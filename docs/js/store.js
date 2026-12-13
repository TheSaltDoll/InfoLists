// Data loading and persisted settings.

const SETTINGS_KEY = "dndref.settings.v1";

const DEFAULTS = {
  books: null,          // null = every book enabled; otherwise array of enabled codes
  theme: "auto",        // auto | dark | light
  size: "m",            // s | m | l | xl
  searchText: false,    // search descriptions as well as names
  lastQuery: {},        // per-list query string, restored when you tap a tab
  bookmarks: [],        // "section/id", newest first
  savedLists: [],       // { id, name, section, qs }: saved searches, a list's filters and sort under a name (marks.js)
  myLists: [],          // { id, name, keys: ["section/id", …] }: the reader's own lists, newest first (mylists.js)
  rolls: true,          // dice, saving throws, attack bonuses and roll tables can be tapped to roll (dice.js)
  recentRolls: [],      // the last 20 rolls, newest first (dice.js)
};

function readSettings() {
  try {
    return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}") };
  } catch {
    return { ...DEFAULTS };
  }
}

export const settings = readSettings();

export function saveSettings() {
  try {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
  } catch {
    /* private mode or storage full: settings last for this session only */
  }
}

export const data = {
  manifest: null,
  books: [],              // [{code, name}]
  bookName: {},           // code -> name
  spells: [],
  conditions: [],
  byId: { spells: new Map(), conditions: new Map() },
};

export function bookEnabled(code) {
  return !settings.books || settings.books.includes(code);
}

export function setBookEnabled(code, on) {
  const all = data.books.map((b) => b.code);
  let cur = settings.books ? [...settings.books] : [...all];
  cur = on ? [...new Set([...cur, code])] : cur.filter((c) => c !== code);
  settings.books = cur.length === all.length ? null : cur;
  saveSettings();
}

async function getJSON(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: ${res.status}`);
  return res.json();
}

const lazyLoads = {};

/** Load a file the manifest marks as lazy (e.g. monster lore) the first time it's needed. */
export function loadLazy(key) {
  if (data[key]) return Promise.resolve(data[key]);
  const file = data.manifest?.lazy?.[key];
  if (!file) return Promise.reject(new Error(`No data file for ${key}`));
  lazyLoads[key] ||= getJSON(`data/${file}`).then((d) => (data[key] = d)).catch((e) => { delete lazyLoads[key]; throw e; });
  return lazyLoads[key];
}

export async function loadData(prepare) {
  const manifest = await getJSON("data/manifest.json");
  data.manifest = manifest;
  data.books = manifest.books;
  for (const b of manifest.books) data.bookName[b.code] = b.name;
  const entries = await Promise.all(
    Object.entries(manifest.files).map(async ([key, file]) => [key, await getJSON(`data/${file}`)])
  );
  for (const [key, list] of entries) {
    if (!Array.isArray(list)) { data[key] = list; continue; }      // lookup tables, e.g. weapon properties
    data[key] = prepare[key] ? list.map(prepare[key]) : list;
    const map = new Map(data[key].map((r) => [r.id, r]));
    for (const r of data[key]) for (const a of r.aliases || []) if (!map.has(a)) map.set(a, r);
    data.byId[key] = map;
  }
}

/** Find a record by id; falls back to the nearest parent id ("vampire-warrior" -> "vampire"). */
export function lookup(section, id) {
  const map = data.byId[section];
  if (!map || !id) return null;
  if (map.has(id)) return map.get(id);
  const parts = id.split("-");
  while (parts.length > 1) {
    parts.pop();
    if (map.has(parts.join("-"))) return map.get(parts.join("-"));
  }
  return null;
}
