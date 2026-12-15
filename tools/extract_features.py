"""Features: class features, subclass features, Tasha's optional features and racial traits, plus the
choices and named parts inside features (Eldritch Invocations, Maneuvers, Flurry of Blows, ...) as
entries of their own, for the app's Features list.

usage: python3 -I tools/extract_features.py <data_dir> [<out_file>]

Reads the finished classes.json and races.json (build.py runs this after link.py), so the text and
its links are final. Writes features.json (out_file defaults to <data_dir>/features.json).

What is left out: Ability Score Improvement (the same in every class), the "choose your subclass"
features (Primal Path, Divine Domain, ...), Tasha's "Additional <Class> Spells" (the spell filter
covers them), and racial basics (ability increases, age, size, speed, languages).

Choices (SPLIT with choice=True) and named parts (choice=False) are cut out of their feature's text
into entries of their own; the feature keeps its other text and lists them. Identical choices offered
by several classes (Fighting Styles) and identical racial traits are one entry each.
"""
import copy
import json
import os
import re
import sys
from bs4 import BeautifulSoup, NavigableString, Tag

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ddb import slugify  # noqa: E402

ORD = r"(\d+)(?:st|nd|rd|th)"


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


# ---------- what is left out, and where choices come from ----------

SKIP_NAMES = {"Ability Score Improvement"}
SKIP_OPTIONAL = re.compile(r"^Additional \w+ Spells$")
# Tasha's optional "features" that are only more choices for a feature: the choices join that feature
OPTIONAL_INTO = {
    ("fighter", "Fighting Style Options"): ("fighter", "Fighting Style"),
    ("paladin", "Fighting Style Options"): ("paladin", "Fighting Style"),
    ("ranger", "Fighting Style Options"): ("ranger", "Fighting Style"),
    ("sorcerer", "Metamagic Options"): ("sorcerer", "Metamagic"),
    ("warlock", "Pact Boon Option"): ("warlock", "Pact Boon"),
    ("warlock", "Eldritch Invocation Options"): ("warlock", "Eldritch Invocations"),
}
# extra sections of a class page that hold the choices for a feature
EXTRAS_INTO = {
    ("warlock", "Eldritch Invocations"): ("warlock", "Eldritch Invocations"),
    ("fighter", "Maneuver Options"): ("battle-master", "Maneuvers"),
    ("artificer", "Artificer Infusions"): ("artificer", "Infuse Item"),
}
# a section of a left-out feature that is a feature in its own right: paladins' Channel Divinity
# rules sit inside "Sacred Oath"
PROMOTE = {("paladin", "Sacred Oath"): ["Channel Divinity"]}


def C(group, **kw):
    return dict(group=group, choice=True, **kw)


def P(group, **kw):
    return dict(group=group, choice=False, **kw)


