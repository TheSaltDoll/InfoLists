// Features and traits: class and subclass features, Tasha's optional features, racial traits, and the
// choices and named parts inside features (Eldritch Invocations, Maneuvers, Flurry of Blows, ...).
// Data: features.json, from tools/extract_features.py. The list sits in the Character tab.

import { data, bookEnabled } from "./store.js";
import { esc, sigil, plain, ordinal } from "./ui.js";
import { CHAR_SWITCHER, classLabel } from "./classes.js";

const opt = (v, label, extra = {}) => ({ v, label, ...extra });
const KIND = { class: "Class features", subclass: "Subclass features", optional: "Tasha's optional features",
  option: "Choices and parts of features", race: "Racial traits" };
const ACTION = { action: "Action", bonus: "Bonus action", reaction: "Reaction" };
const RECHARGE = { short: "After a short or long rest", long: "After a long rest", dawn: "At dawn" };
const COST = { ki: "Ki points", sorcery: "Sorcery points", superiority: "Superiority dice", channel: "Channel Divinity",
  bardic: "Bardic Inspiration", wildshape: "Wild Shape", psionic: "Psionic Energy dice", slot: "A spell slot", hitdie: "Hit Dice" };
// ability scores in pairs that give the same modifier: [label, modifier]
const PAIRS = [["8–9", -1], ["10–11", 0], ["12–13", 1], ["14–15", 2], ["16–17", 3], ["18–19", 4], ["20", 5]];
const PB_ROWS = [[2, "1st–4th"], [3, "5th–8th"], [4, "9th–12th"], [5, "13th–16th"], [6, "17th–20th"]];
const signed = (n) => (n < 0 ? `−${-n}` : `+${n}`);

export function prepareFeature(r) {
  r._name = r.name.toLowerCase();
  r._text = null;
  r._classLevel = !r.subclassIds.length || (r.owners || []).some((o) => r.classIds.includes(o.id));
  return r;
}

const raceOf = (id) => data.byId.races?.get(id);
const visible = (r) => (r.kind === "race" ? r.races.some((id) => raceOf(id) && bookEnabled(raceOf(id).source)) : r.sources.some(bookEnabled));
const enabledFeatures = () => data.features.filter(visible);

/** Where an entry comes from, in a few words: "Monk", "Way of Shadow (Monk)", "Ki (Monk)", "Elf, Half-Elf". */
export function fromText(r) {
  if (r.kind === "race") return r.races.map((id) => raceOf(id)?.name).filter(Boolean).join(", ");
  if (r.kind === "subclass") return `${r.ownerName} (${r.className})`;
  if (r.kind === "optional") return `${r.className}, Tasha's optional`;
  if (r.kind === "option") return `${r.group} (${[...new Set(r.owners.map((o) => o.name))].join(", ")})`;
  return r.className;
}

const tagText = (r) => (r.action?.length ? r.action.map((a) => ACTION[a]).join(" or ") : "");

export function featureRow(r) {
  const tag = tagText(r);
  return `<a class="row" href="#/features/${esc(r.id)}">
    ${sigil(r.level, r.kind === "race" ? "t-humanoid" : "muted")}
    <span class="row-main"><span class="row-name">${esc(r.name)}</span>
      <span class="row-meta item"><span class="it">${esc(fromText(r))}</span>${tag ? `<span class="tags">${esc(tag)}</span>` : ""}</span></span>
    <span class="row-src">${esc(r.source)}</span></a>`;
}

// ---------- class and subclass filters (picking a subclass hides the other subclasses' features) ----------

const classRecs = () => data.classes.filter((c) => c.kind === "class" && c.id !== "artificer-erlw");
const subClassOf = (id) => data.byId.classes.get(id)?.classId;

function subOptions() {
  return data.classes.filter((s) => s.kind === "subclass" && s.classId !== "artificer-erlw" && bookEnabled(s.source))
    .sort((a, b) => a.name.localeCompare(b.name))
    .map((s) => opt(s.id, s.name, { cls: s.classId, group: classLabel(data.byId.classes.get(s.classId)) }));
}

function subMatch(r, st) {
  const subs = st.sel.sub;
  if (!subs?.size || r._classLevel) return true;
  const picked = new Set([...subs].map(subClassOf));
  return r.subclassIds.some((id) => !picked.has(subClassOf(id)) || subs.has(id));
}

function subPrune(st) {
  const s = st.sel.sub;
  if (!s) return;
  const cls = st.sel.cls || new Set();
  for (const v of [...s]) if (!cls.has(subClassOf(v))) s.delete(v);
  if (!s.size) delete st.sel.sub;
}

