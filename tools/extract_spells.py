"""Extract every spell (PHB, XGE, TCE) into structured JSON with derived filter fields.

usage: python3 -I extract_spells.py <source_root> <out.json>
"""
import json
import os
import re
import sys
from collections import defaultdict

from bs4 import Tag

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import upcast
from ddb import (ABILITIES, BOOKS, CONDITIONS, DAMAGE, clean_html, conditions_caused, ddb_slug,
                 damage_types, heading_level, load_article, norm_name, page_path, text_of)

ROOT, OUT = sys.argv[1], sys.argv[2]

SPELL_PAGES = [
    ("Players Handbook (2014)", "Spell Descriptions"),
    ("Xanathars Guide to Everything", "Spells -"),
    ("Tashas Cauldron of Everything", "Magical Miscellany"),
]

SCHOOLS = ["abjuration", "conjuration", "divination", "enchantment", "evocation",
           "illusion", "necromancy", "transmutation"]
CLASSES = ["Artificer", "Bard", "Cleric", "Druid", "Paladin", "Ranger", "Sorcerer",
           "Warlock", "Wizard"]

META_RE = re.compile(r"^(?:(\d)(?:st|nd|rd|th)[- ]level (\w+)|(\w+) cantrip)(?:\s*\((ritual)\))?", re.I)
FIELD_RE = re.compile(r"^(Casting Time|Range|Components|Duration)\s*:\s*(.*)$", re.I)


def _take(el, lvl, body):
    """Add `el` to a spell's body. A layout wrapper (the PHB's two-column boxes) can hold the end of
    one spell and the start of the next: then only its parts before the next heading count.
    Returns True once the next heading (level `lvl` or higher) is reached."""
    sl = heading_level(el)
    if sl is not None and sl <= lvl:
        return True
    if el.name == "aside":                   # general sidebars, not part of the spell
        return False
    if not any(heading_level(x) <= lvl for x in el.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])):
        body.append(el)
        return False
    for child in el.children:
        if isinstance(child, Tag) and _take(child, lvl, body):
            return True
    return True


def iter_spell_sections(art):
    heads = [h for h in art.find_all(["h2", "h3", "h4", "h5"])
             if h.find("a", class_="spell-tooltip")]
    for h in heads:
        lvl = heading_level(h)
        body = []
        for sib in h.find_next_siblings():
            if _take(sib, lvl, body):
                break
        yield h, body


def parse_spell(h, body, book_dir, page_file):
    a = h.find("a", class_="spell-tooltip")
    slug, ddb_id = ddb_slug(a["href"])
    rec = {"id": slug, "ddbId": ddb_id, "name": text_of(a),
           "source": BOOKS[book_dir][0],
           "ref": {"page": page_file, "anchor": h.get("id")}}
    fields, desc_nodes, higher_nodes, meta = {}, [], [], None
    for el in body:
        t = text_of(el)
        if meta is None and el.name == "p" and META_RE.match(t):
            meta = META_RE.match(t)
            continue
        m = FIELD_RE.match(t) if el.name == "p" else None
        if m and m.group(1).lower() not in fields:
            fields[m.group(1).lower()] = m.group(2).strip()
            continue
        if re.match(r"^At Higher Levels\.", t):
            # sometimes the paragraph sits in a wrapper that also holds the next spell: take the paragraph only
            higher_nodes += [el] if el.name == "p" else [p for p in el.find_all("p") if re.match(r"^At Higher Levels\.", text_of(p))][:1]
            continue
        desc_nodes.append(el)
    if meta is None:
        rec["_error"] = "no level/school line"
        return rec
    if meta.group(1):
        rec["level"], rec["school"] = int(meta.group(1)), meta.group(2).lower()
    else:
        rec["level"], rec["school"] = 0, meta.group(3).lower()
    rec["ritual"] = bool(meta.group(4))
    rec["castingTime"] = fields.get("casting time", "")
    rec["range"] = fields.get("range", "")
    rec["components"] = fields.get("components", "")
    rec["duration"] = fields.get("duration", "")
    rec["html"] = clean_html(desc_nodes)
    rec["higherLevels"] = clean_html(higher_nodes) if higher_nodes else None
    rec["_desc_nodes"] = desc_nodes + higher_nodes   # temporary, for tag derivation
    return rec


# ---------- derived fields ----------

