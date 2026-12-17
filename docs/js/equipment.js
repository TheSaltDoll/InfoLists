// Equipment: list config (filters/sorts/rows) and detail page.

import { data, bookEnabled } from "./store.js";
import { esc, cap, plain } from "./ui.js";
import { itemListDetails, itemsBuiltOn } from "./items.js";

const CATEGORIES = ["Weapon", "Armor", "Adventuring gear", "Tools", "Mounts and animals", "Tack and vehicles", "Trade goods", "Expenses"];
const DAMAGE = ["bludgeoning", "piercing", "slashing", "fire", "force", "lightning", "necrotic", "radiant"];
const PROPS = ["ammunition", "finesse", "heavy", "light", "loading", "reach", "special", "thrown", "two-handed", "versatile", "burst fire", "reload",
  "loud", "misfire", "muzzle-loading", "rifled", "scatter"];         // the last five are Zeitgeist's
const KIND_ORDER = ["Simple melee weapon", "Simple ranged weapon", "Martial melee weapon", "Martial ranged weapon",
  "Simple firearm", "Martial firearm", "Renaissance firearm", "Modern firearm", "Futuristic firearm", "Light armor", "Medium armor", "Heavy armor", "Shield"];
const kindRank = (k) => (KIND_ORDER.includes(k) ? KIND_ORDER.indexOf(k) : 100);
const COST_STEPS = [[0.01, "1 cp"], [0.1, "1 sp"], [1, "1 gp"], [5, "5 gp"], [10, "10 gp"], [25, "25 gp"], [50, "50 gp"],
  [100, "100 gp"], [500, "500 gp"], [1000, "1,000 gp"], [10000, "10,000 gp"]];
const WEIGHT_STEPS = [0.25, 0.5, 1, 2, 5, 10, 20, 50, 100, 500];

export function prepareEquipment(r) {
  r._name = r.name.toLowerCase();
  r._text = null;
  r._kind = kindText(r);
  return r;
}

/** "Martial melee weapon", "Light armor", "Artisan's tools", … Zeitgeist's firearms are simple or martial ("Martial firearm"). */
export function kindText(r) {
  if (r.category === "Weapon") {
    if (r.weaponClass === "firearm") return `${r.group.replace(/ firearms$/, "")} firearm`;
    return r.firearm ? `${cap(r.weaponClass)} firearm` : `${cap(r.weaponClass)} ${r.attack} weapon`;
  }
  if (r.category === "Armor") return r.armorType === "shield" ? "Shield" : `${cap(r.armorType)} armor`;
  return r.group && r.group !== r.category ? r.group : r.category;
}

function statText(r) {
  if (r.category === "Weapon") return r.damageDice ? `${r.damageDice} ${r.damageType}` : r.damageText || "No damage";
  if (r.category === "Armor") return `AC ${r.acText}`;
  if (r.speed) return r.speed;
  return r.weightText || "";
}

const opt = (v, label) => ({ v, label });
let groupOptions, dieOptions;

