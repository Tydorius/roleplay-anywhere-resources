"""bl-03: the stamp path (design 14).

A recipe compound with a fitting built entry is stamped instead of assembled:
its parts stand exactly where the entry has them, each room's record and
door cells as frozen, and its pieces resolved fresh for this world through
the assembler's own furnisher (freezing never freezes the objects). The
upper storeys ride on the ground layout as the assembler's partitions do, so
the floors extension builds them the way it builds an assembled building's;
the cellar rides along for the floors extension too.

The choice is made once, when the zone expands the recipe (``choose``), and
recorded on the compound, so the footprint the zone packs and the layout it
places agree. When no entry fits — none for the recipe, band, wealth and
settlement, too few beds for the residents, a gate on another side, wings
the parts do not cover — the compound assembles live as before and the
reason is kept for the run's notes."""

import dataclasses

from .model import (OPPOSITE_SIDE, BuildingDesign, Rect, RoomSpec,
                    UpperStorey, settlement_size)


class StampMiss(Exception):
    """An entry that cannot stand here; the compound assembles live."""


# ------------------------------------------------------------------ choice

def settlement_of(zone):
    """The settlement size a zone stands for: a building outside every
    settlement takes a hamlet's (the height rules cap both alike)."""
    kind = getattr(zone, "kind", None)
    return (settlement_size(kind) if isinstance(kind, str) else None) or "hamlet"


def _gate_side(entry):
    """The footprint side the entry's entrance cell opens on, or None."""
    w, h = entry["footprint"]
    x, y = entry["entrance"]["cell"]
    if y == 0:
        return "south"
    if y == h - 1:
        return "north"
    if x == 0:
        return "west"
    if x == w - 1:
        return "east"
    return None


def _capacity(entry):
    s = entry.get("sleeps") or {}
    return (s.get("singles") or 0) + 2 * (s.get("couples") or 0)


def _part_map(entry, compound, wingmap):
    """{part name -> entry wing}: each entry wing, in order, takes the first
    unclaimed part built from the same wing recipe. Raises StampMiss when a
    wing finds no part or a part no wing."""
    parts = [p.building for p in compound.parts]
    free = list(parts)
    out = {}
    for ew in entry["wings"]:
        name = next((n for n in free
                     if (wingmap.get(n) or {}).get("id") == ew["wing"]), None)
        if name is None:
            raise StampMiss(f"no part for its wing {ew['wing']}")
        free.remove(name)
        out[name] = ew
    if free:
        raise StampMiss(f"no wing for part {free[0]}")
    return out


def candidates(lib, recipe_id, band, wealth, settlement):
    """The built entries a stamp may use for this ask, in id order."""
    built = getattr(lib, "built", None) or {}
    return [e for _id, e in sorted(built.items())
            if isinstance(e, dict) and not e.get("retired")
            and e.get("recipe") == recipe_id and e.get("band") == band
            and e.get("wealth") == wealth and e.get("settlement") == settlement]


def choose(ctx, zone, compound, designs, wingmap, recipe):
    """``(entry, part map, None)`` for the first built entry that fits the
    expanded recipe compound, or ``(None, None, reason)``. Fits: the
    recipe, band, the gate's wealth tier and the zone's settlement match;
    the entry sleeps every resident and guest; its gate opens on the side the recipe
    puts the gate; and its wings map onto the compound's parts."""
    key = (getattr(zone, "name", ""), compound.name, recipe["id"])
    cache = getattr(ctx, "stamp_choice", None)
    if cache is not None and key in cache:
        return cache[key]
    got = _choose(ctx, zone, compound, designs, wingmap, recipe)
    if cache is not None:
        cache[key] = got
    if got[0] is None and cache is not None and getattr(ctx.lib, "built", None) \
            and not got[2].startswith("built buildings are switched off"):
        ctx.stamp_misses[compound.name] = got[2]
    return got


