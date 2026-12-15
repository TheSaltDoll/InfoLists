// Small DOM and formatting helpers shared by every view.

const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ESC[c]);

export function frag(html) {
  const t = document.createElement("template");
  t.innerHTML = html.trim();
  return t.content;
}

export const ordinal = (n) => {
  const s = ["th", "st", "nd", "rd"], v = n % 100;
  return n + (s[(v - 20) % 10] || s[v] || s[0]);
};

export const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);

export function sigil(text, school, extra = "") {
  return `<span class="sigil ${extra}" style="--c: var(--${esc(school)})" aria-hidden="true">${esc(text)}</span>`;
}

export function plural(n, [one, many]) {
  return `${n.toLocaleString()} ${n === 1 ? one : many}`;
}

/** Put every table that isn't already in a sideways-scrolling box into one, so a wide table
 *  scrolls on its own instead of making the whole page wider than the screen. */
export function wrapTables(root) {
  for (const t of root.querySelectorAll("table")) {
    if (t.parentElement.closest(".table-wrap, .table-scroll")) continue;
    const wrap = document.createElement("div");
    wrap.className = "table-wrap";
    t.replaceWith(wrap);
    wrap.append(t);
  }
}

/** Strip tags for search indexing. */
export function plain(html) {
  return String(html || "").replace(/<[^>]+>/g, " ").replace(/&[a-z#0-9]+;/gi, " ").replace(/\s+/g, " ");
}
