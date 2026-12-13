"""Check that every in-app link in the data files leads to an entry.

usage: python3 -I tools/audit_links.py [<data_dir>]

Resolves links the way the app does (id, then aliases, then the nearest parent id:
"vampire-warrior" -> "vampire") and lists links that lead nowhere. The app shows those
as plain text, so they aren't errors for the reader, but they are worth a look after a rebuild.
"""
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LINK = re.compile(r'href="#/([a-z-]+)/([^"/]+)(?:/([^"]+))?"')


def main():
    data_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "docs", "data")
    load = lambda f: json.load(open(os.path.join(data_dir, f), encoding="utf-8"))
    manifest = load("manifest.json")
    ids, anchors = {}, collections.defaultdict(set)
    for key, f in manifest["files"].items():
        value = load(f)
        if isinstance(value, list):
            ids[key] = {r["id"] for r in value} | {a for r in value for a in r.get("aliases", [])}
    rules_text = load(manifest["lazy"]["rules-text"])
    for rid, html in rules_text.items():
        anchors[rid].update(re.findall(r'id="([^"]+)"', html))

    def ok(section, rid, anchor):
        known = ids.get(section)
        if known is None:
            return False
        parts = rid.split("-")
        while parts and "-".join(parts) not in known:
            parts.pop()
        if not parts:
            return False
        return not anchor or anchor in anchors.get("-".join(parts), set())

    total, bad = collections.Counter(), collections.Counter()
    files = list(manifest["files"].values()) + list(manifest["lazy"].values())
    def strings(v):
        if isinstance(v, str):
            yield v
        elif isinstance(v, list):
            for x in v:
                yield from strings(x)
        elif isinstance(v, dict):
            for x in v.values():
                yield from strings(x)

    for f in files:
        text = "\n".join(s for s in strings(load(f)) if "href" in s)
        for m in LINK.finditer(text):
            section, rid, anchor = m.groups()
            total[section] += 1
            if not ok(section, rid, anchor):
                bad[(f, m.group(0))] += 1
    print("in-app links:", dict(total), "total", sum(total.values()))
    print("leading nowhere:", sum(bad.values()))
    for (f, link), n in bad.most_common(60):
        print(f"  {n:4}  {f:<18} {link}")


if __name__ == "__main__":
    main()
