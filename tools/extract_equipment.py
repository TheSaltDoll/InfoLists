"""Extract mundane equipment: PHB chapter 5 tables and descriptions, Xanathar's tool
details, the DMG's optional firearms and explosives, and the Zeitgeist Player's Guide's
gear and firearms (a hand transcription kept in tools/books/Zeitgeist).

usage: python3 -I extract_equipment.py <source_root> <equipment.json> <weapon-properties.json>

Also importable: extract(root) -> (records, properties) is used by extract_items.py to
match magic items ("Weapon (any sword)") to base equipment.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ddb import (LOCAL_ROOT, clash_name, clean_html, ddb_slug, heading_level, load_article, norm_name, page_path,
                 slugify, text_of)

PHB_DIR = "Players Handbook (2014)"
COIN = {"cp": 0.01, "sp": 0.1, "ep": 0.5, "gp": 1, "pp": 10}
DAMAGE = ["acid", "bludgeoning", "cold", "fire", "force", "lightning", "necrotic", "piercing", "poison",
          "psychic", "radiant", "slashing", "thunder"]
ZG_PROPERTIES = ["loud", "misfire", "muzzle-loading", "rifled", "scatter"]      # Zeitgeist's "new weapon traits"
PROPERTY_NAMES = ["ammunition", "finesse", "heavy", "light", "loading", "range", "reach", "special", "thrown",
                  "two-handed", "versatile", "burst fire", "reload", *ZG_PROPERTIES]
MOUNT_CREATURES = {"donkey or mule": "mule", "horse, draft": "draft-horse", "draft horse": "draft-horse",
                   "horse, riding": "riding-horse", "riding horse": "riding-horse"}
LAYOUT = ("flexible-double-column", "flexible-triple-column", "quad-wrap", "quad-parent", "quad-child")


def flatten(node):
    """Children in reading order, looking through two/three-column layout wrappers."""
    for c in node.children:
        if not getattr(c, "name", None):
            continue
        cls = c.get("class") or []
        if c.name == "div" and (any(x in LAYOUT for x in cls) or not cls):
            yield from flatten(c)
        else:
            yield c


def parse_cost(t):
    t = (t or "").replace(",", "")
    m = re.search(r"(\d+(?:\.\d+)?)\s*(cp|sp|ep|gp|pp)\b", t)
    return round(float(m.group(1)) * COIN[m.group(2)], 4) if m else None


def parse_weight(t):
    t = (t or "").replace("½", " 1/2").replace("¼", " 1/4").replace("¾", " 3/4")
    m = re.search(r"((?:\d+\s+)?\d+(?:/\d+)?)\s*lb", t)
    if not m:
        return None
    total = 0.0
    for part in m.group(1).split():
        if "/" in part:
            a, b = part.split("/")
            total += int(a) / int(b)
        else:
            total += float(part)
    return round(total, 3)


def dash(t):
    return None if (t or "").strip() in ("", "-", "—", "–") else t.strip()


def parse_properties(t):
    """'Ammunition (range 80/320), loading, two-handed' -> (names, range, versatile dice, thrown range)."""
    t = dash(t) or ""
    props, rng, versatile = [], None, None
    for part in re.split(r",\s*(?![^()]*\))", t):
        p = part.strip().lower()
        if not p:
            continue
        name = next((n for n in PROPERTY_NAMES if p.startswith(n)), None)
        if name:
            props.append(name)
        m = re.search(r"range\s+(\d+/\d+)", p)
        if m:
            rng = m.group(1)
        m = re.search(r"versatile\s*\((\d+d\d+)\)", p)
        if m:
            versatile = m.group(1)
    return props, rng, versatile


def avg_dice(d):
    m = re.match(r"^(\d+)d(\d+)$", d or "")
    if m:
        return int(m.group(1)) * (int(m.group(2)) + 1) / 2
    return float(d) if d and d.isdigit() else 0


def row_cells(tr):
    return [c for c in tr.find_all(["td", "th"])]


def cell_link_slug(cell):
    a = cell.find("a", href=True)
    return ddb_slug(a["href"])[0] if a else None


def runins(nodes):
    """{normalised lead: html} for paragraphs that start with a bold/italic lead ("Acid. As an action…").
    Following plain paragraphs (up to 3) are kept with their lead."""
    out, nodes = {}, list(nodes)
    for i, n in enumerate(nodes):
        if n.name != "p":
            continue
        first = next((c for c in n.children if getattr(c, "name", None) or str(c).strip()), None)
        if getattr(first, "name", None) not in ("strong", "em", "b", "i", "span"):
            continue
        lead = text_of(first)
        if not lead.endswith(".") or len(lead) > 60:
            continue
        key = norm_name(re.sub(r"\s*\([^)]*\)\.?$", "", lead.rstrip(".")))
        body = [n]
        for m in nodes[i + 1:i + 4]:
            if m.name != "p":
                break
            f2 = next((c for c in m.children if getattr(c, "name", None) or str(c).strip()), None)
            if getattr(f2, "name", None) in ("strong", "em", "b") and text_of(f2).endswith("."):
                break
            body.append(m)
        out.setdefault(key, clean_html(body))
    return out


def section_nodes(nodes, heading_text, stop_level=None):
    """Flat nodes after the heading whose text is heading_text, up to the next heading of <= its level."""
    out, inside, lvl = [], False, None
    for n in nodes:
        hl = heading_level(n)
        if inside:
            if hl and hl <= (stop_level or lvl):
                break
            out.append(n)
        elif hl and text_of(n) == heading_text:
            inside, lvl = True, hl
    return out


def describe(name, group, descs):
    """Find a description for a table row: exact name, name without '(…)', the part before a comma, or its group."""
    base = norm_name(re.sub(r"\s*\([^)]*\)", "", name))
    for key in (norm_name(name), base, base.split(",")[0].strip(), norm_name(group or "")):
        if key and key in descs:
            return descs[key]
    return None


def extract(root):
    recs, used = [], set()

    def add(rec, slug=None):
        rid = slug or slugify(rec["name"])
        if rid in used:
            rid = f"{rid}-{slugify(rec['category'])}"
        n = 2
        while rid in used:
            rid, n = f"{rid}-{n}", n + 1
        used.add(rid)
        rec["id"] = rid
        recs.append(rec)

    # ---------- PHB chapter 5 ----------
    path = page_path(root, PHB_DIR, "Equipment")
    page = os.path.basename(path).split(" - ")[0]
    nodes = list(flatten(load_article(path)))
    descs = runins(nodes)
    prop_html = runins(section_nodes(nodes, "Weapon Properties"))
    properties = {k: v for k, v in prop_html.items() if k in PROPERTY_NAMES}
    for extra in ("Improvised Weapons", "Silvered Weapons"):
        sec = section_nodes(nodes, extra)
        if sec:
            properties[norm_name(extra)] = clean_html(sec)
    don = {}
    tables = {text_of(t.find("caption")) if t.find("caption") else "": t for t in [n for n in nodes if n.name == "table"]}
    for tr in tables.get("Donning and Doffing Armor").find_all("tr")[1:]:
        c = [text_of(x) for x in row_cells(tr)]
        if len(c) == 3:
            don[c[0].split()[0].lower()] = {"don": c[1], "doff": c[2]}

    def rows(caption):
        """(group, cells, slug) for each data row; single-cell rows set the group."""
        group = None
        t = tables.get(caption)
        if t is None:
            return
        # Grouped rows are indented (p.hangingIndent); ungrouped rows between groups are not.
        indent_mode = t.select_one("p.hangingIndent") is not None
        for tr in t.find_all("tr"):
            cells = row_cells(tr)
            if not cells or all(c.name == "th" for c in cells):
                continue
            texts = [text_of(c) for c in cells]
            if len(cells) == 1 or all(not x for x in texts[1:]):
                group = texts[0]
                continue
            in_group = cells[0].select_one("p.hangingIndent") is not None if indent_mode else True
            yield (group if in_group else None), texts, cell_link_slug(cells[0])

    def base(name, category, group, cost, weight, slug, **extra):
        rec = {"name": name, "category": category, "group": group, "source": "PHB",
               "ref": {"page": page}, "costText": dash(cost), "cost": parse_cost(cost),
               "weightText": dash(weight), "weight": parse_weight(weight)}
        rec.update(extra)
        rec["html"] = describe(name, group, descs)
        add(rec, slug)
        return rec

    for group, c, slug in rows("Armor"):
        name, cost, ac, strength, stealth, weight = (c + [""] * 6)[:6]
        kind = (group or "").split()[0].lower()            # light / medium / heavy / shield
        m = re.match(r"^\+?(\d+)", ac)
        base(name, "Armor", group, cost, weight, slug,
             armorType=kind if kind in ("light", "medium", "heavy") else "shield",
             acText=ac, acBase=int(m.group(1)) if m else None, acDex="Dex" in ac,
             acDexMax=int(re.search(r"max (\d+)", ac).group(1)) if re.search(r"max (\d+)", ac) else None,
             strength=int(re.search(r"\d+", strength).group(0)) if re.search(r"\d+", strength or "") else None,
             stealthDisadvantage="disadvantage" in (stealth or "").lower(),
             don=don.get(kind, {}).get("don"), doff=don.get(kind, {}).get("doff"))

    for caption in ("Simple Weapons", "Martial Weapons"):
        for group, c, slug in rows(caption):
            name, cost, dmg, weight, props = (c + [""] * 5)[:5]
            dm = re.match(r"^(\d+d\d+|\d+)\s+(\w+)", dash(dmg) or "")
            plist, rng, vers = parse_properties(props)
            base(name, "Weapon", group, cost, weight, slug,
                 weaponClass=caption.split()[0].lower(), attack="ranged" if "Ranged" in (group or "") else "melee",
                 damageDice=dm.group(1) if dm else None, damageType=dm.group(2).lower() if dm else None,
                 damageAvg=avg_dice(dm.group(1)) if dm else 0, properties=plist, propertiesText=dash(props),
                 range=rng, versatile=vers)

    for caption, group_default in (("Ammunition", "Ammunition"), ("Spellcasting Focus", None), ("Other Adventuring Gear", None)):
        for group, c, slug in rows(caption):
            name, cost, weight = (c + [""] * 3)[:3]
            base(name, "Adventuring gear", group or group_default or "Other gear", cost, weight, slug)

    # equipment packs live in a sidebar: "Burglar's Pack (16 gp). Includes a backpack, …"
    for aside in [n for n in nodes if n.name == "aside" and "Equipment Packs" in text_of(n)]:
        for p in aside.find_all("p"):
            m = re.match(r"^(.+?Pack)\s*\(([^)]+)\)\.\s*(.*)$", text_of(p))
            if m:
                rec = {"name": m.group(1), "category": "Adventuring gear", "group": "Equipment packs", "source": "PHB",
                       "ref": {"page": page}, "costText": m.group(2), "cost": parse_cost(m.group(2)),
                       "weightText": None, "weight": None, "html": clean_html([p])}
                add(rec, cell_link_slug(p))

    for group, c, slug in rows("Tools"):
        name, cost, weight = (c + [""] * 3)[:3]
        base(name, "Tools", group or "Other tools", cost, weight, slug)

    for group, c, slug in rows("Mounts and Other Animals"):
        name, cost, speed, capacity = (c + [""] * 4)[:4]
        creature = MOUNT_CREATURES.get(norm_name(name), slugify(name))
        base(name, "Mounts and animals", "Mounts and other animals", cost, None, slug,
             speed=dash(speed), capacity=dash(capacity), creature=creature)

    for group, c, slug in rows("Tack, Harness, and Drawn Vehicles"):
        name, cost, weight = (c + [""] * 3)[:3]
        base(name, "Tack and vehicles", "Tack, harness, and drawn vehicles", cost, weight, slug)

    for group, c, slug in rows("Waterborne Vehicles"):
        name, cost, speed = (c + [""] * 3)[:3]
        base(name, "Tack and vehicles", "Waterborne vehicles", cost, None, slug, speed=dash(speed))

    for group, c, slug in rows("Trade Goods"):
        cost, goods = (c + [""] * 2)[:2]
        m = re.match(r"^(1 (?:lb\.|sq\. yd\.)) of (.+)$", goods)      # "1 lb. of salt" -> "Salt (1 lb.)"
        name = f"{m.group(2)[0].upper() + m.group(2)[1:]} ({m.group(1)})" if m else goods[0].upper() + goods[1:]
        base(name, "Trade goods", "Trade goods", cost, None, slug)

    lifestyle = runins(section_nodes(nodes, "Lifestyle Expenses"))
    for group, c, slug in rows("Lifestyle Expenses"):
        name, price = (c + [""] * 2)[:2]
        rec = base(f"{name} lifestyle", "Expenses", "Lifestyle (per day)", price, None, slug)
        rec["html"] = lifestyle.get(norm_name(name))
    for caption, gname in (("Food, Drink, and Lodging", "Food, drink, and lodging"), ("Services", "Services")):
        for group, c, slug in rows(caption):
            name, cost = (c + [""] * 2)[:2]
            stem = norm_name(re.sub(r"\s*\(.*\)", "", group or ""))
            full = name if not group or norm_name(name).startswith(stem) else f"{group}, {name[0].lower() + name[1:]}"
            base(full, "Expenses", gname, cost, None, slug)

    # ---------- Xanathar's tool details ----------
    try:
        xpath = page_path(root, "Xanathars Guide to Everything", "Dungeon Master's Tools")
        xnodes = list(flatten(load_article(xpath)))
        sec = section_nodes(xnodes, "Tool Descriptions")
        cur, chunks = None, {}
        for n in sec:
            if heading_level(n) == 4:
                cur = norm_name(text_of(n))
                chunks[cur] = []
            elif cur:
                chunks[cur].append(n)
        for r in recs:
            if r["category"] != "Tools":
                continue
            for key in (norm_name(r["name"]), norm_name(r["group"] or "")):
                if key in chunks:
                    r["xgeHtml"] = clean_html(chunks[key])
                    break
    except FileNotFoundError:
        pass

    # ---------- DMG optional firearms and explosives ----------
    try:
        dpath = page_path(root, "Dungeon Masters Guide (2014)", "Dungeon Master")
        dpage = os.path.basename(dpath).split(" - ")[0]
        dnodes = list(flatten(load_article(dpath)))
        ddescs = runins(dnodes)
        for t in [n for n in dnodes if n.name == "table"]:
            hdr = [text_of(th) for th in t.find_all("th")]
            if not hdr or not re.match(r"(Renaissance|Modern|Futuristic) Item", hdr[0]):
                continue
            era = hdr[0].split()[0]
            explosive = len(hdr) == 3
            for tr in t.find_all("tr")[1:]:
                c = [text_of(x) for x in row_cells(tr)]
                if len(c) < 3 or not c[1]:
                    continue
                if explosive:
                    name, cost, weight = c[:3]
                    rec = {"name": name, "category": "Adventuring gear", "group": f"Explosives ({era.lower()})"}
                else:
                    name, cost, dmg, weight, props = (c + [""] * 5)[:5]
                    dm = re.match(r"^(\d+d\d+|\d+)\s+(\w+)", dash(dmg) or "")
                    if not dm:      # bullets, energy cells: ammunition rows
                        rec = {"name": name, "category": "Adventuring gear", "group": f"Firearm ammunition ({era.lower()})"}
                    else:
                        plist, rng, vers = parse_properties(props)
                        rec = {"name": name, "category": "Weapon", "group": f"{era} firearms", "weaponClass": "firearm",
                               "attack": "ranged", "damageDice": dm.group(1), "damageType": dm.group(2).lower(),
                               "damageAvg": avg_dice(dm.group(1)), "properties": plist, "propertiesText": dash(props),
                               "range": rng, "versatile": vers}
                rec.update({"source": "DMG", "ref": {"page": dpage}, "costText": dash(cost), "cost": parse_cost(cost),
                            "weightText": dash(weight), "weight": parse_weight(weight),
                            "html": describe(name, None, ddescs)})
                add(rec, cell_link_slug(tr.find("td")))
        properties.update({k: v for k, v in runins(section_nodes(dnodes, "Properties")).items()
                           if k in ("burst fire", "reload")})
    except FileNotFoundError:
        pass

    # ---------- Zeitgeist Player's Guide (kept in tools/books) ----------
    try:
        zrecs, zprops = zeitgeist_equipment(page_path(LOCAL_ROOT, "Zeitgeist", "Equipment"),
                                            {norm_name(r["name"]) for r in recs})
        for rec in zrecs:
            add(rec)
        properties.update(zprops)
    except FileNotFoundError:
        pass

    for r in recs:
        if r["html"] is None:
            del r["html"]
    return recs, properties


def zeitgeist_equipment(path, taken):
    """Records and weapon-property definitions from the Zeitgeist equipment page.

    Every table row is an entry. data-* attributes on the table, overridden by the row's, give
    category, group, class (simple / martial), firearm ("1"), explosive ("1"), note (a shared block
    added under the description), rules (a shared block shown folded on the page) and html (a shared
    block used as the description). Other descriptions are the bold run-in paragraphs ("Pistol. …").
    A name another book already uses for a piece of equipment (taken) becomes "Pistol (Zeitgeist)"."""
    page = os.path.basename(path).split(" - ")[0]
    art = load_article(path)
    nodes = list(flatten(art))
    descs = runins(nodes)
    blocks = {d["data-block"]: clean_html(list(d.children)) for d in art.select("div[data-block]")}
    recs = []
    for t in art.find_all("table"):
        hdr = [text_of(th).lower() for th in t.find("thead").find_all("th")]
        for tr in t.find("tbody").find_all("tr"):
            c = dict(zip(hdr, (text_of(td) for td in tr.find_all("td"))))
            meta = {k[5:]: v for el in (t, tr) for k, v in el.attrs.items() if k.startswith("data-")}
            name = c.get("item") or c.get("weapon")
            cost = c.get("cost") or c.get("price")
            rec = {"name": clash_name(name, "ZG", taken), "category": meta["category"], "group": meta.get("group"),
                   "source": "ZG", "ref": {"page": page}, "costText": dash(cost), "cost": parse_cost(cost),
                   "weightText": dash(c.get("weight")), "weight": parse_weight(c.get("weight"))}
            if rec["category"] == "Weapon":
                dm = re.match(r"^(\d+d\d+|\d+)\s+(\w+)", dash(c.get("damage")) or "")
                plist, rng, vers = parse_properties(c.get("properties"))
                rec.update({"weaponClass": meta["class"], "attack": "ranged",
                            "damageDice": dm.group(1) if dm else None, "damageType": dm.group(2).lower() if dm else None,
                            "damageAvg": avg_dice(dm.group(1)) if dm else 0,
                            "properties": plist, "propertiesText": dash(c.get("properties")), "range": rng, "versatile": vers})
                if not dm:
                    rec["damageText"] = re.sub(r"\s*\(.*\)$", "", c.get("damage") or "")      # "Special"
                if meta.get("firearm") == "1":
                    rec["firearm"] = True
                if meta.get("explosive") == "1":
                    rec["explosive"] = True
            html = blocks[meta["html"]] if meta.get("html") else describe(name, None, descs)
            if meta.get("note"):
                html = (html or "") + blocks[meta["note"]]
            rec["html"] = html
            if meta.get("rules"):
                rec["rulesHtml"] = blocks[meta["rules"]]
            recs.append(rec)
    props = {k: v for k, v in descs.items() if k in ZG_PROPERTIES}
    missing = [r["name"] for r in recs if not r["html"]] + [p for p in ZG_PROPERTIES if p not in props]
    if missing:
        print("  Zeitgeist equipment without a description:", missing)
    return recs, props


def main():
    root, out, props_out = sys.argv[1], sys.argv[2], sys.argv[3]
    recs, properties = extract(root)
    recs.sort(key=lambda r: r["name"])
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(recs, fh, ensure_ascii=False, separators=(",", ":"))
    with open(props_out, "w", encoding="utf-8") as fh:
        json.dump(properties, fh, ensure_ascii=False, separators=(",", ":"))
    from collections import Counter
    print(f"equipment: {len(recs)}  weapon properties: {len(properties)}  by category: {dict(Counter(r['category'] for r in recs))}")
    nodesc = [r["name"] for r in recs if "html" not in r and r["category"] not in ("Trade goods", "Expenses", "Mounts and animals")]
    print(f"  without description ({len(nodesc)}):", nodesc[:40])


if __name__ == "__main__":
    main()
