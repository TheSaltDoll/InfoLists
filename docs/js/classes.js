// Classes and subclasses: one list (classes with their subclasses beneath), detail pages.

import { data, bookEnabled } from "./store.js";
import { esc, sigil, plain } from "./ui.js";
import { rollChip } from "./dice.js";

const CASTER = { full: "Full spellcaster", half: "Half spellcaster", third: "Third spellcaster", pact: "Pact magic", none: "No spellcasting" };
const CASTER_COLOR = { full: "illusion", half: "abjuration", third: "divination", pact: "necromancy", none: "t-giant" };
const ABILITIES = ["Strength", "Dexterity", "Constitution", "Intelligence", "Wisdom", "Charisma"];
const BOOK_SHORT = { ERLW: "Eberron" };

export const CHAR_SWITCHER = [
  { key: "classes", label: "Classes" }, { key: "races", label: "Races" },
  { key: "feats", label: "Feats" }, { key: "backgrounds", label: "Backgrounds" },
  { key: "features", label: "Features" },
];

const parentOf = (r) => (r.kind === "class" ? r : data.byId.classes.get(r.classId));
/** "Artificer" or "Artificer (Eberron)" when a class exists in two books. */
export const classLabel = (c) => (c ? c.name + (c.id.endsWith("-" + c.source.toLowerCase()) ? ` (${BOOK_SHORT[c.source] || c.source})` : "") : "");
const casterOf = (r) => r.casterType || parentOf(r)?.casterType || "none";

export function prepareClass(r) {
  r._name = r.name.toLowerCase();
  r._text = null;
  return r;
}

const opt = (v, label) => ({ v, label });

export const classList = {
  key: "classes",
  title: "Classes",
  noun: ["entry", "entries"],
  placeholder: "Search classes and subclasses",
  defaultSort: "class",
  switcher: CHAR_SWITCHER,
  records: () => data.classes.filter((r) => bookEnabled(r.source) && bookEnabled(parentOf(r)?.source || r.source)),
  search(r, q, deep) {
    if (r._name.includes(q)) return true;
    if (!deep) return false;
    r._text ||= plain((r.intro || "") + r.features.map((f) => f.name + " " + f.html).join(" ")).toLowerCase();
    return r._text.includes(q);
  },
  filters: [
    { key: "kind", label: "Show", kind: "multi", options: [opt("class", "Classes"), opt("subclass", "Subclasses")], value: (r) => r.kind,
      chip: (o) => `${o.label} only` },
    { key: "cls", label: "Class", kind: "multi", options: () => data.classes.filter((c) => c.kind === "class").map((c) => opt(c.id, classLabel(c))),
      value: (r) => parentOf(r)?.id },
    { key: "cast", label: "Spellcasting", kind: "multi", options: Object.entries(CASTER).map(([v, l]) => opt(v, l)), value: casterOf,
      chip: (o) => o.label },
    { key: "hd", label: "Hit die", kind: "multi", options: [6, 8, 10, 12].map((n) => opt(String(n), `d${n}`)), value: (r) => String(parentOf(r)?.hitDie),
      chip: (o) => `${o.label} hit die` },
    { key: "save", label: "Saving throw proficiencies", kind: "multi", array: true, options: ABILITIES.map((a) => opt(a, a)),
      value: (r) => parentOf(r)?.saves || [], chip: (o) => `${o.label} saves` },
    { key: "armor", label: "Armor training", kind: "multi", array: true,
      options: [opt("light", "Light"), opt("medium", "Medium"), opt("heavy", "Heavy"), opt("shields", "Shields")],
      value: (r) => parentOf(r)?.armorTags || [], chip: (o) => (o.v === "shields" ? "Shields" : `${o.label} armor`) },
    { key: "lvl", label: "Subclass chosen at level", kind: "multi", options: ["1", "2", "3"].map((l) => opt(l, l)),
      value: (r) => (r.kind === "subclass" ? String(r.level) : ""), chip: (o) => `Subclass at level ${o.v}` },
    { key: "bonus", label: "Adds spells to your list", kind: "tri", group: "Subclass extras", value: (r) => r.spells?.length > 0,
      yes: "Adds spells", no: "Adds no spells" },
  ],
  sorts: [
    { key: "class", label: "Class", cmp: (a, b) => classLabel(parentOf(a)).localeCompare(classLabel(parentOf(b)))
        || (a.kind === "class" ? -1 : 0) - (b.kind === "class" ? -1 : 0) || a.name.localeCompare(b.name),
      section: (r) => classLabel(parentOf(r)) },
    { key: "name", label: "Name", cmp: (a, b) => a.name.localeCompare(b.name) },
    { key: "source", label: "Source book", cmp: (a, b) => a.source.localeCompare(b.source), section: (r) => data.bookName[r.source] || r.source },
  ],
  row: classRow,
};

