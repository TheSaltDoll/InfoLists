// Generic filterable, sortable list screen, driven by a per-category config (spells, monsters,
// magic items, equipment, classes, races, feats, backgrounds, rules).
//
// Select mode: "Select" in the header turns row taps into ticks; the bar above the tab bar adds
// the ticked entries to one of the reader's lists (mylists.js).
//
// Filter kinds
//   multi : choose any number of options; record value may be a string or an array
//           (array values get an "any of these / all of these" switch; option "__none"
//           matches records whose array is empty)
//   tri   : Any / Yes / No against a boolean
//   range : "from … to …" over ordered numeric options (value(r) returns a number or null)
//
// `options` may be an array or a function returning one (for options computed from the data).
// An option may carry `group`: the sheet puts a small label before each run of options with a
// new group (unless every option shown shares one group).
//
// Optional per-filter keys for filters that work together (spell classes and subclasses):
//   match(r, st)   replaces the usual test for this filter (return true to let a record through)
//   shown(o, st)   which options the filter sheet shows right now
//   empty(st)      text to show when no option is shown; without it the whole group is hidden
//   dependsOn      key of the filter whose changes redraw this group in the open sheet
//   prune(st)      drops choices that no longer apply (run on every change and when reading a URL)
//   help           a string, or a function of the state

import { esc, plural } from "./ui.js";
import { findSavedList, saveList, renameList, removeList, nameSheet } from "./marks.js";
import { settings, saveSettings } from "./store.js";
import { openListPicker } from "./mylists.js";

export const opts = (d) => (typeof d.options === "function" ? d.options() : d.options);

// ---------- state <-> query string ----------

export function emptyState(cfg) {
  return { sel: {}, mode: {}, tri: {}, rng: {}, q: "", sort: cfg.defaultSort, dir: "asc" };
}

export function parseQuery(cfg, qs) {
  const st = emptyState(cfg);
  const p = new URLSearchParams(qs || "");
  for (const d of cfg.filters) {
    const v = p.get(d.key);
    if (v == null) continue;
    if (d.kind === "tri") {
      if (v === "yes" || v === "no") st.tri[d.key] = v;
    } else if (d.kind === "range") {
      const valid = new Set(opts(d).map((o) => o.v));
      const [lo, hi] = v.split("..");
      const r = { lo: valid.has(lo) ? lo : null, hi: valid.has(hi) ? hi : null };
      if (r.lo !== null || r.hi !== null) st.rng[d.key] = r;
    } else {
      const valid = new Set(opts(d).map((o) => o.v));
      const picked = v.split(",").filter((x) => valid.has(x));
      if (picked.length) st.sel[d.key] = new Set(picked);
      if (p.get(d.key + ".all") === "1") st.mode[d.key] = "all";
    }
  }
  st.q = p.get("q") || "";
  const sort = p.get("sort");
  if (sort && cfg.sorts.some((s) => s.key === sort)) st.sort = sort;
  if (p.get("dir") === "desc") st.dir = "desc";
  prune(cfg, st);
  return st;
}

/** Let filters drop choices that no longer apply (a subclass whose class was unselected). */
function prune(cfg, st) {
  for (const d of cfg.filters) d.prune?.(st);
}

export function toQuery(cfg, st) {
  const p = new URLSearchParams();
  if (st.q) p.set("q", st.q);
  for (const d of cfg.filters) {
    if (d.kind === "tri") {
      if (st.tri[d.key]) p.set(d.key, st.tri[d.key]);
    } else if (d.kind === "range") {
      const r = st.rng[d.key];
      if (r) p.set(d.key, `${r.lo ?? ""}..${r.hi ?? ""}`);
    } else if (st.sel[d.key]?.size) {
      p.set(d.key, [...st.sel[d.key]].join(","));
      if (st.mode[d.key] === "all") p.set(d.key + ".all", "1");
    }
  }
  if (st.sort !== cfg.defaultSort) p.set("sort", st.sort);
  if (st.dir === "desc") p.set("dir", "desc");
  return p.toString().replace(/%2C/g, ",");
}

