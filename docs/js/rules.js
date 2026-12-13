// Rules reference: the rules chapters cut into sections (list), and one section per page.
// Section text lives in a separate file that loads the first time a rules page opens.

import { data, bookEnabled, loadLazy } from "./store.js";
import { esc } from "./ui.js";

const opt = (v, label) => ({ v, label });

export function prepareRule(r) {
  r._name = r.name.toLowerCase();
  r._heads = r.heads.map((h) => h[1].toLowerCase());
  r._chapter = (r.chapterNum ? `Chapter ${r.chapterNum}: ` : "") + r.chapterTitle;
  return r;
}

const enabled = () => data.rules.filter((r) => bookEnabled(r.source));
const bookShort = { PHB: "Player's Handbook", DMG: "Dungeon Master's Guide", MM: "Monster Manual",
  XGE: "Xanathar's Guide", TCE: "Tasha's Cauldron", ERLW: "Eberron", MPMM: "Monsters of the Multiverse" };

/** Section and sub-heading matches for a search. Used by the list and by search everywhere. */
// Rules titles match at the start of a word, so "cover" finds Cover but not Discovery or Recovery.
let wordRe = { q: null, re: null };
// Longer words also match their other endings: "grapple" finds Grappling, "shoves" finds Shoving.
function startsWord(q) {
  if (wordRe.q !== q) {
    const stem = q.length >= 5 ? q.replace(/(ing|es|ed|e|s)$/, "") : q;
    wordRe = { q, re: new RegExp("(^|[^a-z0-9])" + stem.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")) };
  }
  return wordRe.re;
}

export function ruleMatches(r, q, deep) {
  const re = startsWord(q);
  if (re.test(r._name) || re.test(r.chapterTitle.toLowerCase())) return { hit: null };
  const i = r._heads.findIndex((h) => re.test(h));
  if (i >= 0) return { hit: r.heads[i] };
  const text = deep && data["rules-text"]?.[r.id];
  if (text && text.toLowerCase().replace(/<[^>]+>/g, " ").includes(q)) return { hit: null };
  return null;
}

let chapterOptions;

export const ruleList = {
  key: "rules", title: "Rules", noun: ["section", "sections"], placeholder: "Search rules", defaultSort: "book",
  records: enabled,
  search(r, q, deep) {
    if (deep && !data["rules-text"]) loadLazy("rules-text").catch(() => {});   // ready for the next keystroke
    const m = ruleMatches(r, q, deep);
    r._hit = m?.hit || null;                       // shown on the row: which heading matched
    return !!m;
  },
  filters: [
    { key: "who", label: "Mostly for", kind: "multi",
      options: [opt("players", "Players (Player's Handbook)"), opt("dm", "Dungeon Masters")],
      value: (r) => (r.source === "PHB" || r.chapter === "tce-character-options" ? "players" : "dm") },
    { key: "ch", label: "Chapter", kind: "multi",
      options: () => (chapterOptions ||= [...new Map(data.rules.map((r) => [r.chapter, `${r.chapterTitle} (${r.source})`]))].map(([v, l]) => opt(v, l))),
      value: (r) => r.chapter, chip: (o) => o.label },
  ],
  sorts: [
    { key: "book", label: "Book order", cmp: (a, b) => a.order - b.order, section: (r) => `${r._chapter}, ${bookShort[r.source] || r.source}` },
    { key: "name", label: "Name", cmp: (a, b) => a.name.localeCompare(b.name) },
  ],
  row: (r) => ruleRow(r, r._hit),
};

export function ruleRow(r, hit) {
  const href = hit ? `#/rules/${r.id}/${hit[0]}` : `#/rules/${r.id}`;
  const meta = r.intro ? "Chapter introduction" : r._chapter;
  return `<a class="row row-plain" href="${esc(href)}">
    <span class="row-main"><span class="row-name">${esc(hit ? hit[1] : r.name)}</span>
      <span class="row-meta"><span>${esc(hit ? `In ${r.name}, ${r.chapterTitle}` : meta)}</span></span></span>
    <span class="row-src">${esc(r.source)}</span></a>`;
}

function neighbours(r) {
  const list = enabled().sort((a, b) => a.order - b.order);
  const i = list.indexOf(r);
  return [list[i - 1], list[i + 1]];
}

export function ruleDetail(r) {
  const [prev, next] = neighbours(r);
  const top = r.heads.filter((h) => h[2] === 1);
  const subtitle = r.intro ? bookShort[r.source] || r.source : r._chapter;
  return `
    <article class="detail rule">
      <header class="detail-head"><div><h1>${esc(r.name)}</h1><p class="subtitle">${esc(subtitle)}</p></div></header>
      ${top.length > 1 ? `<nav class="contents" aria-label="On this page"><p class="contents-label">On this page</p>
        <div class="class-list">${top.map((h) => `<a class="chip" href="#/rules/${esc(r.id)}/${esc(h[0])}">${esc(h[1])}</a>`).join("")}</div></nav>` : ""}
      <div class="prose rules-text"><p class="muted">Opening the rules…</p></div>
      <nav class="pager">
        ${prev ? `<a class="prev" href="#/rules/${esc(prev.id)}"><small>Previous</small>${esc(prev.name)}</a>` : "<span></span>"}
        ${next ? `<a class="next" href="#/rules/${esc(next.id)}"><small>Next</small>${esc(next.name)}</a>` : "<span></span>"}
      </nav>
      <p class="source">${esc(data.bookName[r.source] || r.source)}${r.intro ? "" : `, ${esc(r._chapter)}`}</p>
    </article>`;
}

/** After the page is drawn: load the text, then scroll to the heading a link pointed at. */
export function fillRule(view, r, anchor, fixLinks) {
  const box = view.querySelector(".rules-text");
  loadLazy("rules-text").then((texts) => {
    if (!box.isConnected) return;
    box.innerHTML = texts[r.id] || "<p>This section has no text.</p>";
    for (const t of box.querySelectorAll("table")) {           // wide tables scroll sideways
      const wrap = document.createElement("div");
      wrap.className = "table-wrap";
      t.replaceWith(wrap);
      wrap.append(t);
    }
    fixLinks(view);
    if (!anchor) return;
    const el = box.querySelector(`[id="${CSS.escape(anchor)}"]`);
    if (!el) return;
    const bar = view.querySelector(".detail-bar")?.offsetHeight || 0;
    window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - bar - 8);
    el.classList.add("flash");
  }).catch(() => {
    if (box.isConnected) box.innerHTML = `<p>The rules text couldn't be loaded. Check your connection and try again.</p>`;
  });
}
