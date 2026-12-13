// Magic items: list config (filters/sorts/rows), detail page, cross-references.

import { data, bookEnabled } from "./store.js";
import { esc, cap, sigil, plain } from "./ui.js";

const RARITIES = ["common", "uncommon", "rare", "very rare", "legendary", "artifact", "varies", "unknown"];
const RARITY_LABEL = { common: "Common", uncommon: "Uncommon", rare: "Rare", "very rare": "Very rare", legendary: "Legendary",
  artifact: "Artifact", varies: "Rarity varies", unknown: "Unknown rarity" };
const RARITY_MARK = { common: "C", uncommon: "U", rare: "R", "very rare": "VR", legendary: "L", artifact: "A", varies: "~", unknown: "?" };
const TYPES = ["armor", "potion", "ring", "rod", "scroll", "staff", "wand", "weapon", "wondrous item"];
const DAMAGE = ["acid", "bludgeoning", "cold", "fire", "force", "lightning", "necrotic", "piercing", "poison", "psychic", "radiant", "slashing", "thunder"];
const CONDITIONS = ["blinded", "charmed", "deafened", "exhaustion", "frightened", "grappled", "incapacitated", "invisible", "paralyzed", "petrified", "poisoned", "prone", "restrained", "stunned", "unconscious"];

// A family whose versions differ in rarity (Belt of Giant Strength, Spell Scroll) has its own record with
// `versions` and `chart`, reached by links to the whole family; each version (one rarity) is the listed entry
// and carries `family`.
const isFamily = (r) => Boolean(r.versions);
let listedCache;
/** The items lists, search and cross-references show: every item and version, not the family records. */
export const listedItems = () => (listedCache ||= data.items.filter((r) => !isFamily(r)));

const rarityKey = (r) => (isFamily(r) ? "varies" : r.rarity[0] || "unknown");
const rarityVar = (r) => "r-" + rarityKey(r).replace(" ", "-");
export const rarityText = (r) => r.rarity.map((x) => RARITY_LABEL[x].toLowerCase()).join(", ");

export function typeText(r) {
  return cap(r.type) + (r.subtype ? ` (${r.subtype})` : "");
}

export function prepareItem(r) {
  r._name = r.name.toLowerCase();
  r._text = null;
  // "varies"/"unknown" rank below common, so a rarest-first sort ends with them rather than starting with them
  r._rank = ["varies", "unknown"].includes(rarityKey(r)) ? -1 : RARITIES.indexOf(rarityKey(r));
  return r;
}

function frequent(get, min, label = (v) => v) {
  let cache;
  return () => {
    if (cache) return cache;
    const counts = new Map();
    for (const m of listedItems()) for (const v of get(m)) counts.set(v, (counts.get(v) || 0) + 1);
    cache = [...counts].filter(([, n]) => n >= min).sort((a, b) => b[1] - a[1] || String(a[0]).localeCompare(String(b[0])))
      .map(([v]) => ({ v, label: label(v) }));
    return cache;
  };
}

let baseOptions;
const opt = (v, label) => ({ v, label });

