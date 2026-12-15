"""Extract classes and subclasses.

usage: python3 -I extract_classes.py <source_root> <classes.json>

Sources:
- PHB class pages (12 classes, their subclasses)
- TCE: the Artificer, plus each class page's optional class features and new subclasses
- (not ERLW: the artificer comes from Tasha's only)
- XGE chapter 1: subclasses (each a second-level heading with a level/feature table)
- DMG: villainous class options (Death Domain, Oathbreaker)

Feature levels come from, in order: a Tasha's-style metadata line ("3rd-level Order Domain
feature"), the class table's Features column or a subclass's level table, wording such as
"Starting at 6th level", and finally the previous feature's level.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ddb import BOOKS, clean_html, ddb_slug, heading_level, load_article, norm_name, page_path, slugify, text_of
from extract_equipment import flatten

CLASS_NAMES = ["Artificer", "Barbarian", "Bard", "Cleric", "Druid", "Fighter", "Monk", "Paladin", "Ranger",
               "Rogue", "Sorcerer", "Warlock", "Wizard"]
ABILITIES = ["Strength", "Dexterity", "Constitution", "Intelligence", "Wisdom", "Charisma"]
NOT_FEATURES = {"hit points", "proficiencies", "equipment", "starting equipment", "quick build"}
ORD = r"(\d+)(?:st|nd|rd|th)"


# ---------- heading tree over a flat node list ----------

class Sec:
    def __init__(self, idx, level, heading):
        self.idx, self.level, self.heading = idx, level, heading
        self.title = text_of(heading)
        self.children, self.parent = [], None
        self.end = self.own_end = None


def tree(nodes):
    secs = [Sec(i, heading_level(n), n) for i, n in enumerate(nodes) if heading_level(n)]
    for k, s in enumerate(secs):
        s.end = next((t.idx for t in secs[k + 1:] if t.level <= s.level), len(nodes))
        s.own_end = secs[k + 1].idx if k + 1 < len(secs) and secs[k + 1].idx < s.end else s.end
    stack = []
    for s in secs:
        while stack and stack[-1].level >= s.level:
            stack.pop()
        if stack:
            s.parent = stack[-1]
            stack[-1].children.append(s)
        stack.append(s)
    return secs


def body(nodes, s, own=False):
    return nodes[s.idx + 1:(s.own_end if own else s.end)]


def demote(ns, top):
    """Render headings inside a section as h4/h5, whatever their original level."""
    import copy
    out = []
    for n in ns:
        lv = heading_level(n)
        if lv:
            n = copy.copy(n)
            n.name = "h4" if lv <= top + 1 else "h5"
        out.append(n)
    return out


def html_of(nodes, s, own=False):
    return clean_html(demote(body(nodes, s, own), s.level))


# ---------- levels ----------

def meta_level(nodes, s):
    """Tasha's-style first line: '3rd-level Order Domain feature'."""
    first = next((n for n in body(nodes, s) if text_of(n)), None)
    if first is not None and first.name == "p":
        m = re.match(rf"^{ORD}-level\b.*\bfeature\b", text_of(first))
        if m:
            return int(m.group(1)), first
    return None, None


def prose_level(nodes, s):
    text = " ".join(text_of(n) for n in body(nodes, s, own=True)[:2])
    # "At 3rd, 5th, 7th, and 9th level" -> 3 (the first of a list)
    m = re.search(rf"\b{ORD}(?:,? (?:and |or )?\d+(?:st|nd|rd|th))*[- ]level\b", text)
    return int(m.group(1)) if m else None


def feature_key(name):
    n = re.sub(r"\s*\([^)]*\)", "", name.lower())
    n = re.sub(r"^channel divinity:\s*", "channel divinity: ", n)
    return n.replace("’", "'").strip()