# (owner id, feature name) -> how to cut it. prefix: name the entries "<group>: <name>";
# own=False: the feature's own text has no choices (they all come from extras);
# mode: "h" (h4/h5 headings) or "runin" (bold lead-ins); default: headings if any, else lead-ins;
# only: cut only at these lead-ins (the others stay inside an option)
SPLIT = {
    ("fighter", "Fighting Style"): C("Fighting Style"),
    ("paladin", "Fighting Style"): C("Fighting Style"),
    ("ranger", "Fighting Style"): C("Fighting Style"),
    ("college-of-swords", "Fighting Style"): C("Fighting Style"),
    ("warlock", "Pact Boon"): C("Pact Boon"),
    ("warlock", "Eldritch Invocations"): C("Eldritch Invocation", own=False),
    ("sorcerer", "Metamagic"): C("Metamagic"),
    ("battle-master", "Maneuvers"): C("Maneuver"),
    ("artificer", "Infuse Item"): C("Infusion", own=False),
    ("way-of-the-four-elements", "Elemental Disciplines"): C("Elemental Discipline"),
    ("arcane-archer", "Arcane Shot Options"): C("Arcane Shot"),
    ("rune-knight", "Rune Carver"): C("Rune", mode="runin"),
    ("hunter", "Hunter's Prey"): C("Hunter's Prey"),
    ("hunter", "Defensive Tactics"): C("Defensive Tactics"),
    ("hunter", "Multiattack"): C("Multiattack"),
    ("hunter", "Superior Hunter's Defense"): C("Superior Hunter's Defense"),
    ("path-of-the-totem-warrior", "Totem Spirit"): C("Totem Spirit", prefix=True),
    ("path-of-the-totem-warrior", "Aspect of the Beast"): C("Aspect of the Beast", prefix=True),
    ("path-of-the-totem-warrior", "Totemic Attunement"): C("Totemic Attunement", prefix=True),
    ("path-of-the-storm-herald", "Storm Aura"): C("Storm Aura", prefix=True),
    ("path-of-the-storm-herald", "Storm Soul"): C("Storm Soul", prefix=True),
    ("path-of-the-storm-herald", "Raging Storm"): C("Raging Storm", prefix=True),
    ("circle-of-stars", "Starry Form"): C("Starry Form", prefix=True),
    ("path-of-the-beast", "Form of the Beast"): C("Form of the Beast", prefix=True),
    ("circle-of-the-shepherd", "Spirit Totem"): C("Spirit Totem"),
    ("school-of-divination", "The Third Eye"): C("The Third Eye", prefix=True),
    ("school-of-transmutation", "Master Transmuter"): C("Master Transmuter"),
    ("armorer", "Armor Model"): C("Armor Model", prefix=True, only=("Guardian", "Infiltrator")),
    ("armorer", "Perfected Armor"): C("Perfected Armor", prefix=True),
    ("ranger", "Deft Explorer"): P("Deft Explorer"),
    ("monk", "Ki"): P("Ki"),
    ("cleric", "Channel Divinity"): P("Channel Divinity"),
    ("psi-warrior", "Psionic Power"): P("Psionic Power"),
    ("psi-warrior", "Telekinetic Adept"): P("Telekinetic Adept"),
    ("soulknife", "Psionic Power"): P("Psionic Power"),
    ("soulknife", "Soul Blades"): P("Soul Blades"),
    ("college-of-swords", "Blade Flourish"): P("Blade Flourish"),
    ("way-of-the-astral-self", "Visage of the Astral Self"): P("Visage of the Astral Self"),
    ("way-of-the-astral-self", "Body of the Astral Self"): P("Body of the Astral Self"),
    ("way-of-the-astral-self", "Awakened Astral Self"): P("Awakened Astral Self"),
    ("way-of-the-drunken-master", "Tipsy Sway"): P("Tipsy Sway"),
    ("way-of-the-kensei", "Path of the Kensei"): P("Path of the Kensei"),
    ("way-of-the-kensei", "One with the Blade"): P("One with the Blade"),
    ("the-genie", "Genie's Vessel"): P("Genie's Vessel", mode="runin"),
    ("knowledge-domain", "Visions of the Past"): P("Visions of the Past"),
    ("aasimar", "Celestial Revelation"): C("Celestial Revelation"),
}
# a feature that is itself the resource doesn't "cost" it (Ki's text talks about spending ki points)
RESOURCE = {("monk", "Ki"): "ki", ("sorcerer", "Font of Magic"): "sorcery", ("battle-master", "Combat Superiority"): "superiority",
            ("psi-warrior", "Psionic Power"): "psionic", ("soulknife", "Psionic Power"): "psionic", ("cleric", "Channel Divinity"): "channel",
            ("paladin", "Channel Divinity"): "channel", ("bard", "Bardic Inspiration"): "bardic", ("druid", "Wild Shape"): "wildshape"}

# paladin oaths' Channel Divinity features: each option is its own entry ("Channel Divinity: Sacred Weapon")
OATH_CD = P("Channel Divinity", prefix=True)

# ---------- charts ----------

# class table columns shown with a feature: (owner, feature) -> [(heading, normalized table column)]
TABLE_CHARTS = {
    ("barbarian", "Rage"): [("Rages", "rages"), ("Rage damage", "ragedamage")],
    ("monk", "Martial Arts"): [("Martial Arts die", "martialarts")],
    ("monk", "Ki"): [("Ki points", "kipoints")],
    ("monk", "Unarmored Movement"): [("Extra speed", "unarmoredmovement")],
    ("rogue", "Sneak Attack"): [("Sneak Attack", "sneakattack")],
    ("sorcerer", "Font of Magic"): [("Sorcery points", "sorcerypoints")],
    ("warlock", "Eldritch Invocations"): [("Invocations known", "invocationsknown")],
    ("artificer", "Infuse Item"): [("Infusions known", "infusionsknown"), ("Infused items", "infuseditems")],
}


def steps(cols, rows, title=None, note=None):
    """A chart whose values change at the given levels: rows are (level, value, ...)."""
    return {"title": title, "cols": cols, "steps": [list(r) for r in rows], "note": note}