// races: picking a subrace also shows the traits of the race it builds on
function raceOptions() {
  return data.races.filter((r) => bookEnabled(r.source)).sort((a, b) => a.name.localeCompare(b.name)).map((r) => opt(r.id, r.name));
}

function raceMatch(r, st) {
  const sel = st.sel.race;
  if (!sel?.size) return true;
  const want = new Set(sel);
  for (const id of sel) for (const p of raceOf(id)?.parents || []) want.add(p);
  return r.races?.some((id) => want.has(id)) || false;
}

export const featureList = {
  key: "features",
  title: "Features and traits",
  noun: ["feature", "features"],
  placeholder: "Search features and traits",
  defaultSort: "class",
  switcher: CHAR_SWITCHER,
  records: enabledFeatures,
  search(r, q, deep) {
    if (r._name.includes(q)) return true;
    if (!deep) return false;
    r._text ||= plain(r.html + " " + (r.prereq || "")).toLowerCase();
    return r._text.includes(q);
  },
  filters: [
    { key: "kind", label: "Show", kind: "multi", options: Object.entries(KIND).map(([v, l]) => opt(v, l)), value: (r) => r.kind, chip: (o) => o.label },
    { key: "cls", label: "Class", kind: "multi", array: true, options: () => classRecs().map((c) => opt(c.id, classLabel(c))), value: (r) => r.classIds },
    { key: "sub", label: "Subclass", kind: "multi", options: subOptions, dependsOn: "cls",
      help: "Shows only these subclasses' features; class features stay.",
      shown: (o, st) => Boolean(st.sel.cls?.has(o.cls)), prune: subPrune, match: subMatch },
    { key: "race", label: "Race", kind: "multi", options: raceOptions, match: raceMatch,
      help: "A subrace also shows the traits of the race it builds on.", chip: (o) => `${o.label} traits` },
    { key: "lvl", label: "Level gained", short: "Level", kind: "range", value: (r) => r.level,
      options: Array.from({ length: 20 }, (_, i) => opt(String(i + 1), ordinal(i + 1))) },
    { key: "act", label: "What it takes", kind: "multi", array: true,
      options: [...Object.entries(ACTION).map(([v, l]) => opt(v, l)), opt("__none", "No action")], value: (r) => r.action,
      chip: (o) => (o.v === "__none" ? "No action" : `Takes ${o.label.toLowerCase()}`) },
    { key: "rest", label: "Uses come back", kind: "multi", options: Object.entries(RECHARGE).map(([v, l]) => opt(v, l)),
      value: (r) => r.recharge || "", chip: (o) => `Back ${o.label.toLowerCase()}` },
    { key: "cost", label: "What it costs", kind: "multi", array: true, options: Object.entries(COST).map(([v, l]) => opt(v, l)),
      value: (r) => (r.cost || []).map((c) => c[0]), chip: (o) => `Costs ${o.label.toLowerCase()}` },
    { key: "chart", label: "Has a chart", kind: "tri", value: (r) => Boolean(r.charts?.length || r.dc || r.casting),
      yes: "Has a chart", no: "No chart" },
  ],
  sorts: [
    { key: "class", label: "Class or race", cmp: (a, b) => a.order - b.order, section: (r) => r.section },
    { key: "level", label: "Level gained", cmp: (a, b) => a.level - b.level || a.order - b.order, section: (r) => `${ordinal(r.level)} level`,
      asc: "Low to high", desc: "High to low" },
    { key: "name", label: "Name", cmp: (a, b) => a.name.localeCompare(b.name) || a.order - b.order },
  ],
  row: featureRow,
};

// ---------- the entry page ----------

const chip = (label) => `<span class="chip">${esc(label)}</span>`;
const chipLink = (href, label) => `<a class="chip" href="${esc(href)}">${esc(label)}</a>`;
const stat = (label, value, wide = false, cls = "") => `<div class="${wide ? "wide" : cls}"><dt>${esc(label)}</dt><dd>${value}</dd></div>`;

/** A dl.stats grid of label/value pairs; short ones go two to a row. */
function statsGrid(items) {
  if (!items.length) return "";
  let html = "", left = true;
  for (const [label, value, wide] of items) {
    if (wide) { html += stat(label, value, true); left = true; continue; }
    html += stat(label, value, false, left ? "" : "r");
    left = !left;
  }
  return `<dl class="stats">${html}</dl>`;
}

function chartHtml(c, fallbackTitle) {
  const title = c.title || fallbackTitle;
  return `${title ? `<h2>${esc(title)}</h2>` : ""}
    <div class="table-wrap upcast chart${c.cols.length > 4 ? " tight" : ""}"><table>
      <thead><tr><th>${esc(c.first || "Level")}</th>${c.cols.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead>
      <tbody>${c.rows.map((row) => `<tr><td>${esc(row[0])}</td>${row.slice(1).map((v) => `<td>${esc(v)}</td>`).join("")}</tr>`).join("")}</tbody>
    </table></div>
    ${c.note ? `<p class="note upcast-note">${esc(c.note)}</p>` : ""}`;
}