function hitSigil(c, extra = "") {
  return sigil(`d${c?.hitDie ?? "?"}`, CASTER_COLOR[c?.casterType || "none"], `sigil-text ${extra}`);
}

export function classRow(r) {
  if (r.kind === "class") {
    return `<a class="row" href="#/classes/${esc(r.id)}">
      ${hitSigil(r)}
      <span class="row-main"><span class="row-name">${esc(classLabel(r))}</span>
        <span class="row-meta"><span class="it">${esc(CASTER[r.casterType])}${r.spellAbility ? ` (${esc(r.spellAbility)})` : ""}</span></span></span>
      <span class="row-src">${esc(r.source)}</span></a>`;
  }
  const c = parentOf(r);
  return `<a class="row row-plain row-sub" href="#/classes/${esc(r.id)}">
    <span class="row-main"><span class="row-name">${esc(r.name)}</span>
      <span class="row-meta"><span class="it">${esc(c?.name || r.className)} subclass, level ${r.level ?? "?"}</span>${r.spells?.length ? `<span class="tags">Spells</span>` : ""}</span></span>
    <span class="row-src">${esc(r.source)}</span></a>`;
}

const chipLink = (href, label) => `<a class="chip" href="${esc(href)}">${esc(label)}</a>`;
const lvlText = (f) => (f.levels ? `Levels ${f.levels.join(", ")}` : f.level ? `Level ${f.level}` : "");

let entryIndex = null;
/** The id of a feature's own entry in the Features list, or null for one left out (Ability Score Improvement). */
function featureEntry(ownerId, name) {
  if (!data.features) return null;
  entryIndex ||= new Map(data.features.filter((r) => r.featureName && r.kind !== "race").map((r) => [`${r.owner}|${r.featureName}`, r.id]));
  return entryIndex.get(`${ownerId}|${name}`) || null;
}

function featureList(features, ownerId, open = false) {
  return features.map((f) => {
    const id = featureEntry(ownerId, f.name);
    return `<details class="lore feature" ${open ? "open" : ""}><summary><span>${esc(f.name)}</span><small>${esc(lvlText(f))}</small></summary>
    <div class="prose">${f.html}</div>${id ? `<p class="feature-link"><a class="chip" href="#/features/${esc(id)}">Open on its own</a></p>` : ""}</details>`;
  }).join("");
}

/** "Druid circle", "Barbarian primal path", "Wizard arcane tradition" (no doubled class name). */
function subTitle(c) {
  const t = c.subclassTitle || "subclass";
  const base = c.name.split(" ")[0];
  return t.split(" ")[0].toLowerCase() === base.toLowerCase() ? base + t.slice(base.length).toLowerCase() : `${base} ${t.toLowerCase()}`;
}

export function classDetail(r) {
  return r.kind === "class" ? classPage(r) : subclassPage(r);
}

