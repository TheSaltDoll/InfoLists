// The My lists pages: every list (#/lists) and one list (#/lists/<id>). The lists themselves, and
// the "Add to a list" panel, are in mylists.js.

import { lookup } from "./store.js";
import { esc, plural } from "./ui.js";
import { SECTIONS, LABEL, ROWS, CONFIG } from "./more.js";
import { ruleRow } from "./rules.js";
import { nameSheet } from "./marks.js";
import { myLists, findMyList, createList, renameMyList, deleteMyList, removeFromList, newListName, confirmSheet } from "./mylists.js";

// how a list counts its entries ("9 spells, 2 magic items")
const NOUNS = {
  spells: ["spell", "spells"], monsters: ["creature", "creatures"], items: ["magic item", "magic items"],
  equipment: ["piece of equipment", "pieces of equipment"], classes: ["class or subclass", "classes and subclasses"],
  features: ["feature", "features"], races: ["race", "races"], feats: ["feat", "feats"], backgrounds: ["background", "backgrounds"],
  conditions: ["condition", "conditions"], rules: ["rules section", "rules sections"],
};
// how each section is ordered on a list's page: the list screen's sort with this key, then by name
const ORDER = { spells: "level", monsters: "cr", items: "rarity", equipment: "cat", classes: "class", features: "class", races: "family", rules: "book" };

/** The entries of a list that still exist in the data, as { key, section, rec }. */
function entries(l) {
  return l.keys.map((key) => {
    const [section, ...rest] = key.split("/");
    return { key, section, rec: lookup(section, rest.join("/")) };
  }).filter((e) => e.rec && ROWS[e.section]);
}

function summary(ents) {
  if (!ents.length) return "Empty";
  return SECTIONS.map((c) => [c.key, ents.filter((e) => e.section === c.key).length])
    .filter(([, n]) => n).map(([key, n]) => plural(n, NOUNS[key])).join(", ");
}

const rowFor = (e) => (e.section === "rules" ? ruleRow(e.rec) : ROWS[e.section](e.rec));

function ordered(key, list) {
  const sort = CONFIG[key]?.sorts.find((s) => s.key === ORDER[key]);
  return list.sort((a, b) => (sort ? sort.cmp(a.rec, b.rec) : 0) || a.rec.name.localeCompare(b.rec.name));
}

function askNewList() {
  nameSheet({ heading: "New list", name: newListName(), saveLabel: "Create",
    onSave: (name) => { location.hash = `#/lists/${createList(name).id}`; } });
}

// ---------- every list ----------

export function myListsView() {
  const lists = myLists();
  const head = (edit) => `<header class="list-head"><div class="title-row"><h1>My lists</h1>
    ${edit ? `<button class="edit-marks" type="button" aria-pressed="false">Edit</button>` : ""}</div></header>`;
  if (!lists.length) {
    return `${head(false)}<div class="my-lists"><div class="empty">
      <p>Make lists of your own: the spells you've prepared, the creatures for the next session, the treasure in a hoard.</p>
      <p>To add to a list, tap the list button beside the star at the top of any page, or tap Select on any list to add several at once.</p>
      <button class="btn btn-primary" type="button" data-new-list>New list</button></div></div>`;
  }
  return `${head(true)}
    <div class="my-lists">
      <ul class="list">${lists.map((l) => `<li class="mark-row"><a class="row row-plain my-list" href="#/lists/${esc(l.id)}">
          <span class="row-main"><span class="row-name">${esc(l.name)}</span>
            <span class="row-meta"><span>${esc(summary(entries(l)))}</span></span></span></a>
          <span class="mark-actions">
            <button type="button" data-rename-mylist="${esc(l.id)}" aria-label="Rename ${esc(l.name)}">Rename</button>
            <button type="button" data-delete-mylist="${esc(l.id)}" aria-label="Delete ${esc(l.name)}">Delete</button>
          </span></li>`).join("")}</ul>
      <div class="page-actions"><button class="btn" type="button" data-new-list>New list</button></div>
    </div>`;
}

