"""Extract every creature stat block, plus its lore, into structured JSON.

usage: python3 -I extract_monsters.py <source_root> <monsters.json> <lore.json>

Lore model: every heading section of a page is a potential lore record. A record's
text is the section's own content plus any sub-sections that hold no stat blocks
(so "Lair Actions" / "Regional Effects" stay with their dragon). Sub-sections that
hold stat blocks become their own records. Each creature lists the records it sits
inside, innermost first.

Pages come from the saved books and from the books kept in tools/books (Zeitgeist).
"""
import copy
import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ddb import (BOOKS, CLASH_LABEL, CONDITIONS, DAMAGE, book_pages, clash_name, clean_html, conditions_caused,
                 damage_types, ddb_slug, heading_level, load_article, norm_name, page_path, slugify, text_of)

ROOT, OUT, LORE_OUT = sys.argv[1], sys.argv[2], sys.argv[3]

# Pages to skip entirely: Tasha's summon spirits live inside their spells.
SKIP_PAGES = {("TCE", "Magical Miscellany")}
# When the same creature (same D&D Beyond id) appears twice, keep the first source in this order.
SOURCE_PRIORITY = ["MM", "MPMM", "ERLW", "TCE", "DMG", "XGE", "PHB", "ZG"]

SIZES = ["Tiny", "Small", "Medium", "Large", "Huge", "Gargantuan"]
TYPES = ["aberration", "beast", "celestial", "construct", "dragon", "elemental", "fey", "fiend",
         "giant", "humanoid", "monstrosity", "ooze", "plant", "undead"]
SENSES = ["blindsight", "darkvision", "tremorsense", "truesight"]
ABBR = {"str": "str", "dex": "dex", "con": "con", "int": "int", "wis": "wis", "cha": "cha"}
LABELS = [  # (regex at start of a stat line, field)
    (r"Armor Class|Armor", "ac"), (r"Hit Points?", "hp"), (r"Speed", "speed"),
    (r"Saving Throws", "saves"), (r"Skills", "skills"),
    (r"Damage Vulnerabilit(?:y|ies)", "vuln"), (r"Damage Resistances?", "resist"),
    (r"Damage Immunities", "immune"), (r"Condition Immunities", "condImmune"),
    (r"Immunities", "immunities"), (r"Senses?", "senses"), (r"Languages", "languages"),
    (r"Challenge", "challenge"), (r"Proficiency Bonus", "pb"),
    (r"Equipment", "equipment"),        # Zeitgeist's stat blocks list what the creature carries
]
LANG_STOP = {"Common plus", "Telepathy", "Understands", "Any", "The", "It", "Its", "Plus", "Speaks",
             "Can", "But", "Usually", "Knew", "Life", "One", "Two", "Three", "Four", "Five", "All",
             "Languages", "Language", "Creator", "Master", "Most", "Other", "Up", "Choice", "And",
             "Or", "Of", "In", "With", "You", "Speak", "Cant", "Can't", "Doesn't", "Ft", "Varies",
             "None", "See", "Below", "Those", "That", "Summoner", "Commands", "Understand", "Mimicry"}


# ---------- small parsers ----------

def cr_number(cr):
    if cr in (None, "", "—", "-"):
        return None
    if "/" in cr:
        a, b = cr.split("/")
        return int(a) / int(b)
    return float(cr)


def pb_for(crn):
    if crn is None:
        return None
    for top, pb in [(4, 2), (8, 3), (12, 4), (16, 5), (20, 6), (24, 7), (28, 8)]:
        if crn <= top:
            return pb
    return 9


