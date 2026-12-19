"""The floors extension's layout step: multi-storey buildings.

Anywhere RPG 1.0 has floors of its own: each upper storey is a region with
``pocket: {anchor: <its ground region>, level: N}``, laid out as a plane of
its own beside the map. We place them as the game does — the first at
``gridSize[0] + FLOOR_GAP``, then FLOOR_GAP cells apart, one spot per
storey, each the size of its building's ground region (``gridSize`` stays
the play area; the floors sit outside it). Inside, rooms and furniture are
laid out like a ground floor, and the rooms connect through interior doors
like ground rooms do.

An upper storey is sealed: no opening on its outer border, no exterior
doors — its only ways in and out are its stairs, 1.0 portal objects pointing
at each other ("Link Portal"). The flat-map builder cannot know that, so the
spec it reads carries one build-time door per storey — the cell over the
ground entrance when floor lies behind it, else the nearest ring cell with
floor behind it (`build_time_door`); finish_scenario strips those cells
again — and writes the pockets and the portal links — in the shipped
scenario, which the checks then verify. 1.0 has no see-through openings
between floors, so a planned gallery or well simply stays ordinary room floor.

A compound's wall walk (the storey above a walkable wall) is a floor too,
reached like any other: a walkable 1x1 passage object in the walk and one
in each tower's storey, linked as a portal pair the way stairs are — planes
cannot share a door in 1.0.

A basement is one more plane, below the ground (level -1): a design whose
library suite or building recipe declares one gets a sealed cellar plane
assembled like a wing into a target rectangle under the building — the wing
that holds its stair room — with a stair in that ground room and a stair on
the plane, linked as a portal pair. The plane's name and its portal carry
the band's own word for it (a cellar, a basement, a sublevel).

A cellar may instead be entered from outside (design 8.4): a block whose
``entry`` is ``"bulkhead"`` — or that keeps its stair and sets ``bulkhead``
for a second entry — joins the building's own outdoor room to the plane.
The down-stair stands on a free cell of the yard or courtyard the layout
already has, the hatch this band shows above it sits on the same cell (the
stair is the walkable thing, the hatch what you see — both walkable, so
they share it cleanly), and the up-stair sits under it on the plane. A
cellar whose only entry is outside may run past the footprint into the yard
it serves — Michael's rule — while a cellar with an inside stair keeps the
footprint cap.
"""
from ..layout_building import layout_rooms
from ..layout_room import _footprint, layout_room, turned
from ..model import (BuildingDesign, ObjectTemplate, Rect, door_inner_cell,
                     shared_wall_cells)

FLOOR_GAP = 24     # 1.0 lays floors out east of the map, 24 cells apart
FLOOR_Y = 1        # the floors' row: a south build-time door keeps a cell to open onto
BOUNDARY_COLOR = "#171614"     # the game's out-of-bounds void (the void zones' tint)

STORY_SUFFIX = {2: "upper floor", 3: "top floor"}

# what a band calls the floor below the ground: the plane and its portal are
# named with it ("<Building> (cellar)", "<Building> Cellar Stairs")
CELLAR_WORDS = {"medieval": "cellar", "industrial": "cellar",
                "modern": "basement", "scifi": "sublevel"}

# what the floor below the ground is paved with, by band: flagstone under the
# older bands, poured concrete under a modern one (the band's own word above
# names the plane either way)
CELLAR_GROUND = {"medieval": ("stone", "flagstone-light"),
                 "industrial": ("stone", "flagstone-light"),
                 "modern": ("stone", "concrete")}

# the hatch a band covers its outside cellar stair with (library/objects/
# mechanical.json; the art pass follows, so the sprite may not exist yet)
HATCH_BY_BAND = {"medieval": "hatch.cellar", "industrial": "hatch.cellar",
                 "modern": "hatch.bulkhead"}


def _band_of(plan_data):
    """The plan's band: the setting's own word when the library phase stamped
    one, else the band the assembler read out of the setting (its era and
    technology), else the library's own reading of a setting that named no
    band outright."""
    band = ((plan_data.get("setting") or {}).get("band")) or ""
    if band:
        return band
    from .. import assembler
    ctx = assembler.active()
    if ctx is not None:
        return ctx.band
    from ..library import load as library_load
    from ..library_plan import band_of
    return band_of(library_load(), plan_data.get("setting") or {})


def _cellar_word(plan_data):
    """The band's own word for the floor below the ground (the plan's setting
    carries the band the library phase stamped; an unknown band keeps the
    medieval word)."""
    return CELLAR_WORDS.get(_band_of(plan_data), "cellar")


class FloorOut:
    def __init__(self, building, storey, region_name, above_name, rect, layout):
        self.building = building      # ground building (or wall) region name; the pocket anchor
        self.storey = storey          # 2..n
        self.region_name = region_name
        self.above = above_name       # region name of the storey below
        self.rect = rect              # same size as the ground building rect
        self.layout = layout          # BuildingLayout of this storey
        # every stair is its own object, so each portal edge has its own pad:
        # (template name, cell) pairs, one per direction
        self.stair_down = None        # this storey's stair to the storey below
        self.stair_up = None          # this storey's stair to the storey above (top: None)
        self.stair_below_up = None    # the up stair on the storey below (ground for storey 2)
        # builder entity names, e.g. "Pillar 12 Apartments stairs up 1"
        self.stair_down_object = None
        self.stair_up_object = None
        self.stair_below_up_object = None
        # a wall walk's passage pads: (template name, cell) in this storey,
        # paired with the walk's own pads in world.walk_links
        self.passages = []
        # a cellar entered from outside: the main stair pair joins the
        # building's outdoor room instead of a ground room (8.4), and the
        # hatch above the outside stair is what you see — the stair under
        # it stays the portal's pad. A second outside entry (the courtyard
        # inn's delivery hatch) keeps the inside pair and adds out_down/
        # out_up beside it.
        self.main_is_bulkhead = False
        self.out_down = None          # the outside stair (yard/courtyard cell)
        self.out_up = None            # the cellar stair it pairs with
        self.hatch = None             # the hatch above the outside stair
        # a cellar's place under the ground: the ground (world) cell its
        # plane's top-left cell lies under. The plane is its own 1.0 floor
        # far east of the play area; this is where it would stand, so a
        # stair's two ends can stand on one cell, ground over cellar
        self.under = None
        self.builder_door = None      # the storey's build-time door cell (see above)