def level_table(table):
    """{feature key: [levels]} plus (subclass feature levels) from a table with Level and Feature(s) columns."""
    rows = table.find_all("tr")
    li = fi = None
    out, sub_levels = {}, []
    for tr in rows:
        cells = tr.find_all(["th", "td"])
        texts = [text_of(c) for c in cells]
        if li is None or fi is None:
            # the header row has both a "Level" cell and a "Feature(s)" cell; skip group rows
            # such as "- Spell Slots per Spell Level -"
            lvl = [i for i, t in enumerate(texts) if re.fullmatch(r"(?:\w+ )?level", t.strip(), re.I)]
            fea = [i for i, t in enumerate(texts) if re.search(r"feature", t, re.I)]
            if lvl and fea:
                li, fi = lvl[0], fea[0]
            continue
        if fi is None or len(texts) <= max(li, fi):
            continue
        m = re.match(ORD, texts[li])
        if not m:
            continue
        lv = int(m.group(1))
        for part in re.split(r",\s*(?![^()]*\))", texts[fi]):
            part = part.strip()
            if not part or part in ("-", "—"):
                continue
            if re.search(r"\bfeature\b", part, re.I) and not re.search(r"ability score", part, re.I):
                sub_levels.append(lv)
            out.setdefault(feature_key(part), []).append(lv)
    return out, sorted(set(sub_levels))


def caster_type(table):
    hdr = " ".join(text_of(th) for th in table.find_all("th"))
    if re.search(r"slot level", hdr, re.I):
        return "pact"
    ords = [int(x) for x in re.findall(rf"\b{ORD}\b", hdr)]
    top = max(ords) if ords else 0
    return "full" if top >= 9 else "half" if top >= 5 else "none"


def spell_ids(nodes):
    return sorted({ddb_slug(a.get("href"))[0] for n in nodes for a in n.find_all("a", class_="spell-tooltip")
                   if ddb_slug(a.get("href"))[0]})


def subclass_spell_tables(ns):
    """Tables of bonus spells (domain, oath, circle, patron, specialist spells)."""
    out = []
    for n in ns:
        for t in ([n] if n.name == "table" else n.find_all("table")):
            hdr = " ".join(text_of(th) for th in t.find_all("th")).lower()
            if "spell" in hdr and t.find("a", class_="spell-tooltip"):
                out.append(t)
    return out


# ---------- feature lists ----------

def features_from(nodes, secs, levels=None, default=None, inherit=True):
    """inherit: a feature with no level clue takes the previous feature's level (class features);
    otherwise it stays None for the caller to fill (subclass features take the subclass level)."""
    out, last = [], default
    for s in secs:
        if feature_key(s.title) in NOT_FEATURES:
            continue
        lv, meta_p = meta_level(nodes, s)
        if lv is None and levels:
            lv = (levels.get(feature_key(s.title)) or [None])[0]
        if lv is None:
            lv = prose_level(nodes, s)
        if lv is None and inherit:
            lv = last
        last = lv if lv is not None else last
        ns = [n for n in body(nodes, s) if n is not meta_p]
        rec = {"name": s.title, "level": lv, "html": clean_html(demote(ns, s.level))}
        if levels and len(levels.get(feature_key(s.title), [])) > 1:
            rec["levels"] = levels[feature_key(s.title)]
        out.append(rec)
    return out


def spell_groups(tables):
    """Alternative spell lists inside one subclass, where the player picks one: Circle of the Land's
    eight land tables (one captioned table each), and The Genie's shared column plus one column per
    kind of patron. Returns [{key, name, spells}] or None when the subclass has a single list."""
    caps = [t.find("caption") for t in tables]
    if len(tables) > 1 and all(caps):
        return [{"key": slugify(text_of(c)), "name": text_of(c), "spells": spell_ids([t])} for t, c in zip(tables, caps)]
    if len(tables) != 1:
        return None
    t = tables[0]
    heads = [text_of(th) for th in t.find_all("th")]
    cols = [i for i, h in enumerate(heads) if i > 0 and "spell" in h.lower()]
    if len(cols) < 3:
        return None
    shared, alts = cols[0], cols[1:]
    cells = [tr.find_all("td") for tr in t.find_all("tr")]
    col_ids = lambda i: {ddb_slug(a.get("href"))[0] for row in cells if len(row) > i
                         for a in row[i].find_all("a", class_="spell-tooltip") if ddb_slug(a.get("href"))[0]}
    base = col_ids(shared)
    out = []
    for i in alts:
        name = re.sub(r"\s*spells?$", "", heads[i], flags=re.I).strip()
        out.append({"key": slugify(name), "name": name, "spells": sorted(base | col_ids(i))})
    return out