def parse_meta(t):
    out = {"size": [], "type": None, "tags": [], "alignment": "", "swarm": False}
    # split "Medium humanoid (human, shapechanger), lawful evil" at the last comma outside parentheses
    depth, cut = 0, None
    for i, ch in enumerate(t):
        depth += ch == "("
        depth -= ch == ")"
        if ch == "," and depth == 0:
            cut = i
    head, align = (t[:cut], t[cut + 1:]) if cut is not None else (t, "")
    out["size"] = [s for s in SIZES if re.search(rf"\b{s}\b", head.split(" swarm of ")[0], re.I)]
    if re.search(r"swarm of", head, re.I):
        out["swarm"] = True
    low = head.lower()
    for ty in TYPES:
        if re.search(rf"\b{ty}s?\b", low.split("swarm of")[-1] if out["swarm"] else low):
            out["type"] = ty
            break
    tm = re.search(r"\(([^)]*)\)", head)
    if tm:
        out["tags"] = [x.strip().lower() for x in re.split(r",|\bor\b", tm.group(1)) if x.strip()]
    out["alignment"] = re.sub(r"^typically\s+", "", align.strip(), flags=re.I).lower()
    return out


def align_tags(a):
    a = a.lower()
    if not a or "unaligned" in a:
        return ["unaligned"]
    tags = set()
    if "any" in a:
        tags.add("any")
    for w in ("lawful", "chaotic", "good", "evil"):
        if re.search(rf"(?<!non-)\b{w}\b", a):
            tags.add(w)
    if re.search(r"\bneutral\b", a):
        tags.add("neutral")
    if "non-good" in a:
        tags.update({"neutral", "evil"})
    if "non-lawful" in a:
        tags.update({"neutral", "chaotic"})
    if "non-chaotic" in a:
        tags.update({"neutral", "lawful"})
    if "non-evil" in a:
        tags.update({"neutral", "good"})
    if a.startswith("any alignment") or a == "any":
        tags = {"any"}
    return sorted(tags)


def first_int(s):
    m = re.search(r"\d[\d,]*", s or "")
    return int(m.group(0).replace(",", "")) if m else None


def parse_speed(s):
    low = s.lower()
    sp = {"walk": None}
    m = re.match(r"\s*(\d+)\s*ft", low)
    if m:
        sp["walk"] = int(m.group(1))
    for mode in ("fly", "swim", "climb", "burrow"):
        m = re.search(rf"\b{mode}\s+(\d+)\s*ft", low)
        if m:
            sp[mode] = int(m.group(1))
    sp["hover"] = "hover" in low
    return sp


def parse_mods(s, keys=None):
    out = {}
    for m in re.finditer(r"([A-Z][A-Za-z']+(?: (?:of )?[A-Z][a-z]+)*)\s*([+\-−]\s?\d+)", s):
        k = m.group(1).lower()
        if keys:
            k = keys.get(k[:3], None)
            if not k:
                continue
        out[k] = int(m.group(2).replace("−", "-").replace(" ", ""))
    return out


def parse_languages(s):
    telepathy = first_int(re.search(r"telepathy\s*\d+", s, re.I).group(0)) if re.search(r"telepathy\s*\d+", s, re.I) else None
    t = re.sub(r"\([^)]*\)", "", s)
    found = []
    for m in re.finditer(r"\b([A-Z][a-z'\-]+(?: [A-Z][a-z'\-]+)?)\b", t):
        name = m.group(1)
        if name in LANG_STOP or name.split()[0] in LANG_STOP:
            continue
        if name.lower() in ("thieves'", "thieves"):
            name = "Thieves' cant"
        found.append(name)
    if re.search(r"thieves' cant", t, re.I) and "Thieves' cant" not in found:
        found.append("Thieves' cant")
    return sorted(set(found)), telepathy


def item_name(p):
    """Name of a trait/action paragraph: its leading bold or italic run."""
    for el in p.descendants:
        if getattr(el, "name", None) in ("strong", "b", "em", "i") or (
                getattr(el, "name", None) == "span" and re.search(r"Bold|Inline-Subhead|Italic", " ".join(el.get("class") or []))):
            t = text_of(el)
            if t:
                return t.rstrip(".").strip()
        if isinstance(el, str) and el.strip():
            return None
    return None


def base_trait(name):
    """'Legendary Resistance (3/Day)' -> 'Legendary Resistance'; 'Bite. Melee Weapon Attack:' -> 'Bite'."""
    n = re.split(r"\.(?:\s|$)", name or "")[0]
    return re.sub(r"\s*\((?:[^)]*)\)", "", n).strip()


