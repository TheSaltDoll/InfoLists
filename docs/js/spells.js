// Spells: record preparation, list config (filters/sorts/rows) and detail page.

import { data, bookEnabled, settings } from "./store.js";
import { esc, ordinal, cap, sigil, plain } from "./ui.js";
import { creaturesCasting, creatureListDetails } from "./monsters.js";
import { itemsCasting, itemListDetails } from "./items.js";

export const SCHOOLS = ["abjuration", "conjuration", "divination", "enchantment", "evocation", "illusion", "necromancy", "transmutation"];
const CLASSES = ["Artificer", "Bard", "Cleric", "Druid", "Paladin", "Ranger", "Sorcerer", "Warlock", "Wizard"];
const DAMAGE = ["acid", "bludgeoning", "cold", "fire", "force", "lightning", "necrotic", "piercing", "poison", "psychic", "radiant", "slashing", "thunder"];
const ABILITIES = ["strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma"];
const CONDITIONS = ["blinded", "charmed", "deafened", "exhaustion", "frightened", "grappled", "incapacitated", "invisible", "paralyzed", "petrified", "poisoned", "prone", "restrained", "stunned", "unconscious"];

const RANGE_BUCKETS = [
  ["self", "Self"], ["touch", "Touch"], ["r30", "30 ft or less"], ["r60", "60 ft"], ["r120", "90–120 ft"],
  ["r300", "150–300 ft"], ["rfar", "500 ft or more"], ["sight", "Sight"], ["unlimited", "Unlimited"], ["special", "Special"],
];
const DURATION_BUCKETS = [
  ["inst", "Instantaneous"], ["rounds", "Rounds"], ["m1", "1 minute"], ["m10", "10 minutes"], ["h1", "1 hour"],
  ["h8", "2–8 hours"], ["h24", "24 hours"], ["days", "Days"], ["dispel", "Until dispelled"], ["special", "Special"],
];
const AREA_LABELS = { cone: "Cone", cube: "Cube", cylinder: "Cylinder", line: "Line", sphere: "Sphere", radius: "Radius", square: "Square", wall: "Wall" };

function rangeBucket(r) {
  if (r.rangeType !== "ranged") return r.rangeType;
  const f = r.rangeFeet;
  return f <= 30 ? "r30" : f <= 60 ? "r60" : f <= 120 ? "r120" : f <= 300 ? "r300" : "rfar";
}

function durationBucket(r) {
  if (r.durationUnit === "instantaneous") return "inst";
  if (r.durationUnit === "until dispelled") return "dispel";
  const m = r.durationMinutes;
  if (m == null) return "special";
  return m < 1 ? "rounds" : m <= 1 ? "m1" : m <= 10 ? "m10" : m <= 60 ? "h1" : m <= 480 ? "h8" : m <= 1440 ? "h24" : "days";
}

const CT_ORDER = { "bonus action": 0, reaction: 1, action: 2 };
function castSortKey(r) {
  if (r.castingTimeUnit in CT_ORDER) return CT_ORDER[r.castingTimeUnit];
  const v = r.castingTimeValue || 1;
  return r.castingTimeUnit === "minute" ? 10 + v : r.castingTimeUnit === "hour" ? 1000 + v * 60 : 1e6;
}
function rangeSortKey(r) {
  return { self: 0, touch: 1, sight: 1e7, unlimited: 1e8, special: 1e9 }[r.rangeType] ?? 1 + r.rangeFeet;
}
function durationSortKey(r) {
  if (r.durationUnit === "instantaneous") return 0;
  if (r.durationUnit === "until dispelled") return 1e8;
  return r.durationMinutes ?? 1e9;
}

export function prepareSpell(r) {
  r._range = rangeBucket(r);
  r._dur = durationBucket(r);
  r._ct = castSortKey(r);
  r._rg = rangeSortKey(r);
  r._du = durationSortKey(r);
  r._name = r.name.toLowerCase();
  r._text = null; // built lazily on first description search
  return r;
}