SHAPES = ["cylinder", "cone", "cube", "line", "sphere", "square", "radius"]   # priority order


def find_area(s):
    found = {}
    for m in re.finditer(r"(\d+)-foot-radius,?\s+(?:\d+-foot-(?:high|tall)\s+)?(sphere|cylinder)", s):
        found.setdefault(m.group(2), int(m.group(1)))
    for m in re.finditer(r"(\d+)-foot(?:-|\s)(radius|cone|cube|line|sphere|cylinder|square)", s):
        found.setdefault(m.group(2), int(m.group(1)))
    for m in re.finditer(r"\bline\b[^.]{0,40}?(\d+) feet long", s):
        found.setdefault("line", int(m.group(1)))
    for m in re.finditer(r"(\d+) feet on a side", s):
        found.setdefault("cube", int(m.group(1)))
    if "cylinder" in found and "radius" in found:     # "10-foot-radius, 40-foot-high cylinder"
        found["cylinder"] = found["radius"]
    for shape in SHAPES:
        if shape in found:
            return {"shape": shape, "size": found[shape]}
    return None


def derive(rec):
    nodes = rec.pop("_desc_nodes")
    text = " ".join(text_of(n) for n in nodes)
    if rec["castingTime"].lower().startswith("1 reaction"):
        text = rec["castingTime"] + " " + text      # trigger text can name damage types
    low = text.lower()

    # casting time
    ct = rec["castingTime"].lower()
    m = re.match(r"(\d+)\s+(bonus action|action|reaction|minute|hour)", ct)
    rec["castingTimeUnit"] = m.group(2) if m else "special"
    rec["castingTimeValue"] = int(m.group(1)) if m else None
    rec["reactionTrigger"] = (re.sub(r"^1 reaction,?\s*", "", rec["castingTime"]).strip() or None) \
        if rec["castingTimeUnit"] == "reaction" else None
    if rec["castingTimeUnit"] == "reaction":
        rec["castingTime"] = "1 reaction"

    # range + area
    rg = rec["range"].lower()
    area_src = rg
    if rg.startswith("self"):
        rec["rangeType"] = "self"
    elif rg.startswith("touch"):
        rec["rangeType"] = "touch"
    elif "sight" in rg:
        rec["rangeType"] = "sight"
    elif "unlimited" in rg:
        rec["rangeType"] = "unlimited"
    elif re.match(r"[\d,]+\s+(feet|foot|mile|miles)", rg):
        rec["rangeType"] = "ranged"
    else:
        rec["rangeType"] = "special"
    m = re.match(r"([\d,]+)\s+(feet|foot|miles?)", rg)
    rec["rangeFeet"] = None
    if m:
        n = int(m.group(1).replace(",", ""))
        rec["rangeFeet"] = n * 5280 if m.group(2).startswith("mile") else n
    rec["area"] = find_area(area_src) or find_area(low)
    if rec["area"] is None and re.search(r"(create|conjure|raise|form)s? an? .{0,40}\bwall\b", low):
        rec["area"] = {"shape": "wall", "size": None}

    # components
    comp = rec["components"]
    letters = re.sub(r"\(.*\)", "", comp)
    rec["v"] = bool(re.search(r"\bV\b", letters))
    rec["s"] = bool(re.search(r"\bS\b", letters))
    rec["m"] = bool(re.search(r"\bM\b", letters))
    mm = re.search(r"\((.*)\)", comp)
    rec["material"] = mm.group(1) if mm else None
    cost = re.search(r"([\d,]+)\s*gp", rec["material"] or "")
    rec["materialCostGp"] = int(cost.group(1).replace(",", "")) if cost else None
    rec["materialConsumed"] = bool(re.search(r"consume", (rec["material"] or "").lower()))
    rec["components"] = re.sub(r"\s*\(.*\)", "", comp).strip()

    # duration
    du = rec["duration"]
    rec["concentration"] = du.lower().startswith("concentration")
    d = re.sub(r"^concentration,\s*", "", du, flags=re.I).lower()
    if d.startswith("instantaneous"):
        rec["durationUnit"] = "instantaneous"
    elif "until dispelled" in d:
        rec["durationUnit"] = "until dispelled"
    elif "special" in d:
        rec["durationUnit"] = "special"
    else:
        m = re.search(r"(round|minute|hour|day)", d)
        rec["durationUnit"] = m.group(1) if m else "special"
    m = re.search(r"(\d+)\s+(round|minute|hour|day)", d)
    rec["durationMinutes"] = None
    if m:
        mult = {"round": 0.1, "minute": 1, "hour": 60, "day": 1440}[m.group(2)]
        rec["durationMinutes"] = int(m.group(1)) * mult

    rec["damageTypes"] = damage_types(low, nodes)
    rec["dealsDamage"] = bool(rec["damageTypes"]) or bool(re.search(r"\d+d\d+\s+damage", low))

    rec["saves"], rec["aidSaves"] = save_kinds(text)
    atk = set()
    if re.search(r"melee spell attack", low):
        atk.add("melee")
    if re.search(r"ranged spell attack", low):
        atk.add("ranged")
    if re.search(r"(melee|ranged) weapon attack|attack with (a|the|that) weapon|weapon attack", low):
        atk.add("weapon")
    rec["attackType"] = sorted(atk)

    rec["conditions"] = conditions_caused(nodes)
    rec["healing"] = bool(re.search(r"regains?\s+(?:a number of\s+)?(?:hit points|\d+d\d+|\d+ hit points|hit points equal)", low)) \
        or bool(re.search(r"regains? .{0,30}hit points", low))
    rec["upcast"] = rec["higherLevels"] is not None
    rec["cantripScaling"] = rec["level"] == 0 and bool(re.search(r"(5th|11th|17th) level", low))
    return rec


