"""Resolve the link placeholders ("#/@?…") the extractors leave behind, once every data file exists.

usage: python3 -I tools/link.py <data_dir>      (build.py runs it after the extractors)

A placeholder is a link whose target couldn't be known while one page was being read:
  k=g    a D&D Beyond glossary link ("advantage", "Perception", "Dash", "darkvision")
         -> the rules section that explains it
  k=src  a link to another book page ("/sources/phb/combat#Grappling") -> rules section,
         or the matching list (classes, feats, spells)
  k=name a creature or item link saved without its address ("cyclopes") -> that entry
  k=t    a cross-reference saved as bare text ("chapter 5", "Detect Magic", "hermit")
         -> a chapter, an entry or a rules section with that name
Anything that can't be resolved goes back to plain text. A summary of what was and wasn't
resolved is printed, which is the cross-link audit for the build.
"""
import collections
import json
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ddb import norm_name, slugify
from extract_rules import OTHER_CHAPTERS

DDB_BOOKS = {"phb": "PHB", "dmg": "DMG", "mm": "MM", "xgte": "XGE", "xge": "XGE", "tcoe": "TCE",
             "tce": "TCE", "erlw": "ERLW", "mpmm": "MPMM"}

# Chapters whose pages don't print their number.
CHAPTER_NUMBERS = {
    "TCE": {"1": "tce/character-options", "2": "tce/group-patrons", "4": "tce/dungeon-masters-tools"},
    "DMG": {"7": "dmg/treasure"},
}

# Glossary links whose rules heading isn't named like the link text: key -> (page, anchor).
GLOSSARY = {
    "rules/36": ("phb/step-by-step-characters", "XPandProficiencyBonusProgression"),   # level
    "rules/37": ("phb/step-by-step-characters", "XPandProficiencyBonusProgression"),   # experience points
    "rules/39": ("phb/step-by-step-characters", "ClassFeaturesandHitDice"),
    "rules/41": ("phb/using-ability-scores", "AbilityScoresandModifiers"),
    "rules/42": ("phb/personality-and-background", "Alignment"),
    "rules/44": ("phb/personality-and-background", "Alignment"),
    "rules/47": ("phb/personality-and-background", "Alignment"),
    "rules/52": ("phb/personality-and-background", "Backgrounds"),
    "rules/53": ("phb/personality-and-background", "PersonalityTraits"),
    "rules/54": ("phb/personality-and-background", "Bonds"),
    "rules/55": ("phb/personality-and-background", "Ideals"),
    "rules/56": ("phb/personality-and-background", "Flaws"),
    "rules/57": ("phb/using-ability-scores", "ArmorClass"),
    "rules/71": ("phb/combat", "CriticalHits"),
    "rules/72": ("phb/combat", "DamageResistanceandVulnerability"),
    "rules/73": ("phb/combat", "DamageResistanceandVulnerability"),
    "rules/75": ("phb/combat", "DeathSavingThrows"),
    "rules/77": ("phb/using-ability-scores", "SavingThrows"),
    "rules/81": ("phb/adventuring", "Speed"),
    "rules/83": ("phb/combat", "Cover"),
    "rules/84": ("phb/combat", "Cover"),
    "rules/85": ("phb/combat", "Cover"),
    "rules/88": ("phb/adventuring", "Suffocating"),
    "rules/89": ("phb/adventuring", "VisionandLight"),
    "rules/90": ("phb/adventuring", "VisionandLight"),
    "rules/92": ("phb/combat", "Surprise"),
    "rules/93": ("phb/combat", "FlyingMovement"),
    "rules/96": ("phb/using-ability-scores", "AdvantageandDisadvantage"),
    "rules/98": ("phb/using-ability-scores", "AdvantageandDisadvantage"),
    "actions/1001": ("phb/combat", "OpportunityAttacks"),
    "actions/1002": ("phb/combat", "Grappling"),
    "actions/1003": ("phb/combat", "ShovingaCreature"),
    "actions/1005": ("phb/combat", "TwoWeaponFighting"),
    "senses/3": ("mm/introduction", "Tremorsense"),
    "rules/91": ("phb/adventuring", "ClimbingSwimmingandCrawling"),
}
# Skills are explained under their ability's checks; weapon properties in one list.
for _ability, _ids in {"Strength": [2], "Dexterity": [3, 4, 5], "Intelligence": [6, 7, 8, 9, 10],
                       "Wisdom": [11, 12, 13, 14, 15], "Charisma": [16, 17, 18, 19]}.items():
    for _i in _ids:
        GLOSSARY[f"skills/{_i}"] = ("phb/using-ability-scores", f"{_ability}Checks")