export function levelSchool(r) {
  const s = r.level === 0 ? `${cap(r.school)} cantrip` : `${ordinal(r.level)}-level ${r.school}`;
  return r.ritual ? `${s} (ritual)` : s;
}

/** Classes that can use the spell, counting only lists from enabled books. */
function classesFor(r) {
  return r.classes.filter((c) => (r.classSources[c] || []).some(bookEnabled));
}

function shortCast(r) {
  const v = r.castingTimeValue;
  switch (r.castingTimeUnit) {
    case "action": return "1 action";
    case "bonus action": return "Bonus";
    case "reaction": return "Reaction";
    case "minute": return `${v} min`;
    case "hour": return `${v} hr`;
    default: return "Special";
  }
}

function areaText(a, short) {
  if (!a) return "";
  if (a.label) return a.label;             // a hand-written description (tools/overrides.json)
  if (!a.size) return AREA_LABELS[a.shape].toLowerCase();
  return short ? `${a.size}-ft ${a.shape}` : `${a.size}-foot ${a.shape}`;
}

function shortRange(r) {
  let s;
  if (r.rangeType === "ranged") s = r.rangeFeet >= 5280 ? r.range : `${r.rangeFeet} ft`;
  else s = cap(r.rangeType);
  if (r.area && r.rangeType === "self") s += ` (${areaText(r.area, true)})`;
  return s;
}

// ---------- spells granted by subclasses, races and feats ----------

let grantsBuilt = false;
/** [{kind, id, label, cls}] — where else the spell comes from (subclass lists, racial and feat spells). */
export function spellGrants(r) {
  if (!grantsBuilt) {
    grantsBuilt = true;
    const add = (id, g) => { const sp = data.byId.spells.get(id); if (sp) (sp._grants ||= []).push(g); };
    for (const c of data.classes || []) if (c.kind === "subclass") for (const id of c.spells || []) {
      // Circle of the Land and The Genie: name the lands or genies whose list has it, unless all do
      const groups = (c.spellGroups || []).filter((g) => g.spells.includes(id)).map((g) => g.name);
      const which = groups.length && groups.length < c.spellGroups.length ? `: ${groups.join(", ")}` : "";
      add(id, { kind: "classes", id: c.id, label: `${c.name} (${c.className})${which}`, cls: c.className, source: c.source });
    }
    for (const r of data.races || []) for (const id of r.spells || []) add(id, { kind: "races", id: r.id, label: r.name, source: r.source });
    for (const f of data.feats || []) for (const id of f.spells || []) add(id, { kind: "feats", id: f.id, label: `${f.name} feat`, source: f.source });
  }
  return (r._grants || []).filter((g) => bookEnabled(g.source));
}

// ---------- class and subclass spell lists (the Class and Subclass filters) ----------

// Subclasses of classes without spells of their own: wizard cantrips, and wizard spells of two
// schools up to 4th level. (Their few picks from any school aren't counted.)
const THIRD_CASTERS = [
  { name: "Eldritch Knight", id: "eldritch-knight", schools: ["abjuration", "evocation"] },
  { name: "Arcane Trickster", id: "arcane-trickster", schools: ["enchantment", "illusion"] },
];
const THIRD_GROUP = "Fighter and rogue subclasses: wizard cantrips, and wizard spells of two schools up to 4th level";
const thirdCaster = (name) => THIRD_CASTERS.find((t) => t.name === name);
const onThirdList = (r, t) => classesFor(r).includes("Wizard") && r.level <= 4 && (r.level === 0 || t.schools.includes(r.school));

/** Class names for the Class filter: the spellcasting classes, then Eldritch Knight and Arcane Trickster. */
function classOptions() {
  const thirds = THIRD_CASTERS.filter((t) => bookEnabled(data.byId.classes?.get(t.id)?.source || "PHB"));
  return [...CLASSES.map((c) => opt(c, c)), ...thirds.map((t) => ({ v: t.name, label: t.name, group: THIRD_GROUP }))];
}