/** What a list state shows, in words: filter labels, the search, and the sort when it isn't the default. */
export function describe(cfg, st) {
  const filters = chipList(cfg, st).map((c) => c.label);
  const sort = cfg.sorts.find((s) => s.key === st.sort) || cfg.sorts[0];
  const dirText = st.dir === "asc" ? (sort.asc || "A to Z") : (sort.desc || "Z to A");
  const dirWords = /^[A-Z] to [A-Z]$/.test(dirText) ? dirText : dirText.charAt(0).toLowerCase() + dirText.slice(1);
  const sortText = `${sort.label.toLowerCase()}, ${dirWords}`;
  const sorted = st.sort !== cfg.defaultSort || st.dir === "desc" ? sortText : null;
  return { filters, q: st.q, sorted, sortText };
}

/** "Spells: Wizard, 3rd level, Fire damage" as a starting name for a saved search. */
function suggestName(cfg, d) {
  const parts = [...(d.q ? [`“${d.q}”`] : []), ...d.filters];
  let s = parts.length ? `${cfg.title}: ${parts.join(", ")}` : d.sorted ? `${cfg.title} by ${d.sorted}` : `All ${cfg.title.toLowerCase()}`;
  if (s.length > 70) s = s.slice(0, 69).replace(/[ ,]+\S*$/, "") + "…";
  return s;
}

function savedDetails(cfg, d, count) {
  return `<div class="saved-what">
      <p>${esc(cfg.title)}: ${esc(count)} right now.</p>
      ${d.filters.length ? `<div class="facts">${d.filters.map((f) => `<span class="chip">${esc(f)}</span>`).join("")}</div>` : `<p>No filters.</p>`}
      ${d.q ? `<p>Search: “${esc(d.q)}”</p>` : ""}
      <p>Sorted by ${esc(d.sortText)}.</p>
    </div>`;
}

function activeCount(cfg, st) {
  let n = 0;
  for (const d of cfg.filters) {
    n += d.kind === "tri" ? (st.tri[d.key] ? 1 : 0) : d.kind === "range" ? (st.rng[d.key] ? 1 : 0) : st.sel[d.key]?.size || 0;
  }
  return n;
}

function clearFilters(st) {
  st.sel = {}; st.tri = {}; st.mode = {}; st.rng = {};
}

// ---------- matching and sorting ----------

export function matches(cfg, st, r) {
  for (const d of cfg.filters) {
    if (d.match) {
      if (!d.match(r, st)) return false;
      continue;
    }
    if (d.kind === "tri") {
      const t = st.tri[d.key];
      if (t && Boolean(d.value(r)) !== (t === "yes")) return false;
      continue;
    }
    if (d.kind === "range") {
      const rg = st.rng[d.key];
      if (!rg) continue;
      const v = d.value(r);
      if (v == null) return false;
      if (rg.lo !== null && v < Number(rg.lo)) return false;
      if (rg.hi !== null && v > Number(rg.hi)) return false;
      continue;
    }
    const sel = st.sel[d.key];
    if (!sel?.size) continue;
    const v = d.value(r);
    if (Array.isArray(v)) {
      const wantNone = sel.has("__none");
      const wanted = [...sel].filter((x) => x !== "__none");
      if (v.length === 0) {
        if (wantNone) continue;
        return false;
      }
      if (!wanted.length) return false;
      const ok = st.mode[d.key] === "all" ? wanted.every((x) => v.includes(x)) : wanted.some((x) => v.includes(x));
      if (!ok) return false;
    } else if (!sel.has(String(v))) {
      return false;
    }
  }
  return true;
}

export function results(cfg, st) {
  const q = st.q.trim().toLowerCase();
  const out = cfg.records().filter((r) => (!q || cfg.search(r, q, settings.searchText)) && matches(cfg, st, r));
  const sort = cfg.sorts.find((s) => s.key === st.sort) || cfg.sorts[0];
  const dir = st.dir === "desc" ? -1 : 1;
  out.sort((a, b) => dir * sort.cmp(a, b) || a.name.localeCompare(b.name));   // ties stay A to Z either way
  return { list: out, sort };
}

