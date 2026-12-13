// Dice: rollable dice in entries and rules, roll tables, the roll window, and the Dice page.
//
// addRolls(root, {rules}) turns what a page asks you to roll into buttons (class "roll"):
//   dice                "2d6 + 3", "8d6", "4d6 × 100", "1d4 − 1"; a bare die only as "roll a d20" (anywhere)
//                       or "a d4" (outside the rules chapters, where plain mentions of "the d20" stay text)
//   attack bonuses      "+5 to hit"                        d20 + 5
//   saving throws       "DC 15 Dexterity saving throw"     d20, with a reminder that the modifier isn't known
//   death saves         "death saving throw"               d20, read as success or failure
//   recharge            "Recharge 5–6"                     d6, recharged or not
//   stat blocks         Saving Throws and Skills lines, ability modifiers: d20 + the creature's own bonus
// and puts a "Roll d100" button before each table whose first column is a die; the result lights up the row.
// rollChip() makes a chip that rolls (monster initiative, a class's hit die).
//
// A roll opens a small window: the page's hexagon tumbles for a second, then shows the total, the dice,
// and what it means; Again / Advantage / Disadvantage / Critical roll again; a tap anywhere else closes it.
// Every roll is kept in settings.recentRolls (newest first, 20 at most) for the Dice page.

import { settings, saveSettings } from "./store.js";
import { esc } from "./ui.js";

const enabled = () => settings.rolls !== false;
const reduceMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const ABILITY = { Str: "Strength", Dex: "Dexterity", Con: "Constitution", Int: "Intelligence", Wis: "Wisdom", Cha: "Charisma",
  STR: "Strength", DEX: "Dexterity", CON: "Constitution", INT: "Intelligence", WIS: "Wisdom", CHA: "Charisma" };
const ABILITIES = "Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma";
const DAMAGE_TYPES = "acid|bludgeoning|cold|fire|force|lightning|necrotic|piercing|poison|psychic|radiant|slashing|thunder";
const num = (s) => parseInt(String(s).replace(/[−–]/g, "-").replace(/\s+/g, ""), 10);
const signed = (n) => (n < 0 ? `−${-n}` : `+${n}`);

// ---------- expressions and rolling ----------

/** "2d6+3", "d20", "4d6x100", "1d4-1", "d%" -> {count, sides, mod, mult}, or null. */
export function parseExpr(s) {
  const m = String(s).replace(/\s+/g, "").replace(/[×*X]/g, "x").replace(/[−–]/g, "-").toLowerCase()
    .match(/^(\d*)d(\d+|%)([+-]\d+)?(?:x(\d[\d,]*))?$/);
  if (!m) return null;
  const count = m[1] ? +m[1] : 1, sides = m[2] === "%" ? 100 : +m[2];
  if (count < 1 || count > 100 || sides < 2 || sides > 1000) return null;
  return { count, sides, mod: m[3] ? +m[3] : 0, mult: m[4] ? +m[4].replace(/,/g, "") : 1 };
}

const canon = (count, sides, mod = 0, mult = 1) =>
  `${count}d${sides}${mod ? (mod > 0 ? "+" : "") + mod : ""}${mult > 1 ? "x" + mult : ""}`;
const exprText = (e, count = e.count) =>
  `${count}d${e.sides}${e.mod ? ` ${e.mod > 0 ? "+" : "−"} ${Math.abs(e.mod)}` : ""}${e.mult > 1 ? ` × ${e.mult.toLocaleString()}` : ""}`;

function die(sides) {
  const a = new Uint32Array(1);
  crypto.getRandomValues(a);
  return 1 + (a[0] % sides);
}

