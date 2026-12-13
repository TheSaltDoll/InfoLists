// Conditions: list and detail (with the spells and creatures that cause each one).

import { data, bookEnabled } from "./store.js";
import { esc, plural } from "./ui.js";
import { spellRow } from "./spells.js";
import { creatureListDetails } from "./monsters.js";
import { itemsCausing, itemListDetails } from "./items.js";

const causingSpells = (id) => data.spells.filter((s) => bookEnabled(s.source) && s.conditions.includes(id));
const causingCreatures = (id) => data.monsters.filter((m) => bookEnabled(m.source) && m.conditionsInflicted.includes(id));
const immuneCreatures = (id) => data.monsters.filter((m) => bookEnabled(m.source) && m.condImmune.includes(id));

export function conditionsView() {
  const rows = data.conditions.map((c) => {
    const s = causingSpells(c.id).length, m = causingCreatures(c.id).length;
    const parts = [s && plural(s, ["spell", "spells"]), m && plural(m, ["creature", "creatures"])].filter(Boolean);
    return `<li><a class="row" href="#/conditions/${esc(c.id)}">
      <span class="row-main"><span class="row-name">${esc(c.name)}</span>
      <span class="row-meta"><span>${parts.length ? `Caused by ${parts.join(" and ")}` : "Nothing here causes it"}</span></span></span>
    </a></li>`;
  }).join("");
  return `
    <header class="list-head"><div class="title-row"><h1>Conditions</h1><span class="count">${data.conditions.length}</span></div></header>
    <ul class="list">${rows}</ul>`;
}

export function conditionDetail(c) {
  const spells = causingSpells(c.id).sort((a, b) => a.level - b.level || a.name.localeCompare(b.name));
  return `
    <article class="detail">
      <header class="detail-head"><div><h1>${esc(c.name)}</h1><p class="subtitle">Condition</p></div></header>
      <div class="prose">${c.html}</div>
      ${spells.length ? `
        <details class="lore xref-list" open><summary>Spells that can cause it <small>${spells.length}</small></summary>
          <ul class="list">${spells.map((s) => `<li>${spellRow(s)}</li>`).join("")}</ul>
          <p><a class="btn" href="#/spells?cond=${esc(c.id)}&sort=level">Open these in the spell list</a></p>
        </details>` : ""}
      ${creatureListDetails("Creatures that can cause it", causingCreatures(c.id))}
      ${itemListDetails("Magic items that can cause it", itemsCausing(c.id))}
      ${creatureListDetails("Creatures immune to it", immuneCreatures(c.id))}
      <p class="source">${esc(data.bookName[c.source] || c.source)}, Appendix A</p>
    </article>`;
}