// ---------- the list screen ----------

const STAR = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.6l2.5 5.2 5.7.8-4.1 4 1 5.7L12 16.6l-5.1 2.7 1-5.7-4.1-4 5.7-.8z"/></svg>`;

export function renderListView(root, cfg, qs, nav) {
  const st = parseQuery(cfg, qs);
  root.innerHTML = `
    <header class="list-head">
      <div class="title-row"><h1>${esc(cfg.title)}</h1><span class="title-tools"><span class="count" aria-live="polite"></span>
        <button class="select-btn" type="button" aria-pressed="false">Select</button>
        <button class="mark save-list" type="button" aria-pressed="false" aria-label="Save this search">${STAR}</button></span></div>
      ${cfg.switcher ? `<nav class="switcher" aria-label="Lists">${cfg.switcher.map((sw) => {
        const q = settings.lastQuery[sw.key];
        return `<a href="#/${sw.key}${q ? "?" + esc(q) : ""}" ${sw.key === cfg.key ? 'aria-current="page"' : ""}>${esc(sw.label)}</a>`;
      }).join("")}</nav>` : ""}
      <div class="search-row">
        <div class="search">
          <input type="search" enterkeyhint="search" autocomplete="off" autocorrect="off" spellcheck="false"
                 placeholder="${esc(cfg.placeholder)}" aria-label="${esc(cfg.placeholder)}" value="${esc(st.q)}">
          <button class="clear" type="button" aria-label="Clear search" ${st.q ? "" : "hidden"}>×</button>
        </div>
        <button class="btn-filter" type="button">Filter</button>
      </div>
      <div class="chips-row" aria-label="Active filters"></div>
      <div class="sort-row">
        <span>Sorted by</span>
        <span class="sort-pick"><span class="sort-current"></span>
          <select aria-label="Sort by">${cfg.sorts.map((s) => `<option value="${s.key}">${esc(s.label)}</option>`).join("")}</select>
        </span>
        <button class="sort-dir" type="button"></button>
      </div>
    </header>
    <div class="list-body"></div>
    <div class="select-bar" hidden>
      <button class="btn" type="button" data-select-all>Select all</button>
      <button class="btn btn-primary" type="button" data-add-picked disabled>Add to a list…</button>
    </div>`;

  const head = root.querySelector(".list-head");
  const body = root.querySelector(".list-body");
  const input = head.querySelector("input");
  const clearBtn = head.querySelector(".clear");
  const filterBtn = head.querySelector(".btn-filter");
  const chipsRow = head.querySelector(".chips-row");
  const select = head.querySelector("select");
  const dirBtn = head.querySelector(".sort-dir");
  const saveBtn = head.querySelector(".save-list");
  const selectBtn = head.querySelector(".select-btn");
  const bar = root.querySelector(".select-bar");
  const allBtn = bar.querySelector("[data-select-all]");
  const addBtn = bar.querySelector("[data-add-picked]");
  select.value = st.sort;
  let picked = null;           // Select mode: the ticked keys ("spells/fireball"), or null when not selecting
  let shown = [];              // keys of the rows on screen now
  const keyOf = (r) => `${cfg.key}/${r.id}`;

  const ro = new ResizeObserver(() => document.documentElement.style.setProperty("--head-h", head.offsetHeight + "px"));
  ro.observe(head);

  function commit() {
    prune(cfg, st);
    const q = toQuery(cfg, st);
    settings.lastQuery[cfg.key] = q;
    saveSettings();
    nav.replace(`#/${cfg.key}${q ? "?" + q : ""}`);
    draw();
  }

  function draw() {
    const { list, sort } = results(cfg, st);
    const total = cfg.records().length;
    shown = list.map(keyOf);
    head.querySelector(".count").textContent = picked ? `${picked.size.toLocaleString()} selected`
      : list.length === total ? plural(total, cfg.noun) : `${list.length.toLocaleString()} of ${total.toLocaleString()}`;
    updateBar();
    const n = activeCount(cfg, st);
    filterBtn.textContent = n ? `Filter (${n})` : "Filter";
    filterBtn.toggleAttribute("data-active", n > 0);
    head.querySelector(".sort-current").textContent = sort.label;
    dirBtn.textContent = st.dir === "asc" ? (sort.asc || "A to Z") : (sort.desc || "Z to A");
    dirBtn.setAttribute("aria-label", `Sort direction: ${dirBtn.textContent}. Tap to reverse.`);
    chipsRow.innerHTML = activeChips(cfg, st);
    const saved = findSavedList(cfg.key, toQuery(cfg, st));
    saveBtn.setAttribute("aria-pressed", !!saved);
    saveBtn.setAttribute("aria-label", saved ? `Saved search “${saved.name}”: rename or remove` : "Save this search: the list's filters and sort");
    saveBtn.title = saved ? saved.name : "Save this search";

    if (!total) {
      body.innerHTML = `<div class="empty"><p>All source books are turned off.</p><a class="btn" href="#/settings">Choose source books</a></div>`;
      return;
    }
    if (!list.length) {
      body.innerHTML = `<div class="empty"><p>No ${esc(cfg.noun[1])} match${st.q ? ` “${esc(st.q)}” with` : ""} these filters.</p><button class="btn" type="button" data-clear-all>Clear filters and search</button></div>`;
      return;
    }
    let html = "", lastSection = null;
    for (const r of list) {
      if (sort.section) {
        const s = sort.section(r);
        if (s !== lastSection) {
          if (lastSection !== null) html += "</ul>";
          html += `<h2 class="section-head">${esc(s)}</h2><ul class="list">`;
          lastSection = s;
        }
      } else if (lastSection === null) {
        html += `<ul class="list">`;
        lastSection = "";
      }
      const k = keyOf(r);
      html += `<li data-k="${esc(k)}"${picked?.has(k) ? ' class="picked"' : ""}>${cfg.row(r, st)}</li>`;
    }
    body.innerHTML = html + "</ul>";
  }

  input.addEventListener("input", () => {
    st.q = input.value;
    clearBtn.hidden = !st.q;
    commit();
  });
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") input.blur(); });
  clearBtn.addEventListener("click", () => { input.value = ""; st.q = ""; clearBtn.hidden = true; commit(); input.focus(); });
  select.addEventListener("change", () => { st.sort = select.value; st.dir = "asc"; commit(); });
  dirBtn.addEventListener("click", () => { st.dir = st.dir === "asc" ? "desc" : "asc"; commit(); });
  filterBtn.addEventListener("click", () => openSheet(cfg, st, commit));
  saveBtn.addEventListener("click", () => {
    const qs = toQuery(cfg, st);
    const saved = findSavedList(cfg.key, qs);
    const d = describe(cfg, st);
    nameSheet({
      heading: saved ? "Saved search" : "Save this search",
      name: saved ? saved.name : suggestName(cfg, d),
      details: savedDetails(cfg, d, head.querySelector(".count").textContent),
      saveLabel: saved ? "Rename" : "Save",
      onSave: (name) => { if (saved) renameList(saved.id, name); else saveList(cfg.key, qs, name); draw(); },
      onRemove: saved ? () => { removeList(saved.id); draw(); } : null,
    });
  });
  chipsRow.addEventListener("click", (e) => {
    const b = e.target.closest("[data-remove]");
    if (!b) return;
    const [key, v] = b.dataset.remove.split("|");
    if (v === undefined) { delete st.tri[key]; delete st.rng[key]; }
    else st.sel[key]?.delete(v);
    commit();
  });
  body.addEventListener("click", (e) => {
    if (picked) {
      const li = e.target.closest("li[data-k]");
      if (li) {
        e.preventDefault();
        const k = li.dataset.k;
        if (picked.has(k)) picked.delete(k); else picked.add(k);
        li.classList.toggle("picked", picked.has(k));
        head.querySelector(".count").textContent = `${picked.size.toLocaleString()} selected`;
        updateBar();
        return;
      }
    }
    if (!e.target.closest("[data-clear-all]")) return;
    clearFilters(st); st.q = ""; input.value = ""; clearBtn.hidden = true;
    commit();
  });

  // ---------- Select mode ----------
  function setSelecting(on) {
    picked = on ? new Set() : null;
    selectBtn.textContent = on ? "Done" : "Select";
    selectBtn.setAttribute("aria-pressed", String(on));
    head.classList.toggle("selecting", on);
    body.classList.toggle("selecting", on);
    bar.hidden = !on;
    document.documentElement.classList.toggle("selecting", on);
    draw();
  }
  function updateBar() {
    if (!picked) return;
    const all = shown.length > 0 && shown.every((k) => picked.has(k));
    allBtn.textContent = all ? "Deselect all" : "Select all";
    allBtn.disabled = !shown.length;
    addBtn.disabled = !picked.size;
    addBtn.textContent = picked.size ? `Add ${plural(picked.size, cfg.noun)} to a list…` : "Add to a list…";
  }
  selectBtn.addEventListener("click", () => setSelecting(!picked));
  allBtn.addEventListener("click", () => {
    const all = shown.every((k) => picked.has(k));
    for (const k of shown) { if (all) picked.delete(k); else picked.add(k); }
    draw();
  });
  addBtn.addEventListener("click", () => {
    if (!picked?.size) return;
    const keys = [...picked];
    const one = keys.length === 1 ? cfg.records().find((r) => keyOf(r) === keys[0])?.name : "";
    openListPicker(keys, { what: one || plural(keys.length, cfg.noun), noun: cfg.noun,
      onClose: ({ changed }) => { if (changed) setSelecting(false); } });
  });

  draw();
  return () => { ro.disconnect(); document.documentElement.classList.remove("selecting"); };
}