# ---------- class spell lists ----------

def names_in(nodes):
    out = []
    for n in nodes:
        for a in n.find_all("a"):
            t = text_of(a)
            if t:
                out.append(norm_name(t))
    return out


def section_after(h, stop_levels):
    body = []
    for sib in h.find_next_siblings():
        sl = heading_level(sib)
        if sl is not None and sl <= stop_levels:
            break
        body.append(sib)
    return body


def class_lists(root):
    access = defaultdict(lambda: defaultdict(set))   # spell name -> class -> {source of list}
    # PHB chapter 11
    art = load_article(page_path(root, "Players Handbook (2014)", "Spells -"))
    for h in art.find_all("h2"):
        m = re.match(r"(\w+) Spells$", text_of(h))
        if m and m.group(1) in CLASSES:
            for n in names_in(section_after(h, 2)):
                access[n][m.group(1)].add("PHB")
    # XGE chapter 3 lists
    art = load_article(page_path(root, "Xanathars Guide to Everything", "Spells -"))
    for h in art.find_all(["h3", "h4"]):
        m = re.match(r"(\w+) Spells$", text_of(h))
        if m and m.group(1) in CLASSES:
            for n in names_in(section_after(h, heading_level(h))):
                access[n][m.group(1)].add("XGE")
    # TCE: "Additional <Class> Spells" on each class page + artificer list
    for cls in CLASSES:
        try:
            art = load_article(page_path(root, "Tashas Cauldron of Everything", cls + " -"))
        except FileNotFoundError:
            continue
        for h in art.find_all(["h3", "h4"]):
            t = text_of(h)
            if re.match(rf"(Additional {cls} Spells|{cls} Spell List)$", t):
                for n in names_in(section_after(h, 3)):
                    access[n][cls].add("TCE")
    # The artificer comes from Tasha's only; Eberron's earlier version of the class isn't used.
    return access


_AB = "|".join(ABILITIES)
_AB_LIST = rf"((?:(?:{_AB})(?:,\s*|\s+and\s+|\s+or\s+|,\s+and\s+|,\s+or\s+))*(?:{_AB}))"


SUMMONED = re.compile(r"^(?:the|a|an)\s+(?:fiend|spirit|beast|construct|elemental|celestial|aberration|undead|demons?|"
                      r"shadowspawn|illusion|dragon|steed|familiar)\b", re.I)
AID_CUE = r"(?<!dis)advantage\b|\bbonus\b|\+\d|\badds?\b|\bproficien"
HINDER_CUE = r"\bdisadvantage\b|\bpenalty\b|\bsubtract|\bminus\b|can't make"
FORCE_CUE = r"\bmust\b|\bmakes?\b|\bsucceeds?\b|\bfails?\b|\brepeat|\battempt|\bon a failed\b"


def _last(pattern, s):
    found = [m.end() for m in re.finditer(pattern, s)]
    return found[-1] if found else -1