/** mode: "" | "adv" | "dis" (a single d20) | "crit" (twice the dice). */
function roll(e, mode) {
  const single20 = e.count === 1 && e.sides === 20;
  const count = mode === "crit" ? e.count * 2 : e.count;
  let dice, pair = null;
  if (single20 && (mode === "adv" || mode === "dis")) {
    pair = [die(20), die(20)];
    dice = [mode === "adv" ? Math.max(...pair) : Math.min(...pair)];
  } else {
    dice = Array.from({ length: count }, () => die(e.sides));
  }
  const sum = dice.reduce((a, b) => a + b, 0);
  return { total: (sum + e.mod) * e.mult, dice, pair, count, natural: single20 ? dice[0] : null };
}

function span(e, mode) {
  const c = mode === "crit" ? e.count * 2 : e.count;
  return [(c + e.mod) * e.mult, (c * e.sides + e.mod) * e.mult];
}

function breakdown(e, r, mode) {
  const parts = [];
  if (r.pair) parts.push(`${r.pair[0]} and ${r.pair[1]}, the ${mode === "adv" ? "higher" : "lower"} kept`);
  const showDice = r.dice.length > 1 || e.mod || e.mult > 1;
  if (showDice) {
    let s = r.dice.length > 1 ? r.dice.join(" + ") : String(r.dice[0]);
    if (e.mod) s += ` ${e.mod > 0 ? "+" : "−"} ${Math.abs(e.mod)}`;
    if (e.mult > 1) s = `${r.dice.length > 1 || e.mod ? `(${s})` : s} × ${e.mult.toLocaleString()}`;
    parts.push(s);
  }
  return parts.join("; ");
}

// ---------- making pages rollable ----------

const SCOPE = ".prose, .statblock, .rules-text, .stats, .upcast, .versions, .roller-row";
const SKIP = "a, button, .roll, h1, h2, h3, h4, summary, caption, th, .facts, .sigil, select, option, input, textarea, script, style";
let tableSeq = 0;

function makeButton(text, opts, cls = "roll") {
  const b = document.createElement("button");
  b.type = "button";
  b.className = cls;
  b.textContent = text;
  for (const [k, v] of Object.entries(opts)) if (v !== undefined && v !== null && v !== "") b.dataset[k] = String(v);
  return b;
}

/** A chip that rolls: "Initiative +2", "Hit die d10". Plain chip when rolling is turned off. */
export function rollChip(text, opts) {
  if (!enabled()) return `<span class="chip">${esc(text)}</span>`;
  const data = Object.entries(opts).filter(([, v]) => v !== undefined && v !== "")
    .map(([k, v]) => `data-${k.replace(/[A-Z]/g, (c) => "-" + c.toLowerCase())}="${esc(v)}"`).join(" ");
  return `<button type="button" class="chip roll roll-chip" ${data}>${esc(text)}</button>`;
}
export const initiativeOpts = (dexScore, name) => {
  const mod = Math.floor((dexScore - 10) / 2);
  return { text: `Initiative ${signed(mod)}`, opts: { roll: canon(1, 20, mod), what: `Initiative ${signed(mod)}`, label: name } };
};

/** Make dice, saving throws, attack bonuses and roll tables under `root` tappable. Safe to call again. */
export function addRolls(root, { rules = false } = {}) {
  if (!enabled() || !root) return;
  for (const sb of root.querySelectorAll(".sb")) statBlockRolls(sb);
  textRolls(root, rules);
  tableRolls(root);
}

function wrapIn(el, re, make) {
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, {
    acceptNode: (n) => (n.parentElement.closest("a, .roll, strong") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT),
  });
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  for (const n of nodes) {
    const found = [...n.data.matchAll(re)].map((m) => ({ start: m.index, end: m.index + m[0].length, text: m[0], opts: make(m, n) }))
      .filter((m) => m.opts);
    if (found.length) replaceText(n, found);
  }
}

