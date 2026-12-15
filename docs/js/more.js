// The More tab: search across every section, bookmarks and saved searches, and links to My lists,
// rules, conditions, dice and settings.

import { data, settings, saveSettings, bookEnabled, lookup } from "./store.js";
import { esc, plural } from "./ui.js";
import { spellList } from "./spells.js";
import { monsterList } from "./monsters.js";
import { itemList } from "./items.js";
import { equipmentList } from "./equipment.js";
import { classList } from "./classes.js";
import { raceList, featList, backgroundList } from "./origins.js";
import { featureList } from "./features.js";
import { ruleList, ruleMatches, ruleRow } from "./rules.js";
import { parseQuery, results, describe } from "./list.js";
import { savedLists, savedListHref, renameList, removeList, nameSheet } from "./marks.js";
import { myLists } from "./mylists.js";

const conditionRow = (c) => `<a class="row row-plain" href="#/conditions/${esc(c.id)}">
  <span class="row-main"><span class="row-name">${esc(c.name)}</span><span class="row-meta"><span>Condition</span></span></span></a>`;

const conditionList = {
  key: "conditions", title: "Conditions", noun: ["condition", "conditions"],
  records: () => data.conditions,
  search: (r, q) => r.name.toLowerCase().includes(q),
  row: conditionRow,
};

// Search order: the sections people look things up in most often come first.
export const SECTIONS = [spellList, monsterList, itemList, equipmentList, classList, featureList, raceList, featList, backgroundList, conditionList, ruleList];
export const LABEL = { spells: "Spells", monsters: "Creatures", items: "Magic items", equipment: "Equipment", classes: "Classes and subclasses",
  features: "Features and traits", races: "Races", feats: "Feats", backgrounds: "Backgrounds", conditions: "Conditions", rules: "Rules" };
const SHOWN = 4;

/** Closer name matches first: exact, then starts with, then a word starts with, then anything else. */
function rank(name, q) {
  const n = name.toLowerCase();
  if (n === q) return 0;
  if (n.startsWith(q)) return 1;
  if (n.includes(" " + q) || n.includes("(" + q)) return 2;
  if (n.includes(q)) return 3;
  return 4;
}

function searchAll(q) {
  const groups = [];
  for (const cfg of SECTIONS) {
    let hits;
    if (cfg === ruleList) {
      // a rules heading can match without its section's name matching: list it as its own result
      hits = [];
      for (const r of cfg.records()) {
        const m = ruleMatches(r, q, settings.searchText);
        if (!m) continue;
        hits.push({ name: m.hit ? m.hit[1] : r.name, html: ruleRow(r, m.hit), order: r.order });
        for (const h of r.heads) {                       // other headings in the same section that match too
          if (m.hit && h !== m.hit && ruleMatches({ ...r, _name: "", chapterTitle: "", _heads: [h[1].toLowerCase()], heads: [h] }, q)) {
            hits.push({ name: h[1], html: ruleRow(r, h), order: r.order });
          }
        }
      }
    } else {
      hits = cfg.records().filter((r) => cfg.search(r, q, settings.searchText))
        .map((r) => ({ name: r.name, html: cfg.row(r), order: 0 }));
    }
    if (!hits.length) continue;
    hits.sort((a, b) => rank(a.name, q) - rank(b.name, q) || a.order - b.order || a.name.localeCompare(b.name));
    groups.push({ cfg, hits });
  }
  // the section with the best match leads
  groups.sort((a, b) => rank(a.hits[0].name, q) - rank(b.hits[0].name, q));
  return groups;
}

function resultsHtml(q) {
  const groups = searchAll(q);
  if (!groups.length) {
    return `<div class="empty"><p>Nothing is called “${esc(q)}”${settings.searchText ? "" : ", and descriptions weren't searched"}.</p>
      ${settings.searchText ? "" : `<a class="btn" href="#/settings">Search descriptions too</a>`}</div>`;
  }
  return groups.map(({ cfg, hits }) => {
    const seeAll = hits.length > SHOWN && cfg.key !== "conditions"
      ? `<a class="see-all" href="#/${cfg.key}?q=${encodeURIComponent(q)}">See all ${hits.length.toLocaleString()}</a>` : "";
    return `<section class="result-group">
      <h2 class="group-head"><span>${esc(LABEL[cfg.key])}</span>${seeAll || `<span class="count">${hits.length}</span>`}</h2>
      <ul class="list">${hits.slice(0, SHOWN).map((h) => `<li>${h.html}</li>`).join("")}</ul></section>`;
  }).join("");
}

