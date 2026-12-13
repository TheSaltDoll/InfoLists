// Monsters: record preparation, list config (filters/sorts/rows), detail page, lore.

import { data, bookEnabled, loadLazy } from "./store.js";
import { rollChip, initiativeOpts } from "./dice.js";
import { esc, cap, sigil, plain } from "./ui.js";

export const TYPES = ["aberration", "beast", "celestial", "construct", "dragon", "elemental", "fey", "fiend",
  "giant", "humanoid", "monstrosity", "ooze", "plant", "undead"];
const SIZES = ["Tiny", "Small", "Medium", "Large", "Huge", "Gargantuan"];
const DAMAGE = ["acid", "bludgeoning", "cold", "fire", "force", "lightning", "necrotic", "piercing", "poison", "psychic", "radiant", "slashing", "thunder"];
const ABILITIES = ["strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma"];
const CONDITIONS = ["blinded", "charmed", "deafened", "exhaustion", "frightened", "grappled", "incapacitated", "invisible", "paralyzed", "petrified", "poisoned", "prone", "restrained", "stunned", "unconscious"];
const ENVIRONMENTS = ["Arctic", "Coastal", "Desert", "Forest", "Grassland", "Hill", "Mountain", "Swamp", "Underdark", "Underwater", "Urban"];
const CRS = [0, 0.125, 0.25, 0.5, ...Array.from({ length: 30 }, (_, i) => i + 1)];
const HP_STEPS = [1, 10, 25, 50, 75, 100, 150, 200, 250, 300, 400, 500, 700];

export const crLabel = (n) => (n == null ? "—" : n === 0.125 ? "1/8" : n === 0.25 ? "1/4" : n === 0.5 ? "1/2" : String(n));
const crGlyph = (n) => (n == null ? "–" : n === 0.125 ? "⅛" : n === 0.25 ? "¼" : n === 0.5 ? "½" : String(n));

export function prepareMonster(r) {
  r._name = r.name.toLowerCase();
  r._text = null;
  r._moves = ["fly", "swim", "climb", "burrow"].filter((k) => r.speed[k]).concat(r.speed.hover ? ["hover"] : []);
  r._fastest = Math.max(0, ...["walk", "fly", "swim", "climb", "burrow"].map((k) => r.speed[k] || 0));
  r._sizeIdx = Math.max(0, ...r.size.map((s) => SIZES.indexOf(s)));
  r._senses = Object.keys(r.senses);
  return r;
}

export function monsterKind(r) {
  const size = r.size.length ? r.size.join(" or ") : "";
  const type = r.swarm ? `swarm of ${r.type}s` : r.type || "creature";
  const tags = r.tags.length ? ` (${r.tags.join(", ")})` : "";
  return `${size} ${type}${tags}`.trim();
}

/** Options computed once from the data: the commonest traits, languages and subtypes. */
function frequent(get, min) {
  let cache;
  return () => {
    if (cache) return cache;
    const counts = new Map();
    for (const m of data.monsters) for (const v of get(m)) counts.set(v, (counts.get(v) || 0) + 1);
    cache = [...counts].filter(([, n]) => n >= min).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
      .map(([v]) => ({ v, label: v }));
    return cache;
  };
}

let acOptions;
const opt = (v, label) => ({ v, label });

// ---------- list config ----------