function statBlockRolls(sb) {
  for (const p of sb.querySelectorAll("p.sb-data")) {
    const head = p.querySelector("strong")?.textContent.trim();
    if (head === "Saving Throws") {
      wrapIn(p, /\b(Str|Dex|Con|Int|Wis|Cha) ([+−–-]\s?\d+)/g, (m) =>
        ({ roll: canon(1, 20, num(m[2])), what: m[0], label: `${ABILITY[m[1]]} saving throw` }));
    } else if (head === "Skills") {
      wrapIn(p, /([+−–-]\s?\d+)/g, (m, node) => {
        const before = node.data.slice(0, m.index);
        const own = before.match(/([A-Z][A-Za-z]*(?: [A-Za-z]+){0,2})\s*$/);      // "Sleight of Hand +5"
        const name = own ? own[1] : before.trim() === "" ? node.previousSibling?.textContent.trim() : "";
        return name ? { roll: canon(1, 20, num(m[1])), what: m[1], label: `${name} check` } : null;
      });
    }
  }
  for (const stat of sb.querySelectorAll(".sb-abil-stat")) {
    const h = stat.querySelector(".sb-abil-h")?.textContent.trim();
    const mod = stat.querySelector(".sb-abil-mod");
    if (!h || !mod || mod.querySelector(".roll") || !ABILITY[h]) continue;
    const n = num(mod.textContent.replace(/[()]/g, ""));
    if (Number.isNaN(n)) continue;
    const text = mod.textContent.trim();
    mod.textContent = "";
    mod.append(makeButton(text, { roll: canon(1, 20, n), what: signed(n), label: `${ABILITY[h]} check` }));
  }
}

// What a page can ask you to roll, in priority order where matches overlap.
const PATTERNS = [
  { kind: "recharge", re: /Recharge (\d)(?:\s*[–-]\s*6)?/g },
  { kind: "hit", re: /([+−–-])\s?(\d+) to hit\b/g },
  { kind: "death", re: /\bdeath saving throws?\b/gi },
  { kind: "save", re: new RegExp(`(?:\\bDC (\\d+) )?\\b(${ABILITIES}) saving throws?\\b`, "g") },
  { kind: "dice", re: /\b(\d+)?d(\d+|%)(?![\w])(?:\s*([+−–-])\s*(\d+)(?![\w–-]))?(?:\s*[×x]\s*(\d[\d,]*))?/g },
];
const ROLL_PHRASE = /\broll(?:s|ed|ing)?\s+(?:(?:a|an|the|one|another|additional|second|single)\s+){0,2}$/i;
const ARTICLE = /\b(?:a|an|one)\s+$/i;

