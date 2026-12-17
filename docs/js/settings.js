// Settings: source books, appearance, search, data and app updates.

import { data, settings, saveSettings, bookEnabled, setBookEnabled } from "./store.js";
import { esc, plural } from "./ui.js";

export const APP_VERSION = "0.13.0";

export function settingsView() {
  const count = (list, code) => list.filter((r) => r.source === code).length;
  const describe = (code) => {
    const parts = [[data.spells, ["spell", "spells"]], [data.monsters, ["creature", "creatures"]],
      [data.items.filter((r) => !r.versions), ["magic item", "magic items"]], [data.equipment, ["piece of equipment", "pieces of equipment"]],
      [data.classes.filter((c) => c.kind === "class"), ["class", "classes"]], [data.classes.filter((c) => c.kind === "subclass"), ["subclass", "subclasses"]],
      [data.races, ["race or subrace", "races and subraces"]], [data.feats, ["feat", "feats"]], [data.backgrounds, ["background", "backgrounds"]],
      [data.features || [], ["feature or trait", "features and traits"]],
      [data.rules, ["rules section", "rules sections"]]]
      .map(([list, noun]) => count(list, code) && plural(count(list, code), noun)).filter(Boolean);
    return parts.length ? parts.join(", ") : "Nothing yet";
  };
  const books = data.books.map((b) => `
    <label class="setting">
      <span class="label">${esc(b.name)}<small>${esc(describe(b.code))}</small></span>
      <span class="switch"><input type="checkbox" data-book="${esc(b.code)}" ${bookEnabled(b.code) ? "checked" : ""}><span></span></span>
    </label>`).join("");

  const seg = (name, current, options) => `<div class="seg" role="group" aria-label="${esc(name)}">${options
    .map(([v, l]) => `<button type="button" data-set="${esc(name)}" data-v="${v}" aria-pressed="${current === v}">${esc(l)}</button>`).join("")}</div>`;

  const built = data.manifest?.built ? new Date(data.manifest.built).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" }) : "unknown";

  return `
    <header class="list-head"><div class="title-row"><h1>Settings</h1></div></header>
    <div class="page">
      <h2 class="group-title">Source books</h2>
      <p class="group-help">Turned-off books are hidden from every list. Spells added to a class list by a turned-off book stop counting for that class. Creatures reprinted in the Player's Handbook appear once, under the Monster Manual.</p>
      ${books}
      <h2 class="group-title">Appearance</h2>
      <div class="setting"><span class="label">Theme</span>${seg("theme", settings.theme, [["auto", "Auto"], ["dark", "Dark"], ["light", "Light"]])}</div>
      <div class="setting"><span class="label">Text size</span>${seg("size", settings.size, [["s", "S"], ["m", "M"], ["l", "L"], ["xl", "XL"]])}</div>
      <h2 class="group-title">Search</h2>
      <label class="setting"><span class="label">Search descriptions too<small>Otherwise search matches names only</small></span>
        <span class="switch"><input type="checkbox" data-deep ${settings.searchText ? "checked" : ""}><span></span></span></label>
      <h2 class="group-title">Dice</h2>
      <label class="setting"><span class="label">Tap dice to roll<small>Dice, attack bonuses, saving throws and roll tables in the text roll when tapped</small></span>
        <span class="switch"><input type="checkbox" data-rolls ${settings.rolls !== false ? "checked" : ""}><span></span></span></label>
      <h2 class="group-title">About this app</h2>
      <div class="setting"><span class="label">App version<small>Data built ${esc(built)}</small></span><span>${APP_VERSION}</span></div>
      <div class="setting"><span class="label">Updates<small>Downloads the newest app and data, then reloads</small></span>
        <button class="btn" type="button" data-update>Check for updates</button></div>
    </div>`;
}

export function bindSettings(root, applyAppearance) {
  root.addEventListener("change", (e) => {
    const t = e.target;
    if (t.dataset.book) setBookEnabled(t.dataset.book, t.checked);
    if (t.hasAttribute("data-deep")) { settings.searchText = t.checked; saveSettings(); }
    if (t.hasAttribute("data-rolls")) { settings.rolls = t.checked; saveSettings(); }
  });
  root.addEventListener("click", async (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.set) {
      settings[b.dataset.set] = b.dataset.v;
      saveSettings();
      b.parentElement.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      applyAppearance();
    }
    if (b.hasAttribute("data-update")) {
      b.disabled = true;
      b.textContent = "Updating…";
      await refreshEverything();
      location.reload();
    }
  });
}

async function refreshEverything() {
  try {
    const reg = await navigator.serviceWorker?.getRegistration();
    await reg?.update();
    const sw = navigator.serviceWorker?.controller;
    if (sw) {
      await new Promise((resolve) => {
        const ch = new MessageChannel();
        ch.port1.onmessage = resolve;
        sw.postMessage({ type: "refresh" }, [ch.port2]);
        setTimeout(resolve, 15000);
      });
    }
  } catch {
    /* fall through to a plain reload */
  }
}
