"""Split magic item families whose versions differ in rarity into one record per version.

"Belt of Giant Strength", "Potion of Healing", "Weapon, +1, +2, or +3", "Ioun Stone", "Spell Scroll" and
the like are one entry in the books. Each version gets its own record (one rarity each), named the way
the books name it ("Belt of Hill Giant Strength", "Potion of Greater Healing", "Weapon, +2",
"Spell Scroll (3rd Level)"). The family keeps its record too, for links to the whole family, with:

  versions: [version ids]
  chart:    {cols: [extra column names], rows: [{id, name, rarity, cells: [...]}]}

and each version carries `family` (the family's id). Versions are found, in order of preference, from:

  1. "+1/+2/+3" in the metadata line ("uncommon (+1), rare (+2), or very rare (+3)")
  2. a table in the text with a Rarity column (Belt of Giant Strength, Spell Scroll, Instrument of the Bards)
  3. run-in paragraphs that name a version ("Absorption (Very Rare)." in Ioun Stone); these versions get
     the opening text plus their own paragraphs, and their own derived tags
  4. rarities labelled in the metadata line ("rare (silver or brass), very rare (bronze), or legendary (iron)")
  5. plain rarities in the metadata line ("common or uncommon")

Extra chart columns come from the Rarity table, or from another table whose rows name the versions
(Horn of Valhalla's d100 roll and berserkers); cells keep their links. That book table is then taken out of
the text (family and versions alike), so the chart is the one table of versions. Rows that aren't a version
("All" in Instrument of the Bards) become the chart's `note`. A family that varies in rarity but matches none
of these is reported.
"""
import copy
import re

from ddb import clean_html, ddb_slug, slugify, text_of

RAR = r"very rare|uncommon|common|rare|legendary"
SMALL = {"of", "the", "and", "or", "a", "an", "in", "on"}


def title(s):
    """'greater healing' -> 'Greater Healing', 'mac-Fuirmidh cittern' -> 'Mac-Fuirmidh Cittern'."""
    words = s.strip().split()
    out = []
    for i, w in enumerate(words):
        if i and w.lower() in SMALL:
            out.append(w.lower())
        else:
            out.append("-".join(p[:1].upper() + p[1:] for p in w.split("-")))
    return " ".join(out)


def level_label(s):
    s = s.strip()
    return "Cantrip" if s.lower().startswith("cantrip") else f"{s} Level"


def giant(s):
    return title(re.sub(r"\s*giant\s*$", "", s, flags=re.I))


# How each family names its versions from the label the book gives them; others get "<Family> (<Label>)".
NAMES = {
    "belt-of-giant-strength": lambda l: f"Belt of {giant(l)} Giant Strength",
    "potion-of-giant-strength": lambda l: f"Potion of {giant(l)} Giant Strength",
    "potion-of-healing": lambda l: "Potion of " + title(l),
    "instrument-of-the-bards": title,
    "ioun-stone": lambda l: f"Ioun Stone of {title(l)}",
    "crystal-ball": title,
    "spell-scroll": lambda l: f"Spell Scroll ({level_label(l)})",
    "spellwrought-tattoo": lambda l: f"Spellwrought Tattoo ({level_label(l)})",
}
# Run-in versions whose rarity isn't in their label, and a base version described by the opening text
RUNIN_RARITY = {"crystal-ball": "legendary"}
BASE_VERSION = {"crystal-ball": ("Crystal Ball", "very rare")}


def tables_in(nodes):
    return [t for n in nodes for t in ([n] if n.name == "table" else n.find_all("table"))]


def rows_of(table):
    return [tr.find_all(["th", "td"]) for tr in table.find_all("tr")]


def item_links(el):
    return [a for a in el.find_all("a") if "magic-item-tooltip" in (a.get("class") or []) and ddb_slug(a.get("href"))[0]]


def cell_html(cell):
    """A table cell's contents as app HTML (spell links kept)."""
    return clean_html(list(cell.children))


def drop_table(html, k):
    """`html` without its k-th table (counting from 0)."""
    spans = [m.span() for m in re.finditer(r"<table\b.*?</table>", html, re.S)]
    if k >= len(spans):
        return html
    a, b = spans[k]
    return (html[:a] + html[b:]).strip()


def spell_ids(el):
    return [ddb_slug(a.get("href"))[0] for a in el.find_all("a", class_="spell-tooltip") if ddb_slug(a.get("href"))[0]]


