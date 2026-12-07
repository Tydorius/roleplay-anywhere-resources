"""The freeze harness and the build gate (design 14): the smallest plan that
makes the real pipeline build one recipe — wings, storeys and cellar included,
with no model call — and the gate that pushes that plan through the builder and
the validator. An entry is frozen only from a build with 0 errors and 0 dropped
(14.4), so the gate is how the freeze work is measured: it reports, per recipe,
wealth tier and seed, what builds clean and why the rest do not.

One configuration lays its plan out once: the build hands back the winning
attempt's world and assembler context (``api._layout_and_build``'s ``trace``),
and ``diagnose`` reads both.

This module emits nothing. No entry is written, ``library/built/`` stays
absent, and nothing changes at generation time. ``api`` and ``library`` are
imported inside the functions: the package's ``__init__`` must never import
this module (a cycle)."""
import os
import shutil
import tempfile

# how each part reached its layout, for the verbose lines
_HOW = {True: "wing-mode", False: "fallback", None: "old method"}


def freeze_plan(recipe, band, wealth, lib=None):
    """The smallest plan the pipeline builds a recipe from. A compound whose
    only P1 part is the gate makes every other wing a part of the library's
    own, and the recipe rewrites the compound's shape, sides and parts — so
    the plan names one building and one part, and everything else the recipe
    assembles comes from the library.

    A one-room cottage beside it is the player's home: the builder refuses a
    character who sleeps where no bed stands, and a clinic or a station has
    none — without the cottage those recipes would fail the gate for the
    harness, not for themselves. The recipe dict is left unmodified."""
    from worldgen import library as library_mod
    if lib is None:
        lib = library_mod.load()
    entry_wing = lib.wings[recipe["entrance"]["wing"]]
    kind = recipe["kinds"][0]
    gate = recipe["id"] + " gate"
    cottage = "Gatekeeper's Cottage"
    rooms = [(r.get("name"), r.get("share") or "medium", r.get("purpose"))
             for r in (entry_wing.get("rooms") or [])]
    return {
        "name": "Freezevale",
        "worldBackground": "A crossroads kept quiet so one building may be "
                           "frozen exactly as it stands.",
        "mapSize": "medium",
        "setting": {"era": "medieval", "technology": "stone and iron",
                    "density": "sparse", "climate": "temperate",
                    "band": band},
        "zones": [{
            "name": "Crossroads", "kind": "village crossroads",
            "sizeClass": "large",
            "description": "The building round its yard at the meeting of "
                           "two roads.",
            "ground": "grass", "adjacentTo": [], "outdoor": [],
            "buildings": [
                {"name": gate, "kind": kind, "sizeClass": "medium",
                 "purpose": f"the {kind} itself", "storeys": 2,
                 "yard": None, "wealth": wealth},
                {"name": cottage, "kind": "cottage", "sizeClass": "small",
                 "purpose": "a bed for the traveller", "storeys": 1,
                 "yard": None, "wealth": wealth},
            ],
            "dressing": {"paths": "dirt", "props": [], "filler": []},
        }, {
            "name": "Emberford", "kind": "hamlet", "sizeClass": "small",
            "description": "A few cottages down the road.",
            "ground": "grass", "adjacentTo": ["Crossroads"], "outdoor": [],
            "buildings": [],
            "dressing": {"paths": "dirt", "props": [], "filler": []},
        }],
        "compounds": [{
            "name": gate + " Compound", "zone": "Crossroads",
            "shape": "enclosure", "courtyard": "medium", "walls": "solid",
            "parts": [{"building": gate, "at": "edge:south:center",
                       "gate": True}],
        }],
        "roads": [{"from": "Crossroads", "to": "Emberford", "kind": "dirt"}],
        "templates": [],
        "buildings": [{
            "name": gate, "wall": "timber", "ground": "wood",
            "rooms": [{"name": rn, "share": rs, "purpose": "p", "use": ru}
                      for (rn, rs, ru) in rooms],
            "connections": [],
            "entrance": {"room": rooms[0][0], "side": "south"},
            "furniture": [],
        }, {
            "name": cottage, "wall": "timber", "ground": "wood",
            "rooms": [{"name": "Bedroom", "share": "small", "purpose": "a bed",
                       "use": "bedroom"}],
            "connections": [],
            "entrance": {"room": "Bedroom", "side": "south"},
            "furniture": [],
        }],
        "npcs": [], "player": {"name": "Traveller", "home": cottage},
        "extensions": [],
    }


def layout(plan, seed):
    """``(world, trace)`` for one layout of ``plan``, the assembler on and the
    floors extension asked for: the run's world, and the trace that pairs
    each attempt with its assembler context. ``diagnose`` reads both."""
    import worldgen
    trace = []
    world = worldgen.run(plan, seed=seed, extensions=("floors",),
                         room_assembler=True, trace=trace)
    return world, trace