def apply(world, plan_data, rng):
    """Place every multi-storey building's upper storeys and every declared
    basement. Runs after the zone loop, before the schedules choose where
    people sleep. Each storey is its own 1.0 floor plane east of the play
    area (first at the map's width + FLOOR_GAP, then FLOOR_GAP apart, any
    y >= 0), and a walkable compound wall gets a wall-walk storey wherever
    both parts it joins have a storey 2, linked to them by passage portals.
    A basement holds one more plane below the ground (storey 0, level -1),
    built the same way and sealed like a storey."""
    if "floors" not in world.extensions:
        return
    singles = []    # [(BuildingOut, [UpperStorey or None])]
    groups = {}     # compound name -> ([BuildingOut-with-uppers], CompoundOut)
    cellars = []    # [BuildingOut] — designs that declared a basement
    for b in world.buildings:
        d = b.layout.design
        if plan_data.get("basements", True) and getattr(d, "basement", None) \
                and d.basement.rooms:
            cellars.append(b)
        if d.storeys < 2 or (not d.upper and not getattr(d, "units", None)):
            continue
        # a unit building's upper storeys repeat its ground stamp: no
        # per-storey design exists, so it carries None placeholders
        uppers = list(d.upper) if d.upper else [None] * (d.storeys - 1)
        if b.layout.room_by_base(d.stairs_room) is None and not getattr(d, "units", None):
            # a stairs room the ground floor does not have would cost the
            # building its storeys; the stairs rise from the entrance room
            # instead (recorded as a hint fallback, never a drop)
            world.fallbacks.append((f"floors of {d.name}",
                                    f"stairs room {d.stairs_room!r} is not a ground room; "
                                    f"the stairs rise from the entrance room"))
        comp = getattr(b, "compound", None)
        if comp and any(c.name == comp for c in getattr(world, "compounds", []) or []):
            groups.setdefault(comp, ([], next(c for c in world.compounds
                                              if c.name == comp)))[0].append((b, uppers))
        else:
            singles.append((b, uppers))
    if not singles and not groups and not cellars:
        return
    stairs = {id(b): _stair_templates(world, plan_data, b.layout.design.name)
              for (b, _u) in singles}
    for (bs, _comp) in groups.values():
        for (b, _u) in bs:
            stairs[id(b)] = _stair_templates(world, plan_data, b.layout.design.name)
    for b in cellars:
        if id(b) not in stairs:
            stairs[id(b)] = _stair_templates(world, plan_data, b.layout.design.name)

    # ---- the floors: one spot per storey, east of the play area, FLOOR_GAP
    # cells apart like the game's own nextFloorSpot. The map (gridSize) is
    # the play area only and never grows to hold them; a planned storey is
    # never dropped for lack of room — the planes just march further east.
    x = world.grid[0] + FLOOR_GAP
    rects = {}

    def spots(b):
        nonlocal x
        rs = []
        for _spec in range(b.layout.design.storeys - 1):
            r = Rect(x, FLOOR_Y, b.layout.rect.w, b.layout.rect.h)
            rs.append(r)
            x += r.w + FLOOR_GAP
        return rs

    for (b, uppers) in singles:
        rects[id(b)] = spots(b)
    walks = []      # [(CompoundOut, CorridorOut, Rect)]
    for (bs, comp) in groups.values():
        for (b, uppers) in bs:
            rects[id(b)] = spots(b)
        for corridor in comp.corridors:
            if not _walk_ends(comp, corridor):
                continue
            r = Rect(x, FLOOR_Y, corridor.rect.w, corridor.rect.h)
            walks.append((comp, corridor, r))
            x += r.w + FLOOR_GAP

    # a basement's spot: the target rectangle its cellar assembles into,
    # under the building (or the wing that holds its stair room) — the same
    # east march, after every storey and walk. A cellar whose only entry is
    # the yard's bulkhead assembles into the wing's rect plus the yard it
    # serves (the lot the zone layout already holds), so the plane may run
    # past the footprint (8.4); a cellar with an inside stair keeps the cap
    cellar_rects = {}
    for b in cellars:
        w, h = b.layout.rect.w, b.layout.rect.h
        if b.layout.design.basement.entry == "bulkhead" and b.yard_rect is not None:
            w, h = b.lot.w, b.lot.h
        r = Rect(x, FLOOR_Y, w, h)
        cellar_rects[id(b)] = r
        x += r.w + FLOOR_GAP

    world.walk_links = []   # [(walk pad, end pad)] — the passage pairs
    for (b, uppers) in singles:
        _build_storeys(world, b, uppers, rects[id(b)], stairs[id(b)], rng)
    for (bs, comp) in groups.values():
        for (b, uppers) in bs:
            _build_storeys(world, b, uppers, rects[id(b)], stairs[id(b)], rng)
    for (comp, corridor, r) in walks:
        # a walk with an end that lost its storey (no stair cell) would
        # dead-end upstairs; its spot stays empty ground instead
        if all(any(f.storey == 2 for f in getattr(b, "floors", []) or [])
               for b in _walk_ends(comp, corridor)):
            _build_wall_walk(world, comp, corridor, r)
    for b in cellars:
        _build_cellar(world, plan_data, b, cellar_rects[id(b)], stairs[id(b)], rng)
    _link_walks(world, plan_data)
    _name_stairs(world, plan_data)


def _walk_ends(comp, corridor, storey=2):
    """The parts a wall corridor joins that rise to `storey` by design: the
    wall walk above it runs tower to tower between them."""
    by_name = {b.layout.design.name: b for b in comp.parts}
    ends = [by_name[b.layout.design.name] for b in comp.parts
            if shared_wall_cells(b.layout.rect, corridor.rect)]
    # every part it joins must rise that high, or the walk dead-ends upstairs
    if not ends or any(b.layout.design.storeys < storey for b in ends):
        return []
    return ends


def _stair_templates(world, plan_data, building):
    """(up template, down template): one walkable 1x1 stair template per
    direction per building — "<Building> stairs up", "<Building> stairs
    down" — so every portal edge names its own pad."""
    out = {}
    for direction in ("up", "down"):
        name = f"{building} stairs {direction}"
        t = world.templates.get(name)
        if t is None:
            where = "up to the floor above" if direction == "up" \
                else "down to the floor below"
            t = ObjectTemplate(name=name, size=(1, 1), walkability=1.0,
                               description=f"The stair {where}, in {building}.",
                               physicalDescription="a narrow staircase seen from above",
                               tags=["stairs"], rule="in the stair hall; kept walkable")
            world.templates[name] = t
            known = {x.get("name") for x in plan_data.setdefault("templates", [])}
            if name not in known:
                plan_data["templates"].append(
                    {"name": name, "size": [1, 1], "walkability": 1.0,
                     "description": t.description, "physicalDescription": t.physicalDescription,
                     "tags": list(t.tags), "rule": t.rule})
        out[direction] = t
    return out["up"], out["down"]


def _upper_design(design, spec, region_name):
    """The storey's own design: the ground building's shell around the spec's
    rooms. The storey keeps the ground entrance's side (its build-time door
    sits over the ground door); the builder's grid pads a cell past every
    edge, so the door always opens onto open ground."""
    return BuildingDesign(
        name=region_name, kind=design.kind, size_class=design.size_class,
        purpose=f"the storey above {design.name}", wall=design.wall, ground=design.ground,
        rooms=spec.rooms, connections=spec.connections,
        entrance_room=spec.rooms[0].name if spec.rooms else "",
        entrance_side=design.entrance_side, furniture=spec.furniture)


def _stairs_room(bl):
    """The ground room the stairs rise from: the design's stairs room, or the
    entrance room when the plan named one the ground floor does not have."""
    room = bl.room_by_base(bl.design.stairs_room)
    return room if room is not None else bl.entrance_room


def build_time_door(templates, rect, rooms, side, door):
    """The cell the builder is handed as a sealed plane's one build-time door:
    ``door`` when floor lies behind it; else the ring cell of ``rect`` that has
    floor behind it, nearest the middle of ``side``, then of south, north, west
    and east; ties by coordinate. ``door`` again when no ring cell has floor
    behind it, so the builder reports the plane as it does today. Floor behind
    a non-corner ring cell: the cell one step inside ``rect`` is on no room's
    ring unless that room already opens it, and no walkability-0 piece of
    ``rooms`` covers it. A corner is never picked."""

    def floor_behind(cell):
        inner = door_inner_cell(rect, cell)
        for room in rooms:
            r = room.rect
            if r.contains_cell(inner) and inner not in room.doors and \
                    (inner[0] in (r.x, r.x1) or inner[1] in (r.y, r.y1)):
                return False
        for room in rooms:
            if room.furniture is None:
                continue
            for (tname, pos) in room.furniture.placements:
                if templates[tname].walkability != 0:
                    continue
                if inner in _footprint(tuple(pos), turned(templates[tname].size,
                                                          room.furniture.rot(tname, pos))):
                    return False
        return True

    if door is not None and floor_behind(door):
        return door
    mx = rect.x + (rect.w - 1) // 2
    my = rect.y + (rect.h - 1) // 2
    mids = {"south": (mx, rect.y), "north": (mx, rect.y1),
            "west": (rect.x, my), "east": (rect.x1, my)}
    sides = ([side] if side in mids else []) + ["south", "north", "west", "east"]
    ring = [(x, rect.y) for x in range(rect.x + 1, rect.x1)] + \
           [(x, rect.y1) for x in range(rect.x + 1, rect.x1)] + \
           [(rect.x, y) for y in range(rect.y + 1, rect.y1)] + \
           [(rect.x1, y) for y in range(rect.y + 1, rect.y1)]
    for cell in sorted(ring, key=lambda c: tuple(
            abs(c[0] - mids[s][0]) + abs(c[1] - mids[s][1]) for s in sides)
            + (c[0], c[1])):
        if floor_behind(cell):
            return cell
    return door