// What a subclass's own spells are called in the results ("Domain spell")
const SUB_TAG = { Artificer: "Specialist", Cleric: "Domain", Druid: "Circle", Paladin: "Oath", Warlock: "Patron" };

let subCache = { key: null, list: [] };
/** One option per subclass spell list from enabled books; Circle of the Land and The Genie give one per
 *  land or kind of genie. `spells` are the subclass's own; `lists` are whole class lists it adds (Divine Soul). */
function subOptions() {
  const key = String(settings.books);
  if (subCache.key === key) return subCache.list;
  const list = [];
  for (const c of data.classes || []) {
    if (c.kind !== "subclass" || !c.spells?.length || !bookEnabled(c.source)) continue;
    const base = { group: c.className, cls: c.className, sub: c };
    if (c.spellGroups) {
      for (const g of c.spellGroups) list.push({ ...base, v: `${c.id}.${g.key}`, label: `${c.name}: ${g.name}`, short: g.name, spells: new Set(g.spells), lists: [] });
    } else if (c.id === "divine-soul") {
      list.push({ ...base, v: c.id, label: c.name, short: c.name, spells: new Set(), lists: ["Cleric"] });   // its affinity spells are all cleric spells
    } else {
      list.push({ ...base, v: c.id, label: c.name, short: c.name, spells: new Set(c.spells), lists: [] });
    }
  }
  const order = (o) => CLASSES.indexOf(o.cls);
  list.sort((a, b) => order(a) - order(b) || a.sub.name.localeCompare(b.sub.name) || a.label.localeCompare(b.label));
  subCache = { key, list };
  return list;
}

/** Whether a subclass option adds spell r: its own spells, or a whole class list it opens up. */
function subAdds(o, r) {
  return o.spells.has(r.id) || (o.lists.length > 0 && o.lists.some((l) => classesFor(r).includes(l)));
}

const pickedSubs = (st) => (st.sel.sub?.size ? subOptions().filter((o) => st.sel.sub.has(o.v)) : []);

/** Class filter: each chosen subclass adds its spells to its own class's list. */
function classMatch(r, st) {
  const sel = st.sel.class;
  if (!sel?.size) return true;
  const own = classesFor(r);
  const subs = pickedSubs(st);
  const on = (c) => {
    const t = thirdCaster(c);
    if (t) return onThirdList(r, t);
    return own.includes(c) || subs.some((o) => o.cls === c && subAdds(o, r));
  };
  return st.mode.class === "all" ? [...sel].every(on) : [...sel].some(on);
}

function subEmpty(st) {
  const chosen = [...(st.sel.class || [])].filter((c) => CLASSES.includes(c));
  if (!chosen.length) return null;   // nothing chosen yet, or only Eldritch Knight / Arcane Trickster: hide the group
  return `${listWords(chosen.map((c) => c.toLowerCase())).replace(/^./, (x) => x.toUpperCase())} subclasses don't add spells to the list.`;
}

function subHelp(st) {
  const ds = st.sel.class?.has("Sorcerer") && subOptions().some((o) => o.v === "divine-soul");
  return `Adds the subclass's spells to its class's list.${ds ? " Divine Soul adds the whole cleric list." : ""}`;
}

function subPrune(st) {
  const s = st.sel.sub;
  if (!s) return;
  const cls = st.sel.class || new Set();
  const byV = new Map(subOptions().map((o) => [o.v, o]));
  for (const v of [...s]) if (!byV.has(v) || !cls.has(byV.get(v).cls)) s.delete(v);
  if (!s.size) delete st.sel.sub;
}

/** The row tag for a spell a chosen subclass adds ("Circle spell"; the land or subclass name when several are chosen). */
function subTag(r, st) {
  const subs = st ? pickedSubs(st) : [];
  const hit = subs.find((o) => o.spells.has(r.id) || (o.lists.length && !classesFor(r).includes(o.cls) && subAdds(o, r)));
  if (!hit) return "";
  if (subs.length > 1) return hit.short;
  if (!hit.spells.has(r.id)) return `${hit.lists[0]} list`;
  return `${SUB_TAG[hit.cls] || "Subclass"} spell`;
}