def parse_subclass(nodes, s, cls_name, source, sub_levels, feat_secs=None, table_levels=None, display_name=None):
    feat_secs = feat_secs if feat_secs is not None else [c for c in s.children]
    first_level = None
    feats = features_from(nodes, feat_secs, table_levels, None, inherit=False)
    # features without any level clue take the next subclass feature level from the class table
    known = [f["level"] for f in feats if f["level"]]
    first_level = min(known) if known else (sub_levels[0] if sub_levels else None)
    for f in feats:
        if f["level"] is None:
            f["level"] = first_level
    intro_end = feat_secs[0].idx if feat_secs else s.end
    intro = [n for n in nodes[s.idx + 1:intro_end] if n.name != "table" or not n.find("a", class_="spell-tooltip")]
    whole = body(nodes, s)
    tables = subclass_spell_tables(whole)
    name = display_name or s.title
    rec = {
        "name": name, "kind": "subclass", "className": cls_name, "source": source,
        "ref": {"anchor": s.heading.get("id")}, "level": first_level,
        "intro": clean_html(intro), "features": feats,
        "spellTable": clean_html(tables[:1]) if len(tables) == 1 else (clean_html(tables) if tables else None),
        "spells": spell_ids(tables),
        "casterType": "third" if any(f["name"] == "Spellcasting" for f in feats) else None,
    }
    groups = spell_groups(tables)
    if groups:
        rec["spellGroups"] = groups
    return rec


# ---------- class pages ----------

def run_ins(ns):
    out = {}
    for n in ns:
        for p in ([n] if n.name == "p" else n.find_all("p")):
            m = re.match(r"^([A-Z][A-Za-z ]+):\s*(.*)$", text_of(p))
            if m:
                out.setdefault(m.group(1).lower(), m.group(2).strip())
    return out