export const itemList = {
  key: "items",
  title: "Magic items",
  noun: ["item", "items"],
  placeholder: "Search magic items",
  defaultSort: "name",
  switcher: [{ key: "items", label: "Magic items" }, { key: "equipment", label: "Equipment" }],
  records: () => listedItems().filter((r) => bookEnabled(r.source)),
  search(r, q, deep) {
    if (r._name.includes(q)) return true;
    if (!deep) return false;
    r._text ||= plain(r.html).toLowerCase();
    return r._text.includes(q);
  },
  filters: [
    { key: "rarity", label: "Rarity", kind: "multi", swatch: "r-",
      options: () => RARITIES.filter((x) => listedItems().some((r) => r.rarity.includes(x))).map((x) => opt(x, RARITY_LABEL[x])),
      value: (r) => r.rarity, swatchKey: (v) => v.replace(" ", "-") },
    { key: "type", label: "Type", kind: "multi", options: TYPES.map((t) => opt(t, cap(t))), value: (r) => r.type },
    { key: "effect", label: "What it does", kind: "multi", array: true,
      help: "Worked out from each item's description, so treat it as a guide",
      options: frequent((m) => m.effects, 1), value: (r) => r.effects },
    { key: "base", label: "Can be made from", kind: "multi", array: true,
      help: "Magic weapons and armor that can take this form",
      options: () => (baseOptions ||= [...new Set(listedItems().flatMap((m) => m.baseItems))]
        .map((id) => opt(id, data.byId.equipment.get(id)?.name || id)).sort((a, b) => a.label.localeCompare(b.label))),
      value: (r) => r.baseItems, chip: (o) => `Made from ${o.label.toLowerCase()}` },
    { key: "bonus", label: "Bonus", kind: "multi", array: true, options: [opt(1, "+1"), opt(2, "+2"), opt(3, "+3")].map((o) => ({ ...o, v: String(o.v) })),
      value: (r) => r.bonus.map(String), chip: (o) => `${o.label} bonus` },
    { key: "attuneby", label: "Attunement limited to", kind: "multi", array: true, options: frequent((m) => m.attuneTags, 1),
      value: (r) => r.attuneTags, chip: (o) => `Attuned by ${o.label.toLowerCase()}` },
    { key: "dmg", label: "Damage it deals", kind: "multi", array: true, options: DAMAGE.map((d) => opt(d, cap(d))),
      value: (r) => r.damageTypes, chip: (o) => `Deals ${o.v}` },
    { key: "resist", label: "Resistance it grants", kind: "multi", array: true,
      options: [...DAMAGE.map((d) => opt(d, cap(d))), opt("chosen", "A type you choose")], value: (r) => r.resist,
      chip: (o) => (o.v === "chosen" ? "Resistance of your choice" : `Resist ${o.v}`) },
    { key: "cond", label: "Conditions it causes", kind: "multi", array: true, options: CONDITIONS.map((c) => opt(c, cap(c))),
      value: (r) => r.conditions, chip: (o) => `Causes ${o.v}` },
    { key: "attune", label: "Requires attunement", kind: "tri", group: "Properties", value: (r) => r.attunement,
      yes: "Requires attunement", no: "No attunement" },
    { key: "spells", label: "Casts spells", kind: "tri", group: "Properties", value: (r) => r.spells.length > 0, no: "Casts no spells" },
    { key: "charges", label: "Has charges", kind: "tri", group: "Properties", value: (r) => Boolean(r.charges), no: "No charges" },
    { key: "consumable", label: "Consumable", kind: "tri", group: "Properties", value: (r) => r.consumable, no: "Not consumable" },
    { key: "cursed", label: "Cursed", kind: "tri", group: "Properties", value: (r) => r.cursed, no: "Not cursed" },
    { key: "sentient", label: "Sentient", kind: "tri", group: "Properties", value: (r) => r.sentient, no: "Not sentient" },
  ],
  sorts: [
    { key: "name", label: "Name", cmp: (a, b) => a.name.localeCompare(b.name) },
    { key: "rarity", label: "Rarity", cmp: (a, b) => a._rank - b._rank, asc: "Common first", desc: "Rarest first",
      section: (r) => RARITY_LABEL[rarityKey(r)] },
    { key: "type", label: "Type", cmp: (a, b) => a.type.localeCompare(b.type), section: (r) => cap(r.type) },
    { key: "source", label: "Source book", cmp: (a, b) => a.source.localeCompare(b.source), section: (r) => data.bookName[r.source] || r.source },
  ],
  row: itemRow,
};

export function itemRow(r) {
  const tags = [r.attunement ? "Attune" : "", r.cursed ? "Cursed" : ""].filter(Boolean).join(" ");
  return `<a class="row" href="#/items/${esc(r.id)}">
    ${sigil(RARITY_MARK[rarityKey(r)], rarityVar(r))}
    <span class="row-main">
      <span class="row-name">${esc(r.name)}</span>
      <span class="row-meta item"><span class="it">${esc(typeText(r))}${isFamily(r) ? `, ${r.versions.length} versions` : ""}</span><span class="tags">${tags}</span></span>
    </span>
    <span class="row-src">${esc(r.source)}</span>
  </a>`;
}

const chipLink = (href, label) => `<a class="chip" href="${esc(href)}">${esc(label)}</a>`;

/** Version names without the words they all start with, for the chart under "All versions of …":
 *  "Spell Scroll (3rd Level)" -> "3rd Level", "Weapon, +2" -> "+2". Full names when any would be left empty. */
