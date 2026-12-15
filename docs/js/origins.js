// Races (with subraces), feats and backgrounds: list configs and detail pages.

import { data, bookEnabled } from "./store.js";
import { esc, cap, plain } from "./ui.js";
import { CHAR_SWITCHER } from "./classes.js";

const ABILITIES = ["Strength", "Dexterity", "Constitution", "Intelligence", "Wisdom", "Charisma"];
const ABBR = { str: "Str", dex: "Dex", con: "Con", int: "Int", wis: "Wis", cha: "Cha" };
const DAMAGE = ["acid", "cold", "fire", "lightning", "necrotic", "poison", "psychic", "radiant", "thunder"];
const SKILLS = ["Acrobatics", "Animal Handling", "Arcana", "Athletics", "Deception", "History", "Insight", "Intimidation",
  "Investigation", "Medicine", "Nature", "Perception", "Performance", "Persuasion", "Religion", "Sleight of Hand", "Stealth", "Survival"];
const opt = (v, label) => ({ v, label });
const chipLink = (href, label) => `<a class="chip" href="${esc(href)}">${esc(label)}</a>`;
const chip = (label) => `<span class="chip">${esc(label)}</span>`;
const sourceLine = (r) => `<p class="source">${esc(data.bookName[r.source] || r.source)}</p>`;

function frequent(list, get, min) {
  let cache;
  return () => {
    if (cache) return cache;
    const counts = new Map();
    for (const r of list()) for (const v of get(r)) counts.set(v, (counts.get(v) || 0) + 1);
    cache = [...counts].filter(([, n]) => n >= min).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([v]) => opt(v, v));
    return cache;
  };
}

export function prepareOrigin(r) {
  r._name = r.name.toLowerCase();
  r._text = null;
  return r;
}

const deepSearch = (fields) => (r, q, deep) => {
  if (r._name.includes(q)) return true;
  if (!deep) return false;
  r._text ||= plain(fields(r)).toLowerCase();
  return r._text.includes(q);
};

// ---------- races ----------

const raceParent = (r) => (r.kind === "subrace" ? data.byId.races.get(r.parents?.[0]) : null);
const family = (r) => raceParent(r) || r;
const familyLabel = (r) => { const f = family(r); return f.name + (f.id.endsWith("-" + f.source.toLowerCase()) ? ` (${f.source === "ERLW" ? "Eberron" : f.source})` : ""); };

export function asiText(r) {
  const parts = Object.entries(r.asi).map(([k, v]) => `${ABBR[k]} +${v}`);
  if (Object.keys(r.asi).length === 6 && Object.values(r.asi).every((v) => v === 1)) return "+1 to every ability";
  if (r.asiFlexible) parts.push(parts.length ? "plus a choice" : "+2/+1 of your choice");
  return parts.join(", ") || "—";
}

function speedText(r) {
  const s = r.speed || {};
  const extra = ["fly", "swim", "climb"].filter((k) => s[k]).map((k) => `${k} ${s[k]}`);
  return [`${s.walk ?? 30} ft.`, ...extra].join(", ");
}