def _build_storeys(world, b, uppers, rects, stairs, rng):
    """Lay out one building's upper storeys and commit them (regions,
    objects, floors and stair objects) only when every storey got the stairs
    it needs; otherwise the building stays single-storey."""
    from .. import ObjectOut, RegionOut

    bl = b.layout
    design = bl.design
    floors, regions, objects = [], [], []
    above = design.name
    for i, (spec, rect) in enumerate(zip(uppers, rects)):
        storey = i + 2
        region_name = f"{design.name} ({STORY_SUFFIX.get(storey, f'floor {storey}')})"
        if getattr(design, "units", None):
            # a unit storey is the ground stamp again: the corridor and the
            # copies' positions repeat, the numbering continues upstairs
            from ..layout_building import layout_units
            layout = layout_units(design, rect, rng, world.templates,
                                  storey=storey, make_entrance=False)
        else:
            # an assembled ground carries its upper storeys as partitions
            # already laid out (the assembler has stepped aside by now, so
            # the conversion is context-free); only the old path lays the
            # spec out itself
            from .. import assembler
            layout = assembler.upper_layout(bl, i, rect)
            if layout is None:
                layout = layout_rooms(_upper_design(design, spec, region_name), rect, rng,
                                      world.templates, furniture=spec.furniture)
        names = {r.base_name for r in layout.rooms}
        for f in layout.furniture:
            if f.room not in names:
                world.failures.append((f"piece {f.template} in {region_name}",
                                       f"room {f.room!r} not in the storey"))
        for room in layout.rooms:
            if room.furniture is not None:
                # an assembled storey's furniture sits at the fixed cells
                # its rooms' pieces name; only the old path scatters here
                continue
            furniture = [f for f in layout.furniture if f.room == room.base_name]
            room.furniture = layout_room(room.rect, sorted(room.doors), furniture,
                                         world.templates, rng)
            for (t, n, reason) in room.furniture.failures:
                world.failures.append((f"piece {t} in {region_name} {room.base_name}",
                                       f"placed {n} of the requested count: {reason}"))
            for (t, reason) in room.furniture.fallbacks:
                world.fallbacks.append((f"piece {t} in {region_name} {room.base_name}", reason))

        f = FloorOut(design.name, storey, region_name, above, rect, layout)
        single = len(layout.rooms) == 1 and layout.rooms[0].rect == rect
        f.builder_door = build_time_door(world.templates, rect, layout.rooms,
                                         layout.entrance_side, layout.entrance_door)
        # sealed: an upper storey has no opening on its outer border — its
        # only ways in and out are its stairs (the builder_door is a
        # build-time fiction the spec writer adds and finish_scenario strips)
        storey_reg = RegionOut(region_name, rect, "building", parent=None,
                               wall=design.wall, ground="wood", ground_texture="floorboards",
                               ambience={"day": "quiet_indoor"},
                               description=f"The {STORY_SUFFIX.get(storey, 'next floor')} "
                                           f"of {design.name}.",
                               doors=set())
        regions.append(storey_reg)
        for room in layout.rooms:
            room.full_name = region_name if single else f"{region_name} {room.base_name}"
            amb = {"day": "quiet_indoor"}
            for (t, _p) in room.furniture.placements:
                if "light" in world.templates[t].tags and world.templates[t].walkability <= 0:
                    amb = {"day": "fireplace"}
                    break
            if single:
                storey_reg.ambience = amb
            else:
                # the layout's own design carries the placed rooms' purposes
                # (an assembled storey's fillers included)
                purposes = {r.name: r.purpose for r in layout.design.rooms}
                # an assembled storey opens exactly the door cells its aligned
                # seams picked, like the assembled ground below it; the old
                # path leaves the doors to the builder's auto-connect
                reg = RegionOut(room.full_name, room.rect, "room", parent=region_name,
                                wall=design.wall, ground="wood", ground_texture="floorboards",
                                ambience=amb,
                                description=purposes.get(room.base_name, ""),
                                doors=set(room.doors) if getattr(layout, "assembled", None) else None)
                reg.entrance_door = None   # sealed: no exterior door upstairs
                regions.append(reg)
            # each piece keeps the quarter turn the room layout gave it, as on
            # the ground floor: the layout checked the turned cells, so an
            # unturned piece would ship on cells nobody checked
            for (tname, pos) in room.furniture.placements:
                objects.append(ObjectOut(tname, pos, room.full_name,
                                         room.furniture.rot(tname, pos)))
        if getattr(design, "units", None):
            from .. import _emit_unit_regions
            from ..layout_room import layout_room as _lr
            for uo in layout.unit_outs:
                for room in uo.layout.rooms:
                    furniture = [f for f in uo.layout.furniture
                                 if f.room == room.base_name]
                    room.furniture = _lr(room.rect, sorted(room.doors), furniture,
                                         world.templates, rng)
                    for (t, n, reason) in room.furniture.failures:
                        world.failures.append((f"piece {t} in {uo.name} {room.base_name}",
                                               f"placed {n} of the requested count: {reason}"))
                    for (t, reason) in room.furniture.fallbacks:
                        world.fallbacks.append((f"piece {t} in {uo.name} {room.base_name}",
                                                reason))
            uregs, uobjs = _emit_unit_regions(world, layout, region_name, {})
            regions.extend(uregs)
            objects.extend(uobjs)
        above = region_name
        floors.append(f)

    placed, where = _plan_stairs(world, b, floors, stairs)
    if placed is None:
        world.failures.append((f"floors of {design.name}",
                               f"no free cell for the stairs on {where}; "
                               f"built single-storey"))
        return
    for (room, tname, cell) in placed:
        room.furniture.placements.append((tname, cell))
        objects.append(ObjectOut(tname, cell, room.full_name))

    world.regions.extend(regions)
    world.objects.extend(objects)
    world.floors.extend(floors)
    b.floors = floors