function findRolls(text, rules) {
  const out = [];
  for (const { kind, re } of PATTERNS) {
    for (const m of text.matchAll(re)) {
      let start = m.index, end = m.index + m[0].length, what = m[0];
      let opts;
      if (kind === "recharge") opts = { roll: "1d6", kind, recharge: m[1] };
      else if (kind === "hit") opts = { roll: canon(1, 20, num(m[1] + m[2])), kind };
      else if (kind === "death") opts = { roll: "1d20", kind: "death" };
      else if (kind === "save") opts = { roll: "1d20", kind, dc: m[1], ability: m[2] };
      else {
        const before = text.slice(Math.max(0, start - 40), start);
        if (!m[1]) {                                   // a bare die: only when the text says to roll it
          const phrase = before.match(ROLL_PHRASE);
          if (phrase) { start -= phrase[0].length; what = text.slice(start, end); }
          else if (rules || !ARTICLE.test(before)) continue;
        }
        const e = parseExpr(canon(m[1] ? +m[1] : 1, m[2] === "%" ? 100 : +m[2], m[3] ? num(m[3] + m[4]) : 0, m[5] ? num(m[5].replace(/,/g, "")) : 1));
        if (!e) continue;
        const after = text.slice(end, end + 60);
        const damage = new RegExp(`^\\)?\\s*(?:(?:[a-z]+\\s+){0,2}damage\\b|(?:${DAMAGE_TYPES})\\b)`, "i").test(after);
        const modNote = after.match(/^\)?\s*(?:\(or \d+\)\s*)?\+\s*((?:your|its|their|the [a-z' ]+?)\s+[a-z ]*?modifier|mod\b)/i);
        opts = { roll: canon(e.count, e.sides, e.mod, e.mult), damage: damage ? "1" : "",
          note: modNote ? `Plus ${modNote[1] === "mod" ? "your spellcasting ability modifier" : modNote[1]}, not included.` : "" };
      }
      out.push({ start, end, text: what, opts: { ...opts, what } });
    }
  }
  out.sort((a, b) => a.start - b.start || b.end - a.end);
  const kept = [];
  for (const m of out) if (!kept.length || m.start >= kept[kept.length - 1].end) kept.push(m);
  return kept;
}

/** "Bite" for a roll in a stat block's "Bite. Melee Weapon Attack: …" paragraph; "Hit Points" for the HP line. */
function contextLabel(node) {
  const p = node.parentElement.closest("p");
  if (!p || !p.closest(".sb")) return "";
  const lead = p.querySelector("strong")?.textContent || "";
  return lead.replace(/\s*\((?:Recharge|Costs|\d+\/)[^)]*\)/g, "").replace(/[.:]\s*$/, "").trim();
}

function textRolls(root, rules) {
  const quick = /\dd|\bd\d|to hit|saving throw|Recharge \d/i;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode(n) {
      if (!quick.test(n.data)) return NodeFilter.FILTER_REJECT;
      const p = n.parentElement;
      return p && p.closest(SCOPE) && !p.closest(SKIP) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
    },
  });
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  for (const n of nodes) {
    const found = findRolls(n.data, rules);
    if (!found.length) continue;
    const label = contextLabel(n);
    const dt = n.parentElement.closest("dd")?.previousElementSibling?.textContent.trim();
    for (const f of found) {
      if (label && label !== f.text) f.opts.label = label;
      if (dt === "Damage" && f.opts.kind === undefined) f.opts.damage = "1";    // equipment: "1d8 slashing"
    }
    replaceText(n, found);
  }
}

function replaceText(node, found) {
  const frag = document.createDocumentFragment();
  let pos = 0;
  for (const f of found) {
    if (f.start > pos) frag.append(node.data.slice(pos, f.start));
    frag.append(makeButton(f.text, f.opts));
    pos = f.end;
  }
  if (pos < node.data.length) frag.append(node.data.slice(pos));
  node.replaceWith(frag);
}

function tableRolls(root) {
  for (const t of root.querySelectorAll("table")) {
    if (t.dataset.rollTable || !t.closest(SCOPE) || t.closest(".roller")) continue;
    const first = t.rows[0]?.cells[0];
    const m = first && first.tagName === "TH" && first.textContent.trim().match(/^1?d(\d+|%)$/i);
    if (!m) continue;
    t.dataset.rollTable = String(++tableSeq);
    const sides = m[1] === "%" ? 100 : +m[1];
    const parent = t.parentElement;
    const anchor = parent.matches(".table-wrap, .table-scroll") && parent.querySelectorAll("table").length === 1 ? parent : t;
    const opts = { roll: `1d${sides}`, kind: "table", table: t.dataset.rollTable, what: `d${sides}`, label: t.caption?.textContent.trim() || "" };
    // "…roll d100 and consult the table" a few paragraphs before it (not past a heading or another table): that roll uses it too
    let prev = anchor.previousElementSibling;
    for (let i = 0; i < 6 && prev && !prev.matches("h1, h2, h3, h4, h5, table, .table-wrap, .table-scroll"); i++, prev = prev.previousElementSibling) {
      for (const r of prev.querySelectorAll(".roll")) {
        if (r.dataset.roll === opts.roll && !r.dataset.kind) Object.assign(r.dataset, { kind: "table", table: opts.table, what: opts.what });
      }
    }
    const b = makeButton("", opts, "chip roll roll-table");
    b.innerHTML = `<span class="sigil sigil-sm" aria-hidden="true"></span>Roll d${sides}`;
    anchor.before(b);
  }
}