function activeChips(cfg, st) {
  return chipList(cfg, st).map((c) => c.key === null ? `<span class="chip" aria-disabled="true">${esc(c.label)}</span>` : chip(c.key, c.label)).join("");
}

/** The active filters as [{key, label}]; key is what a removable chip removes (null: not removable). */
function chipList(cfg, st) {
  const out = [];
  const chip = (key, label) => ({ key, label });
  for (const d of cfg.filters) {
    if (d.kind === "tri") {
      const t = st.tri[d.key];
      if (t) out.push(chip(`${d.key}`, t === "yes" ? d.yes || d.label : d.no || `Not ${d.label.toLowerCase()}`));
      continue;
    }
    if (d.kind === "range") {
      const r = st.rng[d.key];
      if (!r) continue;
      const lab = (v) => opts(d).find((o) => o.v === v)?.label ?? v;
      const name = d.short || d.label;
      const text = r.lo !== null && r.hi !== null ? (r.lo === r.hi ? `${name} ${lab(r.lo)}` : `${name} ${lab(r.lo)} to ${lab(r.hi)}`)
        : r.lo !== null ? `${name} ${lab(r.lo)} or more` : `${name} ${lab(r.hi)} or less`;
      out.push(chip(d.key, text));
      continue;
    }
    const sel = st.sel[d.key];
    if (!sel?.size) continue;
    for (const o of opts(d)) {
      if (sel.has(o.v)) out.push(chip(`${d.key}|${o.v}`, d.chip ? d.chip(o) : o.label));
    }
    if (st.mode[d.key] === "all" && sel.size > 1) out.push({ key: null, label: `${d.label}: all of these` });
  }
  return out;
}