export const raceList = {
  key: "races", title: "Races", noun: ["entry", "entries"], placeholder: "Search races", defaultSort: "family", switcher: CHAR_SWITCHER,
  records: () => data.races.filter((r) => bookEnabled(r.source)),
  search: deepSearch((r) => r.html + " " + (r.lore || "")),
  filters: [
    { key: "kind", label: "Show", kind: "multi", options: [opt("race", "Races"), opt("subrace", "Subraces and dragonmarks")], value: (r) => r.kind, chip: (o) => `${o.label} only` },
    { key: "asi", label: "Ability score increase", kind: "multi", array: true,
      help: "Subraces include their parent race's increases",
      options: [...ABILITIES.map((a) => opt(a.slice(0, 3).toLowerCase(), a)), opt("choice", "Your choice")],
      value: (r) => [...Object.keys(r.asi), ...(r.asiFlexible ? ["choice"] : [])], chip: (o) => `+${o.label}` },
    { key: "size", label: "Size", kind: "multi", array: true, options: [opt("Small", "Small"), opt("Medium", "Medium")], value: (r) => r.size },
    { key: "walk", label: "Walking speed", kind: "multi", options: ["25", "30", "35", "40"].map((v) => opt(v, `${v} ft.`)), value: (r) => String(r.speed?.walk ?? 30),
      chip: (o) => `Speed ${o.label}` },
    { key: "move", label: "Other movement", kind: "multi", array: true, options: [opt("fly", "Fly"), opt("swim", "Swim"), opt("climb", "Climb")],
      value: (r) => ["fly", "swim", "climb"].filter((k) => r.speed?.[k]), chip: (o) => `Can ${o.v}` },
    { key: "dv", label: "Darkvision", kind: "multi", options: [opt("none", "None"), opt("60", "60 ft."), opt("120", "120 ft.")],
      value: (r) => (r.darkvision ? String(r.darkvision) : "none"), chip: (o) => (o.v === "none" ? "No darkvision" : `Darkvision ${o.label}`) },
    { key: "type", label: "Creature type", kind: "multi", options: [opt("humanoid", "Humanoid"), opt("fey", "Fey")], value: (r) => r.creatureType },
    { key: "resist", label: "Damage resistance", kind: "multi", array: true, options: DAMAGE.map((d) => opt(d, cap(d))), value: (r) => r.resist,
      chip: (o) => `Resists ${o.v}` },
    { key: "trait", label: "Traits", kind: "multi", array: true, options: frequent(() => data.races, (r) => r.traits, 2), value: (r) => r.traits },
    { key: "spells", label: "Innate spells", kind: "tri", group: "Gifts", value: (r) => r.spells.length > 0, no: "No innate spells" },
    { key: "skill", label: "Skill proficiency", kind: "tri", group: "Gifts", value: (r) => r.skills.length > 0, no: "No skill proficiency" },
    { key: "weapon", label: "Weapon training", kind: "tri", group: "Gifts", value: (r) => r.weaponTraining, no: "No weapon training" },
    { key: "armor", label: "Armor training", kind: "tri", group: "Gifts", value: (r) => r.armorTraining, no: "No armor training" },
    { key: "mark", label: "Dragonmark", kind: "tri", group: "Gifts", value: (r) => Boolean(r.dragonmark), yes: "Dragonmarks", no: "Not a dragonmark" },
  ],
  sorts: [
    // subraces sit indented under their race, so no section headings are needed
    { key: "family", label: "Race", cmp: (a, b) => familyLabel(a).localeCompare(familyLabel(b)) || (a.kind === "race" ? -1 : 0) - (b.kind === "race" ? -1 : 0) },
    { key: "name", label: "Name", cmp: (a, b) => a.name.localeCompare(b.name) },
    { key: "source", label: "Source book", cmp: (a, b) => a.source.localeCompare(b.source), section: (r) => data.bookName[r.source] || r.source },
  ],
  row: raceRow,
};

export function raceRow(r) {
  return `<a class="row row-plain ${r.kind === "subrace" ? "row-sub" : ""}" href="#/races/${esc(r.id)}">
    <span class="row-main"><span class="row-name">${esc(r.name)}</span>
      <span class="row-meta race"><span class="ra">${esc(asiText(r))}</span><span class="rs">${esc(speedText(r))}</span><span class="tags">${r.darkvision ? `DV ${r.darkvision}` : ""}</span></span></span>
    <span class="row-src">${esc(r.source)}</span></a>`;
}

let traitIndex = null;
/** A race's entries in the Features list, then those of the race it builds on. */
function traitEntries(race) {
  if (!data.features) return [];
  if (!traitIndex) {
    traitIndex = new Map();
    for (const t of data.features) if (t.kind === "race") for (const id of t.races) (traitIndex.get(id) || traitIndex.set(id, []).get(id)).push(t);
  }
  return [...new Set([race.id, ...(race.parents || [])].flatMap((id) => traitIndex.get(id) || []))];
}