export const monsterList = {
  key: "monsters",
  title: "Monsters",
  noun: ["creature", "creatures"],
  placeholder: "Search creatures",
  defaultSort: "name",
  records: () => data.monsters.filter((r) => bookEnabled(r.source)),
  search(r, q, deep) {
    if (r._name.includes(q)) return true;
    if (!deep) return false;
    r._text ||= plain(r.html).toLowerCase();
    return r._text.includes(q);
  },
  filters: [
    { key: "cr", label: "Challenge rating", short: "CR", kind: "range",
      options: CRS.map((n) => opt(String(n), crLabel(n))), value: (r) => r.crNum },
    { key: "type", label: "Type", kind: "multi", swatch: "t-", options: TYPES.map((t) => opt(t, cap(t))), value: (r) => r.type },
    { key: "size", label: "Size", kind: "multi", array: true, options: SIZES.map((s) => opt(s, s)), value: (r) => r.size },
    { key: "env", label: "Environment", kind: "multi", array: true, help: "From the Dungeon Master's Guide lists, so Monster Manual creatures only",
      options: ENVIRONMENTS.map((e) => opt(e, e)), value: (r) => r.environments },
    { key: "align", label: "Alignment", kind: "multi", array: true,
      help: "Choose “all of these” to combine, e.g. Lawful + Evil",
      options: [opt("lawful", "Lawful"), opt("neutral", "Neutral"), opt("chaotic", "Chaotic"), opt("good", "Good"), opt("evil", "Evil"), opt("unaligned", "Unaligned"), opt("any", "Any alignment")],
      value: (r) => r.alignTags },
    { key: "move", label: "Movement", kind: "multi", array: true,
      options: [opt("fly", "Fly"), opt("swim", "Swim"), opt("climb", "Climb"), opt("burrow", "Burrow"), opt("hover", "Hover")],
      value: (r) => r._moves, chip: (o) => `Can ${o.label.toLowerCase()}` },
    { key: "senses", label: "Senses", kind: "multi", array: true,
      options: ["darkvision", "blindsight", "tremorsense", "truesight"].map((s) => opt(s, cap(s))), value: (r) => r._senses },
    { key: "resist", label: "Damage resistances", kind: "multi", array: true, options: DAMAGE.map((d) => opt(d, cap(d))),
      value: (r) => r.resist, chip: (o) => `Resists ${o.v}` },
    { key: "immune", label: "Damage immunities", kind: "multi", array: true, options: DAMAGE.map((d) => opt(d, cap(d))),
      value: (r) => r.immune, chip: (o) => `Immune to ${o.v}` },
    { key: "vuln", label: "Damage vulnerabilities", kind: "multi", array: true, options: DAMAGE.map((d) => opt(d, cap(d))),
      value: (r) => r.vuln, chip: (o) => `Vulnerable to ${o.v}` },
    { key: "cimm", label: "Condition immunities", kind: "multi", array: true, options: CONDITIONS.map((c) => opt(c, cap(c))),
      value: (r) => r.condImmune, chip: (o) => `Can't be ${o.v}` },
    { key: "dealt", label: "Damage it deals", kind: "multi", array: true, options: DAMAGE.map((d) => opt(d, cap(d))),
      value: (r) => r.damageDealt, chip: (o) => `Deals ${o.v}` },
    { key: "atk", label: "Attacks", kind: "multi", array: true,
      options: [opt("melee weapon", "Melee weapon"), opt("ranged weapon", "Ranged weapon"), opt("melee spell", "Melee spell"), opt("ranged spell", "Ranged spell")],
      value: (r) => r.attackTypes },
    { key: "forces", label: "Saving throws it forces", kind: "multi", array: true, options: ABILITIES.map((a) => opt(a, cap(a))),
      value: (r) => r.savesForced, chip: (o) => `Forces ${o.label} saves` },
    { key: "inflicts", label: "Conditions it causes", kind: "multi", array: true, options: CONDITIONS.map((c) => opt(c, cap(c))),
      value: (r) => r.conditionsInflicted, chip: (o) => `Causes ${o.v}` },
    { key: "trait", label: "Traits", kind: "multi", array: true, options: frequent((m) => m.traits, 5), value: (r) => r.traits },
    { key: "lang", label: "Languages", kind: "multi", array: true, options: frequent((m) => m.languages, 2), value: (r) => r.languages,
      chip: (o) => `Speaks ${o.label}` },
    { key: "tag", label: "Subtype", kind: "multi", array: true, options: frequent((m) => m.tags, 2), value: (r) => r.tags },
    { key: "legendary", label: "Legendary actions", kind: "tri", group: "Abilities", value: (r) => r.legendary, no: "Not legendary" },
    { key: "lair", label: "Lair actions", kind: "tri", group: "Abilities", value: (r) => Boolean(r.lair), no: "No lair actions" },
    { key: "lres", label: "Legendary resistance", kind: "tri", group: "Abilities", value: (r) => r.legendaryResistance, no: "No legendary resistance" },
    { key: "caster", label: "Casts spells", kind: "tri", group: "Abilities", value: (r) => r.spellcaster, yes: "Spellcaster", no: "Not a spellcaster" },
    { key: "innate", label: "Innate spellcasting", kind: "tri", group: "Abilities", value: (r) => r.innateSpellcasting, no: "No innate spellcasting" },
    { key: "multi", label: "Multiattack", kind: "tri", group: "Abilities", value: (r) => r.multiattack, no: "No multiattack" },
    { key: "bonus", label: "Bonus actions", kind: "tri", group: "Abilities", value: (r) => r.hasBonusActions, no: "No bonus actions" },
    { key: "react", label: "Reactions", kind: "tri", group: "Abilities", value: (r) => r.hasReactions, no: "No reactions" },
    { key: "nonmag", label: "Shrugs off nonmagical weapons", kind: "tri", group: "Abilities", value: (r) => r.nonmagicalWeapons,
      yes: "Resists nonmagical weapons", no: "Nonmagical weapons work" },
    { key: "tele", label: "Telepathy", kind: "tri", group: "Abilities", value: (r) => r.telepathy != null, no: "No telepathy" },
    { key: "swarm", label: "Swarm", kind: "tri", group: "Kind of creature", value: (r) => r.swarm, no: "Not a swarm" },
    { key: "npc", label: "Monster Manual NPC", kind: "tri", group: "Kind of creature", value: (r) => r.npc, yes: "NPC", no: "Not an NPC" },
    { key: "hascr", label: "Has a challenge rating", kind: "tri", group: "Kind of creature", value: (r) => !r.noCR,
      yes: "Has a challenge rating", no: "Companions and summoned" },
    { key: "ac", label: "Armor Class", short: "AC", kind: "range", value: (r) => r.ac,
      options: () => (acOptions ||= [...new Set(data.monsters.map((m) => m.ac).filter((x) => x != null))].sort((a, b) => a - b).map((n) => opt(String(n), String(n)))) },
    { key: "hp", label: "Hit points", short: "HP", kind: "range", value: (r) => r.hp, options: HP_STEPS.map((n) => opt(String(n), String(n))) },
  ],
  sorts: [
    { key: "name", label: "Name", cmp: (a, b) => a.name.localeCompare(b.name) },
    { key: "cr", label: "Challenge rating", cmp: (a, b) => (a.crNum ?? -1) - (b.crNum ?? -1), asc: "Low to high", desc: "High to low",
      section: (r) => (r.crNum == null ? "No challenge rating" : `Challenge ${crLabel(r.crNum)}`) },
    { key: "type", label: "Type", cmp: (a, b) => (a.type || "").localeCompare(b.type || ""), section: (r) => cap(r.type || "Other") },
    { key: "size", label: "Size", cmp: (a, b) => a._sizeIdx - b._sizeIdx, asc: "Smallest first", desc: "Largest first",
      section: (r) => r.size.join(" or ") || "Unknown size" },
    { key: "ac", label: "Armor Class", cmp: (a, b) => (a.ac ?? 0) - (b.ac ?? 0), asc: "Lowest first", desc: "Highest first" },
    { key: "hp", label: "Hit points", cmp: (a, b) => (a.hp ?? 0) - (b.hp ?? 0), asc: "Lowest first", desc: "Highest first" },
    { key: "speed", label: "Fastest speed", cmp: (a, b) => a._fastest - b._fastest, asc: "Slowest first", desc: "Fastest first" },
    { key: "source", label: "Source book", cmp: (a, b) => a.source.localeCompare(b.source), section: (r) => data.bookName[r.source] || r.source },
  ],
  row: monsterRow,
};