def _choose(ctx, zone, compound, designs, wingmap, recipe):
    if not ctx.plan_data.get("built", True):
        return None, None, "built buildings are switched off"
    if compound.shape not in ("enclosure", "spine", "cluster"):
        return None, None, f"a {compound.shape} compound is not stamped"
    gate = next((p for p in compound.parts if p.gate), None) \
        or next((p for p in compound.parts if p.slot_kind == "hub"), None) \
        or (compound.parts[0] if compound.parts else None)
    if gate is None or gate.building not in designs:
        return None, None, "the compound has no gate wing"
    # the building's tier (the one its wings' programmes were cut at, and
    # the one the freeze records), else the gate wing's own
    wealth = getattr(designs[gate.building], "programme_tier", None)
    if wealth not in ctx.lib.tiers:
        wealth = designs[gate.building].wealth
    if wealth not in ctx.lib.tiers:
        wealth = "modest"
    settlement = settlement_of(zone)
    pool = candidates(ctx.lib, recipe["id"], ctx.band, wealth, settlement)
    if not pool:
        return None, None, (f"no built entry for {recipe['id']} "
                            f"{ctx.band} {wealth} in a {settlement}")
    sleepers = sum((d.residents or 0) + (getattr(d, "guests", 0) or 0)
                   for d in designs.values())
    reasons = []
    for e in pool:
        try:
            if _capacity(e) < sleepers:
                raise StampMiss(f"sleeps {_capacity(e)}, the residents and "
                                f"guests are {sleepers}")
            pmap = _part_map(e, compound, wingmap)
            epart = e["entrance"]["part"]
            gname = next((n for n, w in pmap.items() if w["part"] == epart), None)
            if gname is None:
                raise StampMiss("its entrance names no wing")
            gpart = next(p for p in compound.parts if p.building == gname)
            from .layout_compound import _stamp_side
            want_side = _stamp_side(compound, gpart, gpart)
            side = _gate_side(e)
            if side != want_side:
                raise StampMiss(f"its gate opens {side}, the recipe's "
                                f"{want_side}")
            trial(ctx, e, pmap, compound, designs, wingmap)
            return e, pmap, None
        except StampMiss as m:
            reasons.append(f"{e['id']}: {m}")
        except Exception as m:     # an assembler fallback or a bug: never
            reasons.append(f"{e['id']}: {type(m).__name__}: {m}")  # fail the world
    return None, None, "; ".join(reasons)


def trial(ctx, entry, pmap, compound, designs, wingmap):
    """Stamp every wing (and the cellar) once at the origin, so an entry
    whose records, doors or pieces cannot stand here is refused before the
    zone sizes a block for it. Raises what the stamp would raise."""
    from . import fixed_rooms
    from .layout_compound import _stamp_side
    by_id = {r["id"]: r for r in fixed_rooms.active(ctx.rooms)}
    gate = gate_part(entry, pmap, compound)
    epart = entry["entrance"]["part"]
    for part in compound.parts:
        ew = pmap[part.building]
        is_gate = ew["part"] == epart
        bl = wing_layout(ctx, designs[part.building], ew, (0, 0),
                         _stamp_side(compound, part, gate),
                         entrance=entry["entrance"] if is_gate else None,
                         by_id=by_id, wing=wingmap.get(part.building))
        if entry.get("basement") and ew["part"] == cellar_part(entry):
            make, _cells = cellar(ctx, bl.design, entry["basement"], (0, 0),
                                  by_id, bl.stamp_names)
            make(Rect(0, 0, 1, 1), "trial")


def cellar_part(entry):
    """The entry part the basement lies under: its ``part``, or the
    entrance's part for an entry frozen before the basement named one."""
    base = entry.get("basement") or {}
    return base.get("part") or entry["entrance"]["part"]


def gate_part(entry, pmap, compound):
    """The compound part the entry's entrance stands in."""
    epart = entry["entrance"]["part"]
    name = next(n for n, w in pmap.items() if w["part"] == epart)
    return next(p for p in compound.parts if p.building == name)


# ------------------------------------------------------------------ names