for _i in range(1, 13):
    GLOSSARY[f"weapon-properties/{_i}"] = ("phb/equipment", "WeaponProperties")

PLAIN = re.compile(r'<a href="#/@\?([^"]*)">(.*?)</a>', re.S)


def key(s):
    return norm_name(s.replace("\xad", "")).strip(" .,:;")


def plural(name):
    """Plural forms of a creature name: 'swarm of bats' -> 'swarms of bats', 'cyclops' -> 'cyclopes'."""
    m = re.match(r"(.+?)( of .+)$", name)
    head, tail = (m.group(1), m.group(2)) if m else (name, "")
    words = head.split(" ")
    w = words[-1]
    forms = {w + "s"}
    if w.endswith("ops"): forms.add(w + "es" if not w.endswith("opes") else w)
    if w.endswith("us"): forms.add(w[:-2] + "i")
    if w.endswith("f"): forms.add(w[:-1] + "ves")
    if w.endswith("fe"): forms.add(w[:-2] + "ves")
    if re.search(r"[^aeiou]y$", w): forms.add(w[:-1] + "ies")
    if re.search(r"(s|x|ch|sh)$", w): forms.add(w + "es")
    if w.endswith("man"): forms.add(w[:-3] + "men")
    if w in ("cyclops",): forms.add("cyclopes")
    if w.endswith("eti"): forms.add(w[:-1])              # efreeti -> efreet
    return {" ".join(words[:-1] + [f]) + tail for f in forms}


