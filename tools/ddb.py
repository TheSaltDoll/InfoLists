"""Shared helpers for parsing saved D&D Beyond source-book pages."""
import glob
import html
import os
import re
import urllib.parse
import unicodedata

from bs4 import BeautifulSoup, NavigableString, Tag

BOOKS = {
    "Players Handbook (2014)": ("PHB", "Player's Handbook (2014)"),
    "Dungeon Masters Guide (2014)": ("DMG", "Dungeon Master's Guide (2014)"),
    "Monster Manual (2014)": ("MM", "Monster Manual (2014)"),
    "Xanathars Guide to Everything": ("XGE", "Xanathar's Guide to Everything"),
    "Tashas Cauldron of Everything": ("TCE", "Tasha's Cauldron of Everything"),
    "Mordenkainen Presents Monsters of the Multiverse": ("MPMM", "Mordenkainen Presents: Monsters of the Multiverse"),
    "Eberron Rising From the Last War": ("ERLW", "Eberron: Rising from the Last War"),
}

# Books kept in this repo rather than in the saved D&D Beyond pages: hand transcriptions written in
# D&D Beyond's markup, one folder per book under tools/books, pages named like the saved ones ("Equipment - Zeitgeist.html").
LOCAL_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "books")
BOOKS["Zeitgeist"] = ("ZG", "Zeitgeist")
# An entry from these books whose name another book already uses for the same kind of entry
# gets the book's label after its name: "Pistol (Zeitgeist)" beside the DMG's Pistol.
CLASH_LABEL = {"ZG": "Zeitgeist"}


def book_pages(root):
    """Every page to scan: the saved books under root, then the books kept in tools/books."""
    return (sorted(glob.glob(os.path.join(root, "*", "*.html")))
            + sorted(glob.glob(os.path.join(LOCAL_ROOT, "*", "*.html"))))


def clash_name(name, source, taken):
    """name, or "name (Label)" when name is in taken (normalised names of other books' entries)."""
    label = CLASH_LABEL.get(source)
    return f"{name} ({label})" if label and norm_name(name) in taken else name

ROUTE_FOR_TOOLTIP = {
    "spell-tooltip": "spells",
    "monster-tooltip": "monsters",
    "magic-item-tooltip": "items",
    "condition-tooltip": "conditions",
    "skill-tooltip": "rules",
    "action-tooltip": "rules",
    "sense-tooltip": "rules",
    "item-tooltip": "equipment",
    "equipment-tooltip": "equipment",
    "vehicles-tooltip": "equipment",
    "weapon-property-tooltip": "rules",
    "weapon-properties-tooltip": "rules",
    "rule-tooltip": "rules",
}

# Links whose target is a rules section (D&D Beyond glossary tooltips), e.g. /rules/96-tooltip "advantage".
GLOSSARY_TOOLTIPS = {"rule-tooltip", "skill-tooltip", "sense-tooltip", "action-tooltip",
                     "weapon-property-tooltip", "weapon-properties-tooltip"}

# Set by extract_rules.py: keep element ids (link anchors) and rules sidebars.
RULES_MODE = False


def placeholder(**kw):
    """A link whose target is only known once every data file exists (rules sections,
    names without D&D Beyond ids, chapter references). tools/link.py resolves it after the
    extractors run, or turns it back into plain text."""
    return "#/@?" + urllib.parse.urlencode({k: v for k, v in kw.items() if v})

KEEP_TAGS = {"p", "em", "strong", "i", "b", "br", "table", "thead", "tbody", "tr", "th", "td",
             "ul", "ol", "li", "a", "span", "div", "h4", "h5", "h6", "caption", "blockquote"}
KEEP_CLASS_PREFIXES = ("Stat-Block-Styles_", "stat-block")


def page_path(root, book_dir, page_prefix):
    hits = sorted(glob.glob(os.path.join(root, glob.escape(book_dir), glob.escape(page_prefix) + "*.html")))
    if not hits:
        raise FileNotFoundError(f"{book_dir}/{page_prefix}*")
    return hits[0]