const chip = (key, label) =>
  `<button class="chip chip-removable" type="button" data-remove="${esc(key)}" aria-label="Remove filter: ${esc(label)}">${esc(label)}<span class="x" aria-hidden="true">×</span></button>`;

// ---------- filter sheet ----------

function openSheet(cfg, st, onChange) {
  document.documentElement.classList.add("sheet-open");
  const scrim = document.createElement("div");
  scrim.className = "scrim";
  const sheet = document.createElement("section");
  sheet.className = "sheet";
  sheet.setAttribute("role", "dialog");
  sheet.setAttribute("aria-modal", "true");
  sheet.setAttribute("aria-label", "Filters");
  sheet.innerHTML = `
    <div class="sheet-head"><h2>Filters</h2><button type="button" data-close>Done</button></div>
    <div class="sheet-body"></div>
    <div class="sheet-foot">
      <button class="btn" type="button" data-reset>Clear all</button>
      <button class="btn btn-primary" type="button" data-close></button>
    </div>`;
  document.body.append(scrim, sheet);
  const bodyEl = sheet.querySelector(".sheet-body");
  const showBtn = sheet.querySelector(".sheet-foot .btn-primary");

  function groupsHtml() {
    const parts = [];
    let triGroup = null;
    for (const d of cfg.filters) {
      if (d.kind === "tri") {
        if (triGroup !== d.group) {
          if (triGroup !== null) parts.push("</div>");
          parts.push(`<div class="fgroup"><div class="fgroup-head"><h3>${esc(d.group)}</h3></div>`);
          triGroup = d.group;
        }
        const t = st.tri[d.key] || "";
        parts.push(`<div class="tri-row"><span>${esc(d.label)}</span><div class="seg" role="group" aria-label="${esc(d.label)}">
          ${[["", "Any"], ["yes", "Yes"], ["no", "No"]].map(([v, l]) => `<button type="button" data-tri="${d.key}" data-v="${v}" aria-pressed="${t === v}">${l}</button>`).join("")}
        </div></div>`);
        continue;
      }
      if (triGroup !== null) { parts.push("</div>"); triGroup = null; }
      const helpText = typeof d.help === "function" ? d.help(st) : d.help;
      const help = helpText ? `<p class="fgroup-help">${esc(helpText)}</p>` : "";
      if (d.kind === "range") {
        const r = st.rng[d.key] || { lo: null, hi: null };
        const select = (end) => `<select data-range="${d.key}" data-end="${end}" aria-label="${esc(d.label)} ${end === "lo" ? "from" : "to"}">
          <option value="">Any</option>${opts(d).map((o) => `<option value="${esc(o.v)}" ${r[end] === o.v ? "selected" : ""}>${esc(o.label)}</option>`).join("")}</select>`;
        parts.push(`<div class="fgroup"><div class="fgroup-head"><h3>${esc(d.label)}</h3></div>${help}
          <div class="range-row"><label>From ${select("lo")}</label><label>to ${select("hi")}</label></div></div>`);
        continue;
      }
      const sel = st.sel[d.key] || new Set();
      const shown = d.shown ? opts(d).filter((o) => d.shown(o, st)) : opts(d);
      if (!shown.length) {
        const empty = d.empty?.(st);
        if (empty) parts.push(`<div class="fgroup" data-group="${d.key}"><div class="fgroup-head"><h3>${esc(d.label)}</h3></div><p class="fgroup-help">${esc(empty)}</p></div>`);
        else if (d.dependsOn) parts.push(`<div class="fgroup" data-group="${d.key}" hidden></div>`);
        continue;
      }
      const matchSwitch = d.array
        ? `<button class="match" type="button" data-mode="${d.key}">${st.mode[d.key] === "all" ? "Matching all of these" : "Matching any of these"}</button>`
        : "";
      const swatch = (v) => (d.swatch ? `<span class="swatch" style="--c: var(--${typeof d.swatch === "string" ? d.swatch : ""}${esc(d.swatchKey ? d.swatchKey(v) : v)})"></span>` : "");
      const labelled = new Set(shown.map((o) => o.group || "")).size > 1;
      let lastGroup = "";
      const chips = shown.map((o) => {
        let pre = "";
        if (labelled && (o.group || "") !== lastGroup) {
          lastGroup = o.group || "";
          if (lastGroup) pre = `<span class="chip-group">${esc(lastGroup)}</span>`;
        }
        return `${pre}<button class="chip" type="button" data-key="${d.key}" data-v="${esc(o.v)}" aria-pressed="${sel.has(o.v)}">${swatch(o.v)}${esc(o.label)}</button>`;
      });
      parts.push(`<div class="fgroup" data-group="${d.key}"><div class="fgroup-head"><h3>${esc(d.label)}</h3>${matchSwitch}</div>${help}<div class="chip-wrap">
        ${chips.join("")}
      </div></div>`);
    }
    if (triGroup !== null) parts.push("</div>");
    parts.push(`<div class="fgroup"><div class="tri-row"><span>Search descriptions too</span>
      <label class="switch"><input type="checkbox" data-deep ${settings.searchText ? "checked" : ""}><span></span></label></div></div>`);
    return parts.join("");
  }

  function refreshCount() {
    const n = results(cfg, st).list.length;
    showBtn.textContent = n ? `Show ${plural(n, cfg.noun)}` : `No ${cfg.noun[1]} match`;
  }

  bodyEl.innerHTML = groupsHtml();
  refreshCount();

  function changed() { onChange(); refreshCount(); }

  /** Redraw the groups that depend on filter `key` (the subclass choices under Class), in place. */
  function redrawDependents(key) {
    const deps = cfg.filters.filter((f) => f.dependsOn === key);
    if (!deps.length) return;
    const fresh = document.createElement("div");
    fresh.innerHTML = groupsHtml();
    for (const d of deps) {
      const old = bodyEl.querySelector(`[data-group="${d.key}"]`);
      const now = fresh.querySelector(`[data-group="${d.key}"]`);
      if (old && now) old.replaceWith(now);
    }
  }

  sheet.addEventListener("click", (e) => {
    const t = e.target.closest("button");
    if (!t) return;
    if (t.hasAttribute("data-close")) return close();
    if (t.hasAttribute("data-reset")) {
      clearFilters(st);
      bodyEl.innerHTML = groupsHtml();
      return changed();
    }
    if (t.dataset.mode) {
      const k = t.dataset.mode;
      st.mode[k] = st.mode[k] === "all" ? "any" : "all";
      t.textContent = st.mode[k] === "all" ? "Matching all of these" : "Matching any of these";
      return changed();
    }
    if (t.dataset.tri) {
      const k = t.dataset.tri, v = t.dataset.v;
      if (v) st.tri[k] = v; else delete st.tri[k];
      t.parentElement.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === t)));
      return changed();
    }
    if (t.dataset.key) {
      const k = t.dataset.key, v = t.dataset.v;
      const sel = (st.sel[k] ||= new Set());
      if (sel.has(v)) sel.delete(v); else sel.add(v);
      t.setAttribute("aria-pressed", String(sel.has(v)));
      changed();
      redrawDependents(k);
      return;
    }
  });
  sheet.addEventListener("change", (e) => {
    const s = e.target.closest("[data-range]");
    if (s) {
      const k = s.dataset.range;
      const r = { ...(st.rng[k] || { lo: null, hi: null }), [s.dataset.end]: s.value || null };
      // keep the pair ordered: if "from" passes "to", move "to" along with it
      const d = cfg.filters.find((f) => f.key === k);
      const idx = (v) => opts(d).findIndex((o) => o.v === v);
      if (r.lo !== null && r.hi !== null && idx(r.lo) > idx(r.hi)) {
        if (s.dataset.end === "lo") r.hi = r.lo; else r.lo = r.hi;
        s.parentElement.parentElement.querySelectorAll("select").forEach((x) => { x.value = r[x.dataset.end] ?? ""; });
      }
      if (r.lo === null && r.hi === null) delete st.rng[k]; else st.rng[k] = r;
      return changed();
    }
    if (e.target.matches("[data-deep]")) {
      settings.searchText = e.target.checked;
      saveSettings();
      changed();
    }
  });
  scrim.addEventListener("click", close);
  const onKey = (e) => { if (e.key === "Escape") close(); };
  document.addEventListener("keydown", onKey);
  sheet.querySelector("[data-close]").focus({ preventScroll: true });

  function close() {
    document.removeEventListener("keydown", onKey);
    scrim.remove();
    sheet.remove();
    document.documentElement.classList.remove("sheet-open");
  }
}