function menuHtml() {
  const row = (href, name, meta) => `<li><a class="row row-plain" href="${href}"><span class="row-main"><span class="row-name">${esc(name)}</span>
    <span class="row-meta"><span>${esc(meta)}</span></span></span></a></li>`;
  const marks = validBookmarks().length, lists = validLists().length, mine = myLists().length;
  const kept = [marks ? plural(marks, ["page", "pages"]) : "", lists ? plural(lists, ["search", "searches"]) : ""].filter(Boolean).join(" and ");
  const rules = data.rules.filter((r) => bookEnabled(r.source)).length;
  return `<ul class="list">
      ${row("#/lists", "My lists", mine ? plural(mine, ["list", "lists"]) : "Your own lists of spells, creatures, items and more")}
      ${row("#/bookmarks", "Bookmarks", kept ? kept + " kept" : "Tap the star on any page or list to keep it here")}
      ${row("#/rules", "Rules", `Combat, adventuring, spellcasting and the DM's tools: ${plural(rules, ["section", "sections"])}`)}
      ${row("#/conditions", "Conditions", "What each condition does, and what causes it")}
      ${row("#/dice", "Dice", "Roll any dice, and see your recent rolls")}
      ${row("#/settings", "Settings", "Source books, theme, text size, updates")}
    </ul>`;
}

export function moreView(qs) {
  const q = new URLSearchParams(qs).get("q") || "";
  return `
    <header class="list-head more-head"><div class="title-row"><h1>More</h1></div>
      <div class="search-row"><div class="search">
        <input type="search" enterkeyhint="search" autocomplete="off" autocorrect="off" spellcheck="false"
          placeholder="Search everything" aria-label="Search every section" value="${esc(q)}">
        <button class="clear" type="button" aria-label="Clear search" ${q ? "" : "hidden"}>×</button>
      </div></div>
    </header>
    <div class="more-body">${q.trim() ? resultsHtml(q.trim().toLowerCase()) : menuHtml()}</div>`;
}

export function bindMore(root, nav) {
  const input = root.querySelector(".more-head input");
  const clear = root.querySelector(".more-head .clear");
  const body = root.querySelector(".more-body");
  let timer;
  const run = () => {
    const q = input.value.trim();
    clear.hidden = !input.value;
    body.innerHTML = q ? resultsHtml(q.toLowerCase()) : menuHtml();
    nav.replace(q ? `#/more?q=${encodeURIComponent(q)}` : "#/more");
  };
  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(run, 140); });
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") { clearTimeout(timer); run(); input.blur(); } });
  clear.addEventListener("click", () => { input.value = ""; run(); input.focus(); });
}

// ---------- bookmarks ----------

export const ROWS = Object.fromEntries(SECTIONS.map((c) => [c.key, c.row]));

function validBookmarks() {
  return (settings.bookmarks || []).map((key) => {
    const [section, id] = key.split("/");
    return { key, section, rec: lookup(section, id) };
  }).filter((b) => b.rec && ROWS[b.section]);
}

export const isBookmarked = (section, id) => (settings.bookmarks || []).includes(`${section}/${id}`);

export function toggleBookmark(section, id) {
  const key = `${section}/${id}`;
  const list = (settings.bookmarks || []).filter((k) => k !== key);
  const on = list.length === (settings.bookmarks || []).length;
  settings.bookmarks = on ? [key, ...list] : list;
  saveSettings();
  return on;
}

export function bookmarkButton(section, id) {
  const on = isBookmarked(section, id);
  return `<button class="mark" type="button" data-mark="${esc(section)}/${esc(id)}" aria-pressed="${on}" aria-label="${on ? "Remove bookmark" : "Bookmark this page"}">
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.6l2.5 5.2 5.7.8-4.1 4 1 5.7L12 16.6l-5.1 2.7 1-5.7-4.1-4 5.7-.8z"/></svg></button>`;
}

// ---------- saved searches (savedLists in the code) ----------