/** The row of a roll table that a result falls in ("01–05", "7", "96–00"). */
function tableRow(table, n, sides) {
  const val = (s) => (/^0+$/.test(s) && sides === 100 ? 100 : +s);
  for (const tr of [...table.rows].slice(1)) {
    const m = tr.cells[0]?.textContent.trim().match(/^(\d+)(?:\s*[–-]\s*(\d+))?\+?$/);
    if (!m) continue;
    const lo = val(m[1]), hi = m[2] ? val(m[2]) : lo;
    if (n >= lo && n <= hi) return tr;
  }
  return null;
}

// ---------- the roll window ----------

let box = null, scrim = null, timer = null, landed = false, current = null;

document.addEventListener("click", (e) => {
  const b = e.target.closest(".roll");
  if (!b || e.target.closest("a")) return;
  e.preventDefault();
  openRoll({ ...b.dataset }, b);
});
addEventListener("hashchange", () => closeRoll());
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && box) closeRoll(); });

export function openRoll(opts, from) {
  if (!parseExpr(opts.roll)) return;
  const color = from ? getComputedStyle(from).getPropertyValue("--c").trim() : "";
  current = { opts, color };
  if (!box) {
    scrim = document.createElement("div");
    scrim.className = "roll-scrim";
    box = document.createElement("section");
    box.className = "roller";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-modal", "true");
    box.setAttribute("aria-label", "Dice roll");
    box.tabIndex = -1;
    document.body.append(scrim, box);
    document.documentElement.classList.add("sheet-open");
    scrim.addEventListener("click", () => landed && closeRoll());
    box.addEventListener("click", (e) => {
      const act = e.target.closest("[data-act]");
      if (act) return show(current.opts, act.dataset.act === "again" ? "" : act.dataset.act);
      if (e.target.closest("a, button")) return;                 // links navigate; rolls inside open their own
      if (landed) closeRoll();
    });
  }
  box.style.setProperty("--c", color || "var(--ink)");
  show(opts, "");
  box.focus({ preventScroll: true });
}

export function closeRoll() {
  clearInterval(timer);
  scrim?.remove();
  box?.remove();
  box = scrim = null;
  document.documentElement.classList.remove("sheet-open");
}

const MODE_TEXT = { adv: "with advantage", dis: "with disadvantage", crit: "critical hit, dice doubled" };

function show(opts, mode) {
  const e = parseExpr(opts.roll);
  const r = roll(e, mode);
  const [lo, hi] = span(e, mode);
  const isD20 = e.count === 1 && e.sides === 20;
  const what = opts.kind === "table" ? `Roll ${opts.what}` : opts.what || exprText(e);
  const expr = mode === "crit" ? exprText(e, e.count * 2) : exprText(e);
  box.innerHTML = `
    <p class="roller-what">${opts.label ? `<strong>${esc(opts.label)}</strong>` : ""}<span>${esc(what)}</span>
      ${what.replace(/\s+/g, "") !== expr.replace(/\s+/g, "") && opts.kind !== "table" ? `<small>${esc(expr)}</small>` : ""}
      ${mode ? `<small>${esc(MODE_TEXT[mode])}</small>` : ""}</p>
    <div class="roller-die"><span class="sigil roller-sigil" aria-hidden="true"></span></div>
    <div class="roller-out" aria-live="polite"></div>
    <div class="roller-actions"></div>
    <p class="roller-close">Tap to close</p>`;
  const sig = box.querySelector(".roller-sigil");
  const out = box.querySelector(".roller-out");
  const setNum = (n) => {
    const s = n.toLocaleString();
    sig.textContent = s;
    sig.style.setProperty("--len", Math.max(2, s.length));
  };
  landed = false;
  box.classList.add("is-rolling");
  clearInterval(timer);
  const finish = () => {
    clearInterval(timer);
    landed = true;
    box.classList.remove("is-rolling");
    sig.classList.remove("rolling");
    setNum(r.total);
    void sig.offsetWidth;
    sig.classList.add("landed");
    out.innerHTML = outcome(opts, e, r, mode);
    box.querySelector(".roller-actions").innerHTML = actions(opts, e, isD20);
    remember(opts, e, r, mode);
  };
  if (reduceMotion()) return finish();
  sig.classList.add("rolling");
  const t0 = performance.now();
  setNum(lo + Math.floor(Math.random() * (hi - lo + 1)));
  timer = setInterval(() => {
    if (performance.now() - t0 >= 1000) return finish();
    setNum(lo + Math.floor(Math.random() * (hi - lo + 1)));
  }, 65);
}