SECTION_NORM = {"action": "actions", "actions": "actions", "bonus action": "bonusActions",
                "bonus actions": "bonusActions", "reaction": "reactions", "reactions": "reactions",
                "legendary actions": "legendary", "mythic actions": "mythic", "lair actions": "lairActions"}


def parse_statblock(sb):
    title = sb.select_one(".Stat-Block-Styles_Stat-Block-Title")
    a = title.find("a") if title else None
    slug, ddb_id = ddb_slug(a.get("href")) if a else (None, None)
    rec = {"name": text_of(title) if title else "Unknown", "ddbId": ddb_id, "_slug": slug}
    meta = sb.select_one(".Stat-Block-Styles_Stat-Block-Metadata")
    rec.update(parse_meta(text_of(meta) if meta else ""))
    rec["alignTags"] = align_tags(rec["alignment"])

    data, body_ps, section = {}, defaultdict(list), "traits"
    for p in sb.find_all(["p", "div"], recursive=False):
        cls = " ".join(p.get("class") or [])
        t = text_of(p)
        if "stat-block-ability-scores" in cls:
            scores = {}
            for st in p.select(".stat-block-ability-scores-stat"):
                k = text_of(st.select_one(".stat-block-ability-scores-heading")).lower()
                v = first_int(text_of(st.select_one(".stat-block-ability-scores-score")))
                scores[k] = v
            rec["abilities"] = scores
            continue
        if "Stat-Block-Heading" in cls:
            section = SECTION_NORM.get(t.lower(), "actions" if t.lower().startswith("actions") else slugify(t))
            continue
        if "Stat-Block-Data" in cls:
            for rx, field in LABELS:
                m = re.match(rf"^({rx})\b\s*(.*)$", t)
                if m:
                    data[field] = m.group(2).strip()
                    # MPMM puts the proficiency bonus on the Challenge line
                    if field == "challenge":
                        pm = re.search(r"Proficiency Bonus\s*([+\-−]?\d+)", m.group(2))
                        if pm:
                            data["pb"] = pm.group(1)
                    break
            else:
                body_ps[section].append(p)   # a mis-styled trait line
            continue
        if "Stat-Block-Body" in cls or "Stat-Block-Hanging" in cls or p.name == "p":
            body_ps[section].append(p)

    rec["acText"] = data.get("ac", "")
    rec["ac"] = first_int(rec["acText"])
    hp = data.get("hp", "")
    m = re.match(r"^(\d+)\s*\(([^)]*)\)", hp)
    rec["hp"] = int(m.group(1)) if m else None
    rec["hpFormula"] = m.group(2).replace("−", "-") if m else None
    rec["hpText"] = hp
    rec["speedText"] = data.get("speed", "")
    rec["speed"] = parse_speed(rec["speedText"])
    rec["saves"] = parse_mods(data.get("saves", ""), ABBR)
    rec["skills"] = parse_mods(data.get("skills", ""))
    imm_all = data.get("immunities", "")
    for field in ("vuln", "resist", "immune"):
        txt = data.get(field, "") + (" " + imm_all if field == "immune" else "")
        rec[field] = [d for d in DAMAGE if re.search(rf"\b{d}\b", txt.lower())]
        rec[field + "Text"] = data.get(field, "")
    rec["nonmagicalWeapons"] = bool(re.search(r"nonmagical", data.get("resist", "") + data.get("immune", ""), re.I))
    cond_txt = (data.get("condImmune", "") + " " + imm_all).lower()
    rec["condImmune"] = [c for c in CONDITIONS if re.search(rf"\b{c}\b", cond_txt)]
    senses_txt = data.get("senses", "")
    rec["sensesText"] = senses_txt
    rec["senses"] = {s: first_int(re.search(rf"{s}\s*\d+", senses_txt, re.I).group(0)) for s in SENSES
                     if re.search(rf"{s}\s*\d+", senses_txt, re.I)}
    pp = re.search(r"passive Perception\s*(\d+)", senses_txt, re.I)
    rec["passive"] = int(pp.group(1)) if pp else None
    rec["languagesText"] = data.get("languages", "")
    rec["languages"], rec["telepathy"] = parse_languages(rec["languagesText"])
    ch = data.get("challenge", "")
    cm = re.match(r"^\s*(\d+/\d+|\d+|—|-)", ch)
    rec["cr"] = cm.group(1) if cm and cm.group(1) not in ("—", "-") else None
    rec["crNum"] = cr_number(rec["cr"])
    xm = re.search(r"\(([\d,]+)\s*XP", ch)
    rec["xp"] = int(xm.group(1).replace(",", "")) if xm else None
    pb = data.get("pb")
    rec["pb"] = int(pb.replace("−", "-")) if pb and re.match(r"^[+\-−]?\d+$", pb) else pb_for(rec["crNum"])
    rec["noCR"] = rec["cr"] is None      # class companions and creatures summoned by items

    # traits / actions
    items = {}
    for sec, ps in body_ps.items():
        items[sec] = [n for n in (item_name(p) for p in ps) if n]
    rec["traits"] = sorted({base_trait(n) for n in items.get("traits", []) if len(base_trait(n)) < 40})
    rec["legendary"] = bool(body_ps.get("legendary"))
    rec["mythic"] = bool(body_ps.get("mythic"))
    rec["hasBonusActions"] = bool(body_ps.get("bonusActions"))
    rec["hasReactions"] = bool(body_ps.get("reactions"))
    all_names = [n for v in items.values() for n in v]
    rec["legendaryResistance"] = any(n.startswith("Legendary Resistance") for n in all_names)
    sc = [n for n in all_names if "spellcasting" in n.lower()]
    rec["spellcaster"] = bool(sc)
    rec["innateSpellcasting"] = any("innate" in n.lower() for n in sc)
    rec["multiattack"] = any(n.startswith("Multiattack") for n in all_names)

    body_nodes = [p for ps in body_ps.values() for p in ps]
    body_text = " ".join(text_of(p) for p in body_nodes)
    low = body_text.lower()
    atk = set()
    for m in re.finditer(r"(melee or ranged|melee|ranged) (weapon|spell) attack", low):
        kinds = ["melee", "ranged"] if m.group(1) == "melee or ranged" else [m.group(1)]
        for k in kinds:
            atk.add(f"{k} {m.group(2)}")
    rec["attackTypes"] = sorted(atk)
    # damage it deals: drop sentences about the creature itself taking damage
    # ("The vampire takes 20 acid damage ... running water")
    name_words = "|".join(re.escape(w) for w in rec["name"].lower().split() if len(w) > 2) or "creature"
    self_harm = re.compile(rf"\bthe (?:\w+ )?(?:{name_words})\b[^.]{{0,100}}\btakes?\b")
    dealt_text = " ".join(s for s in re.split(r"(?<=[.!?])\s+", low) if not self_harm.search(s))
    rec["damageDealt"] = damage_types(dealt_text, [p for p in body_nodes if p in body_ps.get("actions", [])])
    rec["savesForced"] = sorted({m.group(1).lower() for m in re.finditer(
        r"DC \d+ (Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma) saving throw", body_text)})
    rec["conditionsInflicted"] = conditions_caused(body_nodes)
    rec["spells"] = sorted({ddb_slug(a.get("href"))[0] for a in sb.select("a.spell-tooltip")
                            if ddb_slug(a.get("href"))[0]})
    rec["html"] = clean_html([sb])
    return rec