def _build_cellar(world, plan_data, b, rect, stairs, rng):
    """Lay out one building's basement (storey 0, level -1) and commit it the
    way a storey commits: a sealed cellar plane assembled like a wing into a
    target rectangle the size of the building's footprint, a stair in the
    ground room the design names and a stair on the plane, linked as a portal
    pair. A cellar entered through a bulkhead trades the ground-room stair
    for one in the building's own outdoor room, the hatch above it (a second
    entry adds that pair beside the inside stair). A cellar whose stairs
    find no cell stays unbuilt — one failure line, and the building keeps
    the ground it has."""
    from .. import ObjectOut, RegionOut, assembler

    bl = b.layout
    design = bl.design
    base = design.basement
    word = _cellar_word(plan_data)
    region_name = f"{design.name} ({word})"
    t_up, t_down = stairs

    # the ground end of the stair pair: the room the design names (else the
    # storeys' own stairs room, else the entrance room — the fallback the
    # uppers take, noted the same way), or the building's own outdoor room
    # when the cellar's entry is the bulkhead. A cellar with no outdoor room
    # to enter through keeps an inside stair instead, noted as a fallback
    outside = None
    if base.entry == "bulkhead" or base.bulkhead:
        outside = _outside_room(world, b)
        if outside is None:
            world.fallbacks.append((f"cellar of {design.name}",
                                    "no yard or courtyard for its bulkhead; "
                                    "the stairs rise inside instead"))
    g_room = None
    if base.entry != "bulkhead" or outside is None:
        g_room = bl.room_by_base(base.stair_room)
        if g_room is None:
            g_room = _stairs_room(bl)
            world.fallbacks.append((f"cellar of {design.name}",
                                    f"stair room {base.stair_room!r} is not a ground room; "
                                    f"the stairs rise from {g_room.base_name!r}"))
        # an inside stair keeps today's footprint cap: give back the yard's
        # width the relaxed target took (the layout is not built yet)
        if base.entry == "bulkhead" and (rect.w, rect.h) != (bl.rect.w, bl.rect.h):
            rect = Rect(rect.x, rect.y, bl.rect.w, bl.rect.h)

    # the cellar plane: assembled like a wing into the footprint's rectangle
    # (the closers may leave the plane smaller, inside it); the old path
    # lays the rooms out itself
    cellar = BuildingDesign(
        name=region_name, kind=design.kind, size_class=design.size_class,
        purpose=f"the {word} below {design.name}", wall=design.wall,
        ground=design.ground, rooms=base.rooms, connections=base.connections,
        entrance_room=base.rooms[0].name if base.rooms else "",
        entrance_side=design.entrance_side, furniture=base.furniture,
        wealth=design.wealth, condition=design.condition,
        loot_pool=design.loot_pool)
    # bl-03: a stamped gate carries its cellar as frozen — the rooms, doors
    # and stair cells the entry built, its pieces resolved for this world
    stamped = getattr(bl, "stamped_cellar", None)
    pin = {}
    if stamped is not None:
        make, pin = stamped
        layout = make(rect, region_name, world.templates)
    else:
        layout = assembler.wing_build(cellar, (rect.x, rect.y), (rect.w, rect.h),
                                      templates=world.templates)
    if layout is None:
        layout = layout_rooms(cellar, rect, rng, world.templates,
                              furniture=base.furniture)
    else:
        # a cellar is sealed: the entrance-side door the assembly opened on
        # the target ring is the same build-time fiction a storey's is —
        # strip it from the rooms so no opening sits on the plane's border
        # (the stairs are the only way in); a stamped cellar is sealed the
        # same way
        ring = _ring(layout.rect)
        for room in layout.rooms:
            room.doors -= ring
    names = {r.base_name for r in layout.rooms}
    for f in layout.furniture:
        if f.room not in names:
            world.failures.append((f"piece {f.template} in {region_name}",
                                   f"room {f.room!r} not in the cellar"))
    for room in layout.rooms:
        if room.furniture is not None:
            # an assembled cellar's furniture sits at the fixed cells its
            # rooms' pieces name; only the old path scatters here
            continue
        furniture = [f for f in layout.furniture if f.room == room.base_name]
        room.furniture = layout_room(room.rect, sorted(room.doors), furniture,
                                     world.templates, rng)
        for (t, n, reason) in room.furniture.failures:
            world.failures.append((f"piece {t} in {region_name} {room.base_name}",
                                   f"placed {n} of the requested count: {reason}"))
        for (t, reason) in room.furniture.fallbacks:
            world.fallbacks.append((f"piece {t} in {region_name} {room.base_name}",
                                    reason))

    # the stairs: down in the named ground room (never on a stair already
    # there — the uppers may have placed theirs), up on the plane under it,
    # mirroring how a storey's stair pairs with the one below
    avoid = set()
    if getattr(bl, "stair_cell", None) is not None:
        avoid.add(bl.stair_cell)
    for room in bl.rooms:
        for (t, pos) in (room.furniture.placements if room.furniture else []):
            if "stairs" in t:
                avoid.add(pos)
    # the outside pair first: its lack on a cellar with no other entry
    # cancels the build, so resolve it before the inside stair commits
    ocell, hatch_t = None, None
    if outside is not None:
        ocell = pin.get("hatch") or _pick_outside_cell(world, b, outside)
        hatch_t = _hatch_template(world, plan_data, _band_of(plan_data))
        if ocell is None:
            where = outside[0]
            if base.entry == "bulkhead":
                world.failures.append((f"cellar of {design.name}",
                                       f"no free cell for the bulkhead in {where}; "
                                       f"built without its cellar"))
                return
            world.fallbacks.append((f"cellar of {design.name}",
                                    f"no free cell for the bulkhead in {where}; "
                                    f"kept the inside stair only"))
    cell = None
    if g_room is not None and pin.get("ground") is not None \
            and _room_with(bl, pin["ground"]) is not None:
        cell = pin["ground"]
        g_room = _room_holding(bl, cell)
    elif g_room is not None:
        cell = _pick_stair_cell(world, [g_room], avoid=avoid) \
            or _pick_stair_cell(world, [g_room], avoid=avoid, relax=True) \
            or _pick_stair_cell(world, bl.rooms, avoid=avoid, relax=True)
        if cell is None:
            world.failures.append((f"cellar of {design.name}",
                                   "no free cell for the stairs on the ground floor; "
                                   "built without its cellar"))
            return
    # where the plane lies under the ground: inside the part's rect for an
    # inside stair, inside the lot (the part and the yard it serves) for a
    # bulkhead-only cellar assembled into it. A stamped cellar names it
    area = bl.rect
    lot = getattr(b, "lot", None)
    if cell is None and lot is not None and (rect.w, rect.h) == (lot.w, lot.h):
        area = lot
    under = pin.get("under")
    ccell = None
    if cell is not None:
        if pin.get("cellar") is not None:
            ccell = (layout.rect.x + pin["cellar"][0], layout.rect.y + pin["cellar"][1])
            if _room_with(layout, ccell) is None:
                ccell = None
        if ccell is not None and under is None:
            under = (cell[0] - (ccell[0] - layout.rect.x),
                     cell[1] - (ccell[1] - layout.rect.y))
        if ccell is None and pin.get("ground") is not None and under is not None:
            ccell = _under(layout, under, cell)
            if ccell not in _free_stair_cells(world, layout.rooms, relax=True):
                ccell = None
        if ccell is None:
            # the cellar stair stands right under the ground stair: shift the
            # plane under the part (and, failing that, move the ground stair
            # within its room) until the cell under it is a free cellar floor
            got = _align_under(world, layout, area, [cell])
            if got is None and pin.get("ground") is None:
                # the named room first, any ground room as a last resort
                got = _align_under(world, layout, area,
                                   _ranked_cells(world, [g_room], avoid, cell)) \
                    or _align_under(world, layout, area,
                                    _ranked_cells(world, bl.rooms, avoid, cell))
            if got is not None:
                cell, ccell, under = got
                g_room = _room_holding(bl, cell)
        if ccell is None:
            under = (area.x, area.y)
            prefer = _under(layout, under, cell)
            ccell = _pick_stair_cell(world, layout.rooms, prefer=prefer) \
                or _pick_stair_cell(world, layout.rooms, prefer=prefer, relax=True)
            if ccell is not None:
                world.fallbacks.append((f"cellar of {design.name}",
                                        "no free cellar cell under the ground stair; "
                                        "the cellar stair stands off it"))
        if ccell is None:
            world.failures.append((f"cellar of {design.name}",
                                   f"no free cell for the stairs in {region_name}; "
                                   f"built without its cellar"))
            return
    # the cellar stair under the bulkhead: its own cell, never the inside
    # pair's (a second entry lands beside the stair already there)
    occell = None
    if ocell is not None:
        taken = {ccell} if ccell is not None else set()
        if pin.get("hatch_cellar") is not None:
            occell = (layout.rect.x + pin["hatch_cellar"][0],
                      layout.rect.y + pin["hatch_cellar"][1])
            if _room_with(layout, occell) is None:
                occell = None
        if occell is not None and under is None:
            under = (ocell[0] - (occell[0] - layout.rect.x),
                     ocell[1] - (occell[1] - layout.rect.y))
        if occell is None and under is None:
            # a bulkhead-only cellar: the plane shifts under the lot until
            # the cell under the hatch is a free cellar floor
            got = _align_under(world, layout, area, [ocell])
            if got is not None:
                _o, occell, under = got
        if under is None:
            under = (area.x, area.y)
        if occell is None:
            # the bulkhead lands inside the cellar: right under the hatch
            # when the hatch stands over the plane, else on the free floor
            # nearest the cell under it (the stair runs in under the wall)
            prefer = _under(layout, under, ocell)
            free = _free_stair_cells(world, layout.rooms, avoid=taken)
            if prefer in free:
                occell = prefer
            else:
                if layout.rect.contains_cell(prefer):
                    world.fallbacks.append((f"cellar of {design.name}",
                                            "the cell under the bulkhead is no free "
                                            "cellar floor; its stair lands beside it"))
                occell = _pick_stair_cell(world, layout.rooms, prefer=prefer, avoid=taken) \
                    or _pick_stair_cell(world, layout.rooms, prefer=prefer, relax=True,
                                        avoid=taken)
        if occell is None:
            where = outside[0]
            if base.entry == "bulkhead":
                world.failures.append((f"cellar of {design.name}",
                                       f"no free cell for the stairs in {region_name}; "
                                       f"built without its cellar"))
                return
            world.fallbacks.append((f"cellar of {design.name}",
                                    f"no free cell for the bulkhead's stair in {region_name}; "
                                    f"kept the inside stair only"))

    regions, objects = [], []
    f = FloorOut(design.name, 0, region_name, design.name, layout.rect, layout)
    f.under = tuple(under) if under is not None else (area.x, area.y)
    single = len(layout.rooms) == 1 and layout.rooms[0].rect == layout.rect
    f.builder_door = build_time_door(world.templates, layout.rect, layout.rooms,
                                     layout.entrance_side, layout.entrance_door) \
        or (layout.rect.x, layout.rect.y + (layout.rect.h - 1) // 2)
    # the floor follows its band: flagstone under the older buildings,
    # concrete under a modern one
    ground, texture = CELLAR_GROUND.get(_band_of(plan_data),
                                        CELLAR_GROUND["medieval"])
    # sealed like a storey: a cellar has no opening on its outer border —
    # its only way in and out is its stair (the builder_door is the same
    # build-time fiction a storey's is)
    cellar_reg = RegionOut(region_name, layout.rect, "building", parent=None,
                           wall=design.wall, ground=ground,
                           ground_texture=texture,
                           ambience={"day": "quiet_indoor"},
                           description=f"The {word} below {design.name}.",
                           doors=set())
    regions.append(cellar_reg)
    for room in layout.rooms:
        room.full_name = region_name if single else f"{region_name} {room.base_name}"
        amb = {"day": "quiet_indoor"}
        for (t, _p) in room.furniture.placements:
            if "light" in world.templates[t].tags and world.templates[t].walkability <= 0:
                amb = {"day": "fireplace"}
                break
        if single:
            cellar_reg.ambience = amb
        else:
            # the layout's own design carries the placed rooms' purposes
            # (an assembled cellar's fillers included)
            purposes = {r.name: r.purpose for r in layout.design.rooms}
            reg = RegionOut(room.full_name, room.rect, "room", parent=region_name,
                            wall=design.wall, ground=ground,
                            ground_texture=texture,
                            ambience=amb,
                            description=purposes.get(room.base_name, ""),
                            doors=set(room.doors) if getattr(layout, "assembled", None) else None)
            reg.entrance_door = None   # sealed: no exterior door below ground
            regions.append(reg)
        for (tname, pos) in room.furniture.placements:
            objects.append(ObjectOut(tname, pos, room.full_name,
                                     room.furniture.rot(tname, pos)))

    # the stair pairs: the ground stair reads as the way down, the cellar's
    # as the way back up — the same two objects a storey's portal links. A
    # bulkhead's ground stair stands in the yard or courtyard with its hatch
    # above it (the stair stays the portal's pad; the hatch and the stair
    # share the cell — both walkable, the way a stair shares its landing)
    if cell is not None:
        f.stair_below_up = (t_down.name, cell)
        f.stair_down = (t_up.name, ccell)
        g_room.furniture.placements.append((t_down.name, cell))
        objects.append(ObjectOut(t_down.name, cell, g_room.full_name))
        c_room = _room_holding(layout, ccell)
        c_room.furniture.placements.append((t_up.name, ccell))
        objects.append(ObjectOut(t_up.name, ccell, c_room.full_name))
    if ocell is not None:
        # the hatch and its stair would share the cell, and the builder
        # claims each cell once: the hatch wins and the stair rides under
        # it — the hatch object is the portal's ground pad (the stair
        # object stands in its place only when the band has no hatch)
        ground_t = hatch_t or t_down.name
        if f.stair_down is None:
            f.stair_below_up = (ground_t, ocell)
            f.stair_down = (t_up.name, occell)
            f.main_is_bulkhead = True
        else:
            f.out_down = (ground_t, ocell)
            f.out_up = (t_up.name, occell)
        f.hatch = (hatch_t, ocell) if hatch_t else None
        objects.append(ObjectOut(ground_t, ocell, outside[0]))
        c_room = _room_holding(layout, occell)
        c_room.furniture.placements.append((t_up.name, occell))
        objects.append(ObjectOut(t_up.name, occell, c_room.full_name))

    world.regions.extend(regions)
    world.objects.extend(objects)
    world.floors.append(f)
    b.floors = sorted((getattr(b, "floors", None) or []) + [f],
                      key=lambda fl: fl.storey)


# ------------------------------------------------------------------ geometry

def _ring(rect):
    return {c for c in rect.cells() if c[0] in (rect.x, rect.x1) or c[1] in (rect.y, rect.y1)}


def _door_reachable(world, room):
    """The interior cells of a room someone coming through one of its doors
    can walk to, around its solid furniture. A stair outside them would be
    boxed in: a lamp across a one-cell corridor cuts its tail off, harmless
    until the stair lands there. A room with no doors keeps every cell."""
    inside = set(room.rect.interior().cells())
    solid = set()
    for (t, pos) in room.furniture.placements:
        if world.templates[t].walkability <= 0:
            tw, th = room.furniture.size_of(t, pos, world.templates)
            solid |= {(x, y) for x in range(pos[0], pos[0] + tw)
                      for y in range(pos[1], pos[1] + th)}
    open_cells = inside - solid
    starts = {(x + dx, y + dy) for (x, y) in room.doors
              for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))} & open_cells
    if not room.doors:
        return open_cells
    seen, todo = set(starts), list(starts)
    while todo:
        x, y = todo.pop()
        for c in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if c in open_cells and c not in seen:
                seen.add(c)
                todo.append(c)
    return seen


