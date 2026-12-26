"""The library's reviewed art as data for the running game: what the ``library-art``
code mod looks in before the game draws an object or an item.

The folder holds ``index.json`` and the pictures::

    objects/<band>/<object id>.webp    items/<item id>.<look>.webp

    {"format": 1,
     "objects": [{"file", "band", "size": [w, h], "names": [...], "looks": "..."}],
     "items":   [{"file", "bands": [...], "names": [...], "looks": "..."}]}

``names`` are what the library calls the thing in that band, first, then its
aliases. ``looks`` is the text the picture was drawn from, so the mod can tell a
stone bench from a wooden one. Only reviewed pictures ship."""
import json
import os
import shutil

from . import item_library, library_art
from .library import LIB_DIR

FORMAT = 1


def _json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _names(entry, band):
    names = entry.get("names") or {}
    first = names.get(band) or names.get("*")
    out = []
    for n in [first, *(entry.get("aliases") or [])]:
        if n and n.lower() not in (x.lower() for x in out):
            out.append(n)
    return out


def objects():
    """``[(index row, source file)]`` for every reviewed object picture."""
    by_id = {}
    folder = os.path.join(LIB_DIR, "objects")
    for fn in sorted(os.listdir(folder)):
        for o in _json(os.path.join(folder, fn))["objects"]:
            by_id[o["id"]] = o
    out = []
    for band in sorted(os.listdir(library_art.SPRITES_DIR)):
        for oid, e in sorted(library_art.load_index(band).items()):
            src = library_art.sprite_path(band, oid)
            o = by_id.get(oid)
            if not o or not e.get("reviewed") or not os.path.exists(src):
                continue
            out.append(({"file": f"objects/{band}/{oid}.webp", "band": band, "size": o["size"],
                         "names": _names(o, band), "looks": e.get("physical", "")}, src))
    return out


def items():
    """The same for item icons, one row per look."""
    index = _json(os.path.join(library_art.ITEM_SPRITES_DIR, "index.json"))
    out = []
    for item in item_library.load().values():
        for look in item.get("looks") or []:
            key = f"{item['id']}.{look['key']}"
            e, src = index.get(key), library_art.item_sprite_path(item["id"], look["key"])
            if not e or not e.get("reviewed") or not os.path.exists(src):
                continue
            names = []
            for band in e["bands"]:
                names += [n for n in _names(item, band) if n not in names]
            out.append(({"file": f"items/{key}.webp", "bands": e["bands"], "names": names,
                         "looks": e.get("physical", "")}, src))
    return out


def write(folder):
    """Write the folder afresh. Returns ``(objects, items)``, how many of each."""
    rows = {"objects": objects(), "items": items()}
    for kind, found in rows.items():
        shutil.rmtree(os.path.join(folder, kind), ignore_errors=True)
        for row, src in found:
            dst = os.path.join(folder, *row["file"].split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
    with open(os.path.join(folder, "index.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write('{"format": %d,\n' % FORMAT)
        for i, (kind, found) in enumerate(rows.items()):
            lines = ",\n".join(json.dumps(r, ensure_ascii=False) for r, _src in found)
            f.write(f'"{kind}": [\n{lines}\n]' + (",\n" if i == 0 else "}\n"))
    return len(rows["objects"]), len(rows["items"])
