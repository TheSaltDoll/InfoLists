// My lists: named lists of entries the reader picks by hand (the spells they've prepared, the
// creatures for the next session, a hoard's treasure). Stored in settings.myLists as
// { id, name, keys }, newest list first. `keys` are "section/id" strings ("spells/fireball"),
// newest first, and may mix sections.
//
// This file holds the storage, the "Add to a list" panel (one entry from its page, or several
// from Select mode on a list screen), the My lists filter every list screen gets, a small
// confirmation dialog and a toast. The My lists pages themselves are in mylistsview.js.

import { settings, saveSettings } from "./store.js";
import { esc, plural } from "./ui.js";
import { nameSheet } from "./marks.js";

export const myLists = () => settings.myLists || (settings.myLists = []);
export const findMyList = (id) => myLists().find((l) => l.id === id);

// ---------- storage ----------

let version = 0;            // bumped on every change, so the key index below is rebuilt when needed
let index = null, indexVersion = -1;

function changed() {
  version++;
  saveSettings();
}

/** key ("spells/fireball") -> ids of the lists holding it */
function keyIndex() {
  if (indexVersion !== version || !index) {
    index = new Map();
    for (const l of myLists()) for (const k of l.keys) {
      if (!index.has(k)) index.set(k, []);
      index.get(k).push(l.id);
    }
    indexVersion = version;
  }
  return index;
}

export const listsWith = (key) => keyIndex().get(key) || [];
export const inAnyList = (key) => listsWith(key).length > 0;

/** "New list", or "New list 2", "New list 3"… if that name is taken. */
export function newListName(base = "New list") {
  const names = new Set(myLists().map((l) => l.name));
  if (!names.has(base)) return base;
  let n = 2;
  while (names.has(`${base} ${n}`)) n++;
  return `${base} ${n}`;
}

export function createList(name, keys = []) {
  const l = { id: Date.now().toString(36) + Math.random().toString(36).slice(2, 6), name, keys: [...new Set(keys)] };
  settings.myLists = [l, ...myLists()];
  changed();
  return l;
}

export function renameMyList(id, name) {
  const l = findMyList(id);
  if (l) { l.name = name; changed(); }
}

export function deleteMyList(id) {
  settings.myLists = myLists().filter((l) => l.id !== id);
  changed();
}

/** Adds the keys a list doesn't have yet, newest first. Returns how many were added. */
export function addToList(id, keys) {
  const l = findMyList(id);
  if (!l) return 0;
  const have = new Set(l.keys);
  const fresh = keys.filter((k) => !have.has(k));
  if (fresh.length) { l.keys = [...fresh, ...l.keys]; changed(); }
  return fresh.length;
}

export function removeFromList(id, keys) {
  const l = findMyList(id);
  if (!l) return;
  const drop = new Set(keys);
  l.keys = l.keys.filter((k) => !drop.has(k));
  changed();
}

// ---------- the filter every list screen gets ----------

/** "My lists" in a list screen's filter sheet: the reader's lists that hold entries of this section. */
export function myListFilter(section) {
  const prefix = section + "/";
  return {
    key: "mylist", label: "My lists", kind: "multi", array: true,
    help: "Lists you made (More, then My lists)",
    options: () => myLists().filter((l) => l.keys.some((k) => k.startsWith(prefix))).map((l) => ({ v: l.id, label: l.name })),
    value: (r) => listsWith(prefix + r.id),
  };
}

// ---------- the button on every page ----------

