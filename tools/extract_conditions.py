"""Extract the conditions from PHB Appendix A.

usage: python3 -I extract_conditions.py <source_root> <out.json>
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ddb import clean_html, heading_level, load_article, page_path, slugify, text_of

ROOT, OUT = sys.argv[1], sys.argv[2]


def main():
    path = page_path(ROOT, "Players Handbook (2014)", "Appendix A_ Conditions")
    art = load_article(path)
    out = []
    for h in art.find_all("h2"):
        body = []
        for sib in h.find_next_siblings():
            if heading_level(sib) is not None and heading_level(sib) <= 2:
                break
            if sib.name == "div" and not text_of(sib):   # empty image grids
                continue
            body.append(sib)
        name = text_of(h)
        out.append({"id": slugify(name), "name": name, "source": "PHB",
                    "ref": {"page": os.path.basename(path), "anchor": h.get("id")},
                    "html": clean_html(body)})
    out.sort(key=lambda c: c["name"])
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, separators=(",", ":"))
    print(f"conditions: {len(out)}")


if __name__ == "__main__":
    main()