const scoreHead = (ability, extra = 0) => `<th colspan="${PAIRS.length}" class="score-head">${esc(ability)} score</th>`;
const pairHeads = () => PAIRS.map(([l, m]) => `<th>${esc(l)}<small>${signed(m)}</small></th>`).join("");

/** Save DC (and spell attack bonus) by proficiency bonus and ability score. */
function dcChart(title, ability, attack) {
  const rows = PB_ROWS.map(([pb, lv]) => `<tr><td>${signed(pb)}<small>${esc(lv)}</small></td>${PAIRS.map(([, m]) =>
    `<td><b>${8 + pb + m}</b>${attack ? `<small>${signed(pb + m)}</small>` : ""}</td>`).join("")}</tr>`).join("");
  return `<h2>${esc(title)}</h2>
    <div class="table-wrap upcast chart score-chart"><table>
      <thead><tr><th rowspan="2">Proficiency<small>bonus</small></th>${scoreHead(ability)}</tr><tr>${pairHeads()}</tr></thead>
      <tbody>${rows}</tbody></table></div>
    <p class="note upcast-note">${attack ? "Each cell: save DC, and attack bonus under it. " : ""}Proficiency bonus goes by your total character level.</p>`;
}

/** Spells a prepared caster can prepare, by class level and ability score (and the wizard's spellbook). */
function preparedChart(r, c) {
  const book = c.spellbook;
  const rows = [];
  for (let lv = c.start; lv <= 20; lv++) {
    const base = c.formula === "half" ? Math.floor(lv / 2) : lv;
    rows.push(`<tr${lv === c.start ? ' class="base"' : ""}><td>${ordinal(lv)}</td>${PAIRS.map(([, m]) => `<td>${Math.max(1, base + m)}</td>`).join("")}${book ? `<td>${6 + 2 * (lv - 1)}</td>` : ""}</tr>`);
  }
  const cls = r.className.toLowerCase();
  const how = c.formula === "half" ? `${c.ability} modifier + half your ${cls} level, rounded down` : `${c.ability} modifier + your ${cls} level`;
  return `<h2>Spells you can prepare</h2>
    <div class="table-wrap upcast chart score-chart"><table>
      <thead><tr><th rowspan="2">Level</th>${scoreHead(c.ability)}${book ? `<th rowspan="2">Spellbook<small>at least</small></th>` : ""}</tr><tr>${pairHeads()}</tr></thead>
      <tbody>${rows.join("")}</tbody></table></div>
    <p class="note upcast-note">${esc(how)}, at least 1.${book ? " Spellbook: the six spells you start with and the two you add at each wizard level; spells you copy add to it." : ""}</p>`;
}

function castingHtml(r) {
  const c = r.casting;
  const ab = c.ability;
  const cls = r.className.toLowerCase();
  const spells = c.mode === "prepared"
    ? (c.formula === "half" ? `Prepared: ${ab} modifier + half your ${cls} level, rounded down (at least 1)` : `Prepared: ${ab} modifier + your ${cls} level (at least 1)`)
    : "Known: a set number for your level, shown in the chart";
  const items = [
    ["Gained at", `${ordinal(c.start)} ${esc(r.className.toLowerCase())} level`], ["Ability", esc(ab)],
    ["Spell save DC", `8 + your proficiency bonus + your ${esc(ab)} modifier`, true],
    ["Spell attack modifier", `Your proficiency bonus + your ${esc(ab)} modifier`, true],
    ["Spells", esc(spells), true],
    ["Changing spells", esc(c.change), true],
  ];
  if (c.limits) items.push(["Which spells", esc(c.limits), true]);
  items.push(["Rituals", esc(c.rituals || "Can't cast spells as rituals"), true], ["Spellcasting focus", esc(c.focus || "None"), true]);
  return `${statsGrid(items)}
    <div class="facts">${chipLink(c.listHref, `${r.ownerName} spell list`)}</div>
    ${dcChart("Spell save DC and attack bonus", ab, true)}
    ${c.mode === "prepared" ? preparedChart(r, c) : ""}
    ${(r.charts || []).map((ch) => chartHtml(ch)).join("")}`;
}

function levelText(r) {
  if (r.kind === "option" && new Set(r.owners.map((o) => o.level)).size > 1) {
    return r.owners.map((o) => `${esc(o.name)} ${ordinal(o.level)}`).join(", ");
  }
  return `${ordinal(r.level)} ${r.levelKind === "character" ? "character" : esc((r.className || "class").toLowerCase())} level`;
}