class Linker:
    def __init__(self, data_dir):
        self.dir = data_dir
        load = lambda f: json.load(open(os.path.join(data_dir, f), encoding="utf-8"))
        self.rules = load("rules.json")
        self.names = collections.OrderedDict()          # section -> {name key: id}
        self.ids = {}                                    # section -> ids and aliases
        self.groups, self.equipment_kind = {}, {}
        for section in ["spells", "monsters", "items", "equipment", "classes", "races", "backgrounds", "feats", "conditions"]:
            idx = {}
            records = load(f"{section}.json")
            self.ids[section] = {r["id"] for r in records} | {a for r in records for a in r.get("aliases", [])}
            if section == "equipment":
                for r in records:
                    if r.get("group"):
                        self.groups.setdefault(slugify(r["group"]), r["group"])
                    self.equipment_kind[r["id"]] = r.get("category")
            for r in records:
                idx.setdefault(key(r["name"]), r["id"])
                if "/" in r["name"]:                         # "Succubus/Incubus"
                    for part in r["name"].split("/"):
                        idx.setdefault(key(part), r["id"])
                        for p in plural(key(part)):
                            idx.setdefault(p, r["id"])
                if section in ("monsters", "items"):
                    for p in plural(key(r["name"])):
                        idx.setdefault(p, r["id"])
                for a in r.get("aliases", []):
                    idx.setdefault(key(a.replace("-", " ")), r["id"])
            self.names[section] = idx
        # rules: page -> {anchor: record}, first record; titles -> (record, anchor)
        self.pages, self.first, self.titles, self.chapter_titles = {}, {}, {}, {}
        for r in self.rules:
            anchors = self.pages.setdefault(r["page"], {})
            for a in r.get("anchors", []):
                anchors.setdefault(a, r)
            self.first.setdefault(r["page"], r)
            if r["intro"] or r["page"] not in self.chapter_titles.get(r["source"], {}).values():
                self.chapter_titles.setdefault(r["source"], {}).setdefault(key(r["chapterTitle"]), r["page"])
            self.titles.setdefault(key(r["name"]), (r, None))
            for a, t, _lv in r["heads"]:
                self.titles.setdefault(key(t), (r, a))
        self.numbers = {}                                    # book -> {chapter number: page}
        for r in self.rules:
            if r["chapterNum"]:
                self.numbers.setdefault(r["source"], {}).setdefault(r["chapterNum"], r["page"])
        for book, nums in CHAPTER_NUMBERS.items():
            for n, page in nums.items():
                self.numbers.setdefault(book, {}).setdefault(n, page)
        self.glossary_text = {}                              # "falling" -> glossary key, learned while linking
        self.stats = collections.Counter()
        self.missed = collections.Counter()
        self.samples = {}

    # ---- targets ----
    def rule(self, page, anchor=None):
        anchors = self.pages.get(page)
        if anchors is None:
            return None
        r = anchors.get(anchor) if anchor else None
        if r is None:
            r = self.first[page]
            anchor = None
        if anchor and r.get("anchors") and anchor == r["anchors"][0] and not r["intro"]:
            anchor = None                                    # the section's own heading
        return f"#/rules/{r['id']}" + (f"/{anchor}" if anchor else "")

    def glossary(self, g, text):
        if g in GLOSSARY:
            return self.rule(*GLOSSARY[g])
        hit = self.titles.get(key(text)) or self.titles.get(key(text).rstrip("s"))
        if hit:
            r, a = hit
            return f"#/rules/{r['id']}" + (f"/{a}" if a else "")
        return None

    def entry(self, text, sections=None, book=None):
        k = key(text)
        order = list(self.names)
        if book == "PHB":        # in the Player's Handbook "noble" is the background, not the creature
            order = ["spells", "backgrounds", "feats", "classes", "races", "items", "equipment", "monsters", "conditions"]
        for section in order:
            idx = self.names[section]
            if sections and section not in sections:
                continue
            if k in idx:
                return f"#/{section}/{idx[k]}"
        return None

    def chapter(self, text, book):
        t = key(text)
        m = re.fullmatch(r"(chapter|appendix) (\w+)", t)
        if m and book:
            n = m.group(2).upper() if m.group(1) == "appendix" else m.group(2)
            if n in self.numbers.get(book, {}):
                return self.rule(self.numbers[book][n])
            return OTHER_CHAPTERS.get(book, {}).get(n)
        others = [] if t in ("introduction", "appendices") else [x for x in self.chapter_titles if x != book]
        for b in [book] + others:
            page = self.chapter_titles.get(b, {}).get(t)
            if page:
                return self.rule(page)
        return {"races": "#/races", "classes": "#/classes", "spells": "#/spells", "feats": "#/feats",
                "magic items": "#/items", "conditions": "#/conditions"}.get(t)

    def source(self, p, anchor, text):
        book_slug, _, page = p.partition("/")
        book = DDB_BOOKS.get(book_slug)
        if not book:
            return None
        ours = f"{book.lower()}/{page}"
        if ours in self.pages:
            return self.rule(ours, anchor)
        if page in self.names["classes"]:
            return f"#/classes/{self.names['classes'][page]}"
        if page in ("feats", "spells", "races", "classes"):
            return f"#/{page}"
        if anchor:                                           # "#SummonAberration" -> the spell
            slug = re.sub(r"(?<!^)(?=[A-Z])", "-", anchor).lower()
            hit = self.entry(slug.replace("-", " "), ["spells", "items", "feats"])
            if hit:
                return hit
            if anchor == "Spells":
                return "#/spells"
        return self.chapter(text, book)

    def resolve(self, qs, book):
        q = dict(urllib.parse.parse_qsl(qs))
        k, text = q.get("k"), q.get("t", "")
        if k == "g":
            target = self.glossary(q.get("g", ""), text)
            if target:
                self.glossary_text.setdefault(key(text), target)
        elif k == "src":
            target = self.source(q.get("p", ""), q.get("a"), text)
        elif k == "name":
            target = self.entry(text, [q.get("s")])
        else:
            target = (self.chapter(text, book) or self.glossary_text.get(key(text)) or self.entry(text, book=book)
                      or (self.glossary("", text) if key(text) not in ("introduction", "appendices") else None))
        self.stats[(k, bool(target))] += 1
        if target and k in ("t", "name", "src"):
            self.samples.setdefault((k, text.lower(), book), target)
        if not target:
            self.missed[(k, text.lower()[:40], book if k == "t" else None)] += 1
        return target

    # ---- repairing links to ids that don't exist ----
    def known(self, section, rid):
        ids = self.ids.get(section)
        if ids is None:
            return True                                      # rules and other sections: not checked here
        parts = rid.split("-")
        while parts:                                         # the app falls back to parent ids the same way
            if "-".join(parts) in ids:
                return True
            parts.pop()
        return False

    def repair(self, section, rid):
        """A better target for '#/section/rid' when rid isn't an entry, or None."""
        hit = self.names.get(section, {}).get(key(rid.replace("-", " ")))
        if hit:
            return f"#/{section}/{hit}"                       # "incubus" -> the Succubus/Incubus entry
        if section == "items":
            m = re.fullmatch(r"(.+)-([123])", rid)           # "longsword-1": Weapon, +1, +2, or +3
            if m and self.equipment_kind.get(m.group(1)) in ("Weapon", "Armor"):
                return f"#/items/{self.equipment_kind[m.group(1)].lower()}-{m.group(2)}"
            m = re.match(r"(adamantine|mithral)-", rid)
            if m and f"{m.group(1)}-armor" in self.ids["items"]:
                return f"#/items/{m.group(1)}-armor"
            parts = rid.split("-")
            for i in range(1, len(parts)):                   # "gray-bag-of-tricks" -> bag-of-tricks
                if "-".join(parts[i:]) in self.ids["items"]:
                    return f"#/items/{'-'.join(parts[i:])}"
        if section == "equipment" and rid in self.groups:    # "arcane-focus": the list of arcane focuses
            return "#/equipment?kind=" + urllib.parse.quote(self.groups[rid])
        return None

    def repair_all(self, html):
        def sub(m):
            section, rid = m.group(1), m.group(2)
            if self.known(section, rid):
                return m.group(0)
            target = self.repair(section, rid)
            self.stats[("repair", bool(target))] += 1
            return f'href="{target}"' if target else m.group(0)
        return re.sub(r'href="#/([a-z-]+)/([^"/?]+)"', sub, html)

    # ---- files ----
    def fix(self, value, book):
        if isinstance(value, str):
            if "#/@?" not in value and 'href="#/' not in value:
                return value

            def sub(m):
                target = self.resolve(m.group(1).replace("&amp;", "&"), book)
                return f'<a href="{target}">{m.group(2)}</a>' if target else m.group(2)
            if "#/@?" in value:
                value = PLAIN.sub(sub, value)
            return self.repair_all(value) if 'href="#/' in value else value
        if isinstance(value, list):
            return [self.fix(v, book) for v in value]
        if isinstance(value, dict):
            return {k: self.fix(v, value.get("source", book) if isinstance(value.get("source"), str) else book)
                    for k, v in value.items()}
        return value

    def run(self, files):
        # glossary links first, so bare-text mentions ("falling") can reuse what they resolved to
        order = sorted(files, key=lambda f: f != "rules-text.json")
        sources = {r["id"]: r["source"] for r in self.rules}
        for f in order:
            path = os.path.join(self.dir, f)
            with open(path, encoding="utf-8") as fh:
                value = json.load(fh)
            if f == "rules-text.json":
                value = {rid: self.fix(html, sources.get(rid)) for rid, html in value.items()}
            elif isinstance(value, dict):
                value = {k: self.fix(v, v.get("source") if isinstance(v, dict) else None) for k, v in value.items()}
            else:
                value = self.fix(value, None)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(value, fh, ensure_ascii=False, separators=(",", ":"))
        for r in self.rules:                                 # the anchor lists were only needed here
            r.pop("anchors", None)
        with open(os.path.join(self.dir, "rules.json"), "w", encoding="utf-8") as fh:
            json.dump(self.rules, fh, ensure_ascii=False, separators=(",", ":"))

    def report(self):
        kinds = sorted({k for k, _ in self.stats})
        print("links:", ", ".join(f"{k} {self.stats[(k, True)]}/{self.stats[(k, True)] + self.stats[(k, False)]}" for k in kinds))
        print("  left as text (most common):", [f"{t}{' ' + b if b else ''} ({n})" for (k, t, b), n in self.missed.most_common(40)])
        if os.environ.get("LINK_SAMPLES"):
            for (k, t, b), target in sorted(self.samples.items(), key=lambda x: (x[0][0], x[0][1])):
                print(f"   {k:4} {t[:34]:<34} {b or '':<5} -> {target}")
        for g, (page, anchor) in GLOSSARY.items():
            if anchor not in self.pages.get(page, {}):
                print("  GLOSSARY target missing:", g, page, anchor)


def main():
    data_dir = sys.argv[1]
    files = [f for f in os.listdir(data_dir) if f.endswith(".json") and f not in ("manifest.json", "rules.json")]
    linker = Linker(data_dir)
    linker.run(files)
    linker.report()


if __name__ == "__main__":
    main()