export const equipmentList = {
  key: "equipment",
  title: "Equipment",
  noun: ["item", "items"],
  placeholder: "Search equipment",
  defaultSort: "cat",
  switcher: [{ key: "items", label: "Magic items" }, { key: "equipment", label: "Equipment" }],
  records: () => data.equipment.filter((r) => bookEnabled(r.source)),
  search(r, q, deep) {
    if (r._name.includes(q)) return true;
    if (!deep) return false;
    r._text ||= plain((r.html || "") + " " + (r.xgeHtml || "")).toLowerCase();
    return r._text.includes(q);
  },
  filters: [
    { key: "cat", label: "Category", kind: "multi", options: CATEGORIES.map((c) => opt(c, c)), value: (r) => r.category },
    { key: "kind", label: "Kind", kind: "multi",
      options: () => (groupOptions ||= [...new Set(data.equipment.map((r) => r._kind))].sort().map((k) => opt(k, k))),
      value: (r) => r._kind },
    { key: "cost", label: "Cost", kind: "range", options: COST_STEPS.map(([v, l]) => opt(String(v), l)), value: (r) => r.cost },
    { key: "weight", label: "Weight (lb.)", short: "Weight", kind: "range", options: WEIGHT_STEPS.map((w) => opt(String(w), String(w))), value: (r) => r.weight },
    { key: "wclass", label: "Weapon class", kind: "multi", options: [opt("simple", "Simple"), opt("martial", "Martial"), opt("firearm", "Firearm")],
      value: (r) => (r.firearm ? [r.weaponClass, "firearm"] : r.weaponClass) },     // a Zeitgeist pistol is martial and a firearm
    { key: "attack", label: "Melee or ranged", kind: "multi", options: [opt("melee", "Melee"), opt("ranged", "Ranged")], value: (r) => r.attack },
    { key: "dtype", label: "Damage type", kind: "multi", options: DAMAGE.map((d) => opt(d, cap(d))), value: (r) => r.damageType,
      chip: (o) => `${o.label} damage` },
    { key: "die", label: "Damage die", kind: "multi",
      options: () => (dieOptions ||= [...new Set(data.equipment.map((r) => r.damageDice).filter(Boolean))]
        .sort((a, b) => avg(a) - avg(b)).map((d) => opt(d, d))),
      value: (r) => r.damageDice },
    { key: "prop", label: "Weapon properties", kind: "multi", array: true, options: PROPS.map((p) => opt(p, cap(p))),
      value: (r) => r.properties || [] },
    { key: "armor", label: "Armor type", kind: "multi", options: ["light", "medium", "heavy", "shield"].map((a) => opt(a, cap(a))),
      value: (r) => r.armorType, chip: (o) => (o.v === "shield" ? "Shield" : `${o.label} armor`) },
    { key: "stealth", label: "Stealth disadvantage", kind: "tri", group: "Armor", value: (r) => r.stealthDisadvantage,
      no: "No stealth disadvantage" },
    { key: "str", label: "Strength requirement", kind: "tri", group: "Armor", value: (r) => r.strength != null,
      yes: "Needs Strength", no: "No Strength requirement" },
    { key: "desc", label: "Has a description", kind: "tri", group: "Other", value: (r) => Boolean(r.html || r.xgeHtml),
      no: "Table entry only" },
  ],
  sorts: [
    { key: "name", label: "Name", cmp: (a, b) => a.name.localeCompare(b.name) },
    { key: "cat", label: "Category", cmp: (a, b) => CATEGORIES.indexOf(a.category) - CATEGORIES.indexOf(b.category)
        || kindRank(a._kind) - kindRank(b._kind) || a._kind.localeCompare(b._kind),
      section: (r) => r._kind },
    { key: "cost", label: "Cost", cmp: (a, b) => (a.cost ?? -1) - (b.cost ?? -1), asc: "Cheapest first", desc: "Priciest first" },
    { key: "weight", label: "Weight", cmp: (a, b) => (a.weight ?? -1) - (b.weight ?? -1), asc: "Lightest first", desc: "Heaviest first" },
    { key: "damage", label: "Damage", cmp: (a, b) => (a.damageAvg ?? -1) - (b.damageAvg ?? -1), asc: "Lowest first", desc: "Highest first" },
    { key: "ac", label: "Armor Class", cmp: (a, b) => (a.acBase ?? -1) - (b.acBase ?? -1), asc: "Lowest first", desc: "Highest first" },
  ],
  row: equipmentRow,
};

function avg(d) {
  const m = /^(\d+)d(\d+)$/.exec(d || "");
  return m ? (m[1] * (+m[2] + 1)) / 2 : +d || 0;
}

