"""Tables for spells cast with higher-level spell slots ("At Higher Levels"), and for cantrips
that grow with character level (level_table, below).

table(spell) -> {"cols": [...], "rows": [[slot, value, ...], ...]} for every slot from the
spell's level to 9th. The app drops the rows above the highest slot any class that can
cast the spell gets (9th for full casters, 5th for paladins, rangers, artificers and
warlocks' Pact Magic).

Most tables are read from the wording ("the damage increases by 1d6 for each slot level
above 3rd", base 8d6 from the description). SPECS holds the rest, by spell id.
"""
import re

ORD = {1: "1st", 2: "2nd", 3: "3rd"}
WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
         "eight": 8, "nine": 9, "ten": 10, "twelve": 12}


def ordinal(n):
    return ORD.get(n, f"{n}th")


def plain(html):
    t = re.sub(r"<[^>]+>", " ", html or "")
    t = t.replace("’", "'").replace("\xa0", " ").replace("−", "-").replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", t).strip()


# ---------- value helpers: each returns f(slot, level) -> text ----------

def add_dice(base, per, k, cap=None):
    """'8d6' + 2 x '1d6' -> '10d6'; '1d8 + mod' keeps its modifier; plain numbers add."""
    m, p = re.match(r"^(\d+)d(\d+)(.*)$", base), re.match(r"^(\d+)d(\d+)$", per)
    if m and p and m.group(2) == p.group(2):
        n = int(m.group(1)) + k * int(p.group(1))
        if cap:
            n = min(n, cap)
        return f"{n}d{m.group(2)}{m.group(3)}"
    if m and p:
        return f"{base} + {k * int(p.group(1))}d{p.group(2)}" if k else base
    if re.fullmatch(r"\d+", base) and re.fullmatch(r"\d+", per):
        return str(int(base) + k * int(per))
    return base if not k else f"{base} + {k} × {per}"