function optionsHtml(r) {
  const opts = (r.options || []).map((id) => data.byId.features.get(id)).filter((o) => o && visible(o));
  if (!opts.length) return "";
  const meta = (o) => o.prereq || (o.level !== r.level ? `From ${ordinal(o.level)} level` : "");
  return `<h2>${r.optionsAre === "choices" ? "Options" : "Parts of this feature"} <small class="note">${opts.length}</small></h2>
    <ul class="list options-list">${opts.map((o) => {
      const tag = tagText(o);
      return `<li><a class="row" href="#/features/${esc(o.id)}">
        ${sigil(o.level, o.kind === "race" ? "t-humanoid" : "muted")}
        <span class="row-main"><span class="row-name">${esc(o.name.replace(`${o.group}: `, ""))}</span>
          <span class="row-meta item"><span class="it">${esc(meta(o))}</span>${tag ? `<span class="tags">${esc(tag)}</span>` : ""}</span></span>
        <span class="row-src">${esc(o.source)}</span></a></li>`;
    }).join("")}</ul>`;
}

function subtitle(r) {
  if (r.kind === "race") return r.races.length > 1 ? "Racial trait" : `${raceOf(r.races[0])?.name || ""} trait`;
  if (r.kind === "option") {
    const who = [...new Set(r.owners.map((o) => o.name))].join(", ");
    return r.choice ? `${r.group}, ${who}` : `Part of ${r.group}, ${who}`;
  }
  if (r.kind === "subclass") return `${r.ownerName} feature`;
  if (r.kind === "optional") return `${r.className} optional feature`;
  return `${r.className} feature`;
}

function originChips(r) {
  const out = [];
  if (r.kind === "race") {
    for (const id of r.races) { const x = raceOf(id); if (x && bookEnabled(x.source)) out.push(chipLink(`#/races/${x.id}`, x.name)); }
    return out;
  }
  if (r.kind === "option") {
    for (const pid of r.parents) {
      const p = data.byId.features.get(pid);
      if (p && visible(p)) out.push(chipLink(`#/features/${p.id}`, r.parents.length > 1 ? `${p.name} (${p.ownerName})` : `${r.choice ? "Choice from" : "Part of"} ${p.name}`));
    }
    return out;
  }
  const cls = data.byId.classes.get(r.classIds[0]);
  if (cls) out.push(chipLink(`#/classes/${cls.id}`, classLabel(cls)));
  if (r.kind === "subclass") out.push(chipLink(`#/classes/${r.owner}`, r.ownerName));
  if (r.kind === "optional") out.push(chip("Tasha's optional feature"));
  return out;
}

export function featureDetail(r) {
  const items = [];
  if (!r.casting) {
    items.push(["Gained at", levelText(r), r.kind === "option" && r.owners.length > 1]);
    const later = (r.levels || []).filter((l) => l > r.level);
    if (later.length) items.push(["Improves at", later.map(ordinal).join(", ")]);
    if (r.action?.length) items.push(["Takes", esc(tagText(r))]);
    if (r.uses) items.push(["Uses", esc(r.uses)]);
    if (r.recharge) items.push(["Uses come back", esc(RECHARGE[r.recharge])]);
    if (r.cost?.length) items.push(["Costs", esc(r.cost.map((c) => c[1]).join(", "))]);
    if (r.prereq) items.push(["Prerequisite", esc(r.prereq), true]);
  }
  const hidden = !visible(r) ? `<p class="note">This is from a book you've turned off in Settings, so it won't appear in lists.</p>` : "";
  const books = r.sources.map((s) => data.bookName[s] || s).join("; ");
  return `
    <article class="detail feature-page">
      <header class="detail-head">${sigil(r.level, r.kind === "race" ? "t-humanoid" : "muted", "sigil-lg")}
        <div><h1>${esc(r.name)}</h1><p class="subtitle">${esc(subtitle(r))}</p></div>
      </header>
      ${hidden}
      <div class="facts">${originChips(r).join("")}</div>
      ${r.casting ? castingHtml(r) : `
        ${statsGrid(items)}
        ${(r.charts || []).map((c) => chartHtml(c, `${r.name} by level`)).join("")}
        ${r.dc ? dcChart(r.dc.label, r.dc.ability, false) : ""}`}
      ${optionsHtml(r)}
      ${r.casting
        ? `<details class="lore"><summary>The book's text</summary><div class="prose">${r.html}</div></details>`
        : r.html ? `${r.options?.length ? `<h2>Description</h2>` : ""}<div class="prose">${r.html}</div>` : ""}
      <p class="source">${esc(books)}</p>
    </article>`;
}