def save_kinds(text):
    """(saves, aidSaves): saving throws the spell can call for against its effects, and saving throws
    it makes easier (Haste: "advantage on Dexterity saving throws"; Bless: a d4 on any save). Penalties
    to saves (Bane, Contagion, Slow) are neither. Each mention goes by the nearest cue before it, so
    "must succeed on a Wisdom saving throw or have disadvantage on Strength saving throws" reads right.
    A summoned creature's own traits (a fiend's Magic Resistance) don't help anyone else."""
    forced, aided = set(), set()
    for sent in re.split(r"(?<=[.!?])\s+", text):
        low = sent.lower().strip()
        summoned = bool(SUMMONED.match(low))
        prev = 0
        for m in re.finditer(rf"{_AB_LIST} saving throws?", sent):
            names = re.findall(_AB, m.group(1))
            before = sent[prev:m.start()].lower()
            prev = m.end()
            after = sent[m.end():m.end() + 20].lower()
            cues = {"aid": _last(AID_CUE, before), "hinder": _last(HINDER_CUE, before), "force": _last(FORCE_CUE, before)}
            if after.startswith(" with advantage"):
                cues["aid"] = len(before) + 1
            kind = max(cues, key=cues.get) if max(cues.values()) >= 0 else "force"
            if kind == "force":
                forced.update(names)
            elif kind == "aid" and not summoned:
                aided.update(names)
        if summoned:
            continue
        if re.search(r"(?<!dis)advantage on (?:all |its |their |your )?(?:attack rolls, ability checks, and |attack rolls and |ability checks and )?saving throws(?! against)"
                     r"|add the number rolled to (?:the attack roll or |one )?saving throw|bonus to (?:ac and )?saving throws(?! against)"
                     r"|makes? all saving throws with advantage", low):
            aided.add("All")
        elif re.search(r"(?<!dis)(?:advantage|bonus) (?:on|to) (?:any )?(?:new )?saving throws? against (?!its |the spell|this spell)", low):
            aided.add("Against some effects")
        if re.search(r"(?<!dis)advantage on [\w ,]*death saving throws", low):
            aided.add("Death")
    return sorted(forced), sorted(aided, key=lambda a: (ABILITIES + ["All", "Against some effects", "Death"]).index(a))


def apply_overrides(spells):
    """Hand corrections from tools/overrides.json: {"spells": {"<id>": {field: value}}}."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "overrides.json")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as fh:
        fixes = json.load(fh).get("spells", {})
    by_id = {s["id"]: s for s in spells}
    for sid, fields in fixes.items():
        if sid not in by_id:
            print("  OVERRIDE for unknown spell:", sid)
            continue
        by_id[sid].update({k: v for k, v in fields.items() if not k.startswith("_")})


def main():
    spells, errors = [], []
    for book_dir, prefix in SPELL_PAGES:
        import glob
        for path in sorted(glob.glob(os.path.join(ROOT, glob.escape(book_dir), glob.escape(prefix) + "*.html"))):
            art = load_article(path)
            for h, body in iter_spell_sections(art):
                rec = parse_spell(h, body, book_dir, os.path.basename(path))
                if "_error" in rec:
                    errors.append((rec["name"], rec["_error"]))
                    continue
                spells.append(derive(rec))
    access = class_lists(ROOT)
    by_name = {norm_name(s["name"]): s for s in spells}
    unmatched = sorted(n for n in access if n not in by_name)
    for s in spells:
        acc = access.get(norm_name(s["name"]), {})
        s["classes"] = sorted(acc)
        s["classSources"] = {c: sorted(v) for c, v in sorted(acc.items())}
    apply_overrides(spells)
    for r in spells:                       # after overrides, so a corrected description is what's read
        r["upcastTable"] = upcast.table(r)
        r["levelTable"] = upcast.level_table(r)
        if r.get("cantripScaling") and not r["levelTable"]:
            print(f"  cantrip grows but its table couldn't be read: {r['name']}")
    spells.sort(key=lambda s: s["name"])
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(spells, fh, ensure_ascii=False, separators=(",", ":"))
    print(f"spells: {len(spells)}  parse errors: {len(errors)}  list names unmatched: {len(unmatched)}")
    for e in errors:
        print("  ERR", e)
    for u in unmatched:
        print("  UNMATCHED", u)


if __name__ == "__main__":
    main()
