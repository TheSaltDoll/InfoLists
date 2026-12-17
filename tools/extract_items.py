"""Extract magic items (DMG, XGE, TCE, ERLW, and stragglers in other books).

usage: python3 -I extract_items.py <source_root> <items.json>

An item is a heading followed by a metadata line naming a type and a rarity
("Wondrous item, rare (requires attunement)"). Headings can sit inside two-column
layout wrappers, so pages are flattened first. Grouped entries ("Weapon, +1, +2, or +3")
keep their per-variant D&D Beyond links as aliases, so links to any variant resolve.
Families whose versions differ in rarity also get one record per version (item_versions.py).
Pages come from the saved books and from the books kept in tools/books (Zeitgeist's mage-cuffs).
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ddb import (BOOKS, CLASH_LABEL, DAMAGE, book_pages, clash_name, clean_html, conditions_caused, damage_types,
                 ddb_slug, heading_level, load_article, norm_name, slugify, text_of)
from extract_equipment import extract as extract_equipment, flatten
from item_versions import split_families

TYPES = ["wondrous item", "armor", "weapon", "ring", "rod", "staff", "wand", "potion", "scroll"]
RARITIES = ["common", "uncommon", "rare", "very rare", "legendary", "artifact", "varies", "unknown"]
# "varies" on its own: the DMG's Spell Scroll line is just "Scroll, varies"
RARITY_RE = r"very rare|uncommon|common|rare|legendary|artifact|rarity varies|unknown rarity|rarity by \w+|varies"
META_RE = re.compile(rf"^(Wondrous item|Armor|Weapon|Ring|Rod|Staff|Wand|Potion|Scroll)\b.*\b({RARITY_RE})\b", re.I)
CLASSES = ["artificer", "barbarian", "bard", "cleric", "druid", "fighter", "monk", "paladin", "ranger",
           "rogue", "sorcerer", "warlock", "wizard"]
NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
       "ten": 10, "twelve": 12, "twenty": 20, "fifty": 50}

EFFECTS = [  # (tag, pattern over lower-cased text)
    ("Flying", r"flying speed|\bfly\b|levitat"),
    ("Swimming and water breathing", r"swimming speed|breathe (?:under)?water|water breathing"),
    ("Climbing", r"climbing speed|spider climb"),
    ("Movement speed", r"(?:walking )?speed (?:increases|is increased|becomes)|increases? your speed|\bhaste\b|longstrider"),
    ("Teleportation", r"teleport|dimension door|plane shift|misty step|gate\b"),
    ("Invisibility", r"\binvisib"),
    ("Senses", r"darkvision|blindsight|truesight|tremorsense|see invisible"),
    ("Healing", r"regains? [^.]{0,40}hit points|restores? [^.]{0,30}hit points|cure wounds|\bheal\b"),
    ("Bonus to AC", r"bonus to (?:ac|armor class)"),
    ("Bonus to saving throws", r"bonus to (?:all )?saving throws"),
    ("Bonus to attacks and damage", r"bonus to attack and damage rolls|bonus to attack rolls"),
    ("Bonus to spell attacks or save DC", r"bonus to (?:your )?spell attack rolls|bonus to (?:the )?spell save dc|spell save dc[^.]{0,30}increases|bonus to spell attack"),
    ("Ability scores", r"(?:strength|dexterity|constitution|intelligence|wisdom|charisma) score (?:is|becomes|increases|of \d+)|increases? (?:your|its) (?:strength|dexterity|constitution|intelligence|wisdom|charisma)"),
    ("Light", r"sheds? (?:bright|dim) light|casts? (?:bright )?light|shed light"),
    ("Communication and languages", r"telepath|understand [^.]{0,25}language|speak [^.]{0,25}language|tongues|comprehend languages"),
    ("Summoning", r"\bsummon|\bconjure|appears? in an unoccupied space"),
    ("Detection and divination", r"\bdetect|\blocate|know the direction|divination|scry|clairvoyance|identify"),
    ("Storage", r"extradimensional|holds? up to|can hold up to"),
    ("Shapechanging and disguise", r"polymorph|change (?:your|its) appearance|disguise|alter self|shapechang|wild shape"),
    ("Protection", r"advantage on saving throws|can't be (?:charmed|frightened|surprised)|immune to (?:disease|poison)"),
]


def parse_meta(meta_el):
    t = text_of(meta_el)
    depth, cut = 0, None
    for i, ch in enumerate(t):
        depth += ch == "("
        depth -= ch == ")"
        if ch == "," and depth == 0:
            cut = i
            break
    head, rest = (t[:cut], t[cut + 1:]) if cut is not None else (t, "")
    m = re.match(r"^\s*([A-Za-z ]+?)\s*(?:\(([^)]*)\))?\s*$", head)
    kind = (m.group(1) if m else head).strip().lower()
    out = {"type": kind if kind in TYPES else next((x for x in TYPES if kind.startswith(x)), kind),
           "subtype": (m.group(2) or "").strip() if m else "", "metaText": t}
    found = []
    for r in re.findall(RARITY_RE, rest, re.I):
        r = re.sub(r"rarity by \w+", "varies", r.lower()).replace("rarity varies", "varies").replace("unknown rarity", "unknown")
        if r not in found:
            found.append(r)
    out["rarity"] = sorted(found, key=RARITIES.index)
    att = re.search(r"requires attunement(?: by ([^)]*))?", rest, re.I)
    out["attunement"] = bool(att)
    by = (att.group(1) or "").strip() if att else ""
    out["attuneBy"] = by
    tags = [c.capitalize() for c in CLASSES if re.search(rf"\b{c}s?\b", by, re.I)]
    if re.search(r"spellcaster", by, re.I):
        tags.append("Spellcaster")
    for w in ("good", "evil", "lawful", "chaotic", "neutral"):
        if re.search(rf"\b{w}\b", by, re.I):
            tags.append(f"{w.capitalize()} alignment")
    for w in ("dwarf", "elf", "half-elf", "gnome", "halfling", "dragonborn", "warforged", "dragonmark"):
        if re.search(rf"\b{w}", by, re.I):
            tags.append(w.capitalize())
    if by and not tags:
        tags.append("Other")
    out["attuneTags"] = tags
    # per-variant links in the metadata ("uncommon (+1), rare (+2), or very rare (+3)")
    out["variants"] = [{"id": ddb_slug(a["href"])[0], "label": text_of(a)}
                       for a in meta_el.find_all("a", class_="magic-item-tooltip") if ddb_slug(a.get("href"))[0]]
    return out


def word_num(s):
    return int(s) if s.isdigit() else NUM.get(s.lower())


def derive(rec, nodes, name):
    text = " ".join(text_of(n) for n in nodes)
    low = text.lower()
    m = re.search(r"\b(?:has|have|holds?|starts? with|contains?) (\d+|one|two|three|four|five|six|seven|eight|nine|ten|twelve|twenty|fifty) charges?\b", low)
    rec["charges"] = word_num(m.group(1)) if m else (True if re.search(r"\bcharges?\b", low) and "expend" in low else None)
    bonus = set(int(b) for b in re.findall(r"\+(\d) bonus", low))
    bonus |= set(int(b) for b in re.findall(r"\+(\d)\b", name))
    if rec["variants"]:
        bonus |= set(int(b) for v in rec["variants"] for b in re.findall(r"\+(\d)", v["label"]))
    rec["bonus"] = sorted(b for b in bonus if 1 <= b <= 3)
    rec["cursed"] = bool(re.search(r"\bcurse[ds]?\b", low))
    rec["sentient"] = bool(re.search(r"\bsentient\b|\bsentience\b", low))
    # Consumable: used up in normal use. The "last charge -> crumbles to ash" clause of wands and staffs doesn't count.
    normal_use = " ".join(s for s in re.split(r"(?<=[.!?])\s+", low) if not re.search(r"last charge|charges|\bd20\b", s))
    rec["consumable"] = (
        rec["type"] in ("potion", "scroll")
        or "ammunition" in rec["subtype"].lower() or rec["subtype"].lower() in ("arrow", "bolt")
        or bool(re.search(r"^(?:bead|dust|oil|elixir|philter|ointment|salve|manual|tome|candle|feather token|universal solvent|"
                          r"sovereign glue|keoghtom|nolzur|marvelous pigments|spellwrought|bag of beans|necklace of fireballs)", name.lower()))
        or (rec["type"] not in ("wand", "staff", "rod", "ring") and "artifact" not in rec["rarity"] and bool(re.search(
            r"(?:is|are) (?:then )?(?:consumed|used up)|once (?:it is|you have) used|single use", normal_use))))
    rec["spells"] = sorted({ddb_slug(a.get("href"))[0] for n in nodes for a in n.find_all("a", class_="spell-tooltip")
                            if ddb_slug(a.get("href"))[0]})
    rec["damageTypes"] = damage_types(low, nodes)
    resist, immune = set(), set()
    for m in re.finditer(r"(resistance|immunity|immune) to ((?:(?:%s)(?:,\s*|\s+or\s+|,\s+or\s+|\s+and\s+|,\s+and\s+))*(?:%s)) damage"
                         % ("|".join(DAMAGE), "|".join(DAMAGE)), low):
        (resist if m.group(1) == "resistance" else immune).update(re.findall("|".join(DAMAGE), m.group(2)))
    if re.search(r"resistance to (?:all|one) damage type|resistance to the triggering|resistance to (?:damage of )?that type", low):
        resist.add("chosen")
    rec["resist"] = sorted(resist)
    rec["immune"] = sorted(immune)
    rec["conditions"] = conditions_caused(nodes)
    eff = [tag for tag, pat in EFFECTS if re.search(pat, low)]
    if rec["resist"] or rec["immune"]:
        eff.append("Damage resistance or immunity")
    if rec["spells"]:
        eff.append("Casts spells")
    rec["effects"] = sorted(set(eff))


# ---------- base equipment matching ----------

SWORDS = {"greatsword", "longsword", "rapier", "scimitar", "shortsword"}
AXES = {"battleaxe", "greataxe", "handaxe"}


def base_items(rec, equipment):
    """Equipment ids a magic weapon/armor item can be built on."""
    # firearms (DMG, Zeitgeist) and grenades aren't bases for magic weapons
    weapons = [e for e in equipment if e["category"] == "Weapon" and e.get("weaponClass") != "firearm"
               and not e.get("firearm") and not e.get("explosive")]
    ammo = [e for e in equipment if e.get("group") == "Ammunition"]
    armor = [e for e in equipment if e["category"] == "Armor"]
    sub = rec["subtype"].lower()
    if rec["type"] == "weapon":
        if "ammunition" in sub:
            pool = ammo
        elif sub in ("", "any", "any weapon"):
            pool = weapons
        elif re.search(r"\b(?:swords?|axes?)\b", sub):  # "any sword", "any axe", "any axe or sword" (not "longsword")
            want = (SWORDS if re.search(r"\bswords?\b", sub) else set()) | (AXES if re.search(r"\baxes?\b", sub) else set())
            pool = [w for w in weapons if w["name"].lower() in want]
        elif "melee" in sub or "ranged" in sub:
            kind = "melee" if "melee" in sub else "ranged"
            pool = [w for w in weapons if w["attack"] == kind]
        else:
            names = [x.strip() for x in re.split(r",|\bor\b", sub.replace("any ", "")) if x.strip()]
            exact = [w for w in weapons + ammo if w["name"].lower() in names]
            pool = exact or [w for w in weapons + ammo if any(n.rstrip("s") in w["name"].lower() for n in names)]
        if "one-handed" in sub:
            pool = [w for w in pool if "two-handed" not in w.get("properties", [])]
        for dt in ("slashing", "piercing", "bludgeoning"):
            if dt in sub:
                pool = [w for w in pool if w.get("damageType") == dt]
        return [w["id"] for w in pool]
    if rec["type"] == "armor":
        if "shield" in sub:
            return [a["id"] for a in armor if a["armorType"] == "shield"]
        body = [a for a in armor if a["armorType"] != "shield"]
        kinds = [k for k in ("light", "medium", "heavy") if k in sub]
        pool = [a for a in body if a["armorType"] in kinds] if kinds else body
        if not kinds and sub not in ("", "any"):
            names = [x.strip() for x in re.split(r",|\bor\b", sub) if x.strip()]
            named = [a for a in body if a["name"].lower() in names] or [a for a in body if any(n in a["name"].lower() for n in names)]
            pool = named or pool
        m = re.search(r"but not ([\w ]+)", sub)
        if m:
            pool = [a for a in pool if m.group(1).strip() not in a["name"].lower()]
        return [a["id"] for a in pool]
    return []


# ---------- main ----------

def items_on_page(art):
    nodes = list(flatten(art))
    heads = []
    for i, n in enumerate(nodes):
        lv = heading_level(n)
        if not lv or lv < 2:
            continue
        nxt = next((m for m in nodes[i + 1:i + 3] if text_of(m)), None)
        if nxt is not None and nxt.name == "p" and META_RE.match(text_of(nxt)):
            heads.append((i, lv, nxt))
    starts = {i for i, _, _ in heads}
    for i, lv, meta in heads:
        body = []
        j = nodes.index(meta) + 1
        while j < len(nodes):
            n = nodes[j]
            hl = heading_level(n)
            if j in starts or (hl and hl <= lv):
                break
            body.append(n)
            j += 1
        yield nodes[i], meta, body


def main():
    root, out = sys.argv[1], sys.argv[2]
    equipment, _ = extract_equipment(root)
    items, used, bodies = [], set(), {}
    for path in book_pages(root):        # the books kept in tools/books come last
        source = BOOKS[os.path.basename(os.path.dirname(path))][0]
        page = os.path.basename(path).split(" - ")[0]
        art = load_article(path)
        for h, meta, body in items_on_page(art):
            a = h.find("a", class_="magic-item-tooltip")
            slug = ddb_slug(a["href"])[0] if a else None
            name = text_of(h)
            if source in CLASH_LABEL:          # "Name (Zeitgeist)" when another book has an item of that name
                name = clash_name(name, source, {norm_name(r["name"]) for r in items if r["source"] != source})
            rec = {"name": name, "source": source, "ref": {"page": page, "anchor": h.get("id")}}
            rec.update(parse_meta(meta))
            rid = slug or slugify(name)
            if rid in used:
                rid = f"{rid}-{source.lower()}"
            used.add(rid)
            rec["id"] = rid
            rec["aliases"] = [v["id"] for v in rec["variants"] if v["id"] != rid]
            derive(rec, body, name)
            rec["baseItems"] = base_items(rec, equipment)
            rec["html"] = clean_html(body)
            items.append(rec)
            bodies[rid] = body
    # Families whose versions differ in rarity (Belt of Giant Strength, Weapon +1/+2/+3, Spell Scroll):
    # one record per version, placed right after the family's own record (see item_versions.py)
    items, unsplit = split_families(items, bodies, derive, used)
    if unsplit:
        print("  rarity varies but no versions found:", unsplit)
    # Variants named only inside an item's own text or tables ("Potion of Frost Giant Strength" in the
    # Potion of Giant Strength table, "Eye of Vecna") become aliases of that item.
    known = {r["id"] for r in items} | {a for r in items for a in r["aliases"]}
    for r in items:
        for slug in re.findall(r'href="#/items/([\w-]+)"', r["html"]):
            # a "+1 lance" mentioned in another item's text belongs to Weapon, +1, +2, or +3, not to that item
            if slug not in known and not re.search(r"-[123]$", slug):
                r["aliases"].append(slug)
                known.add(slug)
    apply_overrides(items)
    items.sort(key=lambda r: r["name"])
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(items, fh, ensure_ascii=False, separators=(",", ":"))
    from collections import Counter
    fams = [r for r in items if r.get("versions")]
    print(f"items: {len(items)} records, {len(items) - len(fams)} listed  by source: {dict(Counter(r['source'] for r in items if not r.get('versions')))}")
    print(f"  families split into versions: {len(fams)} -> {sum(len(r['versions']) for r in fams)} versions")


def apply_overrides(items):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "overrides.json")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as fh:
        fixes = json.load(fh).get("items", {})
    by_id = {m["id"]: m for m in items}
    for iid, fields in fixes.items():
        if iid in by_id:
            by_id[iid].update({k: v for k, v in fields.items() if not k.startswith("_")})
        else:
            print("  OVERRIDE for unknown item:", iid)


if __name__ == "__main__":
    main()
