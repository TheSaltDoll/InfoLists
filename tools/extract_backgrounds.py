"""Extract backgrounds (PHB chapter 4, ERLW House Agent).

usage: python3 -I extract_backgrounds.py <source_root> <backgrounds.json>

A background is a section whose run-in lines include "Skill Proficiencies:". Its
"Feature: …" sub-section, "Suggested Characteristics" tables, other d-tables and
"Variant …" sub-sections are kept separately for the detail page.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ddb import clean_html, load_article, page_path, slugify, text_of
from extract_equipment import flatten
from extract_classes import body, demote, tree

SKILLS = ["Acrobatics", "Animal Handling", "Arcana", "Athletics", "Deception", "History", "Insight", "Intimidation",
          "Investigation", "Medicine", "Nature", "Perception", "Performance", "Persuasion", "Religion",
          "Sleight of Hand", "Stealth", "Survival"]


def colon_runins(ns):
    out = {}
    for n in ns:
        for p in ([n] if n.name == "p" else n.find_all("p")):
            m = re.match(r"^([A-Z][A-Za-z ]+):\s*(.*)$", text_of(p))
            if m and len(m.group(1)) < 30:
                out.setdefault(m.group(1).lower(), m.group(2).strip())
    return out


def backgrounds_on_page(path, source):
    page = os.path.basename(path).split(" - ")[0]
    nodes = list(flatten(load_article(path)))
    out = []
    for s in tree(nodes):
        own = body(nodes, s, own=True)
        info = colon_runins(own)
        if "skill proficiencies" not in info:
            continue
        skills_txt = info.get("skill proficiencies", "")
        feature = next((c for c in s.children if c.title.startswith("Feature:")), None)
        chars = next((c for c in s.children if c.title.startswith("Suggested Characteristics")), None)
        variants = [c for c in s.children if re.match(r"^Variant\b", c.title)]
        others = [c for c in s.children if c not in (feature, chars) and c not in variants]
        intro = [n for n in own if not re.match(r"^[A-Z][A-Za-z ]+:", text_of(n))]
        out.append({
            "name": s.title, "source": source, "ref": {"page": page, "anchor": s.heading.get("id")},
            "skills": [k for k in SKILLS if re.search(rf"\b{k}\b", skills_txt)],
            "skillsText": skills_txt,
            "toolsText": info.get("tool proficiencies") or info.get("tool proficiency"),
            "languagesText": info.get("languages") or info.get("language"),
            "equipmentText": info.get("equipment"),
            "tools": bool(info.get("tool proficiencies") or info.get("tool proficiency")),
            "languages": bool(info.get("languages") or info.get("language")),
            "intro": clean_html(intro),
            "feature": {"name": feature.title.replace("Feature: ", ""), "html": clean_html(body(nodes, feature))} if feature else None,
            "characteristics": clean_html(body(nodes, chars)) if chars else None,
            "extras": [{"title": c.title, "html": clean_html(demote(body(nodes, c), c.level))} for c in others],
            "variants": [{"name": re.sub(r"^Variant [^:]+:\s*", "", c.title), "title": c.title,
                          "html": clean_html(demote(body(nodes, c), c.level))} for c in variants],
        })
    return out


def main():
    root, out_path = sys.argv[1], sys.argv[2]
    recs = backgrounds_on_page(page_path(root, "Players Handbook (2014)", "Personality and Background"), "PHB")
    recs += backgrounds_on_page(page_path(root, "Eberron Rising From the Last War", "Character Creation - Dragonmarks"), "ERLW")
    used = set()
    for r in recs:
        rid = slugify(r["name"])
        if rid in used:
            rid = f"{rid}-{r['source'].lower()}"
        used.add(rid)
        r["id"] = rid
    recs.sort(key=lambda r: r["name"])
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(recs, fh, ensure_ascii=False, separators=(",", ":"))
    print(f"backgrounds: {len(recs)}  variants: {sum(len(r['variants']) for r in recs)}")


if __name__ == "__main__":
    main()