def _rename(ctx, wing, live, entry_storeys, gate=False):
    """{entry room name -> live room name}: the freeze built the wing from
    the library's own room names, the live design may carry the plan's
    names for them (``wing_design``'s reconciliation). Both come from the
    same floors in the same order, so they pair position by position. The
    freeze's gate stood for a P1 building named after the entrance wing's
    own rooms (``freeze_plan``), so its reconciliation ran too, and is run
    again here the same way."""
    from . import library_plan
    from .library import wing_at_tier
    storeys = len(entry_storeys)
    # the live wing's programme tier (its building's wealth), so a wealthy
    # inn's extra chambers pair with the entry's
    tier = getattr(live, "programme_tier", None)
    if tier not in ctx.lib.tiers:
        tier = live.wealth if live.wealth in ctx.lib.tiers else "modest"
    b = None
    if gate:
        b = BuildingDesign(
            name=live.name, kind=live.kind, wealth=live.wealth,
            rooms=[RoomSpec(name=r.get("name"), share=r.get("share") or "medium",
                            purpose="p", use=r.get("purpose") or "")
                   for r in wing_at_tier(wing, tier, ctx.lib.tiers).get("rooms")
                   or []])
    frozen = library_plan.wing_design(ctx.lib, wing, live.name, b,
                                      ctx.band, storeys, tier=tier)
    fnames = [r.name for r in frozen.rooms] + \
        [r.name for s in frozen.upper for r in s.rooms]
    lnames = [r.name for r in live.rooms] + \
        [r.name for s in live.upper[:storeys - 1] for r in s.rooms]
    if len(fnames) != len(lnames):
        return {}
    return {f: l for f, l in zip(fnames, lnames) if f != l}


# ------------------------------------------------------------------ records

def _record(x, by_id):
    """The placed record of one entry room: its inline record, or the
    stored room turned the way the entry says."""
    from . import fixed_rooms
    if "inline" in x:
        rec = dict(x["inline"])
        rec["pieces"] = [dict(p) for p in rec.get("pieces") or []]
        return rec
    base = by_id.get(x.get("room"))
    if base is None:
        raise StampMiss(f"room {x.get('name')}: no active stored room "
                        f"{x.get('room')!r}")
    return fixed_rooms.rotate(base, x.get("turn") or 0, bool(x.get("mirror")))


def _on_ring(rect, cell):
    x, y = cell
    return rect.contains_cell(cell) and (x in (rect.x, rect.x1)
                                         or y in (rect.y, rect.y1))


def _storey_rooms(st, off, by_id, names):
    """``(placed, pairs, uses)`` of one entry storey in the wing's own cells:
    every room as the assembler's ``_Placed`` (its outer rect, its record,
    the door cells its ring opens) and every door pair."""
    from .assembler import _Placed
    placed, by_name, uses = [], {}, {}
    for x in st["rooms"]:
        rec = _record(x, by_id)
        w, h = rec["size"]
        ax, ay = x["at"]
        name = names.get(x["name"], x["name"])
        if name in by_name:
            name = x["name"]
        p = _Placed(name, rec, Rect(ax - 1 - off[0], ay - 1 - off[1], w + 2, h + 2),
                    synthetic=bool(x.get("synthetic")))
        placed.append(p)
        by_name[x["name"]] = p
        if x.get("use"):
            uses[name] = x["use"]
    pairs = []
    for d in st.get("doors") or []:
        a = by_name.get(d["a"])
        cells = [(c[0] - off[0], c[1] - off[1]) for c in d["cells"]]
        if a is None:
            raise StampMiss(f"door names no room {d['a']!r}")
        a.doors.add(cells[0])
        if d.get("b") is not None:
            b = by_name.get(d["b"])
            if b is None:
                raise StampMiss(f"door names no room {d['b']!r}")
            b.doors.add(cells[1])
            pairs.append([cells[0], cells[1]])
    return placed, pairs, uses, by_name


def _specs(placed, uses, design):
    """The RoomSpecs of a stamped storey, in placement order: the live
    design's own spec where the name is one of its rooms, else one made from
    the entry's use (a filler is storage, as the assembler names it)."""
    known = {r.name: r for r in design.rooms}
    for s in design.upper or []:
        for r in s.rooms:
            known.setdefault(r.name, r)
    out = []
    for p in placed:
        if p.name in known and not p.synthetic:
            out.append(known[p.name])
            continue
        use = uses.get(p.name, "")
        out.append(RoomSpec(name=p.name, share="medium",
                            purpose=use.replace("_", " ") if use else "storage",
                            use=use))
    return out