function outcome(opts, e, r, mode) {
  const lines = [];
  const detail = breakdown(e, r, mode);
  if (detail) lines.push(`<p class="roller-detail">${esc(detail)}</p>`);
  const nat = r.natural;
  const verdict = (t) => lines.push(`<p class="roller-verdict">${esc(t)}</p>`);
  const note = (t) => lines.push(`<p class="roller-note">${esc(t)}</p>`);
  switch (opts.kind) {
    case "hit":
      if (nat === 20) verdict("Natural 20: a critical hit");
      else if (nat === 1) verdict("Natural 1: a miss");
      note("Compare it with the target's AC.");
      break;
    case "save":
      if (nat === 20) verdict("Natural 20");
      else if (nat === 1) verdict("Natural 1");
      note(`Add the ${opts.ability ? opts.ability + " " : ""}saving throw modifier, which isn't known here.${opts.dc ? ` The save succeeds on a total of ${opts.dc} or more.` : ""}`);
      break;
    case "death":
      verdict(nat === 20 ? "Natural 20: you regain 1 hit point" : nat === 1 ? "Natural 1: two failures"
        : r.total >= 10 ? "A success" : "A failure");
      note("Three successes and you're stable; three failures and you die.");
      break;
    case "recharge": {
      const need = +opts.recharge;
      verdict(r.total >= need ? "Recharged" : "Not recharged yet");
      note(`It recharges on a ${need}${need < 6 ? "–6" : ""}.`);
      break;
    }
    case "table": {
      const t = document.querySelector(`table[data-roll-table="${CSS.escape(opts.table)}"]`);
      const tr = t && tableRow(t, r.total, e.sides);
      for (const old of t?.querySelectorAll("tr.rolled") || []) old.classList.remove("rolled");
      if (tr) {
        tr.classList.add("rolled");
        tr.scrollIntoView({ block: "center", behavior: reduceMotion() ? "auto" : "smooth" });
        const heads = [...t.rows[0].cells];
        const cells = [...tr.cells].slice(1);
        lines.push(`<div class="roller-row">${cells.map((c, i) =>
          `<p>${cells.length > 1 && heads[i + 1] ? `<strong>${esc(heads[i + 1].textContent.trim())}:</strong> ` : ""}${c.innerHTML}</p>`).join("")}</div>`);
      } else {
        note(`No row of the table covers ${r.total}.`);
      }
      break;
    }
    default:
      if (nat === 20) verdict("Natural 20");
      else if (nat === 1) verdict("Natural 1");
  }
  if (opts.note) note(opts.note);
  return lines.join("");
}

function actions(opts, e, isD20) {
  const b = (act, label) => `<button type="button" data-act="${act}">${label}</button>`;
  return [b("again", "Again"), isD20 ? b("adv", "Advantage") + b("dis", "Disadvantage") : "",
    opts.damage === "1" ? b("crit", "Critical") : ""].join("");
}

function remember(opts, e, r, mode) {
  const keep = { roll: opts.roll, what: opts.kind === "table" ? `d${e.sides}` : opts.what, label: opts.label,
    kind: opts.kind === "table" ? "" : opts.kind, dc: opts.dc, ability: opts.ability, recharge: opts.recharge,
    damage: opts.damage, note: opts.note };
  const entry = { at: Date.now(), total: r.total, detail: breakdown(e, r, mode), mode, opts: keep,
    title: [opts.label, opts.kind === "table" ? `Roll ${opts.what}` : opts.what || exprText(e)].filter(Boolean).join(": ") };
  settings.recentRolls = [entry, ...(settings.recentRolls || [])].slice(0, 20);
  saveSettings();
  const list = document.querySelector(".dice-recent");
  if (list) list.innerHTML = recentHtml();
}