class V:
    """One version as found in the source."""
    def __init__(self, label, rarity, link=None, bonus=None, cells=None, nodes=None, spells=None, name=None):
        self.label, self.rarity, self.link, self.bonus = label, rarity.lower(), link, bonus
        self.cells, self.nodes, self.spells, self.name = cells or [], nodes, spells, name


# ---------- ways of finding versions ----------

def by_bonus(rec):
    found = re.findall(rf"({RAR}) \(\+(\d)\)", rec["metaText"], re.I)
    if len(found) < 2:
        return None, [], None, ""
    base = re.sub(r",\s*\+1\b.*$", "", rec["name"])
    out = []
    for rar, n in found:
        link = next((v["id"] for v in rec["variants"] if f"(+{n})" in v["label"]), None)
        out.append(V(f"+{n}", rar, link, bonus=int(n), name=f"{base}, +{n}"))
    return out, [], None, ""


def by_table(rec, nodes):
    for t in tables_in(nodes):
        rows = rows_of(t)
        if not rows:
            continue
        head = [text_of(c) for c in rows[0]]
        ri = next((i for i, h in enumerate(head) if h.strip().lower() == "rarity"), None)
        if ri is None:
            continue
        li = 0                                           # label column: the first (Barrier Tattoo's is the rarity itself)
        extra = [i for i in range(len(head)) if i not in (li, ri)]
        out, shared_spells, notes = [], [], []
        for cells in rows[1:]:
            if len(cells) <= max(ri, li):
                continue
            rar = text_of(cells[ri]).strip().lower()
            if not re.fullmatch(RAR, rar):                    # "All" row of Instrument of the Bards: shared spells
                shared_spells += spell_ids(cells[-1])
                notes.append(f"{text_of(cells[li])}: " + "; ".join(cell_html(cells[i]) for i in extra if text_of(cells[i]).strip()))
                continue
            vals = [cell_html(cells[i]) for i in extra]
            spells = [s for i in extra for s in spell_ids(cells[i])]
            links = item_links(cells[li])
            if len(links) > 1:                               # "Stone/frost giant": one version per link
                for a in links:
                    out.append(V(text_of(a), rar, ddb_slug(a["href"])[0], cells=vals, spells=spells))
            else:
                link = ddb_slug(links[0]["href"])[0] if links else None
                out.append(V(text_of(cells[li]), rar, link, cells=vals, spells=spells))
        if len(out) > 1:
            if shared_spells:
                for v in out:
                    v.spells = shared_spells + [s for s in v.spells if s not in shared_spells]
            return out, [head[i] for i in extra], t, " ".join(notes)
    return None, [], None, ""


def runin_label(p):
    """The bold-italic run-in at the start of a paragraph: (label text, item link id) or None."""
    if p.name != "p":
        return None
    first = next((c for c in p.children if not (isinstance(c, str) and not c.strip())), None)
    if first is None or getattr(first, "name", None) not in ("em", "strong", "b", "i"):
        return None
    text = text_of(first).strip()
    if not text.endswith("."):
        return None
    links = item_links(first)
    if not links and not re.search(rf"\(({RAR})\)\.$", text, re.I):
        return None
    return text[:-1].strip(), (ddb_slug(links[0]["href"])[0] if links else None)


def by_runin(rec, nodes):
    marks = [(i, runin_label(n)) for i, n in enumerate(nodes)]
    marks = [(i, m) for i, m in marks if m]
    if len(marks) < 2:
        return None, [], None, ""
    intro = nodes[:marks[0][0]]
    out = []
    for k, (i, (label, link)) in enumerate(marks):
        end = marks[k + 1][0] if k + 1 < len(marks) else len(nodes)
        m = re.match(rf"^(.*?)\s*\(({RAR})\)$", label, re.I)
        name_part, rar = (m.group(1), m.group(2)) if m else (label, RUNIN_RARITY.get(rec["id"]))
        if not rar:
            return None, [], None, ""
        out.append(V(name_part, rar, link, nodes=intro + nodes[i:end]))
    if rec["id"] in BASE_VERSION:
        nm, rar = BASE_VERSION[rec["id"]]
        out.insert(0, V(nm, rar, None, nodes=intro, name=nm))
    return out, [], None, ""


def by_meta_labels(rec):
    found = [(r, lab) for r, lab in re.findall(rf"({RAR}) \(([^)]*)\)", rec["metaText"], re.I)
             if not lab.lower().startswith("requires")]
    if len(found) < 2:
        return None, [], None, ""
    out = []
    for rar, lab in found:
        for part in re.split(r",\s*|\s+or\s+|\s+and\s+", lab):
            if part.strip():
                out.append(V(part.strip(), rar))
    return out, [], None, ""