def dice(base, per, every=1, cap=None, unit=""):
    return lambda slot, level: add_dice(base, per, (slot - level) // every, cap) + unit


def num(base, per, every=1, unit="", fmt=None):
    def f(slot, level):
        v = base + per * ((slot - level) // every)
        return fmt(v) if fmt else f"{v:,}{unit}"
    return f


def steps(table):
    """{slot: text}: each value holds until the next listed slot."""
    keys = sorted(table)

    def f(slot, level):
        hit = [k for k in keys if k <= slot]
        return table[hit[-1]] if hit else table[keys[0]]
    return f


def same(text):
    return lambda slot, level: text


def slot_level(slot, level):
    return str(slot)


# ---------- hand-written tables (id -> [(column, f), ...]) ----------

def _summon(ac_base, hit_points, attacks):
    """TCE summon spells: AC, hit points and attack damage use the slot's level ("the spell's level")."""
    cols = [("AC", lambda s, l: str(ac_base + s))]
    cols += [(label, (lambda base, per, above: lambda s, l: str(base + per * (s - above)))(*hp)) for label, hp in hit_points]
    cols.append(("Attacks", lambda s, l: str(s // 2)))
    cols += [(label, (lambda d, plus, extra: lambda s, l: f"{d} + {plus + s}{extra}")(*atk)) for label, atk in attacks]
    return cols


SPECS = {
    # 1st level
    "armor-of-agathys": [("Temporary hit points", num(5, 5)), ("Cold damage", num(5, 5))],
    "catapult": [("Object weight", num(5, 5, unit=" lb.")), ("Damage", dice("3d8", "1d8"))],
    "chaos-bolt": [("Damage", lambda s, l: f"2d8 + {1 + s - l}d6")],
    "color-spray": [("Hit points affected", dice("6d10", "2d10"))],
    "sleep": [("Hit points affected", dice("5d8", "2d8"))],
    "create-or-destroy-water": [("Water", num(10, 10, unit=" gallons")), ("Or fog in a", num(30, 5, fmt=lambda v: f"{v}-foot cube"))],
    "false-life": [("Temporary hit points", lambda s, l: f"1d4 + {4 + 5 * (s - l)}")],
    "healing-spirit": [("Healing", dice("1d6", "1d6"))],
    "fog-cloud": [("Radius", num(20, 20, unit=" feet"))],
    "hex": [("Concentration, up to", steps({1: "1 hour", 3: "8 hours", 5: "24 hours"}))],
    "hunters-mark": [("Concentration, up to", steps({1: "1 hour", 3: "8 hours", 5: "24 hours"}))],
    "magic-missile": [("Darts", num(3, 1)), ("Total damage", lambda s, l: f"{s + 2}d4 + {s + 2}")],
    "absorb-elements": [("Extra damage", dice("1d6", "1d6"))],
    "searing-smite": [("Initial extra damage", dice("1d6", "1d6"))],
    "witch-bolt": [("Initial damage", dice("1d12", "1d12"))],
    "ice-knife": [("Cold damage", dice("2d6", "1d6"))],
    "hail-of-thorns": [("Damage", dice("1d10", "1d10", cap=6))],
    "ensnaring-strike": [("Damage per turn", dice("1d6", "1d6"))],
    # 2nd level
    "aid": [("Hit point increase", num(5, 5))],
    "animal-messenger": [("Duration", num(24, 48, fmt=lambda v: f"{v} hours" + (f" ({v // 24} days)" if v > 24 else "")))],
    "branding-smite": [("Extra damage", dice("2d6", "1d6"))],
    "cordon-of-arrows": [("Pieces of ammunition", num(4, 2))],
    "flame-blade": [("Damage", dice("3d6", "1d6", every=2))],
    "spiritual-weapon": [("Damage", dice("1d8 + mod", "1d8", every=2))],
    "magic-weapon": [("Bonus", steps({2: "+1", 4: "+2", 6: "+3"}))],
    "melfs-acid-arrow": [("Initial damage", dice("4d4", "1d4")), ("Later damage", dice("2d4", "1d4"))],
    "scorching-ray": [("Rays", num(3, 1)), ("Damage per ray", same("2d6"))],
    "shadow-blade": [("Damage", steps({2: "2d8", 3: "3d8", 5: "4d8", 7: "5d8"}))],
    "summon-beast": _summon(11, [("HP (Air)", (20, 5, 2)), ("HP (Land, Water)", (30, 5, 2))], [("Maul", ("1d8", 4, ""))]),
    # 3rd level
    "animate-dead": [("Undead", num(1, 2))],
    "bestow-curse": [("Duration", steps({3: "Concentration, up to 1 minute", 4: "Concentration, up to 10 minutes",
                                         5: "8 hours", 7: "24 hours", 9: "Until dispelled"}))],
    "conjure-animals": [("Creatures", steps({3: "As chosen", 5: "Twice as many", 7: "Three times as many",
                                             9: "Four times as many"}))],
    "counterspell": [("Stops spells of", lambda s, l: f"{ordinal(s)} level or lower")],
    "dispel-magic": [("Ends spells of", lambda s, l: f"{ordinal(s)} level or lower")],
    "elemental-weapon": [("Attack bonus", steps({3: "+1", 5: "+2", 7: "+3"})), ("Extra damage", steps({3: "1d4", 5: "2d4", 7: "3d4"}))],
    "flame-arrows": [("Pieces of ammunition", num(12, 2))],
    "glyph-of-warding": [("Explosive runes damage", dice("5d8", "1d8")), ("Spell glyph holds", lambda s, l: f"Up to {ordinal(s)} level")],
    "lightning-arrow": [("Damage on a hit", dice("4d8", "1d8")), ("Damage to others nearby", dice("2d8", "1d8"))],
    "magic-circle": [("Duration", num(1, 1, fmt=lambda v: f"{v} hour{'s' if v > 1 else ''}"))],
    "major-image": [("Duration", steps({3: "Concentration, up to 10 minutes", 6: "Until dispelled, no concentration"}))],
    "melfs-minute-meteors": [("Meteors", num(6, 2))],
    "spirit-shroud": [("Extra damage", dice("1d8", "1d8", every=2))],
    "summon-lesser-demons": [("Demons", steps({3: "As rolled", 6: "Twice as many", 8: "Three times as many"}))],
    "tiny-servant": [("Objects", num(1, 2))],
    "summon-fey": _summon(12, [("HP", (30, 10, 3))], [("Shortsword", ("1d6", 3, " + 1d6 force"))]),
    "summon-shadowspawn": _summon(11, [("HP", (35, 15, 3))], [("Chilling Rend", ("1d12", 3, ""))]),
    "summon-undead": _summon(11, [("HP (Ghostly, Putrid)", (30, 10, 3)), ("HP (Skeletal)", (20, 10, 3))],
                             [("Deathly Touch", ("1d8", 3, "")), ("Rotting Claw", ("1d6", 3, "")), ("Grave Bolt", ("2d4", 3, ""))]),
    "call-lightning": [("Damage", dice("3d10", "1d10"))],
    # 4th level
    "confusion": [("Radius", num(10, 5, unit=" feet"))],
    "conjure-minor-elementals": [("Creatures", steps({4: "As chosen", 6: "Twice as many", 8: "Three times as many"}))],
    "conjure-woodland-beings": [("Creatures", steps({4: "As chosen", 6: "Twice as many", 8: "Three times as many"}))],
    "dominate-beast": [("Concentration, up to", steps({4: "1 minute", 5: "10 minutes", 6: "1 hour", 7: "8 hours"}))],
    "ice-storm": [("Bludgeoning damage", dice("2d8", "1d8")), ("Cold damage", same("4d6"))],
    "mordenkainens-private-sanctum": [("Cube size", num(100, 100, fmt=lambda v: f"Up to {v} feet on a side"))],
    "storm-sphere": [("Sphere damage", dice("2d6", "1d6")), ("Lightning bolt damage", dice("4d6", "1d6"))],
    "summon-greater-demon": [("Demon's challenge rating", num(5, 1, fmt=lambda v: f"{v} or lower"))],
    "vitriolic-sphere": [("Initial damage", dice("10d4", "2d4")), ("Later damage", same("5d4"))],
    "summon-aberration": _summon(11, [("HP", (40, 10, 4))], [("Eye Ray, Psychic Slam", ("1d8", 3, "")), ("Claws (Slaad)", ("1d10", 3, ""))]),
    "summon-construct": _summon(13, [("HP", (40, 15, 4))], [("Slam", ("1d8", 4, ""))]),
    "summon-elemental": _summon(11, [("HP", (50, 10, 4))], [("Slam", ("1d10", 4, ""))]),
    # 5th level
    "animate-objects": [("Objects", num(10, 2))],
    "bigbys-hand": [("Clenched Fist damage", dice("4d8", "2d8")), ("Grasping Hand damage", dice("2d6 + mod", "2d6"))],
    "enervation": [("Damage", dice("4d8", "1d8")), ("On a successful save", dice("2d8", "1d8"))],
    "conjure-elemental": [("Elemental's challenge rating", num(5, 1, fmt=lambda v: f"{v} or lower"))],
    "creation": [("Cube size", num(5, 5, fmt=lambda v: f"{v}-foot cube"))],
    "danse-macabre": [("Corpses", num(5, 2, fmt=lambda v: f"Up to {v}"))],
    "dominate-person": [("Concentration, up to", steps({5: "1 minute", 6: "10 minutes", 7: "1 hour", 8: "8 hours"}))],
    "flame-strike": [("Fire or radiant damage", dice("4d6", "1d6")), ("The other", same("4d6"))],
    "geas": [("Duration", steps({5: "30 days", 7: "1 year", 9: "Until ended by remove curse, greater restoration or wish"}))],
    "infernal-calling": [("Devil's challenge rating", num(6, 1, fmt=lambda v: f"{v} or lower"))],
    "modify-memory": [("Can alter memories from", steps({5: "Up to 24 hours ago", 6: "Up to 7 days ago", 7: "Up to 30 days ago",
                                                         8: "Up to 1 year ago", 9: "Any time in the past"}))],
    "planar-binding": [("Duration", steps({5: "24 hours", 6: "10 days", 7: "30 days", 8: "180 days", 9: "A year and a day"}))],
    "summon-celestial": _summon(11, [("HP", (40, 10, 5))], [("Radiant Bow", ("2d6", 2, "")), ("Radiant Mace", ("1d10", 3, ""))])
    + [("Healing Touch", lambda s, l: f"2d8 + {s}")],
    # 6th level
    "bones-of-the-earth": [("Pillars", num(6, 2))],
    "chain-lightning": [("Bolts after the first target", num(3, 1)), ("Damage", same("10d8"))],
    "conjure-fey": [("Fey's challenge rating", num(6, 1, fmt=lambda v: f"{v} or lower"))],
    "create-undead": [("Undead", steps({6: "Up to 3 ghouls", 7: "Up to 4 ghouls", 8: "Up to 5 ghouls, or 2 ghasts or wights",
                                        9: "Up to 6 ghouls, or 3 ghasts or wights, or 2 mummies"}))],
    "globe-of-invulnerability": [("Blocks spells of", lambda s, l: f"{ordinal(s - 1)} level or lower")],
    "heal": [("Healing", num(70, 10))],
    "mass-suggestion": [("Duration", steps({6: "24 hours", 7: "10 days", 8: "30 days", 9: "A year and a day"}))],
    "wall-of-ice": [("Damage when it appears", dice("10d6", "2d6")), ("Frigid air damage", dice("5d6", "1d6"))],
    "wall-of-thorns": [("Piercing damage", dice("7d8", "1d8")), ("Slashing damage", dice("7d8", "1d8"))],
    "summon-fiend": _summon(12, [("HP (Demon)", (50, 15, 6)), ("HP (Devil)", (40, 15, 6)), ("HP (Yugoloth)", (60, 15, 6))],
                            [("Bite (Demon)", ("1d12", 3, "")), ("Hurl Flame (Devil)", ("2d6", 3, "")), ("Claws (Yugoloth)", ("1d8", 3, ""))]),
    # 7th level and up
    "conjure-celestial": [("Celestial's challenge rating", steps({7: "4 or lower", 9: "5 or lower"}))],
    "crown-of-stars": [("Motes", num(7, 2))],
    "delayed-blast-fireball": [("Base damage", dice("12d6", "1d6"))],
    "etherealness": [("Creatures", lambda s, l: "You" if s == 7 else f"You and up to {3 * (s - 7) - 1} others")],
    "dominate-monster": [("Concentration, up to", steps({8: "1 hour", 9: "8 hours"}))],
}

# A line under a table, where its columns need explaining.
NOTES = {
    "flame-strike": "You choose which damage type increases.",
    "summon-celestial": "The Defender has 2 more AC. Attacks: how many attacks its Multiattack makes.",
    "chaos-bolt": "Each target takes the extra damage, including targets the bolt leaps to.",
    "magic-missile": "Each dart deals 1d4 + 1 force damage.",
    "scorching-ray": "Each ray needs its own attack roll.",
    "chain-lightning": "Each creature takes the damage.",
    "conjure-animals": "Twice as many with a 5th-level slot, three times with 7th, four times with 9th.",
}
for _id in ("summon-beast", "summon-fey", "summon-shadowspawn", "summon-undead", "summon-aberration",
            "summon-construct", "summon-elemental", "summon-fiend"):
    NOTES[_id] = "Attacks: how many attacks its Multiattack makes."

TARGET_WORDS = r"(?:creatures?|humanoids?|beasts?|willing creatures?|targets?)"


def base_targets(desc):
    m = re.search(rf"\bup to (\w+) (?:willing )?{TARGET_WORDS}", desc, re.I)
    if m and m.group(1).lower() in WORDS:
        return WORDS[m.group(1).lower()]
    return 1


def base_dice(desc, which):
    """The description's dice for the damage the higher-levels text talks about."""
    which = which.lower()
    types = re.findall(r"acid|bludgeoning|cold|fire|force|lightning|necrotic|piercing|poison|psychic|radiant|slashing|thunder", which)
    if types:
        m = re.search(rf"(\d+d\d+)(?: \+ \w+)? {types[0]} damage", desc)
        if m:
            return m.group(1)
    m = re.search(r"(\d+d\d+(?: \+ \d+)?)(?: \+ [\w ]+?)? (?:\w+ )?damage", desc)
    return m.group(1) if m else None


def auto(spell, desc, higher):
    """Columns read from the common wordings, or None."""
    h = higher.lower()
    every = 2 if "every two slot levels" in h else 1
    m = re.search(r"\b(?:the )?((?:[\w-]+ )*?)damage (?:\([^)]*\) )?increases by (\d+d\d+) for (?:each|every two) slot level", h)
    if m and not re.search(r"both|each of its effects|and the damage|damage from", h):
        which = m.group(1).strip()
        base = base_dice(desc, which)
        if base:
            cap = re.search(r"maximum of (\d+)d", h)
            label = (which[:1].upper() + which[1:] + " damage").replace("The ", "") if which else "Damage"
            return [(label, dice(base, m.group(2), every, int(cap.group(1)) if cap else None))]
    m = re.search(r"healing increases by (\d+d\d+|\d+) for each slot level", h)
    if m:
        b = re.search(r"regains? (?:a number of )?hit points equal to (\d+d\d+)( \+ your spellcasting ability modifier)?", desc)
        if b:
            return [("Healing", dice(b.group(1) + (" + mod" if b.group(2) else ""), m.group(1), every))]
    m = re.search(r"(?:target|affect) (?:one|up to \w+) additional (willing )?(creatures?|humanoids?|beasts?)", h)
    if m:
        noun = m.group(2).rstrip("s")
        return [(noun.capitalize() + "s", num(base_targets(desc), 1))]
    return None


def table(spell):
    """{"cols": [...], "rows": [[slot, ...]], "note": ...} or None when the spell doesn't scale with slots."""
    if not spell.get("higherLevels") or spell["level"] == 0:
        return None
    level = spell["level"]
    cols = SPECS.get(spell["id"]) or auto(spell, plain(spell["html"]), plain(spell["higherLevels"]))
    if not cols:
        return None
    rows = [[slot] + [f(slot, level) for _, f in cols] for slot in range(level, 10)]
    out = {"cols": [c for c, _ in cols], "rows": rows}
    if spell["id"] in NOTES:
        out["note"] = NOTES[spell["id"]]
    return out


# ---------- cantrips: tables by character level ----------
# Cantrips say how they grow in their description ("This spell's damage increases by 1d6 when you
# reach 5th level (2d6), 11th level (3d6), and 17th level (4d6)."). level_table(spell) reads that into
# {"cols": [...], "rows": [[1, …], [5, …], [11, …], [17, …]]}; the app labels the rows 1st–4th,
# 5th–10th, 11th–16th and 17th–20th (character level).

CHAR_LEVELS = [1, 5, 11, 17]

# column headings where a cantrip has two values per level, by id
TWO_COLS = {
    "toll-the-dead": ["Necrotic damage", "If it's missing hit points"],
    "booming-blade": ["Extra on a hit", "If it moves"],
    "green-flame-blade": ["Extra on a hit", "Second creature"],
}


def one_less(d):
    """'2d8' -> '1d8' (the value before the first increase)."""
    m = re.fullmatch(r"(\d+)d(\d+)(.*)", d)
    return f"{int(m.group(1)) - 1}d{m.group(2)}{m.group(3)}" if m and int(m.group(1)) > 1 else None


def level_table(spell):
    """{"cols": [...], "rows": [[character level, value, ...], ...]} for a cantrip that grows, else None."""
    if spell["level"] != 0:
        return None
    desc = plain(spell["html"])
    rows = None
    cols = None

    # Eldritch Blast: more beams
    m = re.search(r"two beams at 5th level, three beams at 11th level, and four beams at 17th level", desc)
    if m:
        d = re.search(r"takes (\d+d\d+) (\w+) damage", desc)
        cols = ["Beams", f"{d.group(2).capitalize()} damage per beam"]
        rows = [[lv, str(n), d.group(1)] for lv, n in zip(CHAR_LEVELS, [1, 2, 3, 4])]

    # Booming Blade, Green-Flame Blade: an extra die on a hit from 5th level, and a second roll that grows too
    if rows is None:
        m = re.search(r"At 5th level, the melee attack deals an extra (\d+d\d+) \w+ damage to the target on a hit, "
                      r"and the [\w ]*?damage [\w ]*? increases to (\d+d\d+)( \+ your spellcasting ability modifier)?\. "
                      r"Both damage rolls increase by (\d+d\d+) at 11th level \((\d+d\d+) and (\d+d\d+)\) "
                      r"and (?:again )?(?:at )?17th level \((\d+d\d+) and (\d+d\d+)\)", desc)
        if m:
            mod = " + mod" if m.group(3) else ""
            # at 1st level: Booming Blade's 1d8 for moving; Green-Flame Blade's modifier alone
            first = "mod" if mod else one_less(m.group(2))
            cols = TWO_COLS[spell["id"]]
            rows = [[1, "None", first], [5, m.group(1), m.group(2) + mod],
                    [11, m.group(5), m.group(6) + mod], [17, m.group(7), m.group(8) + mod]]

    # the usual wording, with one or two values per level ("2d8 or 2d12")
    if rows is None:
        m = re.search(r"damage increases by (?:\d+d\d+|one die) when you reach (?:certain levels: )?"
                      r"5th level \(([^)]+)\), 11th level \(([^)]+)\), and 17th level \(([^)]+)\)", desc)
        if m:
            later = [v.split(" or ") for v in m.groups()]
            first = [one_less(v) for v in later[0]]
            rows = [[lv] + vals for lv, vals in zip(CHAR_LEVELS, [first] + later)]
            if len(first) > 1:
                cols = TWO_COLS[spell["id"]]
            else:
                t = re.search(rf"{re.escape(first[0])} (\w+) damage", desc)
                cols = [f"{t.group(1).capitalize()} damage" if t else "Damage"]

    if rows is None or any(v is None for row in rows for v in row):
        return None
    return {"cols": cols, "rows": rows}