export function raceDetail(r) {
  const parents = (r.parents || []).map((id) => data.byId.races.get(id)).filter(Boolean);
  const facts = [chip(asiText(r)), chip(r.size.join(" or ")), chip(`Speed ${speedText(r)}`)];
  if (r.darkvision) facts.push(chip(`Darkvision ${r.darkvision} ft.`));
  if (r.creatureType && r.creatureType !== "humanoid") facts.push(chip(cap(r.creatureType)));
  if (r.languages.length) facts.push(chip(r.languages.join(", ")));
  const subs = (r.subraces || []).map((id) => data.byId.races.get(id)).filter((s) => s && bookEnabled(s.source));
  const spells = r.spells.map((id) => data.byId.spells.get(id)).filter(Boolean);
  const traits = traitEntries(r);
  const kindText = r.kind === "race" ? "Race" : r.dragonmark ? `Dragonmark for ${parents.map((p) => p.name).join(" or ")}` : `Subrace of ${parents[0]?.name || "?"}`;
  return `
    <article class="detail">
      <header class="detail-head"><div><h1>${esc(r.name)}</h1><p class="subtitle">${esc(kindText)}</p></div></header>
      <div class="facts">${facts.join("")}</div>
      <div class="prose">${r.html}</div>
      ${parents.map((p) => `<details class="lore"><summary>${esc(p.name)} traits it builds on</summary><div class="prose">${p.html}</div>
        <p><a class="btn" href="#/races/${esc(p.id)}">Open ${esc(p.name)}</a></p></details>`).join("")}
      ${traits.length ? `<h2>Traits on their own</h2><div class="class-list">${traits.map((t) => chipLink(`#/features/${t.id}`, t.name)).join("")}</div>` : ""}
      ${spells.length ? `<h2>Spells</h2><div class="class-list">${spells.map((s) => chipLink(`#/spells/${s.id}`, s.name)).join("")}</div>` : ""}
      ${subs.length ? `<h2>Subraces and variants</h2><ul class="list">${subs.map((s) => `<li>${raceRow(s)}</li>`).join("")}</ul>` : ""}
      ${r.lore ? `<details class="lore"><summary>About the ${esc(r.name.toLowerCase())}</summary><div class="prose">${r.lore}</div></details>` : ""}
      ${sourceLine(r)}
    </article>`;
}

// ---------- feats ----------

const asiShort = (f) => (f.asi.length ? (f.asi.includes("Any") ? "+1 to any ability" : `+1 ${f.asi.map((a) => a.slice(0, 3)).join(" or ")}`) : "");

export const featList = {
  key: "feats", title: "Feats", noun: ["feat", "feats"], placeholder: "Search feats", defaultSort: "name", switcher: CHAR_SWITCHER,
  records: () => data.feats.filter((r) => bookEnabled(r.source)),
  search: deepSearch((r) => r.html),
  filters: [
    { key: "pre", label: "Prerequisite", kind: "multi", array: true,
      options: [opt("none", "None"), opt("race", "Race"), opt("ability score", "Ability score"), opt("spellcasting", "Spellcasting"), opt("proficiency", "Proficiency"), opt("other", "Other")],
      value: (r) => r.prereqTags, chip: (o) => (o.v === "none" ? "No prerequisite" : `Needs ${o.label.toLowerCase()}`) },
    { key: "race", label: "For race", kind: "multi", array: true, options: frequent(() => data.feats, (r) => r.races, 1), value: (r) => r.races,
      chip: (o) => `${o.label} feats` },
    { key: "asi", label: "Raises an ability (half-feat)", kind: "multi", array: true, options: [...ABILITIES.map((a) => opt(a, a)), opt("Any", "Any ability")],
      value: (r) => r.asi, chip: (o) => `+1 ${o.label}` },
    { key: "fx", label: "What it helps with", kind: "multi", array: true, help: "Worked out from each feat's text, so treat it as a guide",
      options: frequent(() => data.feats, (r) => r.effects, 1), value: (r) => r.effects },
    { key: "half", label: "Half-feat (+1 to an ability)", kind: "tri", group: "Properties", value: (r) => r.asi.length > 0, yes: "Half-feat", no: "Not a half-feat" },
    { key: "spells", label: "Grants specific spells", kind: "tri", group: "Properties", value: (r) => r.spells.length > 0, no: "Grants no specific spells" },
  ],
  sorts: [
    { key: "name", label: "Name", cmp: (a, b) => a.name.localeCompare(b.name) },
    { key: "source", label: "Source book", cmp: (a, b) => a.source.localeCompare(b.source), section: (r) => data.bookName[r.source] || r.source },
  ],
  row: (r) => `<a class="row row-plain" href="#/feats/${esc(r.id)}">
    <span class="row-main"><span class="row-name">${esc(r.name)}</span>
      <span class="row-meta item"><span class="it">${esc(r.prerequisite || "No prerequisite")}</span><span class="tags">${esc(asiShort(r))}</span></span></span>
    <span class="row-src">${esc(r.source)}</span></a>`,
};