export const CONFIG = Object.fromEntries(SECTIONS.filter((c) => c.filters).map((c) => [c.key, c]));

function validLists() {
  return savedLists().filter((l) => CONFIG[l.section]);
}

/** "12 spells: Wizard, 3rd level, Fire damage; “bolt”; by level, Z to A", counted now. */
function savedListMeta(l) {
  const cfg = CONFIG[l.section];
  const st = parseQuery(cfg, l.qs);
  const n = results(cfg, st).list.length;
  const d = describe(cfg, st);
  const parts = [d.filters.join(", "), d.q ? `“${d.q}”` : "", d.sorted ? `by ${d.sorted}` : ""].filter(Boolean);
  return `${plural(n, cfg.noun)}${parts.length ? ": " + parts.join("; ") : ""}`;
}

function savedListRow(l) {
  return `<li class="mark-row"><a class="row row-plain saved-list" href="${esc(savedListHref(l))}">
      <span class="row-main"><span class="row-name">${esc(l.name)}</span>
        <span class="row-meta"><span>${esc(savedListMeta(l))}</span></span></span></a>
      <span class="mark-actions">
        <button type="button" data-rename-list="${esc(l.id)}" aria-label="Rename ${esc(l.name)}">Rename</button>
        <button type="button" data-unlist="${esc(l.id)}" aria-label="Remove the saved search ${esc(l.name)}">Remove</button>
      </span></li>`;
}

export function bookmarksView() {
  const marks = validBookmarks(), lists = validLists();
  if (!marks.length && !lists.length) {
    return `<header class="list-head"><div class="title-row"><h1>Bookmarks</h1></div></header>
      <div class="empty"><p>Nothing kept yet. Tap the star at the top of any spell, creature, item, class or rules page to keep it here.
        On a list, the star saves the search: its filters, search and sort, under a name you choose.</p>
        <p>To gather entries into lists of your own, use <a href="#/lists">My lists</a>.</p></div>`;
  }
  const groups = SECTIONS.map((c) => [c.key, marks.filter((m) => m.section === c.key)]).filter(([, l]) => l.length);
  return `
    <header class="list-head"><div class="title-row"><h1>Bookmarks</h1><button class="edit-marks" type="button" aria-pressed="false">Edit</button></div></header>
    <div class="bookmarks">
      ${lists.length ? `<h2 class="section-head static">Saved searches</h2><ul class="list">${lists.map(savedListRow).join("")}</ul>` : ""}
      ${groups.map(([key, list]) => `
      <h2 class="section-head static">${esc(LABEL[key])}</h2>
      <ul class="list">${list.map((m) => `<li class="mark-row">${ROWS[key](m.rec)}
        <span class="mark-actions"><button type="button" data-unmark="${esc(m.key)}" aria-label="Remove ${esc(m.rec.name)} from bookmarks">Remove</button></span></li>`).join("")}</ul>`).join("")}
    </div>`;
}

export function bindBookmarks(root, redraw) {
  const edit = root.querySelector(".edit-marks");
  if (!edit) return;
  const box = root.querySelector(".bookmarks");
  edit.addEventListener("click", () => {
    const on = edit.getAttribute("aria-pressed") !== "true";
    edit.setAttribute("aria-pressed", on);
    edit.textContent = on ? "Done" : "Edit";
    box.classList.toggle("editing", on);
  });
  box.addEventListener("click", (e) => {
    const rename = e.target.closest("[data-rename-list]");
    if (rename) {
      const l = savedLists().find((x) => x.id === rename.dataset.renameList);
      if (l) nameSheet({ heading: "Rename search", name: l.name, saveLabel: "Rename",
        onSave: (name) => { renameList(l.id, name); rename.closest("li").querySelector(".row-name").textContent = name; } });
      return;
    }
    const b = e.target.closest("[data-unmark], [data-unlist]");
    if (!b) return;
    if (b.dataset.unlist) removeList(b.dataset.unlist);
    else settings.bookmarks = (settings.bookmarks || []).filter((k) => k !== b.dataset.unmark);
    saveSettings();
    const li = b.closest("li"), ul = li.parentElement;
    li.remove();
    if (!ul.children.length) { ul.previousElementSibling?.remove(); ul.remove(); }
    if (!box.querySelector("li")) redraw();
  });
}