function classPage(c) {
  const facts = [];
  facts.push(`<span class="chip">Saves: ${esc(c.saves.join(", "))}</span>`);
  if (c.hitDie) facts.push(rollChip(`Hit die d${c.hitDie}`, { roll: `1d${c.hitDie}`, what: `Hit die d${c.hitDie}`, label: c.name,
    note: "Plus your Constitution modifier, not included." }));
  if (c.casterType !== "none") {
    const listName = c.name;
    facts.push(chipLink(`#/spells?class=${encodeURIComponent(listName)}&sort=level`, `${c.name} spell list`));
  }
  if (c.multiclass) facts.push(`<span class="chip">Multiclass: ${esc(c.multiclass)}</span>`);
  const subs = c.subclasses.map((id) => data.byId.classes.get(id)).filter((s) => s && bookEnabled(s.source))
    .sort((a, b) => a.name.localeCompare(b.name));
  const hidden = !bookEnabled(c.source) ? `<p class="note">This class is from a book you've turned off in Settings.</p>` : "";
  return `
    <article class="detail" style="--c: var(--${CASTER_COLOR[c.casterType]})">
      <header class="detail-head">${hitSigil(c, "sigil-lg")}
        <div><h1>${esc(classLabel(c))}</h1><p class="subtitle">d${c.hitDie} hit die, ${esc(CASTER[c.casterType].toLowerCase())}${c.spellAbility ? ` (${esc(c.spellAbility)})` : ""}</p></div>
      </header>
      ${hidden}
      <div class="facts">${facts.join("")}</div>
      ${c.tableHtml ? `<div class="table-scroll prose">${c.tableHtml}</div>` : ""}
      <details class="lore"><summary>Hit points, proficiencies and equipment</summary><div class="prose">${c.basicsHtml}</div></details>
      <h2>Class features</h2>
      ${featureList(c.features, c.id)}
      ${c.optional.length ? `<h2>Optional features <small class="note">Tasha's Cauldron</small></h2>${featureList(c.optional, c.id)}` : ""}
      ${c.extras.map((x) => `<details class="lore"><summary><span>${esc(x.title)}</span><small>${esc(x.source)}</small></summary><div class="prose">${x.html}</div></details>`).join("")}
      ${subs.length ? `<h2>${esc(c.subclassTitle ? c.subclassTitle + " options" : "Subclasses")}</h2><ul class="list">${subs.map((s) => `<li>${classRow(s)}</li>`).join("")}</ul>` : ""}
      ${c.lore ? `<details class="lore"><summary>About the ${esc(c.name.toLowerCase())}</summary><div class="prose">${c.lore}</div></details>` : ""}
      <p class="source">${esc(data.bookName[c.source] || c.source)}</p>
    </article>`;
}

const subSpellsHref = (c, v) => `#/spells?class=${encodeURIComponent(c.name)}&sub=${encodeURIComponent(v)}&sort=level`;

/** A chip opening the spell list with this subclass chosen in the Subclass filter. Eldritch Knight and
 *  Arcane Trickster have their own entry in the Class filter. Subclasses with several lists (Circle of
 *  the Land, The Genie) get a row of chips under their spell tables instead (subclassListLinks). */
function subclassSpellLinks(s, c) {
  if (!c || !bookEnabled(s.source)) return [];
  if (s.casterType === "third") return [chipLink(`#/spells?class=${encodeURIComponent(s.name)}&sort=level`, `${s.name} spell list`)];
  if (!s.spells?.length || s.spellGroups) return [];
  return [chipLink(subSpellsHref(c, s.id), `${c.name} spells with ${s.name}`)];
}

function subclassListLinks(s, c) {
  if (!c || !s.spellGroups || !bookEnabled(s.source)) return "";
  return `<p class="note">Open the ${esc(c.name.toLowerCase())} spell list with the spells of:</p>
    <div class="facts">${s.spellGroups.map((g) => chipLink(subSpellsHref(c, `${s.id}.${g.key}`), g.name)).join("")}</div>`;
}

function subclassPage(s) {
  const c = parentOf(s);
  const facts = [];
  if (c) facts.push(chipLink(`#/classes/${c.id}`, classLabel(c)));
  if (s.level) facts.push(`<span class="chip">From level ${s.level}</span>`);
  if (s.casterType === "third") facts.push(`<span class="chip">Third spellcaster</span>`);
  facts.push(...subclassSpellLinks(s, c));
  const kin = c ? c.subclasses.map((id) => data.byId.classes.get(id)).filter((x) => x && x !== s && bookEnabled(x.source)) : [];
  return `
    <article class="detail" style="--c: var(--${CASTER_COLOR[casterOf(s)]})">
      <header class="detail-head">${hitSigil(c, "sigil-lg")}
        <div><h1>${esc(s.name)}</h1><p class="subtitle">${esc(c ? subTitle(c) : "Subclass")}</p></div>
      </header>
      <div class="facts">${facts.join("")}</div>
      ${s.intro ? `<div class="prose">${s.intro}</div>` : ""}
      ${s.spellTable ? `<div class="table-scroll prose sub-spells">${s.spellTable}</div>` : ""}
      ${subclassListLinks(s, c)}
      <h2>Features</h2>
      ${featureList(s.features, s.id, true)}
      ${kin.length ? `<details class="lore xref-list"><summary>Other ${esc(c.name.toLowerCase())} options <small>${kin.length}</small></summary><ul class="list">${kin.sort((a, b) => a.name.localeCompare(b.name)).map((x) => `<li>${classRow(x)}</li>`).join("")}</ul></details>` : ""}
      <p class="source">${esc(data.bookName[s.source] || s.source)}</p>
    </article>`;
}