// ---------- list config ----------

const opt = (v, label) => ({ v, label });

export const spellList = {
  key: "spells",
  title: "Spells",
  noun: ["spell", "spells"],
  placeholder: "Search spells",
  defaultSort: "name",
  records: () => data.spells.filter((r) => bookEnabled(r.source)),
  search(r, q, deep) {
    if (r._name.includes(q)) return true;
    if (!deep) return false;
    r._text ||= plain(r.html + " " + (r.higherLevels || "") + " " + (r.material || "")).toLowerCase();
    return r._text.includes(q);
  },
  filters: [
    { key: "level", label: "Level", kind: "multi",
      options: [opt("0", "Cantrip"), ...[1, 2, 3, 4, 5, 6, 7, 8, 9].map((l) => opt(String(l), ordinal(l)))],
      value: (r) => String(r.level), chip: (o) => (o.v === "0" ? "Cantrips" : `${o.label} level`) },
    { key: "class", label: "Class", kind: "multi", array: true, options: classOptions, value: classesFor, match: classMatch },
    { key: "sub", label: "Subclass", kind: "multi", options: subOptions, dependsOn: "class", help: subHelp,
      shown: (o, st) => Boolean(st.sel.class?.has(o.cls)), empty: subEmpty, prune: subPrune, match: () => true },
    { key: "school", label: "School", kind: "multi", swatch: true, options: SCHOOLS.map((s) => opt(s, cap(s))), value: (r) => r.school },
    { key: "ct", label: "Casting time", kind: "multi",
      options: [opt("action", "Action"), opt("bonus action", "Bonus action"), opt("reaction", "Reaction"), opt("minute", "Minutes"), opt("hour", "Hours")],
      value: (r) => r.castingTimeUnit, chip: (o) => `Casting time: ${o.label.toLowerCase()}` },
    { key: "range", label: "Range", kind: "multi", options: RANGE_BUCKETS.map(([v, l]) => opt(v, l)),
      value: (r) => r._range, chip: (o) => `Range: ${o.label.toLowerCase()}` },
    { key: "area", label: "Area of effect", kind: "multi",
      options: [...Object.entries(AREA_LABELS).map(([v, l]) => opt(v, l)), opt("__none", "No area")],
      value: (r) => (r.area ? r.area.shape : "__none"), chip: (o) => (o.v === "__none" ? "No area" : `${o.label} area`) },
    { key: "dur", label: "Duration", kind: "multi", options: DURATION_BUCKETS.map(([v, l]) => opt(v, l)),
      value: (r) => r._dur, chip: (o) => `Duration: ${o.label.toLowerCase()}` },
    { key: "dmg", label: "Damage type", kind: "multi", array: true,
      options: [...DAMAGE.map((d) => opt(d, cap(d))), opt("__none", "No damage")],
      value: (r) => r.damageTypes, chip: (o) => (o.v === "__none" ? "No damage" : `${o.label} damage`) },
    { key: "save", label: "Saving throw", kind: "multi", array: true,
      options: [...ABILITIES.map((a) => opt(a, cap(a))), opt("__none", "No save")],
      value: (r) => r.saves.map((s) => s.toLowerCase()), chip: (o) => (o.v === "__none" ? "No save" : `${o.label} save`) },
    { key: "aid", label: "Helps saving throws", kind: "multi", array: true,
      help: "Spells that give advantage or a bonus on saves, not ones that call for a save",
      options: [...ABILITIES.map((a) => opt(a, cap(a))), opt("all", "All saving throws"), opt("against", "Against some effects"), opt("death", "Death saving throws")],
      value: (r) => r.aidSaves.map(aidKey), chip: (o) => `Helps ${aidLabel(o.v)}` },
    { key: "atk", label: "Attack roll", kind: "multi", array: true,
      options: [opt("melee", "Melee spell attack"), opt("ranged", "Ranged spell attack"), opt("weapon", "Weapon attack"), opt("__none", "No attack roll")],
      value: (r) => r.attackType },
    { key: "cond", label: "Conditions caused", kind: "multi", array: true,
      options: CONDITIONS.map((c) => opt(c, cap(c))), value: (r) => r.conditions },
    { key: "conc", label: "Concentration", kind: "tri", group: "Properties", value: (r) => r.concentration, no: "No concentration" },
    { key: "ritual", label: "Ritual", kind: "tri", group: "Properties", value: (r) => r.ritual, no: "Not a ritual" },
    { key: "dealsdmg", label: "Deals damage", kind: "tri", group: "Properties", value: (r) => r.dealsDamage, no: "Deals no damage" },
    { key: "heal", label: "Restores hit points", kind: "tri", group: "Properties", value: (r) => r.healing, no: "No healing" },
    { key: "scale", label: "Scales at higher levels", kind: "tri", group: "Properties", value: (r) => r.upcast || r.cantripScaling, no: "Doesn't scale" },
    { key: "v", label: "Verbal (V)", kind: "tri", group: "Components", value: (r) => r.v, yes: "Verbal", no: "No verbal" },
    { key: "s", label: "Somatic (S)", kind: "tri", group: "Components", value: (r) => r.s, yes: "Somatic", no: "No somatic" },
    { key: "m", label: "Material (M)", kind: "tri", group: "Components", value: (r) => r.m, yes: "Material", no: "No material" },
    { key: "cost", label: "Material with a gold cost", kind: "tri", group: "Components", value: (r) => Boolean(r.materialCostGp), yes: "Costly material", no: "No costly material" },
    { key: "consumed", label: "Material is consumed", kind: "tri", group: "Components", value: (r) => r.materialConsumed, yes: "Material consumed", no: "Material not consumed" },
  ],
  sorts: [
    { key: "name", label: "Name", cmp: (a, b) => a.name.localeCompare(b.name) },
    { key: "level", label: "Level", cmp: (a, b) => a.level - b.level, asc: "Low to high", desc: "High to low",
      section: (r) => (r.level ? `${ordinal(r.level)} level` : "Cantrips") },
    { key: "school", label: "School", cmp: (a, b) => a.school.localeCompare(b.school), section: (r) => cap(r.school) },
    { key: "ct", label: "Casting time", cmp: (a, b) => a._ct - b._ct, asc: "Fastest first", desc: "Slowest first" },
    { key: "range", label: "Range", cmp: (a, b) => a._rg - b._rg, asc: "Shortest first", desc: "Longest first" },
    { key: "dur", label: "Duration", cmp: (a, b) => a._du - b._du, asc: "Shortest first", desc: "Longest first" },
    { key: "source", label: "Source book", cmp: (a, b) => a.source.localeCompare(b.source),
      section: (r) => data.bookName[r.source] || r.source },
  ],
  row: spellRow,
};

