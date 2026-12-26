"""The freeze harness and the build gate (design 14): the smallest plan that
makes the real pipeline build one recipe — wings, storeys and cellar included,
with no model call — and the gate that pushes that plan through the builder and
the validator. An entry is frozen only from a build with 0 errors and 0 dropped
(14.4), so the gate is how the freeze work is measured: it reports, per recipe,
wealth tier and seed, what builds clean and why the rest do not.

One configuration lays its plan out once: the build hands back the winning
attempt's world and assembler context (``api._layout_and_build``'s ``trace``),
and ``diagnose`` reads both.

This module writes nothing into the repository's own library: ``library/built/``
changes only when a person copies staged entries in, which is a reviewed
step. ``write`` stages the entries in a folder you name, and nothing changes
at generation time. ``api`` and ``library`` are
imported inside the functions: the package's ``__init__`` must never import
this module (a cycle)."""
import json
import os
import shutil
import tempfile

# how each part reached its layout, for the verbose lines
_HOW = {True: "wing-mode", False: "fallback", None: "old method"}


def freeze_plan(recipe, band, wealth, lib=None, settlement="village", built=False):
    """The smallest plan the pipeline builds a recipe from. A compound whose
    only P1 part is the gate makes every other wing a part of the library's
    own, and the recipe rewrites the compound's shape, sides and parts — so
    the plan names one building and one part, and everything else the recipe
    assembles comes from the library.

    A one-room cottage beside it is the player's home: the builder refuses a
    character who sleeps where no bed stands, and a clinic or a station has
    none — without the cottage those recipes would fail the gate for the
    harness, not for themselves. The recipe dict is left unmodified.

    The building stands in a ``settlement`` crossroads — a village unless
    asked otherwise: the height rules cap its wings by the size of the
    settlement they stand in, so the same recipe is built differently in a
    town, and the entry carries the settlement it was built in.

    The recipe is assembled live even where the library holds a built entry
    for it — an entry frozen from a stamped build would only be the old one
    again. ``built=True`` lets the entry be stamped."""
    from worldgen import library as library_mod
    from worldgen.model import SETTLEMENT_SIZES
    if lib is None:
        lib = library_mod.load()
    if settlement not in SETTLEMENT_SIZES:
        raise ValueError(f"no settlement size {settlement!r} (sizes: "
                         f"{', '.join(SETTLEMENT_SIZES)})")
    entry_wing = lib.wings[recipe["entrance"]["wing"]]
    kind = recipe["kinds"][0]
    gate = recipe["id"] + " gate"
    cottage = "Gatekeeper's Cottage"
    rooms = [(r.get("name"), r.get("share") or "medium", r.get("purpose"))
             for r in (library_mod.wing_at_tier(entry_wing, wealth, lib.tiers)
                       .get("rooms") or [])]
    return {
        "name": "Freezevale", "built": bool(built),
        "worldBackground": "A crossroads kept quiet so one building may be "
                           "frozen exactly as it stands.",
        "mapSize": "medium",
        "setting": {"era": "medieval", "technology": "stone and iron",
                    "density": "sparse", "climate": "temperate",
                    "band": band},
        "zones": [{
            "name": "Crossroads", "kind": f"{settlement} crossroads",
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


def _pieces(room):
    """A room record's pieces as comparable tuples: role, size and at."""
    return [(q.get("role"), q.get("size"), q.get("at"))
            for q in room.get("pieces") or []]


def _orientation(record, by_id):
    """``{"room", "turn", "mirror"}`` when one of the eight orientations of a
    stored room is exactly the record the assembler placed — size, doors and
    every piece's role, size and at — or None when the placed room is none of
    them (composed on the spot, or a stored one stretched past recognition)."""
    from worldgen import fixed_rooms
    base = by_id.get(record.get("id"))
    if base is None:
        return None
    for mirror in (False, True):
        for turn in range(4):
            r = fixed_rooms.rotate(base, turn, mirror)
            if (r["size"], r["doors"], _pieces(r)) == (record["size"],
                                                       record["doors"],
                                                       _pieces(record)):
                return {"room": base["id"], "turn": turn, "mirror": mirror}
    return None


def _inline(record):
    """The placed record as an entry carries it: every key but its
    description."""
    return {k: v for k, v in record.items() if k != "description"}


def _on_ring(rect, cell):
    """Whether ``cell`` stands on ``rect``'s ring (a door cell is one)."""
    x, y = cell
    return rect.contains_cell(cell) and (x in (rect.x, rect.x1)
                                         or y in (rect.y, rect.y1))


def _shift(cell, frame, off):
    """A cell of a storey's own ``frame`` as the compound's footprint holds
    it, at ``off``."""
    return [cell[0] - frame[0] + off[0], cell[1] - frame[1] + off[1]]


def _room_entry(room, use, frame, off, by_id, problems, where):
    """One placed room as the entry carries it: its name, its floor's
    top-left cell (bl-01's convention — the wall ring stands outside the
    placed rect), a reference when one of the eight orientations of a stored
    room is exactly the placed record and the record itself inline otherwise,
    and the room's ``use``. A room the assembler gave no record — a part laid
    out the old method — is a problem: nothing of the build is frozen."""
    x = {"name": room.base_name,
         "at": _shift((room.rect.x + 1, room.rect.y + 1), frame, off)}
    if room.synthetic:
        x["synthetic"] = True
    if room.record is None:
        problems.append(f"{where} room {room.base_name}: "
                        "placed without a room record")
    else:
        o = _orientation(room.record, by_id)
        x.update(o if o else {"inline": _inline(room.record)})
    if use:
        x["use"] = use
    return x


def _storey_entry(rooms, pairs, frame, off, uses, by_id, problems, where,
                  entrance=None):
    """One storey of the entry: its rooms and its door pairs, every cell in
    the compound's frame. ``frame`` is where this storey's own cells start
    (the ground building's rect, a storey plane's or the cellar's), ``off``
    where that frame sits in the compound's frame. A door names the two rooms
    of its own storey; a door cell that pairs with no other room and is not
    the entrance opens outward (``b`` is None)."""
    out_rooms, out_doors, used = [], [], set()
    for a, b in pairs:
        used.update((a, b))
        ra = [r for r in rooms if _on_ring(r.rect, a)]
        rb = [r for r in rooms if _on_ring(r.rect, b)]
        if len(ra) != 1 or len(rb) != 1:
            problems.append(f"{where}: door pair {a}-{b} sits on "
                            f"{len(ra)} and {len(rb)} rooms")
            continue
        out_doors.append({"a": ra[0].base_name, "b": rb[0].base_name,
                          "cells": [_shift(a, frame, off),
                                    _shift(b, frame, off)]})
    for r in rooms:
        out_rooms.append(_room_entry(r, uses.get(r.base_name), frame, off,
                                     by_id, problems, where))
        for c in sorted(r.doors):
            if c in used or c == entrance:
                continue
            out_doors.append({"a": r.base_name, "b": None,
                              "cells": [_shift(c, frame, off)]})
    _doors_on_records(out_rooms, out_doors,
                      _shift(entrance, frame, off) if entrance else None)
    return {"rooms": out_rooms, "doors": out_doors}


def _doors_on_records(rooms, doors, entrance=None):
    """bl-04: an inline record lists, among its ``doors`` offsets, every cell
    the storey opens on its room's ring — each pair's cell on its own room,
    each outward door, and ``entrance`` (a cell of the footprint) on the
    entrance room. The build opens some doors the record never offered: the
    compound's doors onto a courtyard or a neighbouring part, a filler's
    seam. The record as built has a door there, so the entry says so, and
    the checker's rule — a door on an inline room stands on one of its
    record's offsets — holds for every frozen entry. A ring corner has no
    offset and is left alone. The record is copied, never changed in
    place: the world's own room keeps its record."""
    from worldgen.library import _ring_offset
    by_name = {x["name"]: x for x in rooms if isinstance(x.get("inline"), dict)}
    if not by_name:
        return
    placed = []
    for d in doors:
        names = (d["a"],) if d["b"] is None else (d["a"], d["b"])
        placed += list(zip(names, d["cells"]))
    if entrance is not None:
        placed += [(n, entrance) for n in by_name]
    for name, cell in placed:
        x = by_name.get(name)
        if x is None:
            continue
        rec = x["inline"]
        w, h = rec["size"]
        side, k = _ring_offset((x["at"][0], x["at"][1], w, h), cell)
        if side is None:
            continue
        have = (rec.get("doors") or {}).get(side) or []
        if k in have:
            continue
        rec["doors"] = {sd: list(v) for sd, v in (rec.get("doors") or {}).items()}
        rec["doors"][side] = sorted(set(have) | {k})


def entry(world, recipe, band, wealth, seed, lib):
    """``(entry, reasons)`` for the recipe's compound as the layout placed
    it: the entry the freeze writes — wings, storeys, rooms with their
    records, doors, stairs, entrance, the courtyard, the cellar and the
    sleeps sum, every cell in the compound's own frame — or ``(None,
    reasons)`` when nothing can be frozen, one reason naming each room the
    assembler gave no record. The build must already have run clean: the
    gate, not the entry, judges that."""
    from worldgen import fixed_rooms
    from worldgen import library as library_mod
    if world is None:
        return None, ["no world to read the entry from"]
    compound = next((c for c in world.compounds
                     if getattr(c.compound, "from_recipe", None)
                     == recipe["id"]), None)
    if compound is None:
        return None, [f"no compound from recipe {recipe['id']}"]
    # the settlement the building stands in, read from its zone's kind: the
    # height rules capped the wings by it, so the entry is built for that
    # settlement and no other
    from worldgen.model import settlement_size
    zone_name = getattr(compound.compound, "zone", None)
    kind = (getattr(world, "zone_kinds", None) or {}).get(zone_name)
    settlement = settlement_size(kind) if isinstance(kind, str) else None
    if settlement is None:
        return None, [f"zone {zone_name!r} names no settlement, so the entry "
                      "cannot say which height its wings were built for"]
    by_id = {r["id"]: r for r in fixed_rooms.active(fixed_rooms.load())}
    problems = []
    O = compound.rect
    gate = recipe["id"] + " gate"
    entry_wing = recipe["entrance"]["wing"]
    wings, entrance, basement = [], None, None
    for part in compound.parts:
        bl = part.layout
        name = bl.design.name
        # the wing recipe this part was built from: a recipe may list one
        # wing twice (clinic.care and clinic.care 2), and both parts carry
        # that wing's id — the part names tell them apart. The gate is the
        # recipe's entrance wing; any other part the recipe's wings do not
        # name has no id to carry — a part's name is never a wing id
        wings_data = (compound.compound.recipe_data or {}).get("wings") or {}
        wid = wings_data.get(name, {}).get("id")
        if not wid and name == gate:
            wid = entry_wing
        if not wid:
            problems.append(f"part {name}: the recipe's wings do not name "
                            "it, so it has no wing id")
            continue
        off = (bl.rect.x - O.x, bl.rect.y - O.y)
        frame = (bl.rect.x, bl.rect.y)
        uses = {r.name: r.use for r in bl.design.rooms}
        ground = _storey_entry(bl.rooms, bl.door_pairs, frame, off, uses,
                               by_id, problems, f"part {name} storey 1",
                               bl.entrance_door if name == gate else None)
        floors = sorted((f for f in world.floors
                         if f.building == name and f.storey >= 2),
                        key=lambda f: f.storey)
        stairs = {}
        if floors:
            stairs["up"] = [floors[0].stair_below_up[1][0] - O.x,
                            floors[0].stair_below_up[1][1] - O.y]
        ground["stairs"] = stairs
        storeys = [ground]
        for f in floors:
            lay = f.layout
            pframe = (f.rect.x, f.rect.y)  # the plane's own cells, the ground's offset
            uuses = {r.name: r.use for r in lay.design.rooms}
            st = _storey_entry(lay.rooms, lay.door_pairs, pframe, off, uuses,
                               by_id, problems, f"part {name} storey {f.storey}",
                               lay.entrance_door)
            cst = {}
            if f.stair_down:
                # as built: the stair down need not sit on the stair up below
                cst["down"] = _shift(f.stair_down[1], pframe, off)
            if f.stair_up:
                cst["up"] = _shift(f.stair_up[1], pframe, off)
            st["stairs"] = cst
            storeys.append(st)
        wings.append({"wing": wid, "part": name,
                      "rect": [off[0], off[1], bl.rect.w, bl.rect.h],
                      "storeys": storeys})
        if name == gate:
            entrance = {"part": name, "room": bl.design.entrance_room,
                        "cell": [bl.entrance_door[0] - O.x,
                                 bl.entrance_door[1] - O.y]}
        # the cellar, under whichever part holds its stair room
        for f in (c for c in world.floors
                  if c.building == name and c.storey == 0):
            if f.main_is_bulkhead:
                # a bulkhead-only cellar's plane is sized to the part's
                # lot, which may start elsewhere than the part: the entry
                # cannot place it yet, so nothing of the build is frozen
                problems.append(f"part {name} storey 0: a bulkhead-only "
                                "cellar's plane is not yet carried by "
                                "the entry")
                continue
            lay = f.layout
            cframe = (f.rect.x, f.rect.y)
            # the cellar's rooms and doors sit in the basement's own frame
            cellar = _storey_entry(
                lay.rooms, lay.door_pairs, cframe, (0, 0),
                {r.name: r.use for r in lay.design.rooms}, by_id,
                problems, f"part {name} storey 0")
            below, down = f.stair_below_up[1], f.stair_down[1]
            # where the plane lies under the building: the ground cell
            # over its top-left cell, as the floors extension placed it
            ux, uy = f.under if f.under is not None else (bl.rect.x, bl.rect.y)
            basement = {
                "entry": "bulkhead" if f.main_is_bulkhead else "stair",
                "part": name,
                "footprint": [f.rect.w, f.rect.h], "at": [ux - O.x, uy - O.y],
                "rooms": cellar["rooms"], "doors": cellar["doors"],
                "stairs": {"ground": [below[0] - O.x, below[1] - O.y],
                           "cellar": [down[0] - f.rect.x,
                                      down[1] - f.rect.y]},
            }
            if f.out_down is not None:
                # a second, outside entry: the hatch (or, in a band with
                # none, the bare stair) in the yard or courtyard
                basement["bulkhead"] = {
                    "cell": [f.out_down[1][0] - O.x, f.out_down[1][1] - O.y],
                    "cellar": [f.out_up[1][0] - f.rect.x,
                               f.out_up[1][1] - f.rect.y]}
    if problems:
        return None, problems
    # sleeps: every placed room whose record is a sleep family, the cellar's
    # included — the number a stamp advertises to cover residents
    sleeps = {"singles": 0, "couples": 0}
    placed = [x for w in wings for st in w["storeys"] for x in st["rooms"]]
    if basement is not None:
        placed += basement["rooms"]
    for x in placed:
        rec = x.get("inline") or by_id.get(x.get("room")) or {}
        if rec.get("family") in library_mod.SLEEP_FAMILIES:
            sl = rec.get("sleeps") or {}
            sleeps["singles"] += sl.get("singles") or 0
            sleeps["couples"] += sl.get("couples") or 0
    # every outdoor room the build placed, each under the recipe item's own
    # name and purpose (report 015 cause 3), in the recipe's order
    outdoor = []
    for i, court in enumerate(getattr(compound, "courts", None) or []):
        if not court.get("room"):
            continue
        rec_items = recipe.get("outdoor") or []
        name = court.get("name") or \
            (rec_items[i].get("name") if i < len(rec_items) else None) or "Yard"
        item = {"name": name,
                "at": [court["at"][0] - O.x, court["at"][1] - O.y]}
        if court.get("purpose"):
            item["purpose"] = court["purpose"]
        o = _orientation(court["room"], by_id)
        item.update(o if o else {"inline": _inline(court["room"])})
        outdoor.append(item)
    # a spine's walled corridor: the only thing that joins its parts. Its
    # rect, its wall and the cells the layout opened on it, in the building's
    # frame; the builder opens the junction with the gate itself
    corridors = [{"rect": [c.rect.x - O.x, c.rect.y - O.y, c.rect.w, c.rect.h],
                  "wall": c.wall,
                  "doors": sorted([dx - O.x, dy - O.y] for dx, dy in c.doors)}
                 for c in compound.corridors]
    e = {"id": f"{recipe['id']}.{band}.{wealth}.{settlement}.s{seed}",
         "recipe": recipe["id"], "band": band, "wealth": wealth,
         "settlement": settlement,
         "seed": seed, "source": "freeze", "shape": recipe.get("shape"),
         "footprint": [O.w, O.h], "sleeps": sleeps, "entrance": entrance,
         "wings": wings, "corridors": corridors, "outdoor": outdoor}
    if basement is not None:
        e["basement"] = basement
    return e, []


def gate(recipe, band, wealth, seed, out_dir=None, settlement="village", built=False):
    """One configuration through the real pipeline, its plan laid out once:
    the freeze plan through the builder and the validator, the layout's own
    world and assembler context read back from the build's trace. The result
    is the diagnose dict plus the configuration's name and:

    ``ok`` — the build ran, the validator found no error, the mods check
    raised no issue, and nothing was dropped (14.4's gate); ``zip`` — its
    name, or None; ``errors`` — the ERROR lines the build emitted, each
    once, the first six; ``entry`` — the configuration's entry when the
    build ran clean and every room kept its record, None otherwise;
    ``entry_blocked`` — why there is no entry, one line per reason (empty
    after a failed build). An exception inside the build is a failed gate,
    never a crash. Without ``out_dir`` the build's folder is temporary and
    removed; with it the folder stays as
    ``<out_dir>/<recipe>.<band>.<wealth>.<settlement>.<seed>/``."""
    from worldgen import api
    from worldgen import library as library_mod
    lib = library_mod.load()
    rd = lib.buildings.get(recipe)
    if rd is None:
        raise KeyError(f"no recipe {recipe!r} in the building library")
    plan = freeze_plan(rd, band, wealth, lib=lib, settlement=settlement, built=built)
    result = {"recipe": rd["id"], "band": band, "wealth": wealth,
              "settlement": settlement, "seed": seed}
    lines, trace = [], []
    folder = (os.path.join(out_dir, f"{rd['id']}.{band}.{wealth}.{settlement}.{seed}")
              if out_dir else None)
    tmp = None if folder else tempfile.mkdtemp(prefix="worldgen-freeze-")
    try:
        summary = api._layout_and_build(plan, seed=seed, out_dir=folder or tmp,
                                        extra_exts=("floors",), built=built,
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
    # the entry: read back only from a build that ran clean — the gate has
    # already refused the rest, so they carry no entry and no reasons
    if result["ok"]:
        result["entry"], result["entry_blocked"] = entry(
            trace[-1][0] if trace else None, rd, band, wealth, seed, lib)
    else:
        result["entry"], result["entry_blocked"] = None, []
    result["out"] = folder
    return result


def sweep(lib=None, recipes=None, bands=None, tiers=None, seeds=(1, 2, 3),
          out_dir=None, settlements=("village",)):
    """``gate`` for every recipe and band pair, wealth tier, settlement and
    seed — a generator, not a list: a configuration costs one layout and a
    build, and the CLI prints as it goes. Recipes come in ``lib.buildings``
    order, a recipe's own bands narrowed by ``bands`` (a band the recipe does
    not serve is skipped silently), the tiers defaulting to the library's and
    the settlements to the village alone."""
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
                for settlement in settlements:
                    for seed in seeds:
                        yield gate(rid, band, wealth, seed, out_dir=out_dir,
                                   settlement=settlement)


def report(result, out=print):
    """One line: recipe, band, wealth, settlement and seed in fixed columns,
    the verdict, the footprint, and — after a failure — the first error."""
    line = (f"{result['recipe']:<22}  {result['band']:<11}  "
            f"{result['wealth']:<8}  {result['settlement']:<8}  "
            f"seed {result['seed']}  "
            f"{'ok' if result['ok'] else 'FAIL'}")
    fp = result.get("footprint")
    line += f"  {fp[0]}x{fp[1]}" if fp else "  -"
    if not result["ok"] and result.get("errors"):
        line += "  " + _error_text(result["errors"][0])
    out(line, flush=True)


def _read_staged(path, name, bad):
    """One staged file's list of entries — None when it cannot be read, with
    a line that says why appended to ``bad``."""
    try:
        with open(path, encoding="utf-8") as fh:
            staged = json.load(fh)
    except (OSError, ValueError) as exc:
        bad.append((name, None, [f"cannot read: {exc}"]))
        return None
    built = staged.get("built", []) if isinstance(staged, dict) else staged
    if not isinstance(staged, dict) or not isinstance(built, list):
        bad.append((name, None, ['a staged file is a JSON object whose "built" '
                                 f"holds a list of entries, not {built!r}"]))
        return None
    return built


def write(entries, folder, overwrite=False):
    """Stage ``entries`` under ``folder`` (made when it does not stand), one
    file per band: ``<band>.json`` holds ``{"built": [...]}`` sorted by id,
    with LF line endings on every platform. A file already standing in the
    folder is merged, its entries kept — and checked first, as a new entry
    is. A file that cannot be read, an entry of it that is no object with a
    string id or is staged twice, is reported under ``bad``; so is a kept
    entry the checker refuses. Nothing is written to a band with anything
    ``bad``: its file is left as it stands, so a bad entry is never carried
    along and never dropped, and this run's entries for that band are
    refused. Each new entry is checked on a
    library carrying that one entry alone: an error refuses it and the
    checker's lines say why, a warning does not — the entry is written and
    its warning carried back. An id already staged with other content is
    refused unless ``overwrite`` replaces it. Returns what happened:
    ``{"written": [(id, warnings)], "refused": [(id, lines)], "bad":
    [(file, id or None, lines)]}``."""
    from worldgen import fixed_rooms
    from worldgen import library as library_mod
    lib = library_mod.load()
    rooms = fixed_rooms.load()
    kept, bad, frozen = {}, [], set()
    if os.path.isdir(folder):
        for name in sorted(os.listdir(folder)):
            band, dot, ext = name.rpartition(".")
            if not (dot and ext == "json"):
                continue
            staged = _read_staged(os.path.join(folder, name), name, bad)
            if staged is None:
                frozen.add(band)
                continue
            for e in staged:
                bid = e.get("id") if isinstance(e, dict) else None
                if not isinstance(bid, str) or not bid:
                    bad.append((name, None, ["an entry is no object with a "
                                             f"string id, not {e!r}"]))
                    frozen.add(band)
                elif bid in kept.setdefault(band, {}):
                    bad.append((name, bid, [f"staged twice in {name}"]))
                    frozen.add(band)
                else:
                    kept.setdefault(band, {})[bid] = e

    def checked(e, fname=None):
        """The checker's lines for one entry alone, as the library will hold
        it — in ``fname``, the staged file it stands in, or its own band's
        file: its errors, its warnings."""
        band, bid = e["band"], e["id"]
        lib.built, lib.built_files = {bid: e}, {bid: fname or band + ".json"}
        errors, warnings = [], []
        library_mod.check_built(lib, errors.append, warnings.append,
                                rooms=rooms)
        return errors, warnings

    written, refused, fresh, touched = [], [], [], set()
    for e in entries:
        band, bid = e["band"], e["id"]
        prior = kept.get(band, {}).get(bid)
        if prior is not None and prior != e and not overwrite:
            refused.append((bid, [f"built {bid}: already staged under "
                                  f"{band}.json with other content "
                                  f"(--overwrite replaces it)"]))
            continue
        errors, warnings = checked(e)
        if errors:
            refused.append((bid, errors))
            continue
        fresh.append((e, warnings))
    # what stands in a file and stays is checked, as what this run brings: an
    # entry the checker refuses is reported and its band left as it is. An id
    # that opens with an underscore is the loader's own comment, never checked
    replaced = {e["id"] for e, _warnings in fresh}
    for band, table in sorted(kept.items()):
        for bid, e in table.items():
            if bid in replaced or bid.startswith("_"):
                continue
            errors, _warnings = checked(e, band + ".json")
            if errors:
                bad.append((band + ".json", bid, errors))
                frozen.add(band)
    for e, warnings in fresh:
        band, bid = e["band"], e["id"]
        if band in frozen:
            refused.append((bid, [f"{band}.json is left as it stands: "
                                  f"something staged in it cannot be merged"]))
            continue
        written.append((bid, warnings))
        kept.setdefault(band, {})[bid] = e
        touched.add(band)
    if touched:
        os.makedirs(folder, exist_ok=True)
    for band in sorted(touched):
        with open(os.path.join(folder, band + ".json"), "w",
                  encoding="utf-8", newline="\n") as fh:
            json.dump({"built": [kept[band][i] for i in sorted(kept[band])]},
                      fh, indent=2)
            fh.write("\n")
    return {"written": written, "refused": refused, "bad": bad}


def cli(recipes=None, bands=None, wealth=None, seeds=None, out=None,
        verbose=False, write_dir=None, overwrite=False, settlements=None):
    """The ``library freeze`` command's body: a header, one line per
    configuration (with the parts, failures and fallbacks indented above it
    when ``verbose``), a tally per recipe and band, a tally overall. It is a
    gate: 1 when any configuration failed, 0 when every one built clean, and
    2 when there is nothing to judge — a recipe or a wealth tier the library
    does not have, or no recipe serving the bands asked for. ``out`` keeps
    each configuration's build under it. ``write_dir`` stages each clean
    configuration's entry under that folder (``write``), and the exit turns 1
    when an entry was refused or something staged in the folder cannot be
    merged; a configuration without an entry alone is no failure.
    ``settlements`` names the sizes to build in — a village alone unless
    asked for."""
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
    settlements = (list(settlements) if settlements is not None
                   else ["village"])
    from worldgen.model import SETTLEMENT_SIZES
    bad_sizes = sorted(set(settlements) - set(SETTLEMENT_SIZES))
    if bad_sizes:
        print("freeze: no settlement " + ", ".join(repr(s) for s in bad_sizes)
              + f" (sizes: {', '.join(SETTLEMENT_SIZES)})", flush=True)
        return 2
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
    print(f"freeze: {len(pairs) * len(tiers) * len(settlements) * len(seeds)} "
          f"configurations — {len(pairs)} recipe and band pairs x {len(tiers)} "
          f"tiers x {len(settlements)} "
          f"settlement{'s' if len(settlements) != 1 else ''} "
          f"x {len(seeds)} seeds", flush=True)
    passed = total = 0
    pair, tally = None, [0, 0]
    results = []

    def tally_line():
        print(f"{pair[0]} [{pair[1]}]: {tally[0]} of {tally[1]} build clean",
              flush=True)

    for result in sweep(lib=lib, recipes=recipes, bands=bands, tiers=tiers,
                        seeds=seeds, out_dir=out, settlements=settlements):
        key = (result["recipe"], result["band"])
        if key != pair:
            if pair is not None:
                tally_line()
            pair, tally = key, [0, 0]
        if verbose:
            _detail(result)
        report(result)
        results.append(result)
        tally[1] += 1
        total += 1
        if result["ok"]:
            tally[0] += 1
            passed += 1
    if pair is not None:
        tally_line()
    print(f"freeze: {passed} of {total} build clean", flush=True)
    refused = _stage(results, write_dir, overwrite)
    return 1 if passed < total or refused else 0


def _stage(results, write_dir, overwrite):
    """The ``--write`` tail of the CLI: stage the entries the sweep produced
    (``write``) and print what came of it — the tally line, each file or
    entry that stands in the folder and cannot be merged, each refusal with
    the checker's lines, each configuration that built clean without an entry,
    and each warning a written entry carries. Returns whether any entry was
    refused or anything staged could not be merged, which turns the command's
    exit code."""
    if write_dir is None:
        return False
    by_id = {r["entry"]["id"]: r for r in results if r.get("entry")}
    outcome = write([r["entry"] for r in results if r.get("entry")],
                    write_dir, overwrite=overwrite)
    blocked = [r for r in results if r["ok"] and not r.get("entry")]
    print(f"entries: {len(outcome['written'])} written, "
          f"{len(outcome['refused'])} refused, {len(outcome['bad'])} not "
          f"merged, {len(blocked)} without an entry", flush=True)
    for name, bid, lines in outcome["bad"]:
        print(f"not merged  {name}" + (f"  {bid}" if bid else ""), flush=True)
        for line in lines:
            print(f"  {line}", flush=True)
    for bid, lines in outcome["refused"]:
        r = by_id[bid]
        print(f"refused {bid}  {r['recipe']} [{r['band']}]  {r['wealth']}  "
              f"{r['settlement']}  seed {r['seed']}", flush=True)
        for line in lines:
            print(f"  {line}", flush=True)
    for r in blocked:
        print(f"no entry  {r['recipe']} [{r['band']}]  {r['wealth']}  "
              f"{r['settlement']}  seed {r['seed']}: {r['entry_blocked'][0]}",
              flush=True)
    for bid, warnings in outcome["written"]:
        for line in warnings:
            print(f"warning {bid}: {line}", flush=True)
    return bool(outcome["refused"] or outcome["bad"])


def _detail(result):
    """The verbose lines above a report line: how each part reached its
    layout and where it landed, the run's failures and fallbacks, and the
    entry the configuration yielded."""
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
    e = result.get("entry")
    if e is not None:
        rooms = [x for w in e["wings"] for st in w["storeys"]
                 for x in st["rooms"]]
        refs = sum(1 for x in rooms if "room" in x)
        doors = [d for w in e["wings"] for st in w["storeys"]
                 for d in st["doors"]]
        outward = sum(1 for d in doors if d["b"] is None)
        line = (f"  entry: {len(rooms)} rooms ({refs} references, "
                f"{len(rooms) - refs} inline), {len(doors)} doors "
                f"({outward} outward)")
        if e.get("basement"):
            line += ", cellar"
        print(line, flush=True)
    elif result["ok"] and result.get("entry_blocked"):
        print(f"  no entry: {result['entry_blocked'][0]}", flush=True)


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