def _sleepers(ctx, design, storeys):
    """Set the assembler's per-room sleeper counts the way an assembly of
    this design would (the furnisher reads them for sleep pieces)."""
    from . import library_plan
    rooms = [{"name": r.name, "use": r.use} for r in design.rooms]
    rooms += [{"name": r.name, "use": r.use}
              for s in design.upper[:storeys - 1] for r in s.rooms]
    ctx.sleepers = library_plan._sleepers(
        ctx.lib, rooms, design.residents, design.couples,
        getattr(design, "guests", 0) or 0)


# ------------------------------------------------------------------ one wing

def wing_layout(ctx, design, ewing, origin, side, entrance=None, by_id=None,
                wing=None, templates=None):
    """The stamped BuildingLayout of one entry wing at ``origin`` (the
    compound's own origin): the ground storey from the entry, its upper
    storeys as partitions for the floors extension, every piece resolved
    for this world. ``design`` is the part's live design; the layout's
    design is it with the entry's storeys and rooms. ``entrance`` is the
    gate's entry entrance, or None for any other wing."""
    from . import assembler
    from .assembler import _Assembly, _Storey, _furnish_assembly, _building_layout
    from . import fixed_rooms
    if by_id is None:
        by_id = {r["id"]: r for r in fixed_rooms.active(ctx.rooms)}
    rx, ry, rw, rh = ewing["rect"]
    off = (rx, ry)
    storeys = ewing["storeys"]
    names = _rename(ctx, wing, design, storeys, gate=entrance is not None) \
        if wing is not None else {}
    tier = design.wealth if design.wealth in ctx.lib.tiers else "modest"
    cond = design.condition if design.condition in ctx.lib.vocab["conditions"] \
        else "kept"

    ground, pairs, uses, by_entry = _storey_rooms(storeys[0], off, by_id, names)
    # the layout's design: the live one, as many storeys as the entry built,
    # its rooms the placed ones (so every region's purpose reads true)
    uppers = []
    upper_specs = []
    up_layouts = []
    for k, st in enumerate(storeys[1:], start=2):
        placed, spairs, suses, _b = _storey_rooms(st, off, by_id, names)
        upper_specs.append(UpperStorey(storey=k, rooms=_specs(placed, suses, design)))
        up_layouts.append((k, st, placed, spairs, suses))
    d = dataclasses.replace(
        design, storeys=len(storeys), upper=upper_specs,
        rooms=_specs(ground, uses, design), entrance_side=side,
        connections=[])
    if entrance is not None:
        ename = names.get(entrance["room"], entrance["room"])
        if any(p.name == ename for p in ground):
            d = dataclasses.replace(d, entrance_room=ename)
    _sleepers(ctx, d, len(storeys))

    asm = _Assembly(d, side)
    asm.rooms = ground
    asm.pairs = pairs
    if entrance is not None:
        cell = (entrance["cell"][0] - off[0], entrance["cell"][1] - off[1])
        owner = by_entry.get(entrance["room"])
        if owner is None or not _on_ring(owner.rect, cell):
            raise StampMiss(f"the entrance cell is not on room "
                            f"{entrance['room']}'s wall")
        owner.doors.add(cell)
        asm.entrance = cell
    else:
        asm.entrance = _own_door(ground, Rect(0, 0, rw, rh), side)
    stairs = storeys[0].get("stairs") or {}
    if stairs.get("up"):
        asm.stair_cell = (stairs["up"][0] - off[0], stairs["up"][1] - off[1])
    asm.layouts, asm.lines = _furnish_assembly(ctx, d, asm, tier, cond)
    if asm.stair_cell is not None:
        owner = next((p for p in ground
                      if p.rect.interior().contains_cell(asm.stair_cell)), None)
        if owner is not None:
            asm.layouts[owner.name].reserved.add(asm.stair_cell)
    for (k, st, placed, spairs, suses), spec in zip(up_layouts, upper_specs):
        sdesign = dataclasses.replace(d, name=f"{d.name} (floor {k})",
                                      rooms=list(spec.rooms), upper=[],
                                      entrance_room=placed[0].name if placed else "")
        sasm = _Assembly(sdesign, side)
        sasm.rooms = placed
        sasm.pairs = spairs
        sst = st.get("stairs") or {}
        sasm.layouts, sasm.lines = _furnish_assembly(
            ctx, sdesign, sasm, tier, cond,
            keep=[(c[0] - off[0], c[1] - off[1]) for c in sst.values()
                  if isinstance(c, (list, tuple)) and len(c) == 2])
        down = tuple(c - o for c, o in zip(sst["down"], off)) if sst.get("down") else None
        up = tuple(c - o for c, o in zip(sst["up"], off)) if sst.get("up") else None
        for cell in (down, up):
            if cell is None:
                continue
            owner = next((p for p in placed
                          if p.rect.interior().contains_cell(cell)), None)
            if owner is not None:
                sasm.layouts[owner.name].reserved.add(cell)
        uppers.append(_Storey(k, sdesign, placed, spairs, down, up,
                              sasm.layouts, sasm.lines, []))
    asm.uppers = uppers
    assembler._inject_templates(templates)
    used = {f.template for f in asm.lines}
    for st in uppers:
        used |= {f.template for f in st.lines}
    ensure_templates(ctx, used, templates)
    bl = _building_layout(asm, (origin[0] + rx, origin[1] + ry))
    if bl.rect != Rect(origin[0] + rx, origin[1] + ry, rw, rh):
        raise StampMiss(f"wing {ewing['part']}: its rooms cover "
                        f"{bl.rect.w}x{bl.rect.h} of its {rw}x{rh} rect")
    bl.wing_mode = True
    bl.stamped = True
    bl.stamp_names = names
    return bl


