"""Run every extractor and write the app's data files.

usage: python3 -I tools/build.py <source_root> [<out_dir>]
       (out_dir defaults to docs/data next to this tools folder)

source_root is the folder holding the unzipped book folders
("Players Handbook (2014)", "Monster Manual (2014)", ...).
"""
import datetime
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ddb import BOOKS

# (script, output files). The first output of each is a list of records loaded at startup;
# files listed in LAZY are loaded only when the app first needs them.
EXTRACTORS = [
    ("extract_spells.py", ["spells.json"]),
    ("extract_conditions.py", ["conditions.json"]),
    ("extract_monsters.py", ["monsters.json", "lore.json"]),
    ("extract_equipment.py", ["equipment.json", "weapon-properties.json"]),
    ("extract_items.py", ["items.json"]),
    ("extract_classes.py", ["classes.json"]),
    ("extract_races.py", ["races.json"]),
    ("extract_feats.py", ["feats.json"]),
    ("extract_backgrounds.py", ["backgrounds.json"]),
    ("extract_rules.py", ["rules.json", "rules-text.json"]),     # last: it links to feats, backgrounds, items
]
LAZY = {"lore.json", "rules-text.json"}


def main():
    src = os.path.abspath(sys.argv[1])
    out_dir = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else os.path.join(HERE, "..", "docs", "data")
    os.makedirs(out_dir, exist_ok=True)
    counts, files, lazy = {}, {}, {}
    for script, outs in EXTRACTORS:
        paths = [os.path.join(out_dir, o) for o in outs]
        subprocess.run([sys.executable, "-I", os.path.join(HERE, script), src, *paths], check=True)
        for name, path in zip(outs, paths):
            key = name.removesuffix(".json")
            with open(path, encoding="utf-8") as fh:
                counts[key] = len(json.load(fh))
            (lazy if name in LAZY else files)[key] = name
    # links that needed every file to exist (rules sections, chapter references, bare names)
    subprocess.run([sys.executable, "-I", os.path.join(HERE, "link.py"), out_dir], check=True)
    # the Features list is cut from the finished class and race files, so it runs after the linker
    subprocess.run([sys.executable, "-I", os.path.join(HERE, "extract_features.py"), out_dir], check=True)
    with open(os.path.join(out_dir, "features.json"), encoding="utf-8") as fh:
        counts["features"] = len(json.load(fh))
    files["features"] = "features.json"
    manifest = {
        "built": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "books": [{"code": code, "name": name} for code, name in BOOKS.values()],
        "files": files,
        "lazy": lazy,
        "counts": counts,
    }
    with open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=1)
    sizes = {f: f"{os.path.getsize(os.path.join(out_dir, f)) // 1024} KB" for f in [*files.values(), *lazy.values()]}
    print("manifest:", counts)
    print("sizes:", sizes)


if __name__ == "__main__":
    main()