function shortNames(names) {
  let p = names.reduce((a, n) => { let i = 0; while (i < a.length && a[i] === n[i]) i++; return a.slice(0, i); });
  while (p && !(/[\s(]$/.test(p) || names.every((n) => n.length === p.length || /[\s,]/.test(n[p.length])))) p = p.slice(0, -1);
  const out = names.map((n) => n.slice(p.length).replace(/^[\s,(]+/, "").replace(/\)$/, "").trim());
  return p && out.every(Boolean) ? out.map(cap) : names;
}

/** A small hexagon and the rarity; the hexagon and first word stay together, so only "Very rare" can wrap. */
function rarityCell(rarity) {
  const [first, ...rest] = RARITY_LABEL[rarity].split(" ");
  return `<span class="nw">${sigil("", "r-" + rarity.replace(" ", "-"), "sigil-sm")}${esc(first)}</span>${rest.length ? " " + esc(rest.join(" ")) : ""}`;
}

/** The family's versions as a table: name (linked), rarity, and the book table's own columns (cells and note are
 *  app HTML from the pipeline, with spell links); `current` is highlighted. The book's own table of versions
 *  is taken out of the description, so this is the only one. */
function versionsChart(fam, current) {
  const { cols, rows } = fam.chart;
  const short = shortNames(rows.map((v) => v.name));
  const cell = (v, i) => {
    const name = esc(short[i]);
    return v.id === current.id ? `<strong>${name}</strong>` : `<a href="#/items/${esc(v.id)}">${name}</a>`;
  };
  const whole = current !== fam && current.html !== fam.html
    ? `<p class="note upcast-note">The book's whole entry, with every version's text: <a href="#/items/${esc(fam.id)}">${esc(fam.name)}</a></p>` : "";
  return `<h2>${current === fam ? "Versions" : `All versions of ${esc(fam.name)}`}</h2>
    <div class="table-wrap versions"><table>
      <thead><tr><th>Version</th><th>Rarity</th>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead>
      <tbody>${rows.map((v, i) => `<tr${v.id === current.id ? ' class="current" aria-current="true"' : ""}>
        <td>${cell(v, i)}</td>
        <td class="rar">${rarityCell(v.rarity)}</td>
        ${v.cells.map((c) => `<td${plain(c).trim().length <= 12 ? ' class="nw"' : ""}>${c}</td>`).join("")}</tr>`).join("")}</tbody>
    </table></div>${fam.chart.note ? `<p class="note upcast-note">${fam.chart.note}</p>` : ""}${whole}`;
}

export function itemDetail(r) {
  const fam = isFamily(r) ? r : r.family ? data.byId.items.get(r.family) : null;
  const facts = [];
  if (!isFamily(r)) for (const x of r.rarity) facts.push(chipLink(`#/items?rarity=${encodeURIComponent(x)}&sort=type`, RARITY_LABEL[x]));
  facts.push(chipLink(`#/items?type=${encodeURIComponent(r.type)}`, cap(r.type)));
  if (r.attunement) facts.push(chipLink("#/items?attune=yes", r.attuneBy ? `Attunement by ${r.attuneBy}` : "Requires attunement"));
  if (r.charges) facts.push(`<span class="chip">${typeof r.charges === "number" ? `${r.charges} charges` : "Uses charges"}</span>`);
  if (r.consumable) facts.push(chipLink("#/items?consumable=yes", "Consumable"));
  if (r.cursed) facts.push(chipLink("#/items?cursed=yes", "Cursed"));
  if (r.sentient) facts.push(chipLink("#/items?sentient=yes", "Sentient"));

  const spells = r.spells.map((id) => data.byId.spells.get(id)).filter(Boolean);
  const bases = r.baseItems.map((id) => data.byId.equipment.get(id)).filter(Boolean);
  const hidden = !bookEnabled(r.source)
    ? `<p class="note">This item is from a book you've turned off in Settings, so it won't appear in lists.</p>` : "";
  return `
    <article class="detail" style="--c: var(--${rarityVar(r)})">
      <header class="detail-head">
        ${sigil(RARITY_MARK[rarityKey(r)], rarityVar(r), "sigil-lg")}
        <div><h1>${esc(r.name)}</h1><p class="subtitle">${esc(typeText(r))}, ${isFamily(r) ? `${r.versions.length} versions` : esc(rarityText(r))}</p></div>
      </header>
      ${hidden}
      <div class="facts">${facts.join("")}</div>
      ${isFamily(r) ? `<p class="note">Each version has its own entry in the list.</p>` : ""}
      ${fam ? versionsChart(fam, r) : ""}
      ${fam ? `<h2>Description</h2>` : ""}
      <div class="prose">${r.html}</div>
      ${r.variants.length ? `<h2>Versions</h2><p class="note">${r.variants.map((v) => esc(v.label)).join("; ")}</p>` : ""}
      ${spells.length ? `<h2>Spells it can cast</h2><div class="class-list">${spells.map((s) => chipLink(`#/spells/${s.id}`, s.name)).join("")}</div>` : ""}
      ${bases.length ? `<h2>Can be made from</h2><div class="class-list">${bases.map((e) => chipLink(`#/equipment/${e.id}`, e.name)).join("")}</div>` : ""}
      <p class="source">${esc(data.bookName[r.source] || r.source)}</p>
    </article>`;
}

// ---------- cross-references ----------

export function itemListDetails(title, list, open = false, keepOrder = false) {
  const shown = list.filter((m) => bookEnabled(m.source));
  if (!shown.length) return "";
  if (!keepOrder) shown.sort((a, b) => a._rank - b._rank || a.name.localeCompare(b.name));
  return `<details class="lore xref-list" ${open ? "open" : ""}><summary>${esc(title)} <small>${shown.length}</small></summary>
    <ul class="list">${shown.map((m) => `<li>${itemRow(m)}</li>`).join("")}</ul></details>`;
}

export const itemsCasting = (spellId) => listedItems().filter((m) => m.spells.includes(spellId));
export const itemsCausing = (cond) => listedItems().filter((m) => m.conditions.includes(cond));
/** Magic items that can be built on a piece of equipment; specific ones (fewer base options) first. */
export const itemsBuiltOn = (eqId) => listedItems().filter((m) => m.baseItems.includes(eqId))
  .sort((a, b) => a.baseItems.length - b.baseItems.length);