def ensure_templates(ctx, names, templates):
    """Every template a stamp placed, in the dict the caller lays out with:
    the assembler injects a template once per run, but the map measures
    with its own copy and a trial stamp may have injected it first."""
    if templates is None:
        return
    from .model import ObjectTemplate
    for name in sorted(names):
        if name in templates:
            continue
        src = (ctx.world_templates or {}).get(name)
        if src is None:
            t = ctx.registry.by_name.get(name)
            if t is None:
                continue
            extras = {"forSleep": t["forSleep"], "light": t.get("light", 0),
                      "heightM": t["heightM"]}
            if t.get("back"):
                extras["back"] = t["back"]
            src = ObjectTemplate(
                name=t["name"], size=tuple(t["size"]), walkability=t["walkability"],
                description=t["description"],
                physicalDescription=t["physicalDescription"],
                tags=list(t["tags"]), extras=extras)
        templates[name] = src


def _side_cell(rect, side):
    from .layout_building import _entrance_cell
    return _entrance_cell(rect, side)


def _own_door(rooms, rect, side):
    """The door a wing that is not the gate was built with: of the cells its
    rooms open on the wing's own ring, the one nearest the middle of its
    entrance wall, or of any wall when that one has none. The entry's rooms
    hold it, so their pieces keep clear of it; opening any other cell — the
    wall's middle, whatever stands there — would put a second way in behind
    the furniture. A wing with no such door keeps the middle cell."""
    mid = _side_cell(rect, side)
    ring = {c for p in rooms for c in p.doors if _on_ring(rect, c)}
    wall = {c for c in ring
            if (c[1] == mid[1] if side in ("north", "south") else c[0] == mid[0])}
    return min(wall or ring or {mid},
               key=lambda c: (abs(c[0] - mid[0]) + abs(c[1] - mid[1]), c))


# ------------------------------------------------------------------ cellar