export function spellRow(r, st) {
  const tags = [r.concentration ? "Conc." : "", r.ritual ? "Ritual" : ""].filter(Boolean).join(" ");
  const sub = subTag(r, st);
  return `<a class="row" href="#/spells/${esc(r.id)}">
    ${sigil(r.level === 0 ? "C" : r.level, r.school)}
    <span class="row-main">
      <span class="row-name">${esc(r.name)}</span>
      <span class="row-meta"><span class="ct">${esc(shortCast(r))}</span><span class="rg">${esc(shortRange(r))}</span>${sub ? `<span class="sub-tag">${esc(sub)}</span>` : ""}${tags ? `<span class="tags">${tags}</span>` : ""}</span>
    </span>
    <span class="row-src">${esc(r.source)}</span>
  </a>`;
}

// ---------- detail ----------

const factChip = (href, label) => `<a class="chip" href="${esc(href)}">${esc(label)}</a>`;

// Saving throws a spell makes easier: "Dexterity", "All", "Against some effects", "Death"
const aidKey = (a) => ({ "All": "all", "Against some effects": "against", "Death": "death" }[a] || a.toLowerCase());
function aidLabel(key) {
  return { all: "all saves", against: "saves against some effects", death: "death saves" }[key] || `${cap(key)} saves`;
}