def _free_stair_cells(world, rooms, avoid=(), relax=False):
    """Cells a 1x1 stair may take in `rooms`: inside the walls, reachable
    from the room's doors, never on furniture, off the reserved walkways
    unless `relax`, minus the `avoid` cells."""
    free = set()
    for room in rooms:
        cells = set(room.rect.interior().cells()) & _door_reachable(world, room)
        for (t, pos) in room.furniture.placements:
            tw, th = room.furniture.size_of(t, pos, world.templates)
            cells -= {(x, y) for x in range(pos[0], pos[0] + tw)
                      for y in range(pos[1], pos[1] + th)}
        if not relax and room.furniture is not None:
            cells -= set(room.furniture.reserved)
        free |= cells
    return free - set(avoid)


def _pick_stair_cell(world, rooms, avoid=(), prefer=None, relax=False):
    """The best free stair cell among `rooms`, nearest to `prefer` (the room
    cluster's centre by default). None when every cell is taken."""
    free = _free_stair_cells(world, rooms, avoid, relax)
    if not free:
        return None
    if prefer is None:
        prefer = (sum(c[0] for c in free) // len(free), sum(c[1] for c in free) // len(free))
    return min(free, key=lambda c: (abs(c[0] - prefer[0]) + abs(c[1] - prefer[1]), c[1], c[0]))


def _under(layout, under, cell):
    """The plane cell under ground ``cell``, the plane's top-left cell
    lying under ground cell ``under``."""
    return (layout.rect.x + cell[0] - under[0], layout.rect.y + cell[1] - under[1])


def _ranked_cells(world, rooms, avoid, near):
    """The free stair cells of ``rooms`` (strict, then relaxed), nearest
    ``near`` first."""
    out = []
    for relax in (False, True):
        cells = _free_stair_cells(world, rooms, avoid, relax) - set(out)
        out += sorted(cells, key=lambda c: (abs(c[0] - near[0]) + abs(c[1] - near[1]),
                                            c[1], c[0]))
    return out


def _align_under(world, layout, area, grounds):
    """``(ground cell, plane cell, under)`` putting a plane stair right under
    a ground stair, or None. The plane (``layout.rect``'s size) lies under
    ``area`` and never past it — the foundation rule — at the shift nearest
    the area's top-left; each ground cell of ``grounds`` is tried in turn,
    over the plane's strictly free stair cells first, then the relaxed ones."""
    lw, lh = layout.rect.w, layout.rect.h
    shifts = sorted(((sx, sy) for sx in range(max(0, area.w - lw) + 1)
                     for sy in range(max(0, area.h - lh) + 1)),
                    key=lambda s: (s[0] + s[1], s[1], s[0]))
    for relax in (False, True):
        free = _free_stair_cells(world, layout.rooms, relax=relax)
        if not free:
            continue
        seen = set()
        for g in grounds:
            if g is None or g in seen:
                continue
            seen.add(g)
            for sx, sy in shifts:
                under = (area.x + sx, area.y + sy)
                c = _under(layout, under, g)
                if c in free:
                    return g, c, under
    return None


def _room_with(layout, cell):
    """The room whose floor holds ``cell``, or None (a stamped stair cell
    is honoured only where it stands on a floor)."""
    for r in layout.rooms:
        if r.rect.interior().contains_cell(cell):
            return r
    return None


def _room_holding(layout, cell):
    for r in layout.rooms:
        if r.rect.interior().contains_cell(cell):
            return r
    return layout.rooms[0]


def _solid_in_region(world, region, within=None):
    """The cells covered by the solid objects of one region (walkability 0:
    a bench, a stack). A walkable stair shares its cell with the hatch, so
    only a solid piece takes its cell off the free ground."""
    out = set()
    for o in world.objects:
        if o.region != region:
            continue
        t = world.templates.get(o.template)
        if t is None or t.walkability > 0:
            continue
        tw, th = t.size
        cells = {(x, y) for x in range(o.pos[0], o.pos[0] + tw)
                 for y in range(o.pos[1], o.pos[1] + th)}
        out |= cells if within is None else cells & within
    return out


def _yard_mouth(yard, building):
    """The yard cells that touch open ground beyond the yard and the building:
    the free ground there runs on into the zone, so a bulkhead reached from
    them is not sealed behind whatever stands in the yard."""
    inner = set(yard.cells()) | set(building.cells())
    return {c for c in yard.cells()
            if any(n not in inner
                   for n in ((c[0] + 1, c[1]), (c[0] - 1, c[1]),
                             (c[0], c[1] + 1), (c[0], c[1] - 1)))}


def _outside_room(world, b):
    """The building's own outdoor room its bulkhead stands in (8.4): the yard
    the zone layout gave the building, else the courtyard of the compound it
    is a part of. (region name, rect, blocked cells, entry cells) — the
    room's ground, what stands on it, and the cells its free ground must
    connect to (a yard's mouth; the cell outside a courtyard's gate). None
    when the layout holds neither."""
    bl = b.layout
    if b.yard_rect is not None:
        name = next((r.name for r in world.regions
                     if r.kind == "yard" and r.rect == b.yard_rect), None)
        if name is None:
            return None
        blocked = _solid_in_region(world, name)
        return (name, b.yard_rect, blocked, _yard_mouth(b.yard_rect, bl.rect))
    comp = None
    if getattr(b, "compound", None) is not None:
        comp = next((c for c in getattr(world, "compounds", []) or []
                     if c.name == b.compound), None)
    if comp is not None and comp.courtyard is not None:
        court = comp.courtyard
        # the furnished courtyard has a region of its own; a bare one is
        # open ground of the compound's own region
        from ..layout_compound import court_region_name
        names = [court_region_name(comp, i)
                 for i in range(len(getattr(comp, "courts", None) or []))]
        name = names[0] if names else comp.name
        blocked = set()
        for part in comp.parts:
            blocked |= {c for c in part.layout.rect.cells()
                        if court.contains_cell(c)}
        for corridor in comp.corridors:
            blocked |= {c for c in corridor.rect.cells()
                        if court.contains_cell(c)}
        for n in names or [name]:
            blocked |= _solid_in_region(world, n, within=court.cells())
        from ..layout_compound import gate_courtyard_cell
        gate = gate_courtyard_cell(comp)
        starts = {gate} if gate is not None else set()
        return (name, court, blocked, starts)
    return None


def _pick_outside_cell(world, b, room):
    """The cell a bulkhead takes in one outdoor room: free ground (nothing
    solid stands there — the hatch and its stair are walkable, so a path or
    a landing may lie under them), reachable from the room's open side (its
    mouth, or the gate a courtyard walks in by) so nothing seals the hatch
    behind it, with a free neighbour beside it (whoever steps out of the
    stair lands beside the pad), nearest the building it serves."""
    name, rect, blocked, starts = room
    free = set(rect.cells()) - blocked - set(b.layout.rect.cells())
    if not free:
        return None
    # the reachable free ground: flood from the entry cells; a room with
    # none (no gate, no mouth) keeps its largest run
    def flood(seed):
        seed = {c for c in seed if c in free}
        seen, todo = set(seed), list(seed)
        while todo:
            x, y = todo.pop()
            for c in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if c in free and c not in seen:
                    seen.add(c)
                    todo.append(c)
        return seen

    if starts:
        reachable = flood(starts)
    else:
        reachable = set()
        left = set(free)
        while left:
            comp = flood({next(iter(left))})
            left -= comp
            if len(comp) > len(reachable):
                reachable = comp
    # the hatch needs a free neighbour in the room: the stair's landing
    good = {c for c in (free & reachable)
            if any(n in free
                   for n in ((c[0] + 1, c[1]), (c[0] - 1, c[1]),
                             (c[0], c[1] + 1), (c[0], c[1] - 1)))}
    cells = good or (free & reachable)
    if not cells:
        return None
    # nearest the building: the hatch leans against the wall it serves
    cx = b.layout.rect.x + b.layout.rect.w // 2
    cy = b.layout.rect.y + b.layout.rect.h // 2
    prefer = (min(max(cx, rect.x), rect.x1), min(max(cy, rect.y), rect.y1))
    return min(cells, key=lambda c: (abs(c[0] - prefer[0]) + abs(c[1] - prefer[1]),
                                     c[1], c[0]))


def _hatch_template(world, plan_data, band):
    """The plan's template for the hatch this band covers its outside cellar
    stair with (HATCH_BY_BAND): the library's own object, rendered the way
    the registry renders any other — through the assembler's context when
    it is active (the normal path, whose registry injects the template into
    the plan), else a one-off registry whose template is written straight to
    the plan (its libraryId lets the assembler adopt it on a re-run). None
    when the library holds no hatch for the band."""
    from .. import assembler

    oid = HATCH_BY_BAND.get(band)
    if oid is None:
        return None
    ctx = assembler.active()
    lib = ctx.lib if ctx is not None else None
    if lib is None or oid not in lib.objects:
        from ..library import load as library_load
        lib = library_load()
    obj = lib.objects.get(oid)
    if obj is None:
        return None
    if ctx is not None:
        t = ctx.registry.get(obj, band, "modest", "kept")
        assembler._inject_templates(world.templates)
        return t["name"]
    from ..library_rooms import Templates
    reg = Templates(lib, seed=1,
                    taken={x.get("name") for x in plan_data.get("templates", [])
                           if isinstance(x, dict)})
    t = reg.get(obj, band, "modest", "kept")
    return _adopt_hatch(world, plan_data, t, oid)


def _adopt_hatch(world, plan_data, t, oid):
    """Write a context-free registry's hatch template into the plan and the
    world (the assembler's own injection, by hand): the plan entry carries
    the libraryId so an active assembler adopts it on a re-run."""
    from ..model import ObjectTemplate

    known = {x.get("name") for x in plan_data.setdefault("templates", [])
             if isinstance(x, dict)}
    if t["name"] not in known:
        plan_data["templates"].append(dict(t, libraryId=oid))
    if t["name"] not in world.templates:
        world.templates[t["name"]] = ObjectTemplate(
            name=t["name"], size=tuple(t["size"]), walkability=t["walkability"],
            description=t["description"], physicalDescription=t["physicalDescription"],
            tags=list(t["tags"]),
            extras={"forSleep": t.get("forSleep", False), "light": t.get("light", 0)})
    return t["name"]


def _storey_blocked(world, f):
    """The cells nobody can cross on one storey: its sealed outer wall, the
    walls between its rooms minus the door cells those rooms share, and
    solid furniture."""
    blocked = _ring(f.rect)
    rooms = f.layout.rooms
    doors = set()
    for i, ra in enumerate(rooms):
        for rb in rooms[i + 1:]:
            for cell in shared_wall_cells(ra.rect, rb.rect):
                doors.add(cell)
    for room in rooms:
        blocked |= (_ring(room.rect) - doors)
        for (t, pos) in room.furniture.placements:
            if world.templates[t].walkability <= 0:
                tw, th = room.furniture.size_of(t, pos, world.templates)
                blocked |= {(x, y) for x in range(pos[0], pos[0] + tw)
                            for y in range(pos[1], pos[1] + th)}
    return blocked


def _connected(rect, a, b, blocked):
    """Whether `b` is walkable from `a` inside `rect` with `blocked` closed."""
    if a in blocked or b in blocked:
        return a == b
    seen = {a}
    todo = [a]
    while todo:
        x, y = todo.pop()
        if (x, y) == b:
            return True
        for c in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if c in seen or not rect.contains_cell(c) or c in blocked:
                continue
            seen.add(c)
            todo.append(c)
    return False


def _pick_second_stair_cell(world, f, down):
    """The cell for a storey's up stair: a cell of its own, never adjacent to
    the down stair (so neither blocks the other's approach), still reachable
    from it across the storey. Nearest cell about three cells out wins; the
    distance and then the reachability requirement relax as a last resort."""
    near = {(x, y) for x in range(down[0] - 1, down[0] + 2)
            for y in range(down[1] - 1, down[1] + 2)}
    blocked = _storey_blocked(world, f)
    for avoid, need_path, relax in ((near, True, False), ({down}, True, False),
                                    (near, True, True), ({down}, True, True),
                                    (near, False, True)):
        cands = _free_stair_cells(world, f.layout.rooms, avoid, relax)
        if need_path:
            cands = {c for c in cands if _connected(f.rect, down, c, blocked)}
        if cands:
            def gap(c):
                return max(abs(c[0] - down[0]), abs(c[1] - down[1]))
            return min(cands, key=lambda c: (abs(gap(c) - 3), c[1], c[0]))
    return None


def _plan_stairs(world, b, floors, stairs):
    """[(room, template name, cell)] for every stair of one building, or
    (None, where) when a storey has no cell for the stairs it needs. The up
    stair rises from the ground stairs room; every upper storey gets a down
    stair (preferring the cell over the stair it pairs with) and, below the
    top storey, an up stair of its own — every stair a separate object, so
    each portal edge has its own pad. An assembled building names its cells
    itself (the ground stair it reserved, each partition's stair cells) and
    those are honoured as they stand."""
    bl = b.layout
    t_up, t_down = stairs
    out = []
    cell = getattr(bl, "stair_cell", None)
    if cell is not None:
        g_room = _room_holding(bl, cell)
    else:
        g_room = _stairs_room(bl)
        cell = _pick_stair_cell(world, [g_room]) \
            or _pick_stair_cell(world, [g_room], relax=True) \
            or _pick_stair_cell(world, bl.rooms, relax=True)
    if cell is None:
        return None, "the ground floor"
    out.append((g_room, t_up.name, cell))
    below_up = (t_up.name, cell)
    below_rect = bl.rect
    for i, f in enumerate(floors):
        cell = getattr(f.layout, "stair_down_cell", None)
        if cell is None:
            prefer = (f.rect.x + (below_up[1][0] - below_rect.x),
                      f.rect.y + (below_up[1][1] - below_rect.y))
            cell = _pick_stair_cell(world, f.layout.rooms, prefer=prefer) \
                or _pick_stair_cell(world, f.layout.rooms, prefer=prefer, relax=True)
        if cell is None:
            return None, f.region_name
        f.stair_down = (t_down.name, cell)
        f.stair_below_up = below_up
        out.append((_room_holding(f.layout, cell), t_down.name, cell))
        if i + 1 < len(floors):
            up = getattr(f.layout, "stair_up_cell", None)
            if up is None:
                up = _pick_second_stair_cell(world, f, cell)
            if up is None:
                return None, f"{f.region_name}: no second cell for its up stair"
            f.stair_up = (t_up.name, up)
            out.append((_room_holding(f.layout, up), t_up.name, up))
            below_up = f.stair_up
        below_rect = f.rect
    return out, None


def _build_wall_walk(world, comp, corridor, rect):
    """The storey above a walkable wall: a sealed walled floor the size of
    the corridor, no rooms and no stairs of its own — its ways in and out
    are the passages linked to the parts it joins upstairs."""
    from .. import RegionOut
    from ..layout_building import BuildingLayout
    from ..model import BuildingDesign

    region_name = f"{corridor.name} ({STORY_SUFFIX[2]})"
    design = BuildingDesign(name=corridor.name, wall=corridor.wall)
    layout = BuildingLayout(design, rect)
    f = FloorOut(corridor.name, 2, region_name, corridor.name, rect, layout)
    f.builder_door = (rect.x, rect.y + (rect.h - 1) // 2)
    world.regions.append(RegionOut(
        region_name, rect, "building", parent=None, wall=corridor.wall,
        ground="wood", ground_texture="floorboards",
        ambience={"day": "quiet_indoor"},
        description=f"The walk above {corridor.name}.", doors=set()))
    world.floors.append(f)
    return f


def _passage_template(world, plan_data, name):
    """One walkable 1x1 passage template per name — "<name> passage" — the
    pad a wall walk's portal ends stand on."""
    tname = f"{name} passage"
    t = world.templates.get(tname)
    if t is None:
        t = ObjectTemplate(name=tname, size=(1, 1), walkability=1.0,
                           description=f"The way along {name}, seen from above.",
                           physicalDescription="a narrow walkway",
                           tags=["stairs"], rule="kept walkable")
        world.templates[tname] = t
        known = {x.get("name") for x in plan_data.setdefault("templates", [])}
        if tname not in known:
            plan_data["templates"].append(
                {"name": tname, "size": [1, 1], "walkability": 1.0,
                 "description": t.description, "physicalDescription": t.physicalDescription,
                 "tags": list(t.tags), "rule": t.rule})
    return tname


def _link_walks(world, plan_data):
    """A two-way portal pair for every part a wall walk joins: one walkable
    1x1 passage object in the walk and one just inside that part's storey
    above, placed like stairs (a free cell off the walkways) and linked the
    same way — planes cannot share a door in 1.0, so the walk's old doors
    become portals. Each end gets its own pad in the walk, nearest the part
    it serves, so no pad is ever the end of two portals."""
    from .. import ObjectOut

    walks = [f for f in world.floors
             if f.stair_down is None and f.stair_up is None and f.stair_below_up is None]
    for comp in getattr(world, "compounds", []) or []:
        for corridor in comp.corridors:
            walk = next((f for f in walks if f.building == corridor.name), None)
            if walk is None:
                continue
            wt = _passage_template(world, plan_data, corridor.name)
            ends = [f for b in _walk_ends(comp, corridor)
                    for f in getattr(b, "floors", []) or [] if f.storey == 2]
            if not ends:
                continue
            inter = walk.rect.interior().cells()
            used, links, taken = set(), [], {}   # taken: end floor -> its pad cell
            for b in _walk_ends(comp, corridor):
                f2 = next((f for f in getattr(b, "floors", []) or []
                           if f.storey == 2), None)
                if f2 is None:
                    continue
                # the walk pad nearest the end part, mirroring where its
                # ground wall the corridor meets
                tx = (b.layout.rect.x + b.layout.rect.w // 2
                      - corridor.rect.x + walk.rect.x)
                ty = (b.layout.rect.y + b.layout.rect.h // 2
                      - corridor.rect.y + walk.rect.y)
                free = [c for c in inter if c not in used]
                if not free:
                    world.failures.append((f"wall walk {corridor.name}",
                                           "no clear cell for its passages"))
                    break
                wcell = min(free, key=lambda c: (abs(c[0] - tx) + abs(c[1] - ty),
                                                 c[1], c[0]))
                used.add(wcell)
                t = _passage_template(world, plan_data, f2.building)
                avoid = {ref[1] for ref in (f2.stair_down, f2.stair_up,
                                            f2.stair_below_up) if ref is not None}
                avoid |= {c for (ff, c) in taken.items() if ff is f2}
                cell = _pick_stair_cell(world, f2.layout.rooms, avoid=avoid) \
                    or _pick_stair_cell(world, f2.layout.rooms, avoid=avoid, relax=True)
                if cell is None:
                    world.failures.append((f"wall walk {corridor.name}",
                                           f"no free cell for a passage in {f2.region_name}"))
                    continue
                taken[f2] = cell
                links.append((wcell, f2, t, cell))
            for (wcell, f2, t, cell) in links:
                walk.passages.append((wt, wcell))
                world.objects.append(ObjectOut(wt, wcell, walk.region_name))
                f2.passages.append((t, cell))
                room = _room_holding(f2.layout, cell)
                room.furniture.placements.append((t, cell))
                world.objects.append(ObjectOut(t, cell, room.full_name))
                world.walk_links.append(((wt, wcell), (t, cell)))


def _name_stairs(world, plan_data):
    """Give every stair and passage object its builder entity name
    ("<template> <i>", numbered per template in placement order, exactly as
    build_scenario.py numbers them) and link the pairs as two-way portals:
    the up stair on the storey below to the down stair on the storey above,
    and each wall walk's passage pads to their partners — two different
    objects every time, so no pad is ever the end of two portals. A cellar's
    portal carries the band's own word for it, not a storey range."""
    counts, names = {}, {}
    for o in world.objects:
        counts[o.template] = counts.get(o.template, 0) + 1
        names[(o.template, o.pos)] = f"{o.template} {counts[o.template]}"

    def end(ref):
        return names.get((ref[0], ref[1])) if ref is not None else None

    for f in world.floors:
        if f.stair_down is None and f.stair_below_up is None:
            continue   # a wall walk: its passages, not stairs, are its ways in
        f.stair_down_object = end(f.stair_down)
        f.stair_up_object = end(f.stair_up)
        f.stair_below_up_object = end(f.stair_below_up)
        if f.stair_down_object is None or f.stair_below_up_object is None:
            world.failures.append((f"stairs of {f.building}",
                                   "a stair object has no builder name"))
            continue
        if f.storey == 0:
            # a cellar whose only entry is the bulkhead names its portal for
            # the thing you actually walk through, not a stair room it has not
            # got; a second entry's pair is a portal of its own (the
            # courtyard inn's delivery hatch beside its inside stair)
            word = _cellar_word(plan_data).title()
            name = f"{f.building} {word} " + \
                ("Bulkhead" if f.main_is_bulkhead else "Stairs")
        else:
            name = f"{f.building} Stairs {f.storey - 1}-{f.storey}"
        world.portals.append({
            "name": name,
            "from": {"object": f.stair_below_up_object},
            "to": {"object": f.stair_down_object},
            "twoWay": True,
        })
        if f.out_down is not None and f.out_up is not None:
            a, b = end(f.out_down), end(f.out_up)
            if a is None or b is None:
                world.failures.append((f"stairs of {f.building}",
                                       "a bulkhead stair object has no builder name"))
                continue
            world.portals.append({
                "name": f"{f.building} {_cellar_word(plan_data).title()} Bulkhead",
                "from": {"object": a},
                "to": {"object": b},
                "twoWay": True,
            })
    for (wpad, epad) in getattr(world, "walk_links", []) or []:
        a, b = end(wpad), end(epad)
        if a is None or b is None:
            world.failures.append(("passages of the wall walks",
                                   "a passage object has no builder name"))
            continue
        world.portals.append({
            "name": f"Passage {a} to {b}",
            "from": {"object": a},
            "to": {"object": b},
            "twoWay": True,
        })


# ------------------------------------------------------------------ the output

def native_floors(world):
    """The 1.0-native floor data the output step splices into the built
    scenario: one entry per storey (its region name, the ground region it
    hangs off, its level — storey 2 is level 1), one pair per linked stair
    or passage (object entity names), the storeys whose build-time fiction
    doors the seal strips, and the play-area grid the floors sit outside
    (the shipped gridSize; the builder's grid is bigger to hold the floors)."""
    return {
        "grid": [world.grid[0], world.grid[1]],
        "floors": [{"region": f.region_name, "anchor": f.building,
                    "level": f.storey - 1} for f in world.floors],
        "portals": [{"a": p["from"]["object"], "b": p["to"]["object"]}
                    for p in world.portals],
        "seal": [f.region_name for f in world.floors],
    }