def cellar(ctx, design, basement, origin, by_id=None, names=None):
    """The stamped cellar of the gate wing: ``(make, cells)``, where
    ``make(plane_rect)`` gives the cellar's BuildingLayout on its plane and
    ``cells`` holds the stair cells the entry built — ``ground`` and the
    optional ``hatch`` in world cells, ``cellar`` and ``hatch_cellar`` in
    the plane's own frame — and ``under``, the world cell over the plane's
    top-left cell (the entry's ``at``)."""
    from .assembler import _Assembly, _furnish_assembly, _building_layout
    from . import fixed_rooms
    if by_id is None:
        by_id = {r["id"]: r for r in fixed_rooms.active(ctx.rooms)}
    placed, pairs, uses, _by = _storey_rooms(basement, (0, 0), by_id, names or {})
    tier = design.wealth if design.wealth in ctx.lib.tiers else "modest"
    cond = design.condition if design.condition in ctx.lib.vocab["conditions"] \
        else "kept"
    fw, fh = basement["footprint"]
    st = basement["stairs"]
    cells = {"ground": (origin[0] + st["ground"][0], origin[1] + st["ground"][1]),
             "cellar": tuple(st["cellar"]), "entry": basement.get("entry", "stair")}
    # where the plane lies under the building: the ground cell over its
    # top-left cell, so the floors extension keeps each stair's two ends on
    # one cell as frozen
    if basement.get("at") is not None:
        cells["under"] = (origin[0] + basement["at"][0], origin[1] + basement["at"][1])
    if basement.get("bulkhead"):
        bk = basement["bulkhead"]
        cells["hatch"] = (origin[0] + bk["cell"][0], origin[1] + bk["cell"][1])
        cells["hatch_cellar"] = tuple(bk["cellar"])
    specs = _specs(placed, uses, BuildingDesign(name="", rooms=list(
        getattr(design.basement, "rooms", None) or [])))

    def make(rect, region_name, templates=None):
        cd = dataclasses.replace(design, name=region_name, rooms=specs,
                                 upper=[], storeys=1, basement=None,
                                 connections=[],
                                 entrance_room=placed[0].name if placed else "")
        asm = _Assembly(cd, design.entrance_side)
        asm.rooms = [_copy(p) for p in placed]
        asm.pairs = [list(p) for p in pairs]
        asm.entrance = _side_cell(Rect(0, 0, fw, fh), design.entrance_side)
        asm.layouts, asm.lines = _furnish_assembly(
            ctx, cd, asm, tier, cond,
            keep=[st[k] for k in ("cellar", "hatch_cellar") if st.get(k)]
            + ([basement["bulkhead"]["cellar"]] if basement.get("bulkhead") else []))
        from . import assembler
        assembler._inject_templates(templates)
        ensure_templates(ctx, {f.template for f in asm.lines}, templates)
        for key in ("cellar", "hatch_cellar"):
            cell = cells.get(key)
            if cell is None:
                continue
            owner = next((p for p in asm.rooms
                          if p.rect.interior().contains_cell(cell)), None)
            if owner is not None:
                asm.layouts[owner.name].reserved.add(cell)
        return _building_layout(asm, (rect.x, rect.y))

    return make, cells


def _copy(p):
    from .assembler import _Placed
    q = _Placed(p.name, p.room, p.rect, p.synthetic)
    q.doors = set(p.doors)
    return q


# ------------------------------------------------------------------ the compound

def outdoor(entry, origin, by_id, programme=None, tier=None):
    """``[{"room", "at", "name", "purpose", "family", "tier"}]``: every
    outdoor room of the entry, in world cells and in the entry's order. Each
    keeps the name it was frozen under; an older entry's item without one
    (or without a purpose) takes the recipe's item at the same place in
    ``programme``, else its family's. ``tier`` is the build's wealth tier."""
    out = []
    for i, x in enumerate(entry.get("outdoor") or []):
        rec = _record(x, by_id)
        if rec is None:
            continue
        mine = (programme or [])[i] if i < len(programme or []) else {}
        family = rec.get("family") or mine.get("family") or "courtyard"
        out.append({"room": rec,
                    "at": (origin[0] + x["at"][0], origin[1] + x["at"][1]),
                    "name": x.get("name") or mine.get("name") or "Courtyard",
                    "purpose": x.get("purpose") or mine.get("purpose")
                    or family,
                    "family": family, "tier": tier})
    return out


def courtyard_rect(entry, origin):
    """The open ground the perimeter wings leave, the way the enclosure's
    geometry measures it: each side's band is as deep as the deepest wing
    standing on that edge of the footprint."""
    fw, fh = entry["footprint"]
    west = east = south = north = 0
    # a wing spanning the whole width stands on the south or north edge
    # only (it touches both side edges too); one spanning the whole height
    # on the west or east only
    for w in entry["wings"]:
        x, y, ww, hh = w["rect"]
        across, along = ww == fw, hh == fh
        if x == 0 and not across:
            west = max(west, ww)
        if x + ww == fw and not across:
            east = max(east, ww)
        if y == 0 and not along:
            south = max(south, hh)
        if y + hh == fh and not along:
            north = max(north, hh)
    return Rect(origin[0] + west, origin[1] + south,
                max(1, fw - west - east), max(1, fh - south - north))


def inward(side):
    return OPPOSITE_SIDE[side]