# features that grow in their wording rather than in the class table
SPECS = {
    ("bard", "Bardic Inspiration"): steps(["Inspiration die"], [(1, "1d6"), (5, "1d8"), (10, "1d10"), (15, "1d12")]),
    ("bard", "Song of Rest"): steps(["Extra healing"], [(2, "1d6"), (9, "1d8"), (13, "1d10"), (17, "1d12")]),
    ("cleric", "Channel Divinity"): steps(["Uses between rests"], [(2, "1"), (6, "2"), (18, "3")]),
    ("barbarian", "Brutal Critical"): steps(["Extra weapon dice on a critical hit"], [(9, "1"), (13, "2"), (17, "3")]),
    ("fighter", "Action Surge"): steps(["Uses between rests"], [(2, "1"), (17, "2")]),
    ("fighter", "Indomitable"): steps(["Uses between long rests"], [(9, "1"), (13, "2"), (17, "3")]),
    ("fighter", "Extra Attack"): steps(["Attacks when you take the Attack action"], [(5, "2"), (11, "3"), (20, "4")]),
    ("paladin", "Aura of Protection"): steps(["Aura reach"], [(6, "10 feet"), (18, "30 feet")]),
    ("paladin", "Aura of Courage"): steps(["Aura reach"], [(10, "10 feet"), (18, "30 feet")]),
    ("wizard", "Arcane Recovery"): steps(["Slot levels you recover"], [(l, str((l + 1) // 2)) for l in range(1, 21, 2)],
                                         note="Combined levels of the slots; none can be 6th level or higher."),
    ("warlock", "Mystic Arcanum"): steps(["Arcanum spells"], [(11, "6th"), (13, "6th and 7th"), (15, "6th to 8th"), (17, "6th to 9th")]),
    ("sorcerer", "Metamagic"): steps(["Options known"], [(3, "2"), (10, "3"), (17, "4")]),
    ("battle-master", "Combat Superiority"): steps(["Superiority dice", "Die"],
                                                   [(3, "4", "1d8"), (7, "5", "1d8"), (10, "5", "1d10"), (15, "6", "1d10"), (18, "6", "1d12")]),
    ("battle-master", "Maneuvers"): steps(["Maneuvers known"], [(3, "3"), (7, "5"), (10, "7"), (15, "9")]),
    ("psi-warrior", "Psionic Power"): steps(["Psionic Energy dice", "Die"],
                                            [(3, "4", "1d6"), (5, "6", "1d8"), (9, "8", "1d8"), (11, "8", "1d10"), (13, "10", "1d10"), (17, "12", "1d12")],
                                            note="Dice: twice your proficiency bonus."),
    ("soulknife", "Psionic Power"): steps(["Psionic Energy dice", "Die"],
                                          [(3, "4", "1d6"), (5, "6", "1d8"), (9, "8", "1d8"), (11, "8", "1d10"), (13, "10", "1d10"), (17, "12", "1d12")],
                                          note="Dice: twice your proficiency bonus."),
    ("rune-knight", "Giant's Might"): steps(["Extra damage"], [(3, "1d6"), (10, "1d8"), (18, "1d10")]),
    ("arcane-archer", "Arcane Shot"): steps(["Options known"], [(3, "2"), (7, "3"), (10, "4"), (15, "5"), (18, "6")]),
    ("way-of-the-four-elements", "Elemental Disciplines"): steps(["Disciplines known"], [(3, "2"), (6, "3"), (11, "4"), (17, "5")],
                                                                 note="Counting Elemental Attunement."),
    ("race", "Breath Weapon"): steps(["Damage"], [(1, "2d6"), (6, "3d6"), (11, "4d6"), (16, "5d6")]),
}
# a chart by spell slot rather than by level
SLOT_CHARTS = {
    ("paladin", "Divine Smite"): {"title": "Damage by spell slot", "first": "Slot", "cols": ["Damage", "Undead or fiend"],
                                  "rows": [["1st", "2d8", "3d8"], ["2nd", "3d8", "4d8"], ["3rd", "4d8", "5d8"], ["4th", "5d8", "6d8"], ["5th", "5d8", "6d8"]]},
}
# save DCs worked out like a spell save DC: (owner, feature) -> (heading, ability)
DCS = {
    ("monk", "Ki"): ("Ki save DC", "Wisdom"),
    ("battle-master", "Combat Superiority"): ("Maneuver save DC", "Strength or Dexterity"),
    ("arcane-archer", "Arcane Shot"): ("Arcane Shot save DC", "Intelligence"),
    ("rune-knight", "Rune Carver"): ("Rune save DC", "Constitution"),
    ("psi-warrior", "Psionic Power"): ("Psionic save DC", "Intelligence"),
    ("race", "Breath Weapon"): ("Breath Weapon save DC", "Constitution"),
}

# ---------- spellcasting ----------

FOCUS = {"arcane": "An arcane focus", "holy": "A holy symbol"}
CASTING = {
    "bard": dict(mode="known", focus="A musical instrument", rituals="Bard spells you know that have the ritual tag",
                 change="When you gain a bard level, you can replace one bard spell you know with another you have slots for."),
    "cleric": dict(mode="prepared", formula="level", focus=FOCUS["holy"], rituals="Cleric spells you have prepared that have the ritual tag",
                   change="After a long rest, prepare a new set from the whole cleric list. Domain spells are always prepared and don't count."),
    "druid": dict(mode="prepared", formula="level", focus="A druidic focus", rituals="Druid spells you have prepared that have the ritual tag",
                  change="After a long rest, prepare a new set from the whole druid list. Circle spells are always prepared and don't count."),
    "paladin": dict(mode="prepared", formula="half", focus=FOCUS["holy"], rituals=None,
                    change="After a long rest, prepare a new set from the whole paladin list. Oath spells are always prepared and don't count."),
    "ranger": dict(mode="known", focus=None, rituals=None,
                   change="When you gain a ranger level, you can replace one ranger spell you know with another you have slots for."),
    "sorcerer": dict(mode="known", focus=FOCUS["arcane"], rituals=None,
                     change="When you gain a sorcerer level, you can replace one sorcerer spell you know with another you have slots for."),
    "warlock": dict(mode="known", focus=FOCUS["arcane"], rituals="Only with the Book of Ancient Secrets invocation", pact=True,
                    change="When you gain a warlock level, you can replace one warlock spell you know with another you have slots for."),
    "wizard": dict(mode="prepared", formula="level", focus=FOCUS["arcane"], spellbook=True,
                   rituals="Wizard spells in your spellbook that have the ritual tag, without preparing them",
                   change="After a long rest, prepare a new set from the spells in your spellbook."),
    "artificer": dict(mode="prepared", formula="half", focus="Thieves' tools or artisan's tools; you must have one of them to cast",
                      rituals="Artificer spells you have prepared that have the ritual tag",
                      change="After a long rest, prepare a new set from the whole artificer list. Specialist spells are always prepared and don't count."),
    "eldritch-knight": dict(mode="known", ability="Intelligence", focus=None, rituals=None, list="Eldritch Knight",
                            change="When you gain a fighter level, you can replace one wizard spell you know with another of a level you have slots for.",
                            limits="Abjuration or evocation spells, except the ones you learn at 3rd, 8th, 14th and 20th level, which can be from any school."),
    "arcane-trickster": dict(mode="known", ability="Intelligence", focus=None, rituals=None, list="Arcane Trickster",
                             change="When you gain a rogue level, you can replace one wizard spell you know with another of a level you have slots for.",
                             limits="Enchantment or illusion spells, except the ones you learn at 3rd, 8th, 14th and 20th level, which can be from any school. Mage hand is one of your cantrips."),
}

# ---------- html helpers ----------

LEAD = {"strong", "b", "em", "i"}


def parse(html):
    soup = BeautifulSoup(f"<div>{html or ''}</div>", "html.parser")
    return [n for n in soup.div.contents if not (isinstance(n, NavigableString) and not n.strip())]


def outer(nodes):
    return "".join(str(n) for n in nodes)


def text(n):
    s = n.get_text(" ") if isinstance(n, Tag) else str(n)
    return re.sub(r"\s+", " ", s).strip()


def plain(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()


def same_key(html):
    """Text for telling whether two entries say the same thing: letters and digits only, so the spacing
    around links and the kind of apostrophe don't matter."""
    return re.sub(r"[^a-z0-9]", "", plain(html).lower().replace("’", "'"))


def heading(n):
    return isinstance(n, Tag) and n.name in ("h3", "h4", "h5", "h6")


def runin(n):
    """The bold or italic lead-in of a paragraph ("Bear." -> ("Bear", has_em)), or None."""
    if not (isinstance(n, Tag) and n.name == "p"):
        return None
    lead, em, rest = "", False, None
    for c in n.contents:
        if isinstance(c, NavigableString):
            if not c.strip():
                lead += c
                continue
            rest = str(c)
            break
        if c.name not in LEAD:
            rest = text(c)
            break
        lead += c.get_text()
        em = em or c.name in ("em", "i") or bool(c.find(["em", "i"]))
    lead = re.sub(r"\s+", " ", lead).strip()
    if not lead or len(lead) > 80 or lead.lower().startswith(("prerequisite", "item:")):
        return None
    if lead.endswith((".", ":")):
        return lead.rstrip(".: ").strip(), em
    if rest is not None and rest.lstrip().startswith((".", ":")):
        return lead, em
    return None


def drop_lead(p):
    """A copy of a paragraph without its lead-in."""
    p = copy.copy(p)
    while p.contents:
        c = p.contents[0]
        if isinstance(c, NavigableString):
            if c.strip():
                s = re.sub(r"^\s*[.:]\s*", "", str(c))
                c.replace_with(s)
                break
            c.extract()
            continue
        if c.name in LEAD:
            c.extract()
            continue
        break
    return p


def level_in_name(name):
    """'Breath of Winter (17th Level Required)' -> ('Breath of Winter', 17)."""
    m = re.match(rf"^(.*?)\s*\((?:{ORD})[ -]level\b[^)]*\)\s*$", name, re.I)
    return (m.group(1), int(m.group(2))) if m else (name, None)


def split_options(nodes, how):
    """Cut a feature's nodes into the text it keeps and its options: (intro nodes, [(name, nodes)])."""
    mode = how.get("mode") or ("h" if any(heading(n) for n in nodes) else "runin")
    only = how.get("only")
    intro, opts, cur = [], [], None
    for n in nodes:
        if mode == "h" and heading(n):
            cur = [text(n), []]
            opts.append(cur)
            continue
        if mode == "runin":
            ri = runin(n)
            if ri and (not only or ri[0] in only):
                cur = [ri[0], [drop_lead(n)]]
                opts.append(cur)
                continue
            if heading(n):
                cur = None             # a heading ends an option; what follows is the feature's own text
        (cur[1] if cur else intro).append(n)
    return intro, [(name, ns) for name, ns in opts]


def take_prereq(nodes):
    """Pull a 'Prerequisite: ...' line out of an option's nodes."""
    pre, out = None, []
    for n in nodes:
        t = text(n) if isinstance(n, Tag) else ""
        if pre is None and isinstance(n, Tag) and n.name == "p" and re.match(r"^Prerequisites?:", t):
            pre = re.sub(r"^Prerequisites?:\s*", "", t).strip()
            continue
        out.append(n)
    return pre, out


# ---------- tags read from the text ----------

def tags(html):
    t = plain(html)
    low = t.lower()
    out = {}
    act = []
    if re.search(r"\b(?:as an action|use your action|use an action|uses? (?:its|your) action to|take an action to)\b", low):
        act.append("action")
    if re.search(r"\b(?:as|use|uses|using|take|spend|with) (?:a|your) bonus action\b", low):
        act.append("bonus")
    if re.search(r"\b(?:your|its|a) reaction\b|\bas a reaction\b", low):
        act.append("reaction")
    out["action"] = act
    if re.search(r"finish(?:es)? a short or long rest", low):
        out["recharge"] = "short"
    elif re.search(r"finish(?:es)? a long rest", low):
        out["recharge"] = "long"
    elif re.search(r"\b(?:at|next) dawn\b", low):
        out["recharge"] = "dawn"
    m = re.search(r"a number of times equal to (?:your |its )?(proficiency bonus|(?:strength|dexterity|constitution|intelligence|wisdom|charisma) modifier)", low)
    if m:
        out["uses"] = "Proficiency bonus times" if m.group(1) == "proficiency bonus" else f"{m.group(1).split()[0].capitalize()} modifier times (at least once)"
    elif re.search(r"\bonce you use this (?:feature|trait|ability|invocation|option|power|rune|property|benefit|action)\b|\bonce you (?:do so|use it)\b", low):
        out["uses"] = "Once"
    cost = []
    m = re.search(r"\bspend(?:ing)? (\d+|one|two|three|four|five|six|seven|eight|nine|ten|\w+ or more|additional) ki points?\b", low)
    if m or re.search(r"\bspend(?:ing)? (?:a|1|one) ki point\b", low):
        num = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6"}.get(m.group(1), m.group(1)) if m else "1"
        cost.append(("ki", f"{num} ki point" + ("" if num == "1" else "s") if num.isdigit() else "Ki points"))
    if re.search(r"\bspend (?:\d+|one|two|three|a number of) (?:additional )?sorcery points?\b|\bsorcery points? (?:to|equal)\b", low):
        m = re.search(r"\bspend (\d+) sorcery points?\b", low)
        cost.append(("sorcery", f"{m.group(1)} sorcery point" + ("" if m.group(1) == "1" else "s") if m else "Sorcery points"))
    if re.search(r"\bexpend(?:ing)? (?:one|a|1) superiority dice?\b|\bsuperiority die\b", low):
        cost.append(("superiority", "1 superiority die"))
    if re.search(r"\b(?:use|expend) your channel divinity\b|\buse of your channel divinity\b", low):
        cost.append(("channel", "Channel Divinity"))
    if re.search(r"\bexpend(?:ing)? (?:one|a) use of your bardic inspiration\b|\buse of bardic inspiration\b", low):
        cost.append(("bardic", "1 use of Bardic Inspiration"))
    if re.search(r"\bexpend(?:ing)? (?:one|a|two) uses? of (?:your )?wild shape\b|\buses? of your wild shape\b", low):
        cost.append(("wildshape", "Wild Shape"))
    if re.search(r"\bexpend(?:ing)? (?:one|a|1) psionic energy die\b|\bpsionic energy die\b", low):
        cost.append(("psionic", "1 Psionic Energy die"))
    if re.search(r"\bexpend(?:ing)? (?:a|one) spell slot\b|\bexpend(?:ing)? a .{0,20}spell slot\b", low):
        cost.append(("slot", "A spell slot"))
    if re.search(r"\bexpend(?:s|ing)? (?:one|a|two|\w+) (?:of (?:its|your) )?hit dice?\b|\bspend (?:one|a) hit die\b", low):
        cost.append(("hitdie", "Hit Dice"))
    out["cost"] = cost
    return out


# ---------- class tables ----------

def norm(h):
    return re.sub(r"[^a-z0-9]", "", h.lower())


def read_table(html):
    """{normalized column: {level: value}} from a class table (header row has a Level cell)."""
    soup = BeautifulSoup(html or "", "html.parser")
    table = soup.find("table")
    if table is None:
        return {}
    head, cols = None, {}
    for tr in table.find_all("tr"):
        cells = [text(c) for c in tr.find_all(["th", "td"])]
        if head is None:
            if any(norm(c) in ("level", "classlevel", "fighterlevel", "roguelevel") for c in cells):
                head = [norm(c) for c in cells]
            continue
        if not cells:
            continue
        m = re.match(ORD, cells[0])
        if not m or len(cells) != len(head):
            continue
        lv = int(m.group(1))
        for h, v in zip(head[1:], cells[1:]):
            cols.setdefault(h, {})[lv] = v
    return cols


def ranges(levels, start=1, end=20):
    """[(from, to)] for the levels at which a chart's values change."""
    pts = sorted(set(l for l in levels if start <= l <= end))
    return [(a, (pts[i + 1] - 1 if i + 1 < len(pts) else end)) for i, a in enumerate(pts)]


def range_label(a, b):
    return ordinal(a) if a == b else f"{ordinal(a)}–{ordinal(b)}"


def table_chart(cols, wanted, start, title=None, note=None):
    """A chart of class table columns from `start`, one row per run of identical values."""
    got = [(label, cols[k]) for label, k in wanted if k in cols]
    if not got:
        return None
    rows, prev = [], None
    for lv in range(start, 21):
        vals = [col.get(lv, "—") for _, col in got]
        if vals != prev:
            rows.append([lv, lv, *vals])
            prev = vals
        else:
            rows[-1][1] = lv
    return {"title": title, "first": "Level", "cols": [label for label, _ in got],
            "rows": [[range_label(a, b), *v] for a, b, *v in rows], "note": note}


def steps_chart(spec, start=1):
    pts = ranges([s[0] for s in spec["steps"]], start)
    by = {s[0]: s[1:] for s in spec["steps"]}
    return {"title": spec.get("title"), "first": "Level", "cols": spec["cols"],
            "rows": [[range_label(a, b), *by[a]] for a, b in pts], "note": spec.get("note")}


# ---------- building entries ----------

class Builder:
    def __init__(self, classes, races):
        self.classes, self.races = classes, races
        self.by_id = {c["id"]: c for c in classes}
        self.out, self.used, self.notes = [], set(), []
        self.option_keys = {}          # (group, name, text) -> option record, for merging identical choices
        self.seen_specs = set()

    def new_id(self, base):
        i, n = base, 2
        while i in self.used:
            i, n = f"{base}-{n}", n + 1
        self.used.add(i)
        return i

    # one feature (class, subclass or optional) and its options
    def feature(self, owner, f, kind, section, extra_options=()):
        cls = owner if owner["kind"] == "class" else self.by_id.get(owner["classId"])
        key = (owner["id"], f["name"])
        how = SPLIT.get(key) or (OATH_CD if cls and cls["id"] == "paladin" and owner["kind"] == "subclass" and f["name"] == "Channel Divinity" else None)
        nodes = parse(f["html"])
        opts = []
        if how and how.get("own", True):
            nodes, opts = split_options(nodes, how)
        rec = {
            "id": self.new_id(f"{owner['id']}-{slugify(f['name'])}"),
            "name": f["name"], "kind": kind, "source": f.get("source") or owner["source"],
            "classIds": [cls["id"]] if cls else [], "subclassIds": [owner["id"]] if owner["kind"] == "subclass" else [],
            "owner": owner["id"], "ownerName": owner["name"], "className": cls["name"] if cls else "",
            "featureName": f["name"],
            "level": f["level"] or 1, "levelKind": "class", "html": outer(nodes), "section": section,
        }
        if f.get("levels"):
            rec["levels"] = f["levels"]
        rec.update(tags(rec["html"]))
        if key in RESOURCE:
            rec["cost"] = [c for c in rec["cost"] if c[0] != RESOURCE[key]]
        self.charts(rec, owner, f, cls)
        if owner["id"] in CASTING and f["name"] in ("Spellcasting", "Pact Magic"):
            self.casting(rec, owner, f, cls)
        self.out.append(rec)
        group = how["group"] if how else None
        options = [(name, ns, rec["source"]) for name, ns in opts] + list(extra_options)
        if how and how["choice"]:
            options.sort(key=lambda o: level_in_name(o[0])[0])      # choices from several books: A to Z
        if options and not how:
            self.notes.append(f"choices without a SPLIT entry: {key}")
        if how:
            rec["options"] = []
            rec["optionsAre"] = "choices" if how["choice"] else "parts"
            for name, ns, src in options:
                o = self.option(rec, how, name, ns, src, section)
                if o["id"] not in rec["options"]:
                    rec["options"].append(o["id"])
        return rec

    def option(self, parent, how, name, nodes, source, section):
        name, lv = level_in_name(name)
        prereq, nodes = take_prereq(nodes)
        if lv is None and prereq:
            m = re.search(rf"\b{ORD}[ -]level\b", prereq, re.I)
            lv = int(m.group(1)) if m else None
        group = how["group"]
        full = f"{group}: {name}" if how.get("prefix") and not name.startswith(group) else name
        html = outer(nodes)
        k = (group, full, same_key(html))
        if k in self.option_keys:                      # the same choice offered by another class
            o = self.option_keys[k]
            for f in ("classIds", "subclassIds"):
                o[f] += [x for x in parent[f] if x not in o[f]]
            o["parents"].append(parent["id"])
            o["sources"] = sorted(set(o["sources"]) | {source, parent["source"]})
            o["owners"].append({"id": parent["owner"], "name": parent["ownerName"], "level": lv or parent["level"]})
            o["level"] = min(o["level"], lv or parent["level"])
            if len(set(o["classIds"])) > 1:
                o["section"] = group + "s"
            return o
        base = slugify(full if full.lower().startswith(group.lower()) else f"{group} {name}")
        o = {
            "id": self.new_id(base), "name": full, "kind": "option", "source": source, "sources": [source],
            "group": group, "choice": how["choice"], "parent": parent["id"], "parents": [parent["id"]],
            "classIds": list(parent["classIds"]), "subclassIds": list(parent["subclassIds"]), "races": list(parent.get("races", [])),
            "owner": parent["owner"], "ownerName": parent["ownerName"], "className": parent.get("className", ""),
            "owners": [{"id": parent["owner"], "name": parent["ownerName"], "level": lv or parent["level"]}],
            "level": lv or parent["level"], "levelKind": parent["levelKind"], "html": html, "section": section,
        }
        if prereq:
            o["prereq"] = prereq
        o.update(tags(html))
        self.option_keys[k] = o
        self.out.append(o)
        return o

    def charts(self, rec, owner, f, cls):
        key = (owner["id"], f["name"])
        rkey = ("race", f["name"]) if owner["kind"] in ("race", "subrace") else None
        charts = []
        if key in TABLE_CHARTS and cls:
            c = table_chart(read_table(cls["tableHtml"]), TABLE_CHARTS[key], rec["level"])
            if c:
                charts.append(c)
            self.seen_specs.add(("t",) + key)
        for k in (key, rkey):
            if k in SPECS:
                charts.append(steps_chart(SPECS[k], rec["level"]))
                self.seen_specs.add(("s",) + k)
            if k in SLOT_CHARTS:
                charts.append(dict(SLOT_CHARTS[k], note=None))
                self.seen_specs.add(("l",) + k)
            if k in DCS:
                rec["dc"] = {"label": DCS[k][0], "ability": DCS[k][1]}
                self.seen_specs.add(("d",) + k)
        if charts:
            rec["charts"] = charts

    def casting(self, rec, owner, f, cls):
        spec = dict(CASTING[owner["id"]])
        ability = spec.pop("ability", None) or cls["spellAbility"]
        start = f["level"] or 1
        if owner["kind"] == "subclass":       # Arcane Trickster's table is in the feature, Eldritch Knight's in the intro
            table = next((t for t in (read_table(h) for h in (f["html"], owner.get("intro"), owner.get("spellTable"))) if "spellsknown" in t), {})
        else:
            table = read_table(cls["tableHtml"])
        charts = []
        known = [("Cantrips known", "cantripsknown"), ("Spells known", "spellsknown")]
        c = table_chart(table, known, start, title="Cantrips and spells known" if "spellsknown" in table else "Cantrips known")
        if c:
            charts.append(c)
        if spec.get("pact"):
            c = table_chart(table, [("Spell slots", "spellslots"), ("Slot level", "slotlevel")], start, title="Pact Magic slots",
                            note="All your slots are the same level, and they come back after a short or long rest.")
        else:
            c = table_chart(table, [(ordinal(n), ordinal(n).lower()) for n in range(1, 10)], start, title="Spell slots per spell level")
        if c:
            charts.append(c)
        rec["casting"] = dict(spec, ability=ability, start=start,
                              listHref="#/spells?class=" + (spec.pop("list", None) or cls["name"]).replace(" ", "+") + "&sort=level")
        rec["casting"].pop("list", None)
        rec["charts"] = charts
        for k in ("action", "uses", "recharge"):
            rec.pop(k, None)
        rec["action"], rec["cost"] = [], []

    # ---------- classes ----------

    def run_classes(self):
        cls_list = [c for c in self.classes if c["kind"] == "class" and c["id"] != "artificer-erlw"]
        subs_of = {c["id"]: sorted([s for s in self.classes if s["kind"] == "subclass" and s.get("classId") == c["id"]], key=lambda s: s["name"])
                   for c in cls_list}
        # choices that live outside the feature that offers them
        extra = {}
        for c in cls_list:
            for o in c.get("optional") or []:
                into = OPTIONAL_INTO.get((c["id"], o["name"]))
                if into:
                    how = SPLIT[into]
                    _, opts = split_options(parse(o["html"]), how)
                    extra.setdefault(into, []).extend((n, ns, "TCE") for n, ns in opts)
            for x in c.get("extras") or []:
                into = EXTRAS_INTO.get((c["id"], x["title"]))
                if into:
                    how = SPLIT[into]
                    nodes = parse(x["html"])
                    _, opts = split_options(nodes, dict(how, mode="h"))
                    extra.setdefault(into, []).extend((n, ns, x["source"]) for n, ns in opts)
        for c in cls_list:
            section = c["name"]
            feats = [(f, "class") for f in c["features"]] + [(dict(o, source="TCE"), "optional") for o in c.get("optional") or []]
            feats.sort(key=lambda p: (p[0]["level"] or 1))
            for f, kind in feats:
                if f["name"] in SKIP_NAMES or (kind == "class" and f["name"] == c.get("subclassTitle")):
                    for part in PROMOTE.get((c["id"], f["name"]), []):
                        nodes = parse(f["html"])
                        _, secs = split_options(nodes, {"mode": "h"})
                        for name, ns in secs:
                            if name == part:
                                self.feature(c, {"name": name, "level": f["level"], "html": outer(ns)}, "class", section)
                    continue
                if kind == "optional" and (SKIP_OPTIONAL.match(f["name"]) or (c["id"], f["name"]) in OPTIONAL_INTO):
                    continue
                self.feature(c, f, kind, section, extra.get((c["id"], f["name"]), ()))
            for s in subs_of[c["id"]]:
                for f in s["features"]:
                    if f["name"] in SKIP_NAMES:
                        continue
                    self.feature(s, dict(f, source=s["source"]), "subclass", section, extra.get((s["id"], f["name"]), ()))

    # ---------- races ----------

    def run_races(self):
        merged = {}                    # (name, text) -> trait record
        for r in self.races:
            traits = self.race_traits(r)
            for name, nodes, opts in traits:
                html = outer(nodes)
                k = (name, same_key(html))
                if k in merged:
                    t = merged[k]
                    if r["id"] not in t["races"]:
                        t["races"].append(r["id"])
                        t["sources"] = sorted(set(t["sources"]) | {r["source"]})
                    continue
                t = {"id": None, "name": name, "kind": "race", "source": r["source"], "sources": [r["source"]], "races": [r["id"]],
                     "classIds": [], "subclassIds": [], "owner": r["id"], "ownerName": r["name"], "featureName": name,
                     "level": 1, "levelKind": "character", "html": html, "section": "Racial traits"}
                low = plain(html).lower()
                m = re.match(rf"^(?:starting at|at|when you reach) {ORD} level", low)
                if m:
                    t["level"] = int(m.group(1))
                later = sorted({int(x) for x in re.findall(rf"\b(?:reach|at) {ORD} level", low)} | {t["level"]})
                if len(later) > 1:
                    t["levels"] = later
                t.update(tags(html))
                self.charts(t, {"id": r["id"], "kind": r["kind"]}, {"name": name}, None)
                merged[k] = t
                t["_opts"] = opts
        names = {}
        for t in merged.values():
            names.setdefault(t["name"], []).append(t)
        for t in merged.values():
            base = slugify(t["name"]) if len(names[t["name"]]) == 1 else f"{slugify(t['name'])}-{t['races'][0]}"
            t["id"] = self.new_id(base)
            opts = t.pop("_opts")
            self.out.append(t)
            how = SPLIT.get((t["races"][0], t["name"]))
            if opts and how:
                t["options"], t["optionsAre"] = [], "choices" if how["choice"] else "parts"
                for name, ns in opts:
                    o = self.option(t, how, name, ns, t["source"], "Racial traits")
                    o["level"] = t["level"]
                    t["options"].append(o["id"])

    def race_traits(self, r):
        """[(name, nodes, options)] for a race record's own traits, in order."""
        wanted = set(r.get("traits") or []) | {"Darkvision", "Superior Darkvision"}
        nodes = parse(r["html"])
        out, cur, pending = [], None, None
        for i, n in enumerate(nodes):
            ri = runin(n)
            if ri:
                name, em = ri
                if cur and not em and re.search(r"choose one of|options below|following options", plain(outer(cur[1])).lower()):
                    cur[2].append((name, [drop_lead(n)]))       # a choice inside the trait (Celestial Revelation)
                    continue
                if name in wanted and name not in ("Feat", "Extra Language", "Languages"):
                    cur = [name, [drop_lead(n)], []]
                    if pending is not None and name.lower() in text(pending).lower():
                        cur[1].insert(0, pending)              # a table captioned with this trait's name, just before it
                    pending = None
                    out.append(cur)
                else:
                    cur = None                                  # age, size, speed, languages ...
                continue
            if isinstance(n, Tag) and n.name == "table":
                nxt = next((m for m in nodes[i + 1:] if runin(m)), None)
                cap = text(n.find("caption")) if n.find("caption") else ""
                if nxt and cap and runin(nxt)[0].lower() in cap.lower():
                    pending = n                                 # belongs to the next trait
                    continue
            if heading(n):
                cur = None
                continue
            if cur:
                if cur[2]:
                    cur[2][-1][1].append(n)
                else:
                    cur[1].append(n)
        return [(name, ns, opts) for name, ns, opts in out]


def main():
    data_dir = os.path.abspath(sys.argv[1])
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(data_dir, "features.json")
    load = lambda f: json.load(open(os.path.join(data_dir, f), encoding="utf-8"))
    b = Builder(load("classes.json"), load("races.json"))
    b.run_classes()
    b.run_races()
    recs = b.out
    for i, r in enumerate(recs):
        r["order"] = i
        if not r.get("sources"):
            r["sources"] = [r["source"]]
    # sections: each class's own entries, then choices shared by several classes, then racial traits
    rank = {c["name"]: k for k, c in enumerate(c for c in b.classes if c["kind"] == "class")}
    for s in dict.fromkeys(r["section"] for r in recs):
        rank.setdefault(s, len(rank) + (1000 if s == "Racial traits" else 0))
    recs.sort(key=lambda r: (rank[r["section"]], r["order"]))
    for i, r in enumerate(recs):
        r["order"] = i
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(recs, fh, ensure_ascii=False, separators=(",", ":"))
    from collections import Counter
    kinds = Counter(r["kind"] for r in recs)
    print(f"features: {len(recs)}  {dict(kinds)}  options by group: {dict(Counter(r['group'] for r in recs if r['kind'] == 'option'))}")
    every = {("t",) + k for k in TABLE_CHARTS} | {("s",) + k for k in SPECS} | {("l",) + k for k in SLOT_CHARTS} | {("d",) + k for k in DCS}
    missed = sorted(every - b.seen_specs)
    if missed:
        print("  charts not matched to a feature:", missed)
    for n in b.notes:
        print("  " + n)
    unused = sorted(set(SPLIT) - {(r["owner"], r["featureName"]) for r in recs if r.get("options") is not None})
    if unused:
        print("  SPLIT entries not used:", unused)


if __name__ == "__main__":
    main()