def by_meta_rarities(rec):
    found = []
    for r in re.findall(RAR, rec["metaText"].split("(requires")[0], re.I):
        if r.lower() not in found:
            found.append(r.lower())
    if len(found) < 2:
        return None, [], None, ""
    return [V(r, r) for r in found], [], None, ""


def label_columns(nodes, versions):
    """Another table whose rows name the versions (Horn of Valhalla's horn types): (its other columns, the table)."""
    want = {v.label.lower() for v in versions}
    for t in tables_in(nodes):
        rows = rows_of(t)
        if len(rows) < 2:
            continue
        head = [text_of(c) for c in rows[0]]
        for li in range(len(head)):
            labels = {text_of(r[li]).strip().lower(): r for r in rows[1:] if len(r) > li}
            if want <= set(labels):
                extra = [i for i in range(len(head)) if i != li]
                for v in versions:
                    v.cells = [cell_html(labels[v.label.lower()][i]) for i in extra]
                return [head[i] for i in extra], t
    return [], None


# ---------- building the records ----------

def meta_for(rec, rarity):
    t = rec["metaText"]
    depth, cut = 0, len(t)
    for i, ch in enumerate(t):
        depth += ch == "("
        depth -= ch == ")"
        if ch == "," and depth == 0:
            cut = i
            break
    att = re.search(r"\(requires attunement[^)]*\)", t, re.I)
    return f"{t[:cut]}, {rarity}" + (f" {att.group(0)}" if att else "")


def split_families(items, bodies, derive, used):
    """Add version records after each family whose rarity varies. `bodies`: id -> source nodes;
    `derive(rec, nodes, name)` sets derived tags; `used`: every id taken so far (updated)."""
    out, report = [], []
    for rec in items:
        out.append(rec)
        if not (len(rec["rarity"]) > 1 or rec["rarity"] == ["varies"]):
            continue
        nodes = bodies[rec["id"]]
        found, cols, table, note = by_bonus(rec)
        if not found:
            found, cols, table, note = by_table(rec, nodes)
        if not found:
            found, cols, table, note = by_runin(rec, nodes)
        if not found:
            found, cols, table, note = by_meta_labels(rec)
            if found:
                cols, table = label_columns(nodes, found)
        if not found:
            found, cols, table, note = by_meta_rarities(rec)
        if not found:
            report.append(rec["id"])
            continue
        if table is not None:                        # the chart replaces the book's table of versions
            rec["html"] = drop_table(rec["html"], tables_in(nodes).index(table))
        name_of = NAMES.get(rec["id"], lambda l: f"{rec['name']} ({title(l)})")
        versions, words = [], lambda s: sorted(s.split("-"))
        for v in found:
            name = v.name or name_of(v.label)
            vid = v.link
            if not vid:   # an id the books already use for it ("potion-of-healing-greater"), else one from the name
                vid = next((a for a in rec["aliases"] if words(a) == words(slugify(name))), None) or slugify(name)
            if vid == rec["id"] or vid in used:
                vid = f"{slugify(name)}-{slugify(v.rarity)}"
            used.add(vid)
            vr = copy.deepcopy({k: x for k, x in rec.items() if k not in ("html", "aliases", "variants")})
            vr.update({"id": vid, "name": name, "rarity": [v.rarity], "metaText": meta_for(rec, v.rarity),
                       "family": rec["id"], "aliases": [], "variants": []})
            if v.nodes is not None:                  # its own paragraphs: its own text and tags
                derive(vr, v.nodes, name)
                # its run-in heading links to itself: keep the words, drop the link
                vr["html"] = re.sub(rf'<a href="#/items/{re.escape(vid)}">(.*?)</a>', r"\1", clean_html(v.nodes))
            else:
                vr["html"] = rec["html"]
            if v.bonus:
                vr["bonus"] = [v.bonus]
            if v.spells:                             # Instrument of the Bards: each casts its own spells
                vr["spells"] = sorted(set(v.spells))
                vr["effects"] = sorted(set(vr["effects"]) | {"Casts spells"})
            versions.append(vr)
        rec["versions"] = [v["id"] for v in versions]
        rec["chart"] = {"cols": cols, "note": note, "rows": [{"id": vr["id"], "name": vr["name"], "rarity": vr["rarity"][0], "cells": v.cells}
                                               for vr, v in zip(versions, found)]}
        rec["variants"] = []
        rec["aliases"] = [a for a in rec["aliases"] if a not in rec["versions"]]
        out.extend(versions)
    return out, report