// ---------- casting with a higher-level slot ----------

// The highest spell slot each class gets (warlocks: Pact Magic slots).
const TOP_SLOT = { Bard: 9, Cleric: 9, Druid: 9, Sorcerer: 9, Wizard: 9, Warlock: 5, Paladin: 5, Ranger: 5, Artificer: 5 };
const ORD = (n) => ({ 1: "1st", 2: "2nd", 3: "3rd" }[n] || `${n}th`);

/** The highest slot any class that can cast the spell has, counting subclass lists; 9 when no class lists it. */
function topSlot(r) {
  const classes = new Set([...classesFor(r), ...spellGrants(r).filter((g) => g.kind === "classes").map((g) => g.cls)]);
  const tops = [...classes].map((c) => TOP_SLOT[c]).filter(Boolean);
  return tops.length ? Math.max(r.level, ...tops) : 9;
}

function upcastHtml(r) {
  const t = r.upcastTable;
  if (!t) return "";
  const top = topSlot(r);
  const rows = t.rows.filter((row) => row[0] <= top);
  const casters = [...new Set([...classesFor(r), ...spellGrants(r).filter((g) => g.kind === "classes").map((g) => g.cls)])];
  const why = top < 9
    ? `Stops at ${ORD(top)} level, the highest slot ${listWords(casters.map((c) => c === "Warlock" ? "warlocks (Pact Magic)" : c.toLowerCase() + "s"))} get.` : "";
  const mod = t.rows.some((row) => row.some((v) => /\bmod\b/.test(v))) ? "mod: your spellcasting ability modifier." : "";
  const notes = [t.note, mod, why].filter(Boolean);
  return `<h2>Casting it with a higher-level slot</h2>
    <div class="table-wrap upcast"><table>
      <thead><tr><th>Slot</th>${t.cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead>
      <tbody>${rows.map((row) => `<tr${row[0] === r.level ? ' class="base"' : ""}><td>${ORD(row[0])}</td>${row.slice(1).map((v) => `<td>${esc(v)}</td>`).join("")}</tr>`).join("")}</tbody>
    </table></div>
    ${notes.map((n) => `<p class="note upcast-note">${esc(n)}</p>`).join("")}`;
}

// Cantrips that grow with character level (levelTable, from tools/upcast.py): rows for 1st, 5th, 11th, 17th
const CHAR_ROWS = { 1: "1st–4th", 5: "5th–10th", 11: "11th–16th", 17: "17th–20th" };

function levelHtml(r) {
  const t = r.levelTable;
  if (!t) return "";
  const mod = t.rows.some((row) => row.some((v) => /\bmod\b/.test(v))) ? "mod: your spellcasting ability modifier." : "";
  const notes = ["Character level: a multiclassed character counts all their levels.", mod].filter(Boolean);
  return `<h2>At higher character levels</h2>
    <div class="table-wrap upcast"><table>
      <thead><tr><th>Level</th>${t.cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead>
      <tbody>${t.rows.map((row) => `<tr${row[0] === 1 ? ' class="base"' : ""}><td>${CHAR_ROWS[row[0]] || ORD(row[0])}</td>${row.slice(1).map((v) => `<td>${esc(v)}</td>`).join("")}</tr>`).join("")}</tbody>
    </table></div>
    ${notes.map((n) => `<p class="note upcast-note">${esc(n)}</p>`).join("")}`;
}

function listWords(words) {
  return words.length < 2 ? words.join("") : `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}`;
}

function grantsHtml(r) {
  const g = spellGrants(r);
  if (!g.length) return "";
  return `<h2>Also granted by</h2><div class="class-list">${g.map((x) => `<a class="chip" href="#/${x.kind}/${esc(x.id)}">${esc(x.label)}</a>`).join("")}</div>`;
}

