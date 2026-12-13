// Saved searches: a list screen's filters, search and sort, kept under a name the reader chooses.
// (Called "saved lists" before v0.10.0, and still in the code: settings.savedLists, savedList…, so
// nothing already saved is lost. "List" now means the reader's own lists, in mylists.js.)
// Stored in settings.savedLists as { id, name, section, qs }, newest first. `qs` is the list's
// own query string (list.js toQuery), so opening "#/<section>?<qs>" brings the list back exactly.

import { settings, saveSettings } from "./store.js";
import { esc } from "./ui.js";

export const savedLists = () => settings.savedLists || [];

export const findSavedList = (section, qs) => savedLists().find((l) => l.section === section && l.qs === qs);

export const savedListHref = (l) => `#/${l.section}${l.qs ? "?" + l.qs : ""}`;

export function saveList(section, qs, name) {
  const l = { id: Date.now().toString(36) + Math.random().toString(36).slice(2, 6), name, section, qs };
  settings.savedLists = [l, ...savedLists()];
  saveSettings();
  return l;
}

export function renameList(id, name) {
  const l = savedLists().find((x) => x.id === id);
  if (l) { l.name = name; saveSettings(); }
}

export function removeList(id) {
  settings.savedLists = savedLists().filter((x) => x.id !== id);
  saveSettings();
}

/**
 * A small dialog near the top of the screen (clear of the keyboard) for naming a saved search or a list.
 * onSave(name) runs with the trimmed name, or the suggested one if the field was emptied;
 * onCancel() when it's closed without saving.
 */
export function nameSheet({ heading, name, details = "", saveLabel = "Save", onSave, onRemove, onCancel }) {
  document.documentElement.classList.add("sheet-open");
  const scrim = document.createElement("div");
  scrim.className = "scrim";
  const sheet = document.createElement("section");
  sheet.className = "sheet sheet-name";
  sheet.setAttribute("role", "dialog");
  sheet.setAttribute("aria-modal", "true");
  sheet.setAttribute("aria-label", heading);
  sheet.innerHTML = `
    <div class="sheet-head"><h2>${esc(heading)}</h2><button type="button" data-cancel>Cancel</button></div>
    <form class="sheet-body" novalidate>
      <label class="field"><span>Name</span>
        <input type="text" maxlength="80" autocomplete="off" autocorrect="off" enterkeyhint="done" value="${esc(name)}"></label>
      ${details}
    </form>
    <div class="sheet-foot">
      ${onRemove ? `<button class="btn" type="button" data-remove-list>Remove</button>` : ""}
      <button class="btn btn-primary" type="button" data-save>${esc(saveLabel)}</button>
    </div>`;
  document.body.append(scrim, sheet);
  const input = sheet.querySelector("input");
  input.focus();
  input.select();

  function close() {
    document.removeEventListener("keydown", onKey);
    scrim.remove();
    sheet.remove();
    document.documentElement.classList.remove("sheet-open");
  }
  function save() {
    const v = input.value.trim() || name;
    close();
    onSave(v);
  }
  function cancel() {
    close();
    onCancel?.();
  }
  const onKey = (e) => { if (e.key === "Escape") cancel(); };
  document.addEventListener("keydown", onKey);
  sheet.querySelector("form").addEventListener("submit", (e) => { e.preventDefault(); save(); });
  sheet.querySelector("[data-save]").addEventListener("click", save);
  sheet.querySelector("[data-cancel]").addEventListener("click", cancel);
  sheet.querySelector("[data-remove-list]")?.addEventListener("click", () => { close(); onRemove(); });
  scrim.addEventListener("click", cancel);
}
