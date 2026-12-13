"""Rules chapters -> rules.json (an index of sections, loaded at start) and
rules-text.json (section text, loaded the first time a rules page opens).

usage: python3 -I tools/extract_rules.py <source_root> <rules.json> <rules-text.json>

Each chapter is cut at its second-level headings: one record per section, plus one for
the chapter's opening text. A record keeps every heading below it (with D&D Beyond's
anchor ids) so links such as "#/rules/phb-making-an-attack/OpportunityAttacks" can open
the right section and scroll to the right place. Sections that only repeat entries the app
already has (each background, feat or magic item) are replaced by a link to that entry.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ddb
from ddb import BOOKS, clean_html, heading_level, load_article, norm_name, page_path, slugify, text_of
from extract_equipment import flatten

PHB, DMG, MM = "Players Handbook (2014)", "Dungeon Masters Guide (2014)", "Monster Manual (2014)"
XGE, TCE, ERLW = "Xanathars Guide to Everything", "Tashas Cauldron of Everything", "Eberron Rising From the Last War"

# (book folder, page file prefix, options). "collapse": sub-sections named after entries in
# these data files become a link to the entry instead of a copy of its text.
CHAPTERS = [
    (PHB, "Introduction", {}),
    (PHB, "Step-By-Step Characters", {}),
    (PHB, "Personality and Background", {"collapse": ["backgrounds"]}),
    (PHB, "Equipment", {}),
    (PHB, "Customization Options", {"collapse": ["feats"]}),
    (PHB, "Using Ability Scores", {}),
    (PHB, "Adventuring", {}),
    (PHB, "Combat", {}),
    (PHB, "Spellcasting", {}),
    (DMG, "Creating Adventures", {}),
    (DMG, "Adventure Environments", {}),
    (DMG, "Between Adventures", {}),
    (DMG, "Treasure", {}),
    (DMG, "Sentient Magic Items", {"collapse": ["items"]}),
    (DMG, "Other Rewards", {}),
    (DMG, "Running the Game", {}),
    (DMG, "Dungeon Master#U2019s Workshop", {}),
    (MM, "Introduction", {}),
    (XGE, "Dungeon Master's Tools", {}),
    (XGE, "Random Encounters", {}),
    (XGE, "Traps Revisited", {}),
    (XGE, "Downtime Revisited", {}),
    (XGE, "Awarding Magic Items", {}),
    (XGE, "Magic Item Tables", {}),
    (TCE, "Using This Book", {}),
    (TCE, "Character Options", {}),
    (TCE, "Group Patrons", {}),
    (TCE, "Dungeon Master#U2019s Tools", {}),
    (ERLW, "Character Creation - Group Patrons", {}),
    (ERLW, "Treasures", {"collapse": ["items"]}),
]

# Chapters of these books that aren't rules chapters but have a list in the app,
# so "see chapter 11" can still go somewhere. Used by tools/link.py.
OTHER_CHAPTERS = {
    "PHB": {"2": "#/races", "3": "#/classes", "11": "#/spells", "A": "#/conditions", "D": "#/monsters"},
    "DMG": {"B": "#/monsters"},
    "XGE": {"1": "#/classes", "3": "#/spells"},
    "TCE": {"1": "#/classes", "3": "#/spells"},
    "ERLW": {"1": "#/races", "6": "#/monsters"},
}


def chapter_meta(book_dir, path, h1):
    """('Combat', '9', 'combat'): display title, chapter number or appendix letter, D&D Beyond page slug."""
    title = text_of(h1) if h1 is not None else ""
    m = re.match(r"(?:Chapter|Appendix) (\w+):\s*(.+)", title)
    num, name = (m.group(1), m.group(2)) if m else (None, title)
    page = os.path.basename(path).split(" - ")[0].replace("#U2019", "'")
    parts = os.path.basename(path).split(" - ")
    if book_dir == ERLW and not parts[1].startswith("Eberron"):   # "Character Creation - Group Patrons"
        page = parts[1]
    return name.strip(), num, slugify(page)


def entry_names(out_dir, kinds):
    """{name: data file} for the entries a chapter's sub-sections may repeat."""
    names = {}
    for kind in kinds:
        path = os.path.join(out_dir, f"{kind}.json")
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as fh:
            for r in json.load(fh):
                if kind == "items":
                    for x in r.get("aliases", []):
                        names.setdefault(norm_name(x.replace("-", " ")), kind)
                names.setdefault(norm_name(r["name"]), kind)
    return names


def section_html(nodes, top):
    """HTML for a record: its headings shifted so the record's own level becomes the page title."""
    out = []
    for n in nodes:
        lv = heading_level(n)
        if lv:
            tag = f"h{min(6, max(2, lv - top + 1))}"
            hid = f' id="{n["id"]}"' if n.get("id") else ""
            out.append(f"<{tag}{hid}>{clean_html(list(n.children))}</{tag}>")
        else:
            out.append(clean_html([n]))
    return "".join(x for x in out if x)