export function monsterRow(r) {
  const tag = r.legendary ? "Legendary" : r.noCR ? "No CR" : "";
  return `<a class="row" href="#/monsters/${esc(r.id)}">
    ${sigil(crGlyph(r.crNum), "t-" + (r.type || "none"))}
    <span class="row-main">
      <span class="row-name">${esc(r.name)}</span>
      <span class="row-meta mon"><span class="mt">${esc(cap(monsterKind(r).replace(/\s*\(.*\)$/, "")))}</span><span class="ac">AC ${r.ac ?? "–"}</span><span class="hp">HP ${r.hp ?? "–"}</span><span class="tags">${tag}</span></span>
    </span>
    <span class="row-src">${esc(r.source)}</span>
  </a>`;
}

// ---------- detail ----------

const chipLink = (href, label) => `<a class="chip" href="${esc(href)}">${esc(label)}</a>`;

export function monsterDetail(r) {
  const facts = [];
  if (r.crNum != null) facts.push(chipLink(`#/monsters?cr=${r.crNum}..${r.crNum}&sort=type`, `CR ${crLabel(r.crNum)}${r.xp != null ? `, ${r.xp.toLocaleString()} XP` : ""}`));
  if (r.pb != null) facts.push(`<span class="chip">Proficiency +${r.pb}</span>`);
  if (r.abilities?.dex != null) { const ini = initiativeOpts(r.abilities.dex, r.name); facts.push(rollChip(ini.text, ini.opts)); }
  if (r.type) facts.push(chipLink(`#/monsters?type=${r.type}`, cap(r.type)));
  for (const e of r.environments) facts.push(chipLink(`#/monsters?env=${e}`, e));
  if (r.legendary) facts.push(chipLink("#/monsters?legendary=yes&sort=cr", "Legendary"));
  const hidden = !bookEnabled(r.source)
    ? `<p class="note">This creature is from a book you've turned off in Settings, so it won't appear in lists.</p>` : "";
  return `
    <article class="detail detail-monster" style="--c: var(--t-${esc(r.type || "none")})">
      <header class="detail-head">
        ${sigil(crGlyph(r.crNum), "t-" + (r.type || "none"), "sigil-lg")}
        <div><h1>${esc(r.name)}</h1><p class="subtitle">${esc(cap(monsterKind(r)))}${r.alignment ? `, ${esc(r.alignment)}` : ""}</p></div>
      </header>
      ${hidden}
      ${facts.length ? `<div class="facts">${facts.join("")}</div>` : ""}
      <div class="statblock">${r.html}</div>
      <div class="lore-slot" data-monster="${esc(r.id)}">${r.lore.length || r.lair ? `<p class="note">Loading lore…</p>` : ""}</div>
      <p class="source">${esc(data.bookName[r.source] || r.source)}</p>
    </article>`;
}