def diagnose(world, trace=()):
    """What one layout produced, with no build: the recipe's compound as the
    pipeline placed it — its footprint, each part's rect and storeys, the
    wings that fell back, the run's failures. The part rects are relative to
    the compound's rect, the frame a frozen entry's own cells will use.
    ``trace`` is a run's (from ``layout``, or a build's through
    ``api._layout_and_build``); the context is the one paired with ``world``
    in it. A world that is None — a layout that raised before one stood —
    diagnoses to nothing."""
    ctx = None
    for w, c in trace or ():
        if w is world:
            ctx = c
    compound = next((c for c in getattr(world, "compounds", None) or []
                     if getattr(c.compound, "from_recipe", None)), None)
    parts = []
    if compound is not None:
        for b in compound.parts:
            parts.append({
                "name": b.layout.design.name,
                "assembled": getattr(b.layout, "assembled", False),
                "wing_mode": getattr(b.layout, "wing_mode", None),
                "storeys": b.layout.design.storeys,
                "rect": [b.lot.x - compound.rect.x, b.lot.y - compound.rect.y,
                         b.lot.w, b.lot.h],
            })
    names = {p["name"] for p in parts}
    fallbacks = ctx.fallbacks if ctx is not None else {}
    return {
        "footprint": ([compound.rect.w, compound.rect.h]
                      if compound is not None else None),
        "parts": parts,
        "fallbacks": {n: reason for n, reason in fallbacks.items()
                      if n in names},
        "failures": [f"{what}: {reason}"
                     for what, reason in getattr(world, "failures", ())],
    }


def gate(recipe, band, wealth, seed, out_dir=None):
    """One configuration through the real pipeline, its plan laid out once:
    the freeze plan through the builder and the validator, the layout's own
    world and assembler context read back from the build's trace. The result
    is the diagnose dict plus the configuration's name and:

    ``ok`` — the build ran, the validator found no error, the mods check
    raised no issue, and nothing was dropped (14.4's gate); ``zip`` — its
    name, or None; ``errors`` — the ERROR lines the build emitted, each
    once, the first six. An exception inside the build is a failed gate,
    never a crash. Without ``out_dir`` the build's folder is temporary and
    removed; with it the folder stays as
    ``<out_dir>/<recipe>.<band>.<wealth>.<seed>/``."""
    from worldgen import api
    from worldgen import library as library_mod
    lib = library_mod.load()
    rd = lib.buildings.get(recipe)
    if rd is None:
        raise KeyError(f"no recipe {recipe!r} in the building library")
    plan = freeze_plan(rd, band, wealth, lib=lib)
    result = {"recipe": rd["id"], "band": band, "wealth": wealth, "seed": seed}
    lines, trace = [], []
    folder = (os.path.join(out_dir, f"{rd['id']}.{band}.{wealth}.{seed}")
              if out_dir else None)
    tmp = None if folder else tempfile.mkdtemp(prefix="worldgen-freeze-")
    try:
        summary = api._layout_and_build(plan, seed=seed, out_dir=folder or tmp,
                                        extra_exts=("floors",),
                                        emit=lines.append, trace=trace)
        result["ok"] = bool(summary["ok"])
        result["validator_errors"] = summary["validator_errors"]
        result["zip"] = summary["zip"]
        result["errors"] = _error_lines(lines)
    except Exception as exc:
        result["ok"] = False
        result["validator_errors"] = None
        result["zip"] = None
        result["errors"] = [f"RAISED {type(exc).__name__}: {exc}"]
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)
    # the build's own layout: after a layout that raised, the last attempt's
    result.update(diagnose(trace[-1][0] if trace else None, trace))
    result["out"] = folder
    return result


def sweep(lib=None, recipes=None, bands=None, tiers=None, seeds=(1, 2, 3),
          out_dir=None):
    """``gate`` for every recipe and band pair, wealth tier and seed — a
    generator, not a list: a configuration costs one layout and a build, and
    the CLI prints as it goes. Recipes come in ``lib.buildings`` order, a
    recipe's own bands narrowed by ``bands`` (a band the recipe does not
    serve is skipped silently), the tiers defaulting to the library's."""
    from worldgen import library as library_mod
    if lib is None:
        lib = library_mod.load()
    wanted = set(recipes) if recipes is not None else None
    tiers = list(tiers) if tiers is not None else list(lib.tiers)
    for rid, rd in lib.buildings.items():
        if wanted is not None and rid not in wanted:
            continue
        for band in rd.get("bands") or []:
            if bands is not None and band not in bands:
                continue
            for wealth in tiers:
                for seed in seeds:
                    yield gate(rid, band, wealth, seed, out_dir=out_dir)


