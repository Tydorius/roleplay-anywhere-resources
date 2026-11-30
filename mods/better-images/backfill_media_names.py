#!/usr/bin/env python3
"""Backfills media-names.json in every workspace of the gallery: media folders whose template id
a workspace regen has orphaned get the template's name back from the scenario snapshots on disk,
so the gallery matches kept images to the current templates again (see image_gallery.py).

    python backfill_media_names.py                 # the gallery's own workspace folder
    python backfill_media_names.py --work DIR      # another folder, e.g. a copy for testing

Prints one line per workspace with how many media folders it resolved. Existing sidecar entries
are never rewritten, so it only fills what is missing and is safe to run at any time.
"""
import argparse, json, sys
from pathlib import Path

import image_gallery as ig


def backfill_workspace(d):
    """Backfills one workspace folder; returns how many media folders were resolved, or None if
    it has no scenario.json and is not a workspace."""
    src = {"id": "work/" + d.name, "dir": d, "data": d / "scenario.json"}
    if not src["data"].is_file():
        return None
    things = {}
    ig.index_things(json.loads(src["data"].read_text("utf-8")), things)
    _, added = ig.backfill_media_names(src, things, ig.disk_media(src))
    return added


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", type=Path, default=ig.WORK, help="the gallery's workspace folder")
    a = ap.parse_args()
    if not a.work.is_dir():
        sys.exit(f"no workspace folder at {a.work}")
    for d in sorted(p for p in a.work.iterdir() if (p / "scenario.json").exists()):
        print(f"{d.name}: {backfill_workspace(d)} media folder(s) resolved")


if __name__ == "__main__":
    main()