const LIST_ICON = (on) => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3.5 6.5h11M3.5 11.5h11M3.5 16.5h6.5"/>${
  on ? `<path d="M13.5 16.8l2.6 2.6 4.6-5.2"/>` : `<path d="M17.5 12.5v8M13.5 16.5h8"/>`}</svg>`;

export function listButton(section, id) {
  const key = `${section}/${id}`;
  const on = inAnyList(key);
  return `<button class="add-list" type="button" data-addlist="${esc(key)}" aria-pressed="${on}" aria-label="${on ? "In your lists: change which" : "Add to a list"}">${LIST_ICON(on)}</button>`;
}

/** Bring a page's list button up to date after the panel closes. */
export function refreshListButton(btn) {
  const [section, ...rest] = btn.dataset.addlist.split("/");
  btn.outerHTML = listButton(section, rest.join("/"));
}

// ---------- the "Add to a list" panel ----------

/**
 * A bottom sheet listing the reader's lists, each with a tick: ticked when the list holds every one
 * of `keys`, a dash when it holds some. Tapping a list adds them all, or takes them all out when it
 * already holds them all. Changes apply at once; "New list…" names a new list holding `keys`.
 * `what` describes the entries ("Fireball", "5 spells"); `noun` counts them in the toast.
 * onClose({ changed }) runs when the panel closes, whichever way.
 */
export function openListPicker(keys, { what = "", noun = ["entry", "entries"], onClose } = {}) {
  const before = new Map(myLists().map((l) => [l.id, held(l)]));
  let didChange = false;

  function held(l) {
    const have = new Set(l.keys);
    return keys.filter((k) => have.has(k)).length;
  }
  const state = (l) => { const n = held(l); return n === keys.length ? "true" : n ? "mixed" : "false"; };

  document.documentElement.classList.add("sheet-open");
  const scrim = document.createElement("div");
  scrim.className = "scrim";
  const sheet = document.createElement("section");
  sheet.className = "sheet sheet-lists";
  sheet.setAttribute("role", "dialog");
  sheet.setAttribute("aria-modal", "true");
  sheet.setAttribute("aria-label", "Add to a list");
  sheet.innerHTML = `
    <div class="sheet-head"><h2>Add to a list</h2><button type="button" data-close>Done</button></div>
    <div class="sheet-body">
      ${what ? `<p class="pick-what">${esc(what)}</p>` : ""}
      <ul class="pick-list"></ul>
      <button class="pick pick-new" type="button" data-new><span class="tick tick-plus" aria-hidden="true"></span>
        <span class="pick-main"><span class="pick-name">New list…</span></span></button>
    </div>`;
  document.body.append(scrim, sheet);
  const ul = sheet.querySelector(".pick-list");

  function draw() {
    ul.innerHTML = myLists().map((l) => `<li><button class="pick" type="button" role="checkbox" aria-checked="${state(l)}" data-list="${esc(l.id)}">
        <span class="tick" aria-hidden="true"></span>
        <span class="pick-main"><span class="pick-name">${esc(l.name)}</span><span class="pick-meta">${l.keys.length ? plural(l.keys.length, ["entry", "entries"]) : "Empty"}</span></span>
      </button></li>`).join("");
  }
  draw();

  function close() {
    document.removeEventListener("keydown", onKey);
    scrim.remove();
    sheet.remove();
    document.documentElement.classList.remove("sheet-open");
  }
  function finish() {
    close();
    // say where things went: only lists that gained entries
    const gained = myLists().map((l) => ({ l, n: held(l) - (before.get(l.id) || 0) })).filter((g) => g.n > 0);
    if (gained.length === 1) {
      const { l, n } = gained[0];
      toast(keys.length === 1 ? `Added to “${l.name}”` : `Added ${plural(n, noun)} to “${l.name}”`, { href: `#/lists/${l.id}`, label: "Open" });
    } else if (gained.length > 1) {
      toast(`Added to ${gained.length} lists`, { href: "#/lists", label: "My lists" });
    }
    onClose?.({ changed: didChange });
  }

  sheet.addEventListener("click", (e) => {
    const t = e.target.closest("button");
    if (!t) return;
    if (t.hasAttribute("data-close")) return finish();
    if (t.hasAttribute("data-new")) {
      close();
      nameSheet({
        heading: "New list", name: newListName(), saveLabel: "Create",
        details: `<p class="saved-what">${esc(keys.length === 1 ? `${what || "This entry"} goes in it.` : `${plural(keys.length, noun)} go in it.`)}</p>`,
        onSave: (name) => {
          const l = createList(name, keys);
          toast(`Added to “${l.name}”`, { href: `#/lists/${l.id}`, label: "Open" });
          onClose?.({ changed: true });
        },
        onCancel: () => onClose?.({ changed: didChange }),
      });
      return;
    }
    const id = t.dataset.list;
    if (!id) return;
    const l = findMyList(id);
    if (state(l) === "true") removeFromList(id, keys); else addToList(id, keys);
    didChange = true;
    t.setAttribute("aria-checked", state(l));
    t.querySelector(".pick-meta").textContent = l.keys.length ? plural(l.keys.length, ["entry", "entries"]) : "Empty";
  });
  scrim.addEventListener("click", finish);
  const onKey = (e) => { if (e.key === "Escape") finish(); };
  document.addEventListener("keydown", onKey);
  sheet.querySelector("[data-close]").focus({ preventScroll: true });
}

// ---------- small dialogs ----------

/** "Delete “Prepared spells”?" with Cancel and a confirming button, near the top like the naming dialog. */
export function confirmSheet({ heading, text, confirmLabel, onConfirm }) {
  document.documentElement.classList.add("sheet-open");
  const scrim = document.createElement("div");
  scrim.className = "scrim";
  const sheet = document.createElement("section");
  sheet.className = "sheet sheet-name sheet-confirm";
  sheet.setAttribute("role", "alertdialog");
  sheet.setAttribute("aria-modal", "true");
  sheet.setAttribute("aria-label", heading);
  sheet.innerHTML = `
    <div class="sheet-head"><h2>${esc(heading)}</h2></div>
    <div class="sheet-body"><p>${esc(text)}</p></div>
    <div class="sheet-foot">
      <button class="btn" type="button" data-cancel>Cancel</button>
      <button class="btn btn-primary" type="button" data-confirm>${esc(confirmLabel)}</button>
    </div>`;
  document.body.append(scrim, sheet);
  const close = () => {
    document.removeEventListener("keydown", onKey);
    scrim.remove();
    sheet.remove();
    document.documentElement.classList.remove("sheet-open");
  };
  const onKey = (e) => { if (e.key === "Escape") close(); };
  document.addEventListener("keydown", onKey);
  sheet.querySelector("[data-cancel]").addEventListener("click", close);
  sheet.querySelector("[data-confirm]").addEventListener("click", () => { close(); onConfirm(); });
  scrim.addEventListener("click", close);
  sheet.querySelector("[data-cancel]").focus({ preventScroll: true });
}

/** A short message above the tab bar, with an optional link; it goes by itself after a few seconds. */
export function toast(text, link) {
  document.querySelector(".toast")?.remove();
  const t = document.createElement("div");
  t.className = "toast";
  t.setAttribute("role", "status");
  t.innerHTML = `<span>${esc(text)}</span>${link ? `<a href="${esc(link.href)}">${esc(link.label)}</a>` : ""}`;
  document.body.append(t);
  // it belongs to the page it was shown on: going anywhere else (its own link included) takes it away
  addEventListener("hashchange", () => t.remove(), { once: true });
  setTimeout(() => t.classList.add("out"), 3200);
  setTimeout(() => t.remove(), 3600);
}