// ---------- the Dice page ----------

const DICE = [4, 6, 8, 10, 12, 20, 100];

function recentHtml() {
  const rolls = settings.recentRolls || [];
  if (!rolls.length) return `<p class="group-help">Nothing rolled yet. Rolls from any page show up here too.</p>`;
  return `<ul class="list">${rolls.map((r, i) => `<li><button type="button" class="row row-plain dice-again" data-recent="${i}">
      <span class="row-main"><span class="row-name">${esc(r.title)}</span>
      <span class="row-meta"><span>${esc([r.mode ? MODE_TEXT[r.mode] : "", r.detail].filter(Boolean).join("; ") || "Tap to roll it again")}</span></span></span>
      <span class="dice-total">${esc(r.total.toLocaleString())}</span></button></li>`).join("")}</ul>
    <p class="dice-clear"><button class="btn" type="button" data-clear-rolls>Clear recent rolls</button></p>`;
}

export function diceView() {
  return `
    <header class="list-head"><div class="title-row"><h1>Dice</h1></div></header>
    <div class="page dice-page">
      <h2 class="group-title">Roll</h2>
      <div class="dice-count"><span>How many</span>
        <button class="btn" type="button" data-count="-1" aria-label="Fewer dice">−</button>
        <output class="dice-n" aria-live="polite">1</output>
        <button class="btn" type="button" data-count="1" aria-label="More dice">+</button></div>
      <div class="dice-grid">${DICE.map((s) => `<button type="button" class="dice-btn" data-sides="${s}">
        <span class="sigil" style="--c: var(--ink)" aria-hidden="true">${s}</span><span class="dice-label">d${s}</span></button>`).join("")}</div>
      <form class="dice-custom" autocomplete="off">
        <label class="field"><span>Any dice, such as 2d6 + 3, 4d6 × 10 or d20 − 1</span>
          <span class="dice-custom-row"><input type="text" inputmode="text" enterkeyhint="go" autocapitalize="off" spellcheck="false" placeholder="2d6 + 3" aria-label="Dice to roll">
          <button class="btn btn-primary" type="submit">Roll</button></span></label>
        <p class="note dice-error" hidden>That isn't a roll I can read. Try 2d6 + 3.</p>
      </form>
      <h2 class="group-title">Recent rolls</h2>
      <div class="dice-recent">${recentHtml()}</div>
    </div>`;
}

export function bindDice(root) {
  let n = 1;
  const out = root.querySelector(".dice-n");
  root.addEventListener("click", (e) => {
    const c = e.target.closest("[data-count]");
    if (c) { n = Math.min(20, Math.max(1, n + +c.dataset.count)); out.textContent = n; return; }
    const d = e.target.closest("[data-sides]");
    if (d) return openRoll({ roll: `${n}d${d.dataset.sides}`, what: `${n === 1 ? "" : n}d${d.dataset.sides}` }, null);
    const again = e.target.closest("[data-recent]");
    if (again) { const r = settings.recentRolls?.[+again.dataset.recent]; if (r) openRoll({ ...r.opts }, null); return; }
    if (e.target.closest("[data-clear-rolls]")) {
      settings.recentRolls = [];
      saveSettings();
      root.querySelector(".dice-recent").innerHTML = recentHtml();
    }
  });
  const form = root.querySelector(".dice-custom");
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const input = form.querySelector("input");
    const ex = parseExpr(input.value);
    form.querySelector(".dice-error").hidden = Boolean(ex);
    if (!ex) return;
    input.blur();
    openRoll({ roll: canon(ex.count, ex.sides, ex.mod, ex.mult), what: exprText(ex) }, null);
  });
}