export function featDetail(r) {
  const facts = [chip(r.prerequisite ? `Prerequisite: ${r.prerequisite}` : "No prerequisite")];
  if (r.asi.length) facts.push(chip(asiShort(r)));
  const spells = r.spells.map((id) => data.byId.spells.get(id)).filter(Boolean);
  return `
    <article class="detail">
      <header class="detail-head"><div><h1>${esc(r.name)}</h1><p class="subtitle">Feat</p></div></header>
      <div class="facts">${facts.join("")}</div>
      <div class="prose">${r.html}</div>
      ${spells.length ? `<h2>Spells</h2><div class="class-list">${spells.map((s) => chipLink(`#/spells/${s.id}`, s.name)).join("")}</div>` : ""}
      ${sourceLine(r)}
    </article>`;
}

// ---------- backgrounds ----------

export const backgroundList = {
  key: "backgrounds", title: "Backgrounds", noun: ["background", "backgrounds"], placeholder: "Search backgrounds", defaultSort: "name", switcher: CHAR_SWITCHER,
  records: () => data.backgrounds.filter((r) => bookEnabled(r.source)),
  search: deepSearch((r) => r.intro + " " + (r.feature?.html || "")),
  filters: [
    { key: "skill", label: "Skill proficiencies", kind: "multi", array: true, options: SKILLS.map((s) => opt(s, s)), value: (r) => r.skills },
    { key: "tools", label: "Tool proficiencies", kind: "tri", group: "Also grants", value: (r) => r.tools, no: "No tools" },
    { key: "langs", label: "Languages", kind: "tri", group: "Also grants", value: (r) => r.languages, no: "No languages" },
    { key: "variant", label: "Has a variant", kind: "tri", group: "Also grants", value: (r) => r.variants.length > 0, no: "No variant" },
  ],
  sorts: [
    { key: "name", label: "Name", cmp: (a, b) => a.name.localeCompare(b.name) },
    { key: "source", label: "Source book", cmp: (a, b) => a.source.localeCompare(b.source), section: (r) => data.bookName[r.source] || r.source },
  ],
  row: (r) => `<a class="row row-plain" href="#/backgrounds/${esc(r.id)}">
    <span class="row-main"><span class="row-name">${esc(r.name)}</span>
      <span class="row-meta item"><span class="it">${esc(r.skills.join(", "))}</span><span class="tags">${r.variants.length ? "Variant" : ""}</span></span></span>
    <span class="row-src">${esc(r.source)}</span></a>`,
};

export function backgroundDetail(r) {
  const stat = (label, value, cls = "") => (value ? `<div class="${cls}"><dt>${esc(label)}</dt><dd>${esc(value)}</dd></div>` : "");
  return `
    <article class="detail">
      <header class="detail-head"><div><h1>${esc(r.name)}</h1><p class="subtitle">Background</p></div></header>
      <div class="facts">${r.skills.map((s) => chipLink(`#/backgrounds?skill=${encodeURIComponent(s)}`, s)).join("")}</div>
      <dl class="stats">
        ${stat("Skill proficiencies", r.skillsText, "wide")}${stat("Tool proficiencies", r.toolsText, "wide")}
        ${stat("Languages", r.languagesText, "wide")}${stat("Equipment", r.equipmentText, "wide")}
      </dl>
      ${r.intro ? `<div class="prose">${r.intro}</div>` : ""}
      ${r.feature ? `<details class="lore" open><summary>Feature: ${esc(r.feature.name)}</summary><div class="prose">${r.feature.html}</div></details>` : ""}
      ${r.extras.map((x) => `<details class="lore"><summary>${esc(x.title)}</summary><div class="prose">${x.html}</div></details>`).join("")}
      ${r.characteristics ? `<details class="lore"><summary>Suggested characteristics</summary><div class="prose">${r.characteristics}</div></details>` : ""}
      ${r.variants.map((v) => `<details class="lore"><summary>${esc(v.title)}</summary><div class="prose">${v.html}</div></details>`).join("")}
      ${sourceLine(r)}
    </article>`;
}