def load_article(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        soup = BeautifulSoup(fh.read(), "lxml")
    art = soup.select_one(".p-article-content")
    for junk in art.select("figure, .ddb-lightbox-outer, img, #comp-next-nav, script, style"):
        junk.decompose()
    for a in art.select('a[aria-hidden="true"]'):
        a.decompose()
    return art


def norm_name(s):
    s = unicodedata.normalize("NFKD", s).replace("’", "'").replace("‘", "'")
    s = re.sub(r"[*]", "", s)
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def slugify(s):
    s = norm_name(s).replace("'", "")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def ddb_slug(href):
    """'/spells/1989-acid-splash' -> ('acid-splash', 1989)"""
    m = re.search(r"/(?:spells|monsters|magic-items|equipment)/(\d+)-([a-z0-9-]+)", href or "")
    return (m.group(2), int(m.group(1))) if m else (None, None)


BLOCK_TAGS = {"p", "div", "li", "td", "th", "tr", "br", "h1", "h2", "h3", "h4", "h5", "h6",
              "table", "ul", "ol", "blockquote", "aside"}


def _raw_text(el):
    if isinstance(el, NavigableString):
        return str(el)
    inner = "".join(_raw_text(c) for c in el.children)
    return f" {inner} " if el.name in BLOCK_TAGS else inner


def text_of(el):
    """Visible text; inline spans joined without spaces, block elements separated."""
    t = _raw_text(el) if isinstance(el, Tag) else str(el)
    t = t.replace("’", "'").replace("‘", "'").replace("−", "-")
    t = t.replace("–", "-").replace("—", "-").replace("\xa0", " ")
    return re.sub(r"\s+", " ", t).strip()


SPAN_STYLE = [  # D&D Beyond InDesign-export span classes -> semantic tags
    ("Inline-Subhead", ("strong", "em")),
    ("Bold-Italic", ("strong", "em")),
    ("Bold", ("strong",)),
    ("Italic", ("em",)),
]


def rewrite_link(a):
    cls = a.get("class") or []
    route = next((ROUTE_FOR_TOOLTIP[c] for c in cls if c in ROUTE_FOR_TOOLTIP), None)
    href = a.get("href", "") or ""
    if href.startswith("#/"):              # an in-app link written by hand (tools/books); adds no tags
        return href
    if route in ("spells", "monsters", "items", "equipment"):
        slug, _ = ddb_slug(href)
        if not slug:                       # "/vehicles/galley" has no numeric id
            m = re.search(r"/vehicles/([a-z0-9-]+)", href)
            slug = m.group(1) if m else None
        if slug:
            return f"#/{route}/{slug}"
        return placeholder(k="name", s=route, t=text_of(a))      # e.g. "cyclopes", saved without its address
    if route == "conditions":
        m = re.search(r"#(\w+?)Condition", href)
        if m:
            return f"#/conditions/{slugify(m.group(1))}"
        return f"#/conditions/{slugify(text_of(a))}"
    glossary = next((c for c in cls if c in GLOSSARY_TOOLTIPS), None)
    if glossary:
        m = re.search(r"/([a-z-]+)/(\d+)", a.get("data-tooltip-href") or href)
        return placeholder(k="g", g=f"{m.group(1)}/{m.group(2)}" if m else None, t=text_of(a))
    if "sourcebook" in cls:                # a book title
        return None
    m = re.search(r"/(?:sources|compendium/rules)/(?:dnd/)?([^/#?]+)/([^#?]*)(?:#(\w+))?", href)
    if m:
        return placeholder(k="src", p=f"{m.group(1).lower()}/{m.group(2).strip('/').lower()}", a=m.group(3), t=text_of(a))
    if not href and text_of(a):            # cross-reference saved without its address: resolve by its text
        return placeholder(k="t", t=text_of(a))
    return None


def clean_html(nodes):
    """Sanitise a list of sibling nodes into compact app-ready HTML."""
    out = []
    for node in nodes:
        if isinstance(node, NavigableString):
            if node.strip():
                out.append(html.escape(str(node)))
            continue
        out.append(_clean(node))
    s = "".join(out)
    s = re.sub(r"\s*\n\s*", " ", s)
    s = re.sub(r"<(span|div)>\s*</\1>", "", s)
    for _ in range(3):  # merge fragments split across spans: <strong>Ra</strong><strong>nge:</strong>
        s = re.sub(r"</(strong|em)><\1>", "", s)
        s = re.sub(r"</em></strong><strong><em>", "", s)
    return s.strip()


SHORT_CLASSES = {
    "stat-block-background": "sb", "stat-block-finder": None,
    "stat-block-ability-scores": "sb-abil", "stat-block-ability-scores-stat": "sb-abil-stat",
    "stat-block-ability-scores-heading": "sb-abil-h", "stat-block-ability-scores-data": "sb-abil-d",
    "stat-block-ability-scores-score": "sb-abil-score", "stat-block-ability-scores-modifier": "sb-abil-mod",
}


def short_class(c):
    """Compact class names for stat blocks: Stat-Block-Styles_Stat-Block-Body -> sb-body."""
    if c in SHORT_CLASSES:
        return SHORT_CLASSES[c]
    m = re.match(r"Stat-Block-Styles_Stat-Block-(.+)$", c)
    return "sb-" + m.group(1).lower() if m else c


def _clean(el):
    if isinstance(el, NavigableString):
        return html.escape(str(el))
    if el.name == "aside" and RULES_MODE:
        return f"<aside>{''.join(_clean(c) for c in el.children)}</aside>"
    if el.name not in KEEP_TAGS:
        return "".join(_clean(c) for c in el.children)
    if el.name == "a":
        target = rewrite_link(el)
        inner = "".join(_clean(c) for c in el.children)
        return f'<a href="{target}">{inner}</a>' if target else inner
    attrs = f' id="{html.escape(el["id"])}"' if RULES_MODE and el.get("id") else ""
    for span in ("colspan", "rowspan"):            # grouped table headers ("Encounter Difficulty" over four columns)
        if el.name in ("th", "td") and str(el.get(span) or "1").strip() not in ("", "1"):
            attrs += f' {span}="{html.escape(str(el[span]).strip())}"'
    cls = [short_class(c) for c in (el.get("class") or []) if c.startswith(KEEP_CLASS_PREFIXES)]
    cls = [c for c in cls if c]
    if cls:
        attrs += f' class="{" ".join(cls)}"'
    if el.name == "span" and not attrs:
        inner = "".join(_clean(c) for c in el.children)
        names = " ".join(el.get("class") or [])
        for key, tags in SPAN_STYLE:
            if key in names:
                for t in reversed(tags):
                    inner = f"<{t}>{inner}</{t}>"
                break
        return inner
    if el.name == "br":
        return "<br>"
    inner = "".join(_clean(c) for c in el.children)
    return f"<{el.name}{attrs}>{inner}</{el.name}>"


def heading_level(el):
    return int(el.name[1]) if isinstance(el, Tag) and re.fullmatch(r"h[1-6]", el.name or "") else None


# ---------- shared rules-text detection (spells, monsters, items) ----------

DAMAGE = ["acid", "bludgeoning", "cold", "fire", "force", "lightning", "necrotic",
          "piercing", "poison", "psychic", "radiant", "slashing", "thunder"]
ABILITIES = ["Strength", "Dexterity", "Constitution", "Intelligence", "Wisdom", "Charisma"]
CONDITIONS = ["blinded", "charmed", "deafened", "exhaustion", "frightened", "grappled",
              "incapacitated", "invisible", "paralyzed", "petrified", "poisoned", "prone",
              "restrained", "stunned", "unconscious"]


def damage_types(low, nodes=()):
    """Damage types named in lower-cased rules text: "x, y, or z damage", a choice of
    types ("choose acid, cold, or fire" + "chosen type"), and d-table "Damage Type" columns."""
    dmg = set()
    dt = "|".join(DAMAGE)
    defensive = re.compile(r"(resistan\w*|immun\w*|vulnerab\w*) (?:to|against) (?:all |the )?$")
    for m in re.finditer(rf"((?:(?:{dt})(?:,\s*|\s+or\s+|,\s+or\s+|\s+and\s+|,\s+and\s+))*(?:{dt}))\s+damage", low):
        if defensive.search(low[max(0, m.start() - 30):m.start()]):
            continue      # "resistance to fire damage" names a defence, not damage dealt
        dmg.update(re.findall(dt, m.group(1)))
    chosen_type = re.search(r"(chosen|that) (damage )?type|type you chose|of the type|damage type", low)
    for m in re.finditer(rf"\b((?:(?:{dt}),\s*)+(?:or|and)\s+(?:{dt}))\b", low):
        if defensive.search(low[max(0, m.start() - 30):m.start()]):
            continue
        if chosen_type or re.search(r"damage|type", low[m.end():m.end() + 60]):
            dmg.update(re.findall(dt, m.group(1)))
    for n in nodes:
        for tbl in (n.find_all("table") if n.name != "table" else [n]):
            hdr = " ".join(text_of(th) for th in tbl.find_all("th")).lower()
            if "damage" in hdr:
                dmg.update(re.findall(dt, text_of(tbl).lower()))
    return sorted(dmg)


NEGATIVE_CUES = re.compile(
    r"\b(immune|immunity|immunities|can't be|cannot be|isn't|aren't|neither|nor|ends?|ending|"
    r"remove[sd]?|reduce[sd]?|cure[sd]?|suppress(?:ed|es)?|neutraliz\w*|unaffected|afflict\w*|"
    r"advantage on (?:any )?(?:new )?saving throws?|protect\w*|ward(?:ed|s)? against|"
    r"the condition can be|no longer|escape\w*|reaction to stand up|benefit from being|no benefit|see invisible|"
    r"can't become|cannot become|becomes visible|ha(?:s|ve) no effect)\b")


def sentences(nodes):
    """Sentence-ish chunks: every block element separately, split at sentence ends."""
    blocks = []
    for n in nodes:
        inner = n.find_all(["p", "li", "td"]) if n.name not in ("p", "li", "td") else []
        for b in (inner or [n]):
            blocks.append(text_of(b).lower())
    out = []
    for b in blocks:
        out.extend(re.split(r"(?<=[.!?])\s+", b))
    return out


def conditions_caused(nodes):
    """Conditions the spell (or its summoned creature) can impose. A mention only
    counts when its sentence isn't about ending, preventing or being immune to it."""
    found = set()
    linked = {text_of(a).lower() for n in nodes for a in n.find_all("a", class_="condition-tooltip")}
    candidates = {("invisible" if c == "invisibility" else c) for c in linked} & set(CONDITIONS)
    sents = sentences(nodes)
    for c in candidates:
        for s in sents:
            # "...or become frightened of you until the spell ends": how long it lasts, not an ending
            s = re.sub(r"\buntil [^,.;]{0,50}?\bends\b|\bfor the duration\b", " ", s)
            if re.search(rf"\b{c}\b", s) and not NEGATIVE_CUES.search(s):
                found.add(c)
                break
    return sorted(found)