/** Lair actions, lore and related creatures arrive after the lore file loads. */
export async function fillMonsterLore(root, r, fixLinks) {
  const slot = root.querySelector(`.lore-slot[data-monster="${CSS.escape(r.id)}"]`);
  if (!slot) return;
  let lore;
  try {
    lore = await loadLazy("lore");
  } catch {
    slot.innerHTML = `<p class="note">The lore couldn't be loaded. Check your connection and try again.</p>`;
    return;
  }
  if (!slot.isConnected) return;
  let html = "";
  const lair = r.lair && lore[r.lair]?.lair;
  if (lair) html += `<details class="lore" open><summary>Lair actions and regional effects</summary><div class="prose">${lair}</div></details>`;
  const sections = r.lore.map((id) => lore[id]).filter(Boolean);
  if (sections.length) {
    html += `<h2>Lore</h2>` + sections.map((s) => `<details class="lore"><summary>${esc(s.title)}</summary><div class="prose">${s.html}</div></details>`).join("");
  }
  // related creatures: those sharing the most specific lore section that has company
  for (const id of r.lore) {
    const kin = data.monsters.filter((m) => m !== r && bookEnabled(m.source) && m.lore.includes(id));
    if (kin.length) {
      kin.sort((a, b) => (a.crNum ?? -1) - (b.crNum ?? -1) || a.name.localeCompare(b.name));
      html += `<h2>More in “${esc(lore[id]?.title || "this entry")}”</h2><ul class="list">${kin.slice(0, 40).map((m) => `<li>${monsterRow(m)}</li>`).join("")}</ul>`;
      break;
    }
  }
  slot.innerHTML = html;
  fixLinks(slot);
}

// ---------- cross-references used by spells and conditions ----------

let castBy;
export function creaturesCasting(spellId) {
  if (!castBy) {
    castBy = new Map();
    for (const m of data.monsters) for (const s of m.spells) (castBy.get(s) || castBy.set(s, []).get(s)).push(m);
  }
  return (castBy.get(spellId) || []).filter((m) => bookEnabled(m.source));
}

export function creatureListDetails(title, list, open = false) {
  if (!list.length) return "";
  const sorted = [...list].sort((a, b) => (a.crNum ?? -1) - (b.crNum ?? -1) || a.name.localeCompare(b.name));
  return `<details class="lore xref-list" ${open ? "open" : ""}><summary>${esc(title)} <small>${sorted.length}</small></summary>
    <ul class="list">${sorted.map((m) => `<li>${monsterRow(m)}</li>`).join("")}</ul></details>`;
}