export function spellDetail(r) {
  const school = `var(--${r.school})`;
  const rangeLine = r.area && r.rangeType !== "self" ? `${esc(r.range)}<br><span class="note">${esc(areaText(r.area))}</span>` : esc(r.range);
  const facts = [];
  if (r.concentration) facts.push(factChip("#/spells?conc=yes", "Concentration"));
  if (r.ritual) facts.push(factChip("#/spells?ritual=yes", "Ritual"));
  for (const a of r.attackType) facts.push(factChip(`#/spells?atk=${a}`, { melee: "Melee spell attack", ranged: "Ranged spell attack", weapon: "Weapon attack" }[a]));
  for (const s of r.saves) facts.push(factChip(`#/spells?save=${s.toLowerCase()}`, `${s} save`));
  for (const a of r.aidSaves) facts.push(factChip(`#/spells?aid=${aidKey(a)}`, `Helps ${aidLabel(aidKey(a))}`));
  for (const d of r.damageTypes) facts.push(factChip(`#/spells?dmg=${d}`, `${cap(d)} damage`));
  for (const c of r.conditions) facts.push(factChip(`#/conditions/${c}`, cap(c)));
  if (r.healing) facts.push(factChip("#/spells?heal=yes", "Restores hit points"));

  const classes = r.classes.map((c) => {
    const srcs = r.classSources[c] || [];
    const enabled = srcs.some(bookEnabled);
    const via = srcs.filter((s) => s !== "PHB" && s !== r.source);
    const note = via.length && !srcs.includes("PHB") && !srcs.includes(r.source) ? ` <small>${esc(via.join(", "))}</small>` : "";
    return enabled ? `<a class="chip" href="#/spells?class=${esc(c)}">${esc(c)}${note}</a>` : "";
  }).filter(Boolean);

  const hidden = !bookEnabled(r.source)
    ? `<p class="note">This spell is from a book you've turned off in Settings, so it won't appear in lists.</p>` : "";

  return `
    <article class="detail" style="--c: ${school}">
      <header class="detail-head">
        ${sigil(r.level === 0 ? "C" : r.level, r.school, "sigil-lg")}
        <div><h1>${esc(r.name)}</h1><p class="subtitle">${esc(levelSchool(r))}</p></div>
      </header>
      ${hidden}
      <dl class="stats">
        ${r.reactionTrigger ? `
        <div class="wide"><dt>Casting time</dt><dd>${esc(r.castingTime)}, ${esc(r.reactionTrigger)}</dd></div>
        <div><dt>Range</dt><dd>${rangeLine}</dd></div>
        <div class="r"><dt>Components</dt><dd>${esc(r.components)}</dd></div>
        <div class="wide"><dt>Duration</dt><dd>${esc(r.duration)}</dd></div>` : `
        <div><dt>Casting time</dt><dd>${esc(r.castingTime)}</dd></div>
        <div class="r"><dt>Range</dt><dd>${rangeLine}</dd></div>
        <div><dt>Components</dt><dd>${esc(r.components)}</dd></div>
        <div class="r"><dt>Duration</dt><dd>${esc(r.duration)}</dd></div>`}
      </dl>
      ${r.material ? `<p class="material">Material: ${esc(r.material)}</p>` : ""}
      ${facts.length ? `<div class="facts">${facts.join("")}</div>` : ""}
      <div class="prose">${r.html}</div>
      ${r.higherLevels ? `<div class="prose higher">${r.higherLevels}</div>` : ""}
      ${upcastHtml(r)}
      ${levelHtml(r)}
      ${classes.length ? `<h2>Spell lists</h2><div class="class-list">${classes.join("")}</div>` : ""}
      ${grantsHtml(r)}
      ${creatureListDetails("Creatures that can cast it", creaturesCasting(r.id))}
      ${itemListDetails("Magic items that can cast it", itemsCasting(r.id))}
      <p class="source">${esc(data.bookName[r.source] || r.source)}</p>
    </article>`;
}