def collapse(nodes, names, kind_label):
    """Replace sub-sections titled like an existing entry with a one-line link to it."""
    out, i = [], 0
    while i < len(nodes):
        n = nodes[i]
        lv = heading_level(n)
        if lv and norm_name(text_of(n)) in names:
            j = i + 1
            while j < len(nodes) and not (heading_level(nodes[j]) and heading_level(nodes[j]) <= lv):
                j += 1
            out.append(("link", (text_of(n), names[norm_name(text_of(n))])))
            i = j
            continue
        out.append(n)
        i += 1
    # consecutive links become one list
    merged, run = [], []
    for x in out + [None]:
        if isinstance(x, tuple):
            run.append(x[1])
            continue
        if run:
            merged.append(("links", run))
            run = []
        if x is not None:
            merged.append(x)
    return merged


def render(nodes, top):
    parts = []
    for x in nodes:
        if isinstance(x, tuple):
            links = "".join(f'<li><a href="{ddb.placeholder(k="name", s=kind, t=t)}">{t}</a></li>' for t, kind in x[1])
            parts.append(f'<ul class="entry-links">{links}</ul>')
        else:
            parts.append(section_html([x], top))
    return "".join(parts)


def main():
    src, out_index, out_text = sys.argv[1:4]
    out_dir = os.path.dirname(os.path.abspath(out_index))
    ddb.RULES_MODE = True
    index, texts, used = [], {}, set()
    for order_ch, (book_dir, prefix, opts) in enumerate(CHAPTERS):
        code = BOOKS[book_dir][0]
        path = page_path(src, book_dir, prefix)
        art = load_article(path)
        nodes = list(flatten(art))
        h1 = next((n for n in nodes if heading_level(n) == 1), None)
        title, num, page = chapter_meta(book_dir, path, h1)
        names = entry_names(out_dir, opts.get("collapse", []))
        chapter_id = f"{code.lower()}-{page}"
        # cut at the chapter's section level: h2 normally; the next level down if there are no h2s
        levels = sorted({heading_level(n) for n in nodes if heading_level(n) and heading_level(n) > 1})
        cut = levels[0] if levels else None
        groups, cur = [], {"title": title, "heading": None, "nodes": []}
        for n in nodes:
            if n is h1:
                continue
            if heading_level(n) == cut:
                groups.append(cur)
                cur = {"title": text_of(n), "heading": n, "nodes": []}
            else:
                cur["nodes"].append(n)
        groups.append(cur)
        for k, g in enumerate(groups):
            body = [n for n in g["nodes"] if text_of(n) or n.name == "table"]
            if g["heading"] is None and not body:
                continue                                  # chapter with no opening text
            base = chapter_id if g["heading"] is None else f"{code.lower()}-{slugify(g['title'])}"
            rid, n2 = base, 2
            while rid in used:
                rid, n2 = f"{base}-{n2}", n2 + 1
            used.add(rid)
            top = cut if g["heading"] is not None else (cut or 2) - 1
            heads = []
            anchors = [g["heading"]["id"]] if g["heading"] is not None and g["heading"].get("id") else []
            content = collapse(body, names, opts.get("collapse")) if names else body
            for n in (x for x in content if not isinstance(x, tuple)):      # collapsed entries keep no headings
                for el in ([n] if n.get("id") else []) + n.find_all(id=True):
                    anchors.append(el["id"])
                lv = heading_level(n)
                if lv and n.get("id") and "quick-menu-exclude" not in (n.get("class") or []) and text_of(n):
                    heads.append([n["id"], text_of(n), lv - top])
            index.append({
                "id": rid, "name": g["title"] if g["heading"] is not None else (f"{title}" if len(groups) > 1 else title),
                "source": code, "chapter": chapter_id, "chapterTitle": title, "chapterNum": num,
                "page": f"{code.lower()}/{page}", "intro": g["heading"] is None,
                "order": order_ch * 1000 + k, "heads": heads, "anchors": anchors,
            })
            texts[rid] = render(content, top)
    with open(out_index, "w", encoding="utf-8") as fh:
        json.dump(index, fh, ensure_ascii=False, separators=(",", ":"))
    with open(out_text, "w", encoding="utf-8") as fh:
        json.dump(texts, fh, ensure_ascii=False, separators=(",", ":"))
    chapters = {}
    for r in index:
        chapters.setdefault((r["source"], r["chapterTitle"]), 0)
        chapters[(r["source"], r["chapterTitle"])] += 1
    print(f"rules: {len(chapters)} chapters, {len(index)} sections, "
          f"{sum(len(r['heads']) for r in index)} sub-headings, text {sum(len(t) for t in texts.values()) // 1024} KB")


if __name__ == "__main__":
    main()