# ---------- lore sections ----------

class Section:
    __slots__ = ("idx", "level", "heading", "start", "end", "own_end", "has_sb", "children", "parent", "rid")


def page_sections(art):
    kids = [c for c in art.children if getattr(c, "name", None)]
    secs = []
    for i, el in enumerate(kids):
        lv = heading_level(el)
        if lv and lv >= 2:
            s = Section()
            s.idx, s.level, s.heading, s.start = i, lv, el, i + 1
            s.children, s.parent, s.rid = [], None, None
            secs.append(s)
    for k, s in enumerate(secs):
        s.end = next((t.idx for t in secs[k + 1:] if t.level <= s.level), len(kids))
        s.own_end = secs[k + 1].idx if k + 1 < len(secs) and secs[k + 1].idx < s.end else s.end
        s.has_sb = any(kids[j].select_one(".stat-block-background") is not None or
                       "stat-block-background" in (kids[j].get("class") or []) for j in range(s.start, s.end))
    stack = []
    for s in secs:
        while stack and stack[-1].level >= s.level:
            stack.pop()
        if stack:
            s.parent = stack[-1]
            stack[-1].children.append(s)
        stack.append(s)
    return kids, secs


LAIR_RE = re.compile(r"lair|regional effects", re.I)
BESTIARY_PAGE = re.compile(r"^(Monsters|Bestiary|Miscellaneous Creatures|Nonplayer Characters|Friends and Foes|Appendix D)")


