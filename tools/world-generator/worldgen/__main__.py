"""CLI: python -m worldgen layout|generate|check-provider|library ...

A thin wrapper over ``worldgen/api.py`` (the library the Scenario Editor
drives). ``layout`` re-lays-out a saved plan with no model calls; ``generate``
runs the model phases on an idea and builds the scenario; both print a
one-line JSON summary as their last line, for collection scripts.
The builder, validator and renderer live vendored in ``worldgen/vendor/``.
"""
import argparse
import json
import os
import sys

from worldgen import api
from worldgen.extensions import IDS, expand_notes


def _print_event(e):
    """One progress event as a CLI line."""
    tail = ""
    if "calls" in e:
        tail = f"  [{e['calls']} calls, {e['tokens']} tokens]"
    print(f"[{e.get('phase')}] {e.get('label')}{tail}")


def _generate_args(args):
    """generate()'s world arguments from --idea and the rest, or from a
    --settings file with any flags given on top. ValueError when unusable."""
    if args.settings:
        from worldgen import settings as settings_mod
        s = settings_mod.read(args.settings)
        print(f"settings: {args.settings} ({s['mode']} form"
              f"{', with its World Frame' if s.get('frame') else ''})")
        extensions = tuple(sorted(set(s["extensions"]) | set(args.ext)))
        return {"idea": args.idea if args.idea is not None else s["idea"],
                "seed": args.seed if args.seed is not None else s["seed"],
                "extensions": extensions,
                # the settings file's list is the authority: floors runs only
                # when it (or --ext floors) says so, unless --no-floors wins
                "floors": "floors" in extensions
                and not getattr(args, "no_floors", False),
                "library": s["library"] if args.library is None else args.library,
                "item_library": (s["item_library"] if args.item_library is None
                                 else args.item_library),
                "room_assembler": (bool(s.get("room_assembler"))
                                   if getattr(args, "room_assembler", None) is None
                                   else getattr(args, "room_assembler", None)),
                # the settings file's cellars choice rules unless the flag
                # turns them off, the same hand the other switches get
                "basements": (bool(s.get("basements"))
                              if getattr(args, "basements", None) is None
                              else bool(getattr(args, "basements", None))),
                # built buildings: the file's choice unless --no-built
                "built": (bool(s.get("built", True))
                          if getattr(args, "built", None) is None
                          else bool(getattr(args, "built", None))),
                "frame": s.get("frame"),
                "questionnaire": settings_mod.questionnaire(s)}
    if not args.idea:
        raise ValueError("give --idea, or --settings with a world settings file")
    return {"idea": args.idea, "seed": 1 if args.seed is None else args.seed,
            "extensions": args.ext,
            # getattr: callers may build their Namespace by hand (old tests)
            "floors": not getattr(args, "no_floors", False),
            "library": args.library is not False,
            "item_library": args.item_library is not False,
            # on by default; only --no-room-assembler turns it off
            "room_assembler": getattr(args, "room_assembler", None) is not False,
            # cellars too: on by default, --no-basements folds them up
            "basements": getattr(args, "basements", None) is not False,
            "built": getattr(args, "built", None) is not False}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="worldgen")
    sub = ap.add_subparsers(dest="command", required=True)
    lay = sub.add_parser("layout", help="lay out a merged plan and build the scenario")
    lay.add_argument("--plan", required=True)
    lay.add_argument("--out", required=True)
    lay.add_argument("--seed", type=int, default=1)
    lay.add_argument("--ext", action="append", default=[], choices=list(IDS),
                     help="enable an extension (repeatable; also read from "
                          "plan.json)")
    lay.add_argument("--no-floors", action="store_true", default=False,
                     help="turn the floors extension off (it is on by default; "
                          "a plan that records its extensions keeps what it "
                          "recorded unless this is given)")
    lay.add_argument("--no-basements", dest="basements", action="store_false",
                     default=None,
                     help="keep every room on the ground floor: cellars fold "
                          "back into the buildings above them (on by default)")
    lay.add_argument("--no-built", dest="built", action="store_false", default=None,
                     help="assemble every recipe building live, even where the "
                          "building library holds a built (frozen) entry for "
                          "it (built entries are stamped by default)")
    lay.add_argument("--room-assembler", dest="room_assembler", action="store_true",
                     default=None,
                     help="place library buildings from the room library's "
                          "own rooms, upper storeys included (on by default, "
                          "so this changes nothing; the old footprint method "
                          "otherwise)")
    lay.add_argument("--no-room-assembler", dest="room_assembler",
                     action="store_false", default=None,
                     help="lay rooms out with the older room cutter instead "
                          "of the room library's own rooms")
    gen = sub.add_parser("generate", help="run the model phases on an idea and build the scenario")
    gen.add_argument("--idea", default=None,
                     help="the world in one line (or give --settings)")
    gen.add_argument("--settings", default=None,
                     help="a world settings file (settings.json from a run folder, or one "
                          "exported from the Scenario Editor): its idea, answers, frame, seed, "
                          "extensions, room- and item-library choices and room-assembler "
                          "choice; --idea, --seed, --ext, --no-library, --no-item-library "
                          "and the room-assembler flags still override it")
    gen.add_argument("--provider", required=True)
    gen.add_argument("--out", required=True)
    gen.add_argument("--seed", type=int, default=None, help="layout seed (default 1)")
    gen.add_argument("--providers", default=None, help="providers.json path (default: repo root)")
    gen.add_argument("--no-library", dest="library", action="store_false", default=None,
                     help="furnish every room with the model (the old method) instead of "
                          "the room library")
    gen.add_argument("--no-item-library", dest="item_library", action="store_false",
                     default=None,
                     help="the model invents every item (the old method) instead of "
                          "stocking containers from the item library")
    gen.add_argument("--ext", action="append", default=[], choices=list(IDS),
                     help="enable an extension (repeatable; recorded in "
                          "plan.json)")
    gen.add_argument("--no-floors", action="store_true", default=False,
                     help="turn the floors extension off (it is on by default; "
                          "with --settings the file's list rules unless this "
                          "is given)")
    gen.add_argument("--no-built", dest="built", action="store_false", default=None,
                     help="assemble every recipe building live, even where the "
                          "building library holds a built (frozen) entry for "
                          "it (built entries are stamped by default; with "
                          "--settings the file's choice rules unless this is "
                          "given)")
    gen.add_argument("--no-basements", dest="basements", action="store_false",
                     default=None,
                     help="keep every room on the ground floor: cellars fold "
                          "back into the buildings above them (on by default; "
                          "with --settings the file's choice rules unless "
                          "this is given)")
    gen.add_argument("--room-assembler", dest="room_assembler", action="store_true",
                     default=None,
                     help="place library buildings from the room library's "
                          "own rooms, upper storeys included (on by default, "
                          "so this changes nothing; also read from a "
                          "--settings file)")
    gen.add_argument("--no-room-assembler", dest="room_assembler",
                     action="store_false", default=None,
                     help="lay rooms out with the older room cutter instead "
                          "of the room library's own rooms (with --settings "
                          "the file's choice rules unless this is given)")
    chk = sub.add_parser("check-provider",
                         help="send one tiny request and report the model and latency")
    chk.add_argument("name", help="provider name from providers.json")
    chk.add_argument("--providers", default=None, help="providers.json path (default: repo root)")
    lib = sub.add_parser("library", help="check the room and item libraries and report coverage")
    lib.add_argument("action", choices=["check", "items", "groups", "rooms", "built", "freeze"],
                     help="check: validate every room library file; "
                          "items: validate every library/items file; "
                          "groups: validate every library/groups file; "
                          "rooms: validate every library/rooms file; "
                          "built: validate every library/built file; "
                          "freeze: build every recipe from its gate part alone "
                          "and report what builds clean")
    lib.add_argument("--path", default=None, help="library folder (default: library/)")
    lib.add_argument("--coverage", action="store_true",
                     help="also list room slots that no object can fill, or the "
                          "item library's coverage table")
    lib.add_argument("--recipe", action="append",
                     help="freeze: narrow to one building recipe (repeatable)")
    lib.add_argument("--band", action="append",
                     help="freeze: narrow to one band (repeatable)")
    lib.add_argument("--wealth", action="append",
                     help="freeze: narrow to one wealth tier (repeatable)")
    lib.add_argument("--seed", type=int, action="append",
                     help="freeze: narrow to one seed (repeatable)")
    lib.add_argument("--settlement", action="append",
                     help="freeze: build in a settlement of this size — hamlet, "
                          "village, town or city (repeatable; a village unless "
                          "asked)")
    lib.add_argument("--out", default=None,
                     help="freeze: keep each build under this folder")
    lib.add_argument("--write", default=None, metavar="DIR",
                     help="freeze: stage each clean configuration's entry "
                          "under this folder, one file per band")
    lib.add_argument("--overwrite", action="store_true",
                     help="freeze: with --write, replace an entry already in "
                          "the folder whose content differs")
    lib.add_argument("--verbose", action="store_true",
                     help="freeze: show how each wing was assembled")
    pla = sub.add_parser("places", help="build a place pack: buildings the game itself puts "
                                        "down as an open world is explored")
    pla.add_argument("action", choices=["build", "add", "check", "art"],
                     help="build: a pack of the library's own buildings; add: one region of a "
                          "scenario zip, into a new or existing pack; check: validate a pack; art: the library's "
                          "pictures, for the library-art mod")
    pla.add_argument("--out", required=True, help="the pack's folder")
    pla.add_argument("--builds", default=None, metavar="DIR",
                     help="build: the folder \"library freeze --out DIR\" kept its builds in; "
                          "its inns, farms, manors and castles join the pack")
    pla.add_argument("--band", action="append",
                     help="build: only this band (repeatable); add: the building's band")
    pla.add_argument("--wealth", action="append",
                     help="build: only this wealth tier (repeatable); add: the building's tier")
    pla.add_argument("--seed", type=int, action="append", help="build: a layout seed (repeatable)")
    pla.add_argument("--scenario", default=None, help="add: the scenario zip")
    pla.add_argument("--region", default=None, help="add: the building's or its grounds' name")
    pla.add_argument("--kind", action="append",
                     help="add: what a place of this sort is called (repeatable)")
    args = ap.parse_args(argv)

    if args.command == "places" and args.action == "art":
        from worldgen import art_pack
        n, m = art_pack.write(args.out)
        print(f"art: {n} object pictures, {m} item pictures")
        return 0

    if args.command == "places":
        from worldgen import places
        return places.cli(args.action, args.out, builds=args.builds, bands=args.band,
                          wealth=args.wealth, seeds=args.seed, scenario=args.scenario,
                          region=args.region, kinds=args.kind, band=(args.band or [None])[0],
                          tier=(args.wealth or [None])[0])

    if args.command == "library":
        if args.action == "items":
            from worldgen import item_library as item_mod
            items_dir = os.path.join(args.path, "items") if args.path else None
            items = item_mod.load(items_dir)
            errors = item_mod.check(items)
            for e in errors:
                print("ERROR " + e)
            print(f"items: {len(items)} items, {len(errors)} error(s)")
            if not errors and args.coverage:
                item_mod.report(items)
            return 1 if errors else 0
        if args.action == "groups":
            from worldgen import library as library_mod
            from worldgen import room_groups as groups_mod
            lb = library_mod.load(args.path or library_mod.LIB_DIR)
            data = groups_mod.load(os.path.join(args.path, "groups")
                                   if args.path else None)
            errors = groups_mod.check(data, lb)
            for e in errors:
                print("ERROR " + e)
            real = [k for k in data["groups"] if not str(k).startswith("!")]
            print(f"groups: {len(real)} groups, {len(data['recipes'])} recipes, "
                  f"{len(errors)} error(s)")
            return 1 if errors else 0
        if args.action == "rooms":
            from worldgen import fixed_rooms as rooms_mod
            from worldgen import library as library_mod
            from worldgen import room_groups as groups_mod
            lb = library_mod.load(args.path or library_mod.LIB_DIR)
            gdata = groups_mod.load(os.path.join(args.path, "groups")
                                    if args.path else None)
            rooms = rooms_mod.load(os.path.join(args.path, "rooms")
                                   if args.path else None)
            errors = rooms_mod.check(rooms, gdata, lb)
            for e in errors:
                print("ERROR " + e)
            retired = len(rooms) - len(rooms_mod.active(rooms))
            print(f"rooms: {len(rooms)} rooms ({retired} retired, "
                  f"{len(rooms_mod.active(rooms))} active), "
                  f"{len(errors)} error(s)")
            return 1 if errors else 0
        if args.action == "built":
            from worldgen import fixed_rooms as rooms_mod
            from worldgen import library as library_mod
            lb = library_mod.load(args.path or library_mod.LIB_DIR)
            rooms = rooms_mod.load(os.path.join(args.path, "rooms")
                                   if args.path else None)
            # the loader's own findings first, as `library check` has them: a
            # file that cannot be read, an entry that is no object, a
            # duplicate id — none of them reaches lb.built
            errors = (list(getattr(lb, "load_errors", []))
                      + list(getattr(lb, "dupes", [])))
            warnings = []
            library_mod.check_built(lb, errors.append, warnings.append, rooms=rooms)
            for e in errors:
                print("ERROR " + e)
            by_band = {}
            for entry in lb.built.values():
                by_band[entry.get("band")] = by_band.get(entry.get("band"), 0) + 1
            bands = ", ".join(f"{b} {by_band[b]}" for b in lb.bands if by_band.get(b))
            retired = len([x for x in lb.built.values() if x.get("retired")])
            print(f"built: {len(lb.built)} entries ({retired} retired"
                  f"{'; ' + bands if bands else ''}), "
                  f"{len(errors)} error(s), {len(warnings)} warning(s)")
            return 1 if errors else 0
        if args.action == "freeze":
            from worldgen import freeze as freeze_mod
            return freeze_mod.cli(args.recipe, args.band, args.wealth,
                                  args.seed, args.out, args.verbose,
                                  write_dir=args.write,
                                  overwrite=args.overwrite,
                                  settlements=args.settlement)
        from worldgen import library as library_mod
        lb = library_mod.load(args.path or library_mod.LIB_DIR)
        errors, warnings, infos = library_mod.check(lb)
        gaps = library_mod.coverage(lb) if args.coverage else None
        library_mod.report(lb, errors, warnings, infos, gaps)
        return 1 if errors else 0

    if getattr(args, "ext", None):
        _full, notes = expand_notes(args.ext)
        for note in notes:
            print(note)

    if args.command == "check-provider":
        from worldgen import llm
        kwargs = {"providers_path": args.providers} if args.providers else {}
        try:
            report = llm.check_provider(args.name, **kwargs)
        except llm.LLMError as e:
            print(f"FAILED: {e}")
            return 1
        if report["ok"]:
            served = f" (served: {report['served_model']})" if report.get("served_model") else ""
            tokens = f", {report['tokens']} tokens" if report.get("tokens") is not None else ""
            print(f"provider {report['provider']}: model {report['model']}{served}, "
                  f"{report['seconds']}s{tokens}, reply: {report['reply']!r}")
            return 0
        print(f"FAILED: {report['error']}")
        return 1

    if args.command == "generate":
        try:
            run = _generate_args(args)
        except ValueError as e:
            print(f"FAILED: {e}")
            return 2

    try:
        if args.command == "layout":
            summary = api.relayout(args.plan, seed=args.seed, extensions=args.ext,
                                   out_dir=args.out, progress=_print_event, emit=print,
                                   room_assembler=(getattr(args, "room_assembler", None)
                                                    is not False),
                                   floors=not args.no_floors,
                                   basements=getattr(args, "basements", None) is not False,
                                   built=getattr(args, "built", None) is not False)
        else:
            summary = api.generate(provider=args.provider, out_dir=args.out,
                                   progress=_print_event, providers_path=args.providers,
                                   emit=print, **run)
    except api.Cancelled:
        print("CANCELLED")
        return 1
    except Exception as e:
        from worldgen import llm, phases
        if not isinstance(e, (llm.LLMError, phases.PhaseError)):
            raise
        print(f"FAILED: {e}")
        print(json.dumps({"ok": False, "provider": getattr(args, "provider", None),
                          "idea": getattr(args, "idea", None), "error": str(e)},
                         ensure_ascii=False))
        return 1
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
