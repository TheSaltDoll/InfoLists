// App shell: routing, tab bar, appearance, offline support.

import { data, loadData, settings, saveSettings, lookup } from "./store.js";
import { esc, wrapTables } from "./ui.js";
import { renderListView } from "./list.js";
import { spellList, prepareSpell, spellDetail } from "./spells.js";
import { monsterList, prepareMonster, monsterDetail, fillMonsterLore } from "./monsters.js";
import { itemList, prepareItem, itemDetail } from "./items.js";
import { equipmentList, prepareEquipment, equipmentDetail } from "./equipment.js";
import { classList, prepareClass, classDetail } from "./classes.js";
import { raceList, featList, backgroundList, prepareOrigin, raceDetail, featDetail, backgroundDetail } from "./origins.js";
import { ruleList, prepareRule, ruleDetail, fillRule } from "./rules.js";
import { featureList, prepareFeature, featureDetail } from "./features.js";
import { moreView, bindMore, bookmarksView, bindBookmarks, bookmarkButton, toggleBookmark } from "./more.js";
import { conditionsView, conditionDetail } from "./conditions.js";
import { settingsView, bindSettings } from "./settings.js";
import { addRolls, diceView, bindDice } from "./dice.js";
import { listButton, refreshListButton, openListPicker, myListFilter } from "./mylists.js";
import { myListsView, bindMyLists, myListView, bindMyList } from "./mylistsview.js";

const view = document.getElementById("view");
const tabs = document.querySelector(".tabbar");

// ---------- no zoom when a text box gets focus (iPhone and iPad) ----------
// iOS zooms in when you tap into a text box and leaves the page zoomed after. With maximum-scale=1 it
// doesn't, and since iOS 10 pinch zoom still works with it set. Android would lose pinch zoom, so iOS only.
const ios = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
const viewport = document.querySelector('meta[name="viewport"]');
if (ios && viewport && !/maximum-scale/.test(viewport.content)) viewport.content += ", maximum-scale=1";

// ---------- appearance ----------
const media = matchMedia("(prefers-color-scheme: light)");
function applyAppearance() {
  const theme = settings.theme === "auto" ? (media.matches ? "light" : "dark") : settings.theme;
  document.documentElement.dataset.theme = theme;
  document.documentElement.dataset.size = settings.size;
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme === "light" ? "#F2F0F6" : "#1C1A2E");
}
media.addEventListener("change", applyAppearance);
applyAppearance();

// Every list screen gets a "My lists" filter (the reader's own lists, mylists.js), first in its sheet.
for (const cfg of [spellList, monsterList, itemList, equipmentList, classList, raceList, featList, backgroundList, featureList, ruleList]) {
  cfg.filters.unshift(myListFilter(cfg.key));
}

// ---------- routes ----------
// list: config for the list screen; detail: (record) => html; tab: which tab lights up.
// page: (qs) => html for a route without an id; item: (id) => html for one with an id that isn't a record (a list).
const ROUTES = {
  spells: { list: spellList, detail: spellDetail, back: "Spells", missing: "That spell", tab: "spells" },
  monsters: { list: monsterList, detail: monsterDetail, back: "Monsters", missing: "That creature", tab: "monsters",
    afterDetail: (r) => fillMonsterLore(view, r, linkAndRoll(false)) },
  items: { list: itemList, detail: itemDetail, back: "Magic items", missing: "That magic item", tab: "items" },
  equipment: { list: equipmentList, detail: equipmentDetail, back: "Equipment", missing: "That item", tab: "items" },
  classes: { list: classList, detail: classDetail, back: "Classes", missing: "That class", tab: "character" },
  races: { list: raceList, detail: raceDetail, back: "Races", missing: "That race", tab: "character" },
  feats: { list: featList, detail: featDetail, back: "Feats", missing: "That feat", tab: "character" },
  backgrounds: { list: backgroundList, detail: backgroundDetail, back: "Backgrounds", missing: "That background", tab: "character" },
  features: { list: featureList, detail: featureDetail, back: "Features", missing: "That feature", tab: "character" },
  conditions: { page: conditionsView, detail: conditionDetail, back: "Conditions", missing: "That condition", tab: "more" },
  rules: { list: ruleList, detail: ruleDetail, back: "Rules", missing: "That rules section", tab: "more",
    afterDetail: (r, anchor) => fillRule(view, r, anchor, linkAndRoll(true)) },
  bookmarks: { page: bookmarksView, tab: "more", afterPage: () => bindBookmarks(view, () => { view.innerHTML = bookmarksView(); }) },
  lists: { page: myListsView, item: myListView, tab: "more", afterPage: () => bindMyLists(view), afterItem: (id) => bindMyList(view, id) },
  settings: { page: () => `<div class="settings-root">${settingsView()}</div>`, tab: "more",
    afterPage: () => bindSettings(view.firstElementChild, applyAppearance) },   // fresh element each time: no duplicate listeners
  more: { page: moreView, tab: "more", afterPage: () => bindMore(view, nav) },     // search everything
  dice: { page: diceView, tab: "more", afterPage: () => bindDice(view) },
};