def parse_class_page(path, cls_name, source):
    nodes = list(flatten(load_article(path)))
    secs = tree(nodes)
    h2 = [s for s in secs if s.level == 2]
    all_tables = [t for n in nodes for t in ([n] if n.name == "table" else n.find_all("table"))]   # some sit in wrappers
    table = next((t for t in all_tables if re.search(r"\blevel\b", text_of(t.find("tr") or t), re.I)
                  and re.search(r"features", " ".join(text_of(th) for th in t.find_all("th")), re.I)), None)
    levels, sub_levels = level_table(table) if table is not None else ({}, [])
    cf = next((s for s in h2 if s.title == "Class Features"), None)
    basics_secs = [s for s in secs if feature_key(s.title) in NOT_FEATURES and s.level == 3]
    basics = {}
    for s in basics_secs:
        basics.update(run_ins(body(nodes, s)))
    hit = re.search(r"d(\d+)", basics.get("hit dice", ""))
    saves = [a for a in ABILITIES if a in basics.get("saving throws", "")]
    skills_txt = basics.get("skills", "")
    m = re.search(r"choose (\w+)", skills_txt, re.I)
    words = {"two": 2, "three": 3, "four": 4, "any": None}
    feat_secs = [c for c in (cf.children if cf else []) if feature_key(c.title) not in NOT_FEATURES]
    feats = features_from(nodes, feat_secs, levels, 1)
    ability = None
    for s in secs:
        if re.match(r"^spellcasting ability$", s.title, re.I):
            mm = re.search(r"(Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma) is your spellcasting ability", text_of(s.heading.find_next("p")))
            ability = mm.group(1) if mm else None
            break
    # subclass group: an h2 after Class Features whose h3 children contain feature sub-headings
    after = h2[h2.index(cf) + 1:] if cf in h2 else []
    group = next((s for s in after if s.children and sum(1 for c in s.children if c.children) >= max(1, len(s.children) // 2)), None)
    extras = [s for s in after if s is not group and not re.match(r"^Optional Class Features?$", s.title)]
    lore_secs = [s for s in h2[:h2.index(cf)] if not re.match(r"^Creating", s.title)] if cf in h2 else []
    subclass_feature = next((f for f in feats if group and norm_name(group.title).rstrip("s") in norm_name(f["name"])), None)
    rec = {
        "name": cls_name, "kind": "class", "className": cls_name, "source": source,
        "ref": {"page": os.path.basename(path).split(" - ")[0]},
        "hitDie": int(hit.group(1)) if hit else None,
        "saves": saves,
        "armor": basics.get("armor", ""), "weapons": basics.get("weapons", ""), "tools": basics.get("tools", ""),
        "skills": skills_txt, "skillCount": words.get(m.group(1).lower(), None) if m else None,
        "armorTags": sorted({t for t in ("light", "medium", "heavy") if re.search(rf"\b{t}\b", basics.get("armor", ""), re.I)}
                            | ({"shields"} if re.search(r"shield", basics.get("armor", ""), re.I) else set())
                            | ({"light", "medium", "heavy"} if re.search(r"all armor", basics.get("armor", ""), re.I) else set())),
        "casterType": caster_type(table) if table is not None else "none",
        "spellAbility": ability,
        "tableHtml": clean_html([table]) if table is not None else None,
        "basicsHtml": clean_html([x for s in basics_secs for x in [s.heading] + body(nodes, s)]),
        "features": feats,
        "subclassTitle": subclass_feature["name"] if subclass_feature else (group.title.rstrip("s") if group else None),
        "subclassLevel": subclass_feature["level"] if subclass_feature else None,
        "extras": [{"title": s.title, "source": source, "html": html_of(nodes, s)} for s in extras],
        "lore": clean_html([x for s in lore_secs for x in [s.heading] + body(nodes, s)]) if lore_secs else None,
        "optional": [],
    }
    subs = [parse_subclass(nodes, s, cls_name, source, sub_levels) for s in (group.children if group else [])]
    return rec, subs, sub_levels, nodes, secs


def parse_tce_class_additions(path, cls_name, sub_levels):
    nodes = list(flatten(load_article(path)))
    secs = tree(nodes)
    h2 = [s for s in secs if s.level == 2]
    opt = next((s for s in h2 if re.match(r"^Optional Class Features?$", s.title)), None)
    optional = features_from(nodes, opt.children, None, 1) if opt else []
    for f in optional:
        f["source"] = "TCE"
    group = next((s for s in h2 if s is not opt and s.children and any(c.children for c in s.children)), None)
    subs = [parse_subclass(nodes, s, cls_name, "TCE", sub_levels) for s in (group.children if group else [])]
    extras = [{"title": s.title, "source": "TCE", "html": html_of(nodes, s)} for s in h2 if s not in (opt, group)]
    return optional, subs, extras


def parse_xge(path, sub_levels_by_class):
    nodes = list(flatten(load_article(path)))
    secs = tree(nodes)
    cls, subs, extras = None, [], {}
    for s in [s for s in secs if s.level == 2]:
        if s.title in CLASS_NAMES:
            cls = s.title
            continue
        if cls == "Warlock" and s.title == "Eldritch Invocations":     # Xanathar's adds 14 invocations
            extras.setdefault(cls, []).append({"title": s.title, "source": "XGE", "html": html_of(nodes, s)})
            continue
        ns = body(nodes, s)
        lvl_table = next((n for n in ns if n.name == "table" and re.search(r"level", text_of(n.find("tr") or n), re.I)
                          and re.search(r"feature", " ".join(text_of(th) for th in n.find_all("th")), re.I)), None)
        if not cls or lvl_table is None:
            continue
        levels, _ = level_table(lvl_table)
        feat_secs = [c for c in s.children if not c.title.endswith(" Features")]
        # the "<Subclass> Features" heading holds the table; real features are its siblings
        subs.append(parse_subclass(nodes, s, cls, "XGE", sub_levels_by_class.get(cls, []), feat_secs, levels))
    return subs, extras


def parse_dmg(path, sub_levels_by_class):
    nodes = list(flatten(load_article(path)))
    secs = tree(nodes)
    out = []
    for s in secs:
        m = re.match(r"^(\w+): (.+)$", s.title)
        if s.level == 3 and m and m.group(1) in CLASS_NAMES:
            out.append(parse_subclass(nodes, s, m.group(1), "DMG", sub_levels_by_class.get(m.group(1), []),
                                      display_name=m.group(2)))
    return out


def multiclass_minimums(root):
    art = load_article(page_path(root, "Players Handbook (2014)", "Customization Options"))
    out = {}
    for t in art.find_all("table"):
        hdr = [text_of(th) for th in t.find_all("th")]
        if hdr[:2] == ["Class", "Ability Score Minimum"]:
            for tr in t.find_all("tr")[1:]:
                c = [text_of(x) for x in tr.find_all("td")]
                if len(c) == 2:
                    out[c[0]] = c[1]
    return out


def main():
    root, out = sys.argv[1], sys.argv[2]
    classes, subclasses, sub_levels_by_class = [], [], {}
    for name in CLASS_NAMES:
        if name == "Artificer":
            continue
        rec, subs, sub_levels, _, _ = parse_class_page(page_path(root, "Players Handbook (2014)", name + " -"), name, "PHB")
        sub_levels_by_class[name] = sub_levels
        classes.append(rec)
        subclasses += subs
    # The artificer comes from Tasha's only; Eberron's earlier version of the class (and its
    # three specialists, which Tasha's reprints) isn't used.
    for path, src in [(page_path(root, "Tashas Cauldron of Everything", "Artificer"), "TCE")]:
        rec, subs, sub_levels, _, _ = parse_class_page(path, "Artificer", src)
        sub_levels_by_class.setdefault("Artificer", sub_levels)
        classes.append(rec)
        subclasses += subs
    by_name = {c["name"]: c for c in classes if c["source"] == "PHB"}
    for name in CLASS_NAMES:
        if name == "Artificer":
            continue
        try:
            path = page_path(root, "Tashas Cauldron of Everything", name + " -")
        except FileNotFoundError:
            continue
        optional, subs, extras = parse_tce_class_additions(path, name, sub_levels_by_class[name])
        by_name[name]["optional"] = optional
        by_name[name]["extras"] += extras
        subclasses += subs
    xge_subs, xge_extras = parse_xge(page_path(root, "Xanathars Guide to Everything", "Character Options_ Subclasses"), sub_levels_by_class)
    subclasses += xge_subs
    for name, extras in xge_extras.items():
        by_name[name]["extras"] += extras
    subclasses += parse_dmg(page_path(root, "Dungeon Masters Guide (2014)", "Creating Nonplayer Characters"), sub_levels_by_class)

    mins = multiclass_minimums(root)
    used = set()
    for c in classes:
        c["id"] = slugify(c["name"]) + ("" if c["source"] in ("PHB", "TCE") else "-" + c["source"].lower())
        c["multiclass"] = mins.get(c["name"]) or ("Intelligence 13" if c["name"] == "Artificer" else None)
        used.add(c["id"])
    class_id = {c["name"]: c["id"] for c in classes if c["source"] in ("PHB", "TCE")}
    for s in subclasses:
        sid = slugify(s["name"])
        if sid in used:
            sid = f"{sid}-{s['source'].lower()}"
        used.add(sid)
        s["id"] = sid
        # the Eberron artificer's specialists belong to that class
        s["classId"] = "artificer-erlw" if s["className"] == "Artificer" and s["source"] == "ERLW" else class_id.get(s["className"])
    for c in classes:
        c["subclasses"] = [s["id"] for s in subclasses if s["classId"] == c["id"]]
    recs = classes + subclasses
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(recs, fh, ensure_ascii=False, separators=(",", ":"))
    from collections import Counter
    print(f"classes: {len(classes)}  subclasses: {len(subclasses)}  by source: {dict(Counter(s['source'] for s in subclasses))}")
    missing = [f"{s['name']}: {f['name']}" for s in recs for f in s["features"] if f["level"] is None]
    if missing:
        print("  features without a level:", missing[:20])


if __name__ == "__main__":
    main()