def strip_statblocks(node):
    n = copy.copy(node)
    if "stat-block-background" in (n.get("class") or []):
        return None
    for sb in n.select(".stat-block-background"):
        sb.decompose()
    return n


def section_lore(kids, s):
    """(lore_nodes, lair_nodes) for a section: own content plus stat-block-free sub-sections."""
    lore, lair = [], []
    for j in range(s.start, s.own_end):
        n = strip_statblocks(kids[j])
        if n is not None and text_of(n):
            lore.append(n)

    def add_sub(c, into):
        into.append(c.heading)
        for j in range(c.start, c.own_end):
            into.append(kids[j])
        for cc in c.children:
            add_sub(cc, into)

    for c in s.children:
        if c.has_sb:
            continue
        target = lair if LAIR_RE.search(text_of(c.heading)) else lore
        add_sub(c, target)
    return lore, lair


def demote_headings(nodes):
    """Lore headings render as h3/h4 inside the detail page."""
    out = []
    for n in nodes:
        lv = heading_level(n)
        if lv:
            n = copy.copy(n)
            n.name = "h4" if lv <= 4 else "h5"
        out.append(n)
    return out


# ---------- environments (DMG Appendix B) ----------

def environments(root):
    art = load_article(page_path(root, "Dungeon Masters Guide (2014)", "Appendix B_ Monster Lists"))
    env_by_id, env_by_name = defaultdict(set), defaultdict(set)
    for tbl in art.find_all("table"):
        cap = tbl.find("caption")       # each table's caption holds its "<Environment> Monsters" heading
        m = re.match(r"^(\w+) Monsters$", text_of(cap)) if cap else None
        if not m:
            continue
        env = m.group(1)
        for tr in tbl.find_all("tr"):
            td = tr.find("td")
            if not td:
                continue
            for a in td.find_all("a", class_="monster-tooltip"):
                slug, _ = ddb_slug(a.get("href"))
                if slug:
                    env_by_id[slug].add(env)
            for name in re.split(r",\s*", text_of(td)):
                env_by_name[norm_name(name)].add(env)
    return env_by_id, env_by_name


# ---------- main ----------