// ---------- navigation ----------
// We keep our own stack of visited routes so the in-app Back button knows
// whether going back stays inside the app (home-screen apps have no browser back).
const stack = [];
const scrollMemory = new Map();
let current = null;
let cleanup = null;

const nav = {
  replace(hash) {
    history.replaceState(null, "", hash);
    if (stack.length) stack[stack.length - 1] = hash;
    current = hash;
  },
};

function parseHash() {
  const raw = location.hash.replace(/^#\/?/, "");
  const [path, qs = ""] = raw.split("?");
  const [section, id, sub] = path.split("/").map(decodeURIComponent);
  return { section, id, sub, qs };       // sub: a heading inside a rules section
}

function setTab(section) {
  const tab = ROUTES[section]?.tab;
  for (const a of tabs.querySelectorAll("a")) {
    if (a.dataset.tab === tab) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  // tabs reopen a list with its last filters; Items reopens whichever of its two lists you used last
  const href = (key) => (settings.lastQuery[key] ? `#/${key}?${settings.lastQuery[key]}` : `#/${key}`);
  tabs.querySelector('[data-tab="spells"]').href = href("spells");
  tabs.querySelector('[data-tab="monsters"]').href = href("monsters");
  tabs.querySelector('[data-tab="items"]').href = href(settings.lastItemsList || "items");
  tabs.querySelector('[data-tab="character"]').href = href(settings.lastCharList || "classes");
}

function detailShell(inner, backLabel, fallback, mark = "") {
  return `<div class="detail-bar"><button class="back" type="button" data-back="${esc(fallback)}">${esc(backLabel)}</button>${mark}</div>${inner}`;
}

function notFound(what) {
  return `<div class="empty"><p>${esc(what)} isn't in the data yet.</p><a class="btn" href="#/spells">Go to spells</a></div>`;
}

/** Point links at the record they mean (aliases, parent entries); links to nothing become plain text. */
function fixLinks(root) {
  for (const a of root.querySelectorAll('.prose a[href^="#/"], .statblock a[href^="#/"]')) {
    const [, section, id, ...rest] = a.getAttribute("href").split("/");
    if (!id || id.includes("?")) continue;                      // a link to a whole (filtered) list
    const rec = lookup(section, id);
    if (rec) {
      if (rec.id !== id) a.setAttribute("href", [`#/${section}/${rec.id}`, ...rest].join("/"));
    } else {
      const span = document.createElement("span");
      span.className = "xref";
      span.innerHTML = a.innerHTML;
      a.replaceWith(span);
    }
  }
}

/** For text drawn after the page (monster lore, rules text): fix its links, give wide tables their own
 *  sideways scroll, then make its dice tappable.
 *  In the rules chapters a bare "d20" stays text; only "roll a d20" and dice like "2d6" roll. */
const linkAndRoll = (rules) => (root) => { fixLinks(root); wrapTables(root); addRolls(root, { rules }); };

function render() {
  // The bare site address (no "#/…") opens the spell list, with its last filters.
  if (!parseHash().section) {
    const q = settings.lastQuery.spells;
    history.replaceState(null, "", q ? `#/spells?${q}` : "#/spells");
  }
  const hash = location.hash;
  if (current) scrollMemory.set(current, scrollY);       // remember scroll of the screen we're leaving
  if (stack.length > 1 && stack[stack.length - 2] === hash) stack.pop();
  else if (stack[stack.length - 1] !== hash) stack.push(hash);
  current = hash;

  cleanup?.();
  cleanup = null;
  const { section, id, sub, qs } = parseHash();
  const route = ROUTES[section];
  // the Items and Character tabs reopen whichever of their lists was used last
  if (section === "items" || section === "equipment") {
    if (settings.lastItemsList !== section) { settings.lastItemsList = section; saveSettings(); }
  }
  if (["classes", "races", "feats", "backgrounds", "features"].includes(section)) {
    if (settings.lastCharList !== section) { settings.lastCharList = section; saveSettings(); }
  }
  setTab(section);
  document.documentElement.style.removeProperty("--head-h");

  let rec = null;
  if (!route) {
    view.innerHTML = notFound("That page");
  } else if (!id && route.list) {
    cleanup = renderListView(view, route.list, qs, nav);
  } else if (!id && route.page) {
    view.innerHTML = route.page(qs);
  } else if (route.item) {
    view.innerHTML = route.item(id);
  } else if (route.detail) {
    rec = lookup(section, id);
    view.innerHTML = detailShell(rec ? route.detail(rec) : notFound(route.missing), route.back, `#/${section}`,
      rec ? `<span class="bar-tools">${listButton(section, rec.id)}${bookmarkButton(section, rec.id)}</span>` : "");
  } else {
    view.innerHTML = notFound("That page");
  }
  if (rec && route.afterDetail) route.afterDetail(rec, sub);
  if (!id && route?.afterPage) route.afterPage();
  if (id && route?.item && route.afterItem) route.afterItem(id);

  fixLinks(view);
  wrapTables(view);
  if (rec) addRolls(view, { rules: section === "rules" });
  const detail = view.querySelector(".detail");
  if (detail && id) detail.classList.add("enter");
  window.scrollTo(0, id ? 0 : scrollMemory.get(hash) || 0);
}

view.addEventListener("click", (e) => {
  const add = e.target.closest("[data-addlist]");
  if (add) {
    const name = view.querySelector(".detail h1")?.textContent.trim() || "";
    openListPicker([add.dataset.addlist], { what: name, onClose: () => { const b = view.querySelector("[data-addlist]"); if (b) refreshListButton(b); } });
    return;
  }
  const mark = e.target.closest("[data-mark]");
  if (mark) {
    const [section, id] = mark.dataset.mark.split("/");
    const on = toggleBookmark(section, id);
    mark.setAttribute("aria-pressed", on);
    mark.setAttribute("aria-label", on ? "Remove bookmark" : "Bookmark this page");
    return;
  }
  const back = e.target.closest("[data-back]");
  if (!back) return;
  if (stack.length > 1) history.back();
  else location.hash = back.dataset.back;
});

// ---------- start ----------
async function start() {
  view.innerHTML = `<div class="loading">Opening the books…</div>`;
  try {
    await loadData({ spells: prepareSpell, monsters: prepareMonster, items: prepareItem, equipment: prepareEquipment,
      classes: prepareClass, races: prepareOrigin, feats: prepareOrigin, backgrounds: prepareOrigin, rules: prepareRule,
      features: prepareFeature });
  } catch (err) {
    view.innerHTML = `<div class="empty"><p>The data files couldn't be loaded (${esc(err.message)}). Check your connection and reload.</p><button class="btn" type="button" onclick="location.reload()">Reload</button></div>`;
    return;
  }
  addEventListener("hashchange", render);
  render();
}

start();

if ("serviceWorker" in navigator && location.protocol !== "file:") {
  navigator.serviceWorker.register("sw.js").catch(() => { /* offline support unavailable */ });
}