export function equipmentRow(r) {
  return `<a class="row row-plain" href="#/equipment/${esc(r.id)}">
    <span class="row-main">
      <span class="row-name">${esc(r.name)}</span>
      <span class="row-meta eq"><span class="ek">${esc(r._kind)}</span><span class="es">${esc(statText(r))}</span><span class="ec">${esc(r.costText || "")}</span></span>
    </span>
    <span class="row-src">${esc(r.source)}</span>
  </a>`;
}

const chipLink = (href, label) => `<a class="chip" href="${esc(href)}">${esc(label)}</a>`;
const stat = (label, value, cls = "") => (value ? `<div class="${cls}"><dt>${esc(label)}</dt><dd>${value}</dd></div>` : "");

export function equipmentDetail(r) {
  const cells = [];
  cells.push(["Cost", esc(r.costText || "—")], ["Weight", esc(r.weightText || "—")]);
  if (r.category === "Weapon") {
    cells.push(["Damage", r.damageDice ? `${esc(r.damageDice)} ${esc(r.damageType)}${r.versatile ? `<br><span class="note">${esc(r.versatile)} two-handed</span>` : ""}`
      : r.damageText ? `${esc(r.damageText)}<br><span class="note">See below</span>` : "None"]);
    cells.push(["Range", esc(r.range ? `${r.range} ft.` : r.properties.includes("reach") ? "Reach (+5 ft.)" : "Melee")]);
  }
  if (r.category === "Armor") {
    cells.push(["Armor Class", esc(r.acText)], ["Strength", esc(r.strength ? `Str ${r.strength}` : "—")]);
    cells.push(["Stealth", r.stealthDisadvantage ? "Disadvantage" : "—"], ["Don / doff", esc(r.don && r.doff ? `${r.don} / ${r.doff}` : "—")]);
  }
  if (r.speed) cells.push(["Speed", esc(r.speed)]);
  if (r.capacity) cells.push(["Carrying capacity", esc(r.capacity)]);
  const grid = cells.map(([l, v], i) => stat(l, v, i % 2 ? "r" : "")).join("");

  const props = (r.properties || []).filter((p) => p !== "range");
  const propChips = props.map((p) => chipLink(`#/equipment?prop=${encodeURIComponent(p)}`, cap(p))).join("");
  const propDefs = props.map((p) => data["weapon-properties"]?.[p]).filter(Boolean);
  const creature = r.creature && data.byId.monsters.get(r.creature);
  const hidden = !bookEnabled(r.source) ? `<p class="note">This is from a book you've turned off in Settings, so it won't appear in lists.</p>` : "";

  return `
    <article class="detail">
      <header class="detail-head"><div><h1>${esc(r.name)}</h1><p class="subtitle">${esc(r._kind)}</p></div></header>
      ${hidden}
      <dl class="stats">${grid}</dl>
      ${propChips ? `<div class="facts">${propChips}</div>` : ""}
      ${r.html ? `<div class="prose">${r.html}</div>` : ""}
      ${propDefs.length ? `<details class="lore" open><summary>Weapon properties</summary><div class="prose">${propDefs.join("")}</div></details>` : ""}
      ${r.rulesHtml ? `<details class="lore"><summary>Firearms in Zeitgeist</summary><div class="prose">${r.rulesHtml}</div></details>` : ""}
      ${r.xgeHtml ? `<details class="lore"><summary>Xanathar's Guide: using these tools</summary><div class="prose">${r.xgeHtml}</div></details>` : ""}
      ${creature ? `<h2>Statistics</h2><ul class="list"><li><a class="row row-plain" href="#/monsters/${esc(creature.id)}"><span class="row-main"><span class="row-name">${esc(creature.name)}</span><span class="row-meta"><span>Open its stat block</span></span></span></a></li></ul>` : ""}
      ${itemListDetails("Magic items made from it", itemsBuiltOn(r.id), false, true)}
      <p class="source">${esc(data.bookName[r.source] || r.source)}</p>
    </article>`;
}