def main():
    found, lore = [], {}
    for path in book_pages(ROOT):
        book_dir = os.path.basename(os.path.dirname(path))
        source = BOOKS[book_dir][0]
        page = os.path.basename(path).split(" - ")[0]
        if (source, page) in SKIP_PAGES:
            continue
        art = load_article(path)
        if not art.select_one(".stat-block-background"):
            continue
        kids, secs = page_sections(art)
        npc_page = page == "Nonplayer Characters"
        for sb in art.select(".stat-block-background"):
            top = sb
            while top.parent is not art:
                top = top.parent
            ti = kids.index(top)
            chain = [s for s in secs if s.start <= ti < s.end]          # outermost first
            rids = []
            for s in reversed(chain):                                   # innermost first
                if s.rid is None:
                    lore_nodes, lair_nodes = section_lore(kids, s)
                    text_len = sum(len(text_of(n)) for n in lore_nodes + lair_nodes)
                    if text_len >= 40:
                        s.rid = f"{source.lower()}-{slugify(s.heading.get('id') or text_of(s.heading))}"
                        lore[s.rid] = {"title": text_of(s.heading), "source": source,
                                       "html": clean_html(demote_headings(lore_nodes)),
                                       "lair": clean_html(demote_headings(lair_nodes)) if lair_nodes else None}
                    else:
                        s.rid = ""
                if s.rid:
                    rids.append(s.rid)
            rec = parse_statblock(sb)
            rec["source"] = source
            rec["ref"] = {"page": os.path.basename(path), "anchor": chain[-1].heading.get("id") if chain else None}
            # on class/character pages only the creature's own section is lore, not the class chapter
            rec["lore"] = rids if BESTIARY_PAGE.match(page) else rids[:1]
            rec["npc"] = npc_page
            rec["_own"] = rids[0] if rids and chain and chain[-1].rid == rids[0] else None
            found.append(rec)

    # a name another book already uses gets its book's label ("Pistol (Zeitgeist)"), and an id to match
    for src in CLASH_LABEL:
        taken = {norm_name(r["name"]) for r in found if r["source"] != src}
        for r in found:
            if r["source"] == src and norm_name(r["name"]) in taken:
                r["name"], r["_slug"] = clash_name(r["name"], src, taken), None

    # de-duplicate (same D&D Beyond id in two books) and assign ids
    found.sort(key=lambda r: SOURCE_PRIORITY.index(r["source"]))
    seen, monsters, dupes = set(), [], 0
    used = Counter()
    for r in found:
        if r["ddbId"] and r["ddbId"] in seen:
            dupes += 1
            continue
        if r["ddbId"]:
            seen.add(r["ddbId"])
        rid = r.pop("_slug") or slugify(r["name"])
        if used[rid]:
            rid = f"{rid}-{r['source'].lower()}"
        used[rid] += 1
        r["id"] = rid
        monsters.append(r)

    env_by_id, env_by_name = environments(ROOT)
    for r in monsters:
        envs = env_by_id.get(r["id"], set()) | env_by_name.get(norm_name(r["name"]), set())
        r["environments"] = sorted(envs)
        # lair actions apply to legendary creatures, or when the lair is in the creature's own section
        lair_rid = next((rid for rid in r["lore"] if lore[rid]["lair"]), None)
        r["lair"] = lair_rid if lair_rid and (r["legendary"] or lair_rid == r["_own"]) else None
        r.pop("_own")

    apply_overrides(monsters)
    for r in monsters:   # raw stat-line text is already in the rendered stat block
        for k in [k for k in r if k.endswith("Text")]:
            del r[k]
        r["ref"]["page"] = r["ref"]["page"].split(" - ")[0]
    monsters.sort(key=lambda r: r["name"])
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(monsters, fh, ensure_ascii=False, separators=(",", ":"))
    used_lore = {rid for r in monsters for rid in r["lore"]}
    with open(LORE_OUT, "w", encoding="utf-8") as fh:
        json.dump({k: v for k, v in lore.items() if k in used_lore}, fh, ensure_ascii=False, separators=(",", ":"))
    print(f"monsters: {len(monsters)}  duplicates skipped: {dupes}  lore sections: {len(used_lore)}")
    missing = [r["name"] for r in monsters if r["ac"] is None or (r["hp"] is None and not r["noCR"]) or not r["type"]]
    if missing:
        print("  incomplete:", missing[:20])


def apply_overrides(monsters):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "overrides.json")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as fh:
        fixes = json.load(fh).get("monsters", {})
    by_id = {m["id"]: m for m in monsters}
    for mid, fields in fixes.items():
        if mid in by_id:
            by_id[mid].update({k: v for k, v in fields.items() if not k.startswith("_")})
        else:
            print("  OVERRIDE for unknown monster:", mid)


if __name__ == "__main__":
    main()
