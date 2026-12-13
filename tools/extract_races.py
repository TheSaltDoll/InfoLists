"""Extract races and subraces (PHB, MPMM, ERLW including dragonmarks).

usage: python3 -I extract_races.py <source_root> <races.json>

A race is a "<Name> Traits" section of run-in traits ("Ability Score Increase. …").
Subraces are later sibling sections (PHB "Hill Dwarf") or child sections (ERLW shifters)
made of run-in traits, the PHB "Variant Human Traits" sidebar, and ERLW dragonmarks
("Halfling Subrace: Mark of Healing", "Variant Half-Orc or Human: Mark of Finding").
Subraces carry effective values (their parent's traits merged with their own) for filtering.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ddb import BOOKS, DAMAGE, clean_html, ddb_slug, load_article, page_path, slugify, text_of
from extract_equipment import flatten
from extract_classes import body, demote, tree

ABILITIES = ["Strength", "Dexterity", "Constitution", "Intelligence", "Wisdom", "Charisma"]
ABBR = {a: a[:3].lower() for a in ABILITIES}
SKILLS = ["Acrobatics", "Animal Handling", "Arcana", "Athletics", "Deception", "History", "Insight", "Intimidation",
          "Investigation", "Medicine", "Nature", "Perception", "Performance", "Persuasion", "Religion",
          "Sleight of Hand", "Stealth", "Survival"]
LANGS = ["Common", "Dwarvish", "Elvish", "Giant", "Gnomish", "Goblin", "Halfling", "Orc", "Abyssal", "Celestial",
         "Draconic", "Deep Speech", "Infernal", "Primordial", "Sylvan", "Undercommon", "Aquan", "Auran", "Quori", "Sphinx"]
STANDARD = {"ability score increase", "ability score increases", "age", "alignment", "size", "speed", "languages",
            "creature type", "life span", "subrace", "subraces", "darkvision", "superior darkvision"}


def trait_runins(ns):
    """[(name, text, node)] for paragraphs that open with a bold/italic lead ending in a period."""
    out = []
    for n in ns:
        for p in ([n] if n.name == "p" else n.find_all("p")):
            first = next((c for c in p.children if getattr(c, "name", None) or str(c).strip()), None)
            if getattr(first, "name", None) not in ("strong", "em", "b", "i", "span"):
                continue
            lead = text_of(first)
            if lead.endswith(".") and len(lead) < 60:
                out.append((lead.rstrip("."), text_of(p)[len(lead):].strip(), p))
    return out


def parse_traits(runs, source):
    t = {k.lower(): v for k, v, _ in runs}
    all_text = " ".join(v for _, v, _ in runs)
    low = all_text.lower()
    asi, flexible = {}, False
    a = t.get("ability score increase", "")
    for m in re.finditer(r"(Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma) score increases by (\d)", a):
        asi[ABBR[m.group(1)]] = int(m.group(2))
    if re.search(r"ability scores each increase by 1", a):
        asi = {v: 1 for v in ABBR.values()}
    if re.search(r"of your choice|different score|one score", a, re.I) or (not a and source == "MPMM"):
        flexible = True
    size_txt = t.get("size", "")
    size = [s for s in ("Small", "Medium") if re.search(rf"\b{s}\b", size_txt)]
    speed = {}
    m = re.search(r"walking speed is (\d+)", low)
    if m:
        speed["walk"] = int(m.group(1))
    for mode, word in (("fly", "flying"), ("swim", "swimming"), ("climb", "climbing")):
        mm = re.search(rf"{word} speed (?:of (\d+)|equal to your walking speed)", low)
        if mm:
            speed[mode] = int(mm.group(1)) if mm.group(1) else speed.get("walk")
    dv = None
    for k in ("superior darkvision", "darkvision"):
        if k in t:
            m = re.search(r"(\d+) feet", t[k])
            dv = int(m.group(1)) if m else 60
            break
    ctype = re.search(r"You are an? (\w+)", t.get("creature type", ""))
    resist = set()
    for m in re.finditer(r"resistance to ((?:(?:%s)(?:,\s*|\s+or\s+|,\s+or\s+|\s+and\s+|,\s+and\s+))*(?:%s)) damage"
                         % ("|".join(DAMAGE), "|".join(DAMAGE)), low):
        resist.update(re.findall("|".join(DAMAGE), m.group(1)))
    skills = {s for s in SKILLS if re.search(rf"proficien\w* (?:in|with) (?:the )?{s.lower()}\b", low)}
    if re.search(r"proficiency in (?:one|two) skills? of your choice|skill of your choice", low):
        skills.add("Choice")
    langs_txt = t.get("languages", "")
    return {
        "asi": asi, "asiFlexible": flexible, "asiText": a or ("Increase one score by 2 and a different one by 1, or three scores by 1 (Monsters of the Multiverse)" if source == "MPMM" else ""),
        "size": size or ["Medium"], "speed": speed, "darkvision": dv,
        "creatureType": ctype.group(1).lower() if ctype else "humanoid",
        "languagesText": langs_txt, "languages": [l for l in LANGS if re.search(rf"\b{l}\b", langs_txt)],
        "traits": [k for k, _, _ in runs if k.lower() not in STANDARD],
        "spells": sorted({ddb_slug(x.get("href"))[0] for _, _, p in runs for x in p.find_all("a", class_="spell-tooltip") if ddb_slug(x.get("href"))[0]}),
        "resist": sorted(resist), "skills": sorted(skills),
        "weaponTraining": bool(re.search(r"proficiency with (?:the )?[^.]*\b(?:axe|sword|bow|hammer|rapier|weapons)\b", low)),
        "armorTraining": bool(re.search(r"proficiency with (?:light|medium|heavy)[^.]*armor", low)),
    }


def merged(parent, own):
    """Effective subrace values: the parent's traits plus the subrace's own."""
    e = dict(own)
    if own.get("_replaceAsi") and (own["asi"] or own["asiFlexible"]):
        asi, flexible, text = dict(own["asi"]), own["asiFlexible"], own["asiText"]
    else:
        asi = dict(parent["asi"])
        for k, v in own["asi"].items():
            asi[k] = asi.get(k, 0) + v
        flexible = parent["asiFlexible"] or own["asiFlexible"]
        text = "; ".join(x for x in (parent["asiText"], own["asiText"]) if x)
    e["asi"], e["asiFlexible"], e["asiText"] = asi, flexible, text
    e["size"] = parent["size"] if not own.get("_sizeSet") else own["size"]
    sp = dict(parent["speed"])
    for k, v in own["speed"].items():
        sp[k] = max(v or 0, sp.get(k) or 0)
    e["speed"] = sp
    e["darkvision"] = max(parent["darkvision"] or 0, own["darkvision"] or 0) or None
    e["creatureType"] = parent["creatureType"]
    e["languagesText"], e["languages"] = parent["languagesText"], parent["languages"]
    for k in ("traits", "spells", "resist", "skills"):
        e[k] = list(dict.fromkeys(parent[k] + own[k]))
    e["weaponTraining"] = parent["weaponTraining"] or own["weaponTraining"]
    e["armorTraining"] = parent["armorTraining"] or own["armorTraining"]
    return e


def make(name, kind, source, runs, html, anchor, page):
    rec = {"name": name, "kind": kind, "source": source, "ref": {"page": page, "anchor": anchor}}
    rec.update(parse_traits(runs, source))
    rec["_sizeSet"] = any(k.lower() == "size" for k, _, _ in runs)
    rec["html"] = html
    return rec


def races_on_page(path, source):
    page = os.path.basename(path).split(" - ")[0]
    nodes = list(flatten(load_article(path)))
    secs = tree(nodes)
    out = []
    for s in secs:
        m = re.match(r"^(.+?) Traits$", s.title)
        if not m or s.title in ("Racial Traits",):
            continue
        name = m.group(1)
        child_subs = [c for c in s.children if trait_runins(body(nodes, c, own=True))]
        trait_nodes = body(nodes, s, own=True) if child_subs else body(nodes, s)
        trait_nodes = [n for n in trait_nodes if n.name != "aside"]       # sidebars (Variant Human) are handled apart
        runs = trait_runins(trait_nodes)
        if not runs:
            continue
        race = make(name, "race", source, runs, clean_html(trait_nodes), s.heading.get("id"), page)
        # lore: the enclosing section's other, non-trait sub-sections
        parent = s.parent
        lore_nodes = []
        siblings = parent.children if parent else []
        later = siblings[siblings.index(s) + 1:] if s in siblings else []
        sub_secs = [x for x in later if not re.search(r" Traits$", x.title) and (
                    any(k.lower() == "ability score increase" for k, _, _ in trait_runins(body(nodes, x, own=True)))
                    or (trait_runins(body(nodes, x, own=True)) and source == "PHB"))]
        if parent:
            lore_nodes = body(nodes, parent, own=True)
            for x in siblings:
                if x is s or x in sub_secs:
                    continue
                lore_nodes += [x.heading] + body(nodes, x)
        race["lore"] = clean_html(demote(lore_nodes, parent.level if parent else 2)) if lore_nodes else None
        out.append(race)
        for x in sub_secs + child_subs:
            sruns = trait_runins(body(nodes, x))
            sub = make(x.title, "subrace", source, sruns, clean_html(body(nodes, x)), x.heading.get("id"), page)
            sub["_parentName"] = name
            out.append(sub)
    # the PHB "Variant Human Traits" sidebar
    for aside in [n for n in nodes if n.name == "aside" and re.match(r"^variant (\w+) traits", text_of(n), re.I)]:
        base = re.match(r"^variant (\w+) traits", text_of(aside), re.I).group(1).capitalize()
        ps = aside.find_all("p")
        runs = trait_runins(ps[1:])
        sub = make(f"Variant {base}", "subrace", source, runs, clean_html(ps[1:]), aside.get("id"), page)
        sub["_parentName"] = base
        sub["_replaceAsi"] = True          # Variant Human's +1/+1 replaces the human's +1 to everything
        out.append(sub)
    return out


def dragonmarks(path):
    page = os.path.basename(path).split(" - ")[0]
    nodes = list(flatten(load_article(path)))
    out = []
    for s in tree(nodes):
        m = re.match(r"^(?:Variant (.+?)|(.+?) Subrace): (Mark of .+)$", s.title)
        if not m:
            continue
        parents = [p.strip() for p in re.split(r"\bor\b|,", m.group(1) or m.group(2)) if p.strip()]
        ns = body(nodes, s)
        sub = make(m.group(3), "subrace", "ERLW", trait_runins(ns), clean_html(ns), s.heading.get("id"), page)
        sub["_parentNames"] = parents
        sub["dragonmark"] = True
        sub["_replaceAsi"] = bool(m.group(1))   # "Variant Half-Elf: Mark of …" replaces the parent's increases
        out.append(sub)
    return out


def main():
    root, out_path = sys.argv[1], sys.argv[2]
    recs = []
    recs += races_on_page(page_path(root, "Players Handbook (2014)", "Races"), "PHB")
    for prefix in ("Fantastical Races -", "Fantastical Races (Continued)"):
        recs += races_on_page(page_path(root, "Mordenkainen Presents Monsters of the Multiverse", prefix), "MPMM")
    recs += races_on_page(page_path(root, "Eberron Rising From the Last War", "Character Creation - Eberron"), "ERLW")
    recs += dragonmarks(page_path(root, "Eberron Rising From the Last War", "Character Creation - Dragonmarks"))

    used = set()
    for r in recs:
        rid = slugify(r["name"])
        if rid in used:
            rid = f"{rid}-{r['source'].lower()}"
        used.add(rid)
        r["id"] = rid
    races = {r["name"].lower(): r for r in recs if r["kind"] == "race" and r["source"] == "PHB"}
    races.update({r["name"].lower(): r for r in recs if r["kind"] == "race" and r["name"].lower() not in races})
    for r in recs:
        if r["kind"] != "subrace":
            continue
        names = r.pop("_parentNames", None) or [r.pop("_parentName")]
        parents = [races[n.lower()] for n in names if n.lower() in races]
        r["parents"] = [p["id"] for p in parents]
        if parents:
            r.update(merged(parents[0], r))
    for r in recs:
        r.pop("_sizeSet", None)
        r.pop("_replaceAsi", None)
        r.pop("_parentName", None)
        if r["kind"] == "race":
            r["subraces"] = [s["id"] for s in recs if s["kind"] == "subrace" and r["id"] in s.get("parents", [])]
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(recs, fh, ensure_ascii=False, separators=(",", ":"))
    from collections import Counter
    print(f"races: {sum(r['kind'] == 'race' for r in recs)}  subraces: {sum(r['kind'] == 'subrace' for r in recs)}  "
          f"by source: {dict(Counter(r['source'] for r in recs))}")
    orphans = [r["name"] for r in recs if r["kind"] == "subrace" and not r["parents"]]
    if orphans:
        print("  subraces without a parent:", orphans)


if __name__ == "__main__":
    main()