export function bindMyLists(view) {
  const box = view.querySelector(".my-lists");
  if (!box) return;
  const redraw = () => { view.innerHTML = myListsView(); bindMyLists(view); };
  const edit = view.querySelector(".edit-marks");
  edit?.addEventListener("click", () => {
    const on = edit.getAttribute("aria-pressed") !== "true";
    edit.setAttribute("aria-pressed", on);
    edit.textContent = on ? "Done" : "Edit";
    box.classList.toggle("editing", on);
  });
  box.addEventListener("click", (e) => {
    if (e.target.closest("[data-new-list]")) return askNewList();
    const rename = e.target.closest("[data-rename-mylist]");
    if (rename) {
      const l = findMyList(rename.dataset.renameMylist);
      if (l) nameSheet({ heading: "Rename list", name: l.name, saveLabel: "Rename",
        onSave: (name) => { renameMyList(l.id, name); rename.closest("li").querySelector(".row-name").textContent = name; } });
      return;
    }
    const del = e.target.closest("[data-delete-mylist]");
    if (del) {
      const l = findMyList(del.dataset.deleteMylist);
      if (l) confirmDelete(l, () => {
        const li = del.closest("li");
        li.remove();
        if (!box.querySelector("li")) redraw();
      });
    }
  });
}

function confirmDelete(l, done) {
  const n = entries(l).length;
  confirmSheet({
    heading: `Delete “${l.name}”?`,
    text: n ? `The list goes, with its ${plural(n, ["entry", "entries"])}. The entries themselves stay in the app.` : "The list is empty.",
    confirmLabel: "Delete list",
    onConfirm: () => { deleteMyList(l.id); done(); },
  });
}

// ---------- one list ----------

export function myListView(id) {
  const l = findMyList(id);
  const bar = (edit) => `<div class="detail-bar"><button class="back" type="button" data-back="#/lists">My lists</button>
    ${edit ? `<button class="edit-marks" type="button" aria-pressed="false">Edit</button>` : ""}</div>`;
  if (!l) {
    return `${bar(false)}<div class="empty"><p>That list isn't here any more.</p><a class="btn" href="#/lists">My lists</a></div>`;
  }
  const ents = entries(l);
  const groups = SECTIONS.map((c) => [c.key, ordered(c.key, ents.filter((e) => e.section === c.key))]).filter(([, g]) => g.length);
  return `${bar(true)}
    <div class="my-list-page">
      <div class="list-title">
        <h1>${esc(l.name)}</h1>
        <p class="list-sub">${esc(summary(ents))}</p>
        <div class="list-actions">
          <button class="btn" type="button" data-rename-mylist>Rename</button>
          <button class="btn" type="button" data-delete-mylist>Delete list</button>
        </div>
      </div>
      ${groups.length ? groups.map(([key, g]) => `
      <section class="result-group" data-section="${esc(key)}">
        <h2 class="group-head"><span>${esc(LABEL[key])}</span>${CONFIG[key]
          ? `<a class="see-all" href="#/${esc(key)}?mylist=${esc(l.id)}">Filter and sort</a>` : `<span class="count">${g.length}</span>`}</h2>
        <ul class="list">${g.map((e) => `<li class="mark-row">${rowFor(e)}
          <span class="mark-actions"><button type="button" data-unlist-entry="${esc(e.key)}" aria-label="Remove ${esc(e.rec.name)} from this list">Remove</button></span></li>`).join("")}</ul>
      </section>`).join("") : `<div class="empty"><p>Nothing in this list yet.</p>
        <p>Open any spell, creature, item or rules page and tap the list button beside the star at the top, or tap Select on any list to add several at once.</p>
        <a class="btn" href="#/spells">Go to spells</a></div>`}
    </div>`;
}

export function bindMyList(view, id) {
  const box = view.querySelector(".my-list-page");
  const l = findMyList(id);
  if (!box || !l) return;
  const edit = view.querySelector(".edit-marks");
  edit.addEventListener("click", () => {
    const on = edit.getAttribute("aria-pressed") !== "true";
    edit.setAttribute("aria-pressed", on);
    edit.textContent = on ? "Done" : "Edit";
    box.classList.toggle("editing", on);
  });
  box.addEventListener("click", (e) => {
    if (e.target.closest("[data-rename-mylist]")) {
      nameSheet({ heading: "Rename list", name: l.name, saveLabel: "Rename",
        onSave: (name) => { renameMyList(l.id, name); box.querySelector(".list-title h1").textContent = name; } });
      return;
    }
    if (e.target.closest("[data-delete-mylist]")) {
      confirmDelete(l, () => location.replace("#/lists"));
      return;
    }
    const b = e.target.closest("[data-unlist-entry]");
    if (!b) return;
    removeFromList(l.id, [b.dataset.unlistEntry]);
    const li = b.closest("li"), group = li.closest(".result-group");
    li.remove();
    if (!group.querySelector("li")) group.remove();
    else if (!CONFIG[group.dataset.section]) group.querySelector(".group-head .count").textContent = group.querySelectorAll("li").length;
    box.querySelector(".list-sub").textContent = summary(entries(l));
    if (!box.querySelector("li")) {       // the last one went: show the empty page
      view.innerHTML = myListView(id);
      bindMyList(view, id);
    }
  });
}