def report(result, out=print):
    """One line: recipe, band, wealth and seed in fixed columns, the
    verdict, the footprint, and — after a failure — the first error."""
    line = (f"{result['recipe']:<22}  {result['band']:<11}  "
            f"{result['wealth']:<8}  seed {result['seed']}  "
            f"{'ok' if result['ok'] else 'FAIL'}")
    fp = result.get("footprint")
    line += f"  {fp[0]}x{fp[1]}" if fp else "  -"
    if not result["ok"] and result.get("errors"):
        line += "  " + _error_text(result["errors"][0])
    out(line, flush=True)


def cli(recipes=None, bands=None, wealth=None, seeds=None, out=None,
        verbose=False):
    """The ``library freeze`` command's body: a header, one line per
    configuration (with the parts, failures and fallbacks indented above it
    when ``verbose``), a tally per recipe and band, a tally overall. It is a
    gate: 1 when any configuration failed, 0 when every one built clean, and
    2 when there is nothing to judge — a recipe or a wealth tier the library
    does not have, or no recipe serving the bands asked for. ``out`` keeps
    each configuration's build under it."""
    from worldgen import library as library_mod
    lib = library_mod.load()
    wanted = set(recipes) if recipes is not None else None
    unknown = sorted(wanted - set(lib.buildings)) if wanted else []
    if unknown:
        print("freeze: no recipe " + ", ".join(repr(u) for u in unknown)
              + " in the building library (recipes: "
              + ", ".join(lib.buildings) + ")", flush=True)
        return 2
    tiers = list(wealth) if wealth is not None else list(lib.tiers)
    bad_tiers = sorted(set(tiers) - set(lib.tiers))
    if bad_tiers:
        print("freeze: no wealth tier " + ", ".join(repr(t) for t in bad_tiers)
              + f" (tiers: {', '.join(lib.tiers)})", flush=True)
        return 2
    seeds = list(seeds) if seeds is not None else [1, 2, 3]
    pairs = [(rid, band)
             for rid, rd in lib.buildings.items()
             if wanted is None or rid in wanted
             for band in (rd.get("bands") or [])
             if bands is None or band in bands]
    if not pairs:
        print("freeze: nothing to check: none of the selected recipes serves "
              + (", ".join(bands) if bands is not None else "a band"),
              flush=True)
        return 2
    print(f"freeze: {len(pairs) * len(tiers) * len(seeds)} configurations — "
          f"{len(pairs)} recipe and band pairs x {len(tiers)} tiers "
          f"x {len(seeds)} seeds", flush=True)
    passed = total = 0
    pair, tally = None, [0, 0]

    def tally_line():
        print(f"{pair[0]} [{pair[1]}]: {tally[0]} of {tally[1]} build clean",
              flush=True)

    for result in sweep(lib=lib, recipes=recipes, bands=bands, tiers=tiers,
                        seeds=seeds, out_dir=out):
        key = (result["recipe"], result["band"])
        if key != pair:
            if pair is not None:
                tally_line()
            pair, tally = key, [0, 0]
        if verbose:
            _detail(result)
        report(result)
        tally[1] += 1
        total += 1
        if result["ok"]:
            tally[0] += 1
            passed += 1
    if pair is not None:
        tally_line()
    print(f"freeze: {passed} of {total} build clean", flush=True)
    return 1 if passed < total else 0


def _detail(result):
    """The verbose lines above a report line: how each part reached its
    layout and where it landed, then the run's failures and fallbacks."""
    for p in result["parts"]:
        x, y, w, h = p["rect"]
        n = p["storeys"]
        print(f"  part {p['name']}  {_HOW[p['wing_mode']]}  "
              f"{n} storey{'' if n == 1 else 's'}  at {x},{y} {w}x{h}",
              flush=True)
    for failure in result["failures"]:
        print("  failure " + failure, flush=True)
    for name, reason in result["fallbacks"].items():
        print(f"  fallback {name}: {reason}", flush=True)


def _error_lines(chunks):
    """The build's errors, in order, each once, the first six. A line opening
    with ERROR is one — unless it ends in a colon: then it is a heading, and
    the indented items under it are the errors (dropped planned content names
    what it dropped one line at a time). ``emit`` is handed chunks that hold
    several lines."""
    lines = [line for chunk in chunks for line in str(chunk).splitlines()]
    out = []
    for i, line in enumerate(lines):
        if not line.startswith("ERROR"):
            continue
        if line.rstrip().endswith(":"):
            listed = False
            for item in lines[i + 1:]:
                if not item.startswith((" ", "\t")):
                    break
                text = item.strip().lstrip("- ").strip()
                if text and text not in out:
                    out.append(text)
                    listed = True
            if listed:
                continue
        if line not in out:
            out.append(line)
    return out[:6]


def _error_text(line):
    """One error line without its ERROR prefix, for the report's tail."""
    for prefix in ("ERROR: ", "ERROR "):
        if line.startswith(prefix):
            return line[len(prefix):]
    return line
