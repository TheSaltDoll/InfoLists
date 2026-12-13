"""Extract feats (PHB, XGE racial feats, TCE, and ERLW's Revenant Blade and Aberrant Dragonmark).

usage: python3 -I extract_feats.py <source_root> <feats.json>
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ddb import clean_html, ddb_slug, load_article, page_path, slugify, text_of
from extract_equipment import flatten
from extract_classes import body, tree

ABILITIES = ["Strength", "Dexterity", "Constitution", "Intelligence", "Wisdom", "Charisma"]
RACES = ["Dragonborn", "Dwarf", "Elf", "Gnome", "Half-elf", "Half-orc", "Halfling", "Human", "Tiefling", "Drow"]
EFFECTS = [
    ("Spells", r"\blearn (?:the |one |two )?\w*[^.]{0,40}spell|\bcast (?:the |it |this )?[^.]{0,30}spell|spell attack|spellcasting ability"),
    ("Weapons and attacks", r"weapon attack|attack roll|melee attack|ranged attack|wielding"),
    ("Armor and AC", r"\barmor\b|armor class|\bac\b"),
    ("Skills, tools and languages", r"proficiency (?:in|with)|expertise|language"),
    ("Movement", r"\bspeed\b|difficult terrain|\bdash\b|teleport"),
    ("Hit points and healing", r"hit point maximum|regain[s]? [^.]{0,30}hit points|temporary hit points"),
    ("Initiative and awareness", r"initiative|surprised|passive (?:wisdom|perception|investigation)"),
    ("Reactions", r"\breaction\b"),
]


def feat_record(name, ns, source, anchor, page):
    first = next((n for n in ns if text_of(n)), None)
    prereq = None
    if first is not None and re.match(r"^Prerequisites?:", text_of(first)):
        prereq = re.sub(r"^Prerequisites?:\s*", "", text_of(first))
        ns = [n for n in ns if n is not first]
    text = " ".join(text_of(n) for n in ns)
    low = text.lower()
    tags = []
    if prereq:
        if any(re.search(rf"(?<![\w-]){r}\b", prereq, re.I) for r in RACES):
            tags.append("race")
        if any(a in prereq for a in ABILITIES):
            tags.append("ability score")
        if re.search(r"spell|pact magic", prereq, re.I):
            tags.append("spellcasting")
        if re.search(r"proficien", prereq, re.I):
            tags.append("proficiency")
        if not tags:
            tags.append("other")
    else:
        tags.append("none")
    asi = []
    m = re.search(r"increase your ((?:(?:strength|dexterity|constitution|intelligence|wisdom|charisma)(?:,\s*|\s+or\s+|,\s+or\s+))*"
                  r"(?:strength|dexterity|constitution|intelligence|wisdom|charisma)) score by (\d)", low)
    if m:
        asi = [a for a in ABILITIES if a.lower() in m.group(1)]
    if re.search(r"increase one ability score of your choice by 1|ability score of your choice|increase the chosen ability score", low):
        asi.append("Any")
    return {
        "name": name, "source": source, "ref": {"page": page, "anchor": anchor},
        "prerequisite": prereq, "prereqTags": tags,
        "races": [r for r in RACES if prereq and re.search(rf"(?<![\w-]){r}\b", prereq, re.I)],   # "half-elf" isn't "elf"
        "asi": asi,
        "spells": sorted({ddb_slug(a.get("href"))[0] for n in ns for a in n.find_all("a", class_="spell-tooltip") if ddb_slug(a.get("href"))[0]}),
        "effects": [t for t, pat in EFFECTS if re.search(pat, low)],
        "html": clean_html(ns),
    }


def feats_under(path, source, parent_title=None, level=None):
    page = os.path.basename(path).split(" - ")[0]
    nodes = list(flatten(load_article(path)))
    secs = tree(nodes)
    if parent_title:
        parent = next(s for s in secs if s.title == parent_title)
        feat_secs = parent.children
    else:
        feat_secs = [s for s in secs if s.level == level]
    return [feat_record(s.title, body(nodes, s), source, s.heading.get("id"), page) for s in feat_secs]


def erlw_feats(root):
    out = []
    for prefix in ("Character Creation - Eberron", "Character Creation - Dragonmarks"):
        path = page_path(root, "Eberron Rising From the Last War", prefix)
        page = os.path.basename(path).split(" - ")[0]
        nodes = list(flatten(load_article(path)))
        for s in tree(nodes):
            m = re.match(r"^(?:Feat: )?(.+)$", s.title)
            ns = body(nodes, s)
            first = next((n for n in ns if text_of(n)), None)
            is_feat = s.title.startswith("Feat: ") or (s.title == "Aberrant Dragonmark" and first is not None
                                                     and text_of(first).startswith("Prerequisite"))
            if is_feat:
                out.append(feat_record(m.group(1), ns, "ERLW", s.heading.get("id"), page))
    return out


def main():
    root, out_path = sys.argv[1], sys.argv[2]
    feats = []
    feats += feats_under(page_path(root, "Players Handbook (2014)", "Customization Options"), "PHB", "Feats")
    feats += feats_under(page_path(root, "Xanathars Guide to Everything", "Character Options_ Racial Feats"), "XGE", "Racial Feat Descriptions")
    feats += feats_under(page_path(root, "Tashas Cauldron of Everything", "Feats"), "TCE", level=2)
    feats += erlw_feats(root)
    used = set()
    for f in feats:
        fid = slugify(f["name"])
        if fid in used:
            fid = f"{fid}-{f['source'].lower()}"
        used.add(fid)
        f["id"] = fid
    feats.sort(key=lambda f: f["name"])
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(feats, fh, ensure_ascii=False, separators=(",", ":"))
    from collections import Counter
    print(f"feats: {len(feats)}  by source: {dict(Counter(f['source'] for f in feats))}")


if __name__ == "__main__":
    main()
