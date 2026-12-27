"""A compound: several connected structures placed as one block.

The model names the parts and their slots (corner towers, a gatehouse on an
edge, a keep in the courtyard, a chapel attached to the keep); code adds
the walls between them and the doors through them. The parts are the zone's
own buildings, furnished as usual; the wall segments are geometry the
layout makes, not plan buildings, so the same vocabulary describes a
castle, a monastery, a prison or a walled campus.

The enclosure: corner parts set the corner squares of a rectangular
perimeter band, edge parts sit on their side of the band, and wall segments
fill every perimeter gap between consecutive parts. Wings attached to one
part on perpendicular sides are kept apart. Walkable walls are
3-wide single-room walled corridors (a 1-cell interior, per the feasibility
checks) that end one cell from the parts they join, so the builder's
auto-connect gives each end a facing-pair door into the room behind it.
Solid walls are 1-thick walkability-0 object strips on the perimeter line.
A corner with no part turns the corner: the horizontal side's run reaches
across the corner square and the vertical side's run starts three cells
in, so the two join without overlapping. The courtyard is sized from the
inside parts plus walking room, and the enclosure's outer size follows
from it — the block is never stretched to fill the zone.

With the room assembler on, the enclosure's courtyard is furnished from
the room library: a stored courtyard-family room (or one composed on the
spot) lands in the largest clear rectangle of open ground, its pieces
joining the path blocker the way the parts' cells do. With the assembler
off the courtyard stays bare as before.
"""
import dataclasses
import random

from .layout_building import building_footprint, layout_building
from .layout_room import _footprint, turned
from .model import (OPPOSITE_SIDE, SIDE_DX_DY, CompoundPart, Rect,
                    _parse_slot, door_inner_cell, kind_phrases_hit, settlement_size,
                    shared_wall_cells)

WALL_WIDTH = 3        # a walkable wall corridor's outer width (1-cell interior)
MIN_WALL_RUN = 3      # the shortest corridor run that still has an interior
MIN_BAND = 3          # the thinnest side band (room for a wall with no parts)
COURTYARD_CLEAR = {"small": 3, "medium": 5, "large": 7}
COURTYARD_FLOOR = 6   # a courtyard with no inside parts still gets air

SIDE_ORDER = ("south", "west", "north", "east")
# the corners each side runs between, in order along the side
SIDE_CORNERS = {"south": ("sw", "se"), "north": ("nw", "ne"),
                "west": ("sw", "nw"), "east": ("se", "ne")}


class CorridorOut:
    """One wall segment: a walled walkable region joining two parts."""
    def __init__(self, name, rect, wall):
        self.name = name
        self.rect = rect
        self.wall = wall
        self.doors = set()   # absolute door cells on its ring, set once the parts stand


class WallStrip:
    """One solid wall run: a walkability-0 object footprint."""
    def __init__(self, pos, size):
        self.pos = pos
        self.size = size


class CompoundOut:
    def __init__(self, compound, rect):
        self.compound = compound
        self.name = compound.name
        self.rect = rect             # the whole block
        self.courtyard = rect        # the open ground inside the walls
        self.parts = []              # [BuildingOut], also in the zone's buildings
        self.corridors = []          # [CorridorOut] (walkable walls, a spine)
        self.wall_strips = []        # [WallStrip] (solid walls)
        self.paths = []              # [Rect] courtyard path pieces
        self.front_rect = None       # a row's front strip (street/walkway)
        self.front_kind = "none"     # street|parking|walkway|none
        self.parking = None          # (region name, Rect, [(template, pos)])
        self.gate_side = ""          # outward side of the first gate part
        self.gates = []              # [CompoundPart] with doors on both faces
        self.wall_material = "stone"
        self.courts = []             # [{"room", "at", "name", "purpose",
                                     # "tier"}]: the library rooms placed in
                                     # the open ground, one per outdoor item
                                     # of the recipe (assembler on only)
        self.court_family = "courtyard"   # the first item's family
        self.programme = None        # [{"name", "purpose", "family"}]: the
                                     # recipe's outdoor items, or None
        self.tier = "modest"         # the build's wealth tier
        self.failures = []

    @property
    def court(self):
        """The first placed outdoor room (``{"room", "at", ...}``), or None."""
        return self.courts[0] if self.courts else None

    @court.setter
    def court(self, value):
        self.courts = [] if value is None else [value]


# ------------------------------------------------------------------ planning

def _inward_side(part):
    """The side a part's entrance faces: the courtyard side of a perimeter
    part, the head-on side of an inside part, away from the host of an
    attached part."""
    if part.slot_kind == "corner":
        return "east" if part.corner in ("nw", "sw") else "west"
    if part.slot_kind == "edge":
        return OPPOSITE_SIDE[part.side]
    if part.slot_kind == "inside":
        return OPPOSITE_SIDE[part.side] if part.side else "south"
    return part.side   # attached: the side it hangs on, away from its host


def _outward_side(part):
    """The side a gate part's outside entrance faces."""
    if part.slot_kind == "corner":
        return "north" if part.corner in ("nw", "ne") else "south"
    return part.side


def _design_of(zone, building):
    for d in zone.buildings:
        if d.name == building:
            return d
    return None


# ---------------------------------------------------------- recipes (rl-10)
# A compound whose kind matches a building recipe is laid out from the recipe:
# every wing becomes a part design the compound machinery places — doors,
# gates and courtyard as ever — and assembles in wing mode against the rect
# it lands in. Shapes map onto today's arrangements: block is one building
# and never a compound (the assembler takes single buildings itself); l, u
# and courtyard are the enclosure with no wall strips, the wings on their
# sides and the entrance wing the gate; row is the row compound, its wings
# linked along the front; spine is the spine compound, the entrance wing the
# hub and the others alternating columns.

RECIPE_SHAPES = {"l": "enclosure", "u": "enclosure", "courtyard": "enclosure",
                 "row": "row", "spine": "spine"}


def _recipe_walls(compound):
    """What a library recipe puts between its wings, "" without a recipe."""
    recipe = (getattr(compound, "recipe_data", None) or {}).get("recipe") or {}
    return recipe.get("walls", "none") if recipe else ""


def _shared_host(compound):
    """The part the others lean on where a recipe's wings share their walls
    (an L or a U built as one house): the one on the north or south side."""
    if _recipe_walls(compound) != "shared":
        return None
    return next((p for p in compound.parts if p.slot_kind == "edge"
                 and p.side in ("north", "south")), None)


def _compound_kind(zone, compound):
    """The kind that names what this compound is: its gate part's — the part
    whose door is the compound's public face (the inn itself, the farmhouse),
    so a keep behind a gatehouse never claims a castle recipe. "" when P1
    marked no gate."""
    gate = next((p for p in compound.parts if p.gate), None)
    if gate is None:
        return ""
    d = _design_of(zone, gate.building)
    return d.kind if d is not None else ""


def _wing_cap(ctx, zone, kind):
    """The storeys the height rules let this compound's wings rise to. A zone
    that names no settlement stands outside every one, and takes that cap:
    the height table has no row for "no settlement"."""
    from .phases import _storey_cap
    return _storey_cap(ctx.band, kind, settlement_size(zone.kind) or "outside")


def _wing_own_cap(ctx, zone, wing, cap):
    """The cap one wing rises to (rl-19): a wing that holds the hayloft, or
    whose purpose is stables, is capped as the barn it stands as where it
    stands, when that rises higher than the compound's own cap — a village
    farmstead's barn keeps its loft even while the farmhouse stays at one
    (2026-11-19: a barn with its loft is one of the anchors). Every
    other wing keeps the compound's cap."""
    barn_wing = str(wing.get("purpose") or "") == "stables" or any(
        isinstance(r, dict) and r.get("purpose") == "hayloft"
        for r in wing.get("rooms") or [])
    if not barn_wing:
        return cap
    return max(cap, _wing_cap(ctx, zone, "barn"))


def _move_farm_residents(lib, designs, notes, label):
    """A wing of only farm-family rooms never sleeps anyone (rl-15): each
    such wing's residents and couples move to the compound's sleeping wing —
    the first with a bed of its own — noted, never dropped. A compound with
    no sleeping wing keeps its counts where they were."""
    from .library_plan import FARM_FAMILIES, SLEEP_FAMILIES

    def rooms_of(d):
        return list(d.rooms) + [r for u in d.upper for r in u.rooms]

    def all_farm(d):
        rooms = rooms_of(d)
        return bool(rooms) and all(lib.family_of(r.use) in FARM_FAMILIES
                                   for r in rooms)

    home = next((d for d in designs.values()
                 if any(lib.family_of(r.use) in SLEEP_FAMILIES
                        for r in rooms_of(d))), None)
    if home is None:
        return
    for name, d in designs.items():
        if d is home or not all_farm(d) or not (d.residents or d.couples):
            continue
        home.residents += d.residents
        home.couples += d.couples
        notes.append((label,
                      f"residents of {name} sleep elsewhere: farm building"))
        d.residents = d.couples = 0


def _recipe_compound(zone, compound):
    """(compound, designs, wings, notes, recipe): the recipe's compound when
    the compound's kind matches a building recipe, else the compound itself
    with nothing else — with the assembler off, today's layout, byte for
    byte. ``designs`` maps part name -> the wing's BuildingDesign, ``wings``
    part name -> the wing recipe (the parts it drives build in wing mode),
    ``notes`` are (label, note) lines for the run's failures list, and
    ``recipe`` the building recipe that matched (None when none did).

    The P1 parts reconcile with the recipe's wings: the gate part stands for
    the entrance wing (unless only another wing goes by its kind), then each wing takes the first unmatched part whose
    kind names the wing's kinds, keeping its residents, condition and — where
    a room's purpose family matches — its own room names. A wing no part
    claims becomes a part of the library's own; a part no wing claims is
    dropped, noted. An already-expanded compound comes back untouched, so the
    zone may expand once and every later pass agrees with it."""
    from . import assembler, library_plan
    notes = []
    if getattr(compound, "from_recipe", None):
        rd = compound.recipe_data
        return compound, rd["extra"], rd["wings"], notes, rd["recipe"]
    ctx = assembler.active()
    if ctx is None:
        return compound, {}, {}, notes, None
    kind = _compound_kind(zone, compound)
    recipe = library_plan.building_by_kind(ctx.lib, kind, ctx.band) if kind else None
    if recipe is None or recipe.get("shape") not in RECIPE_SHAPES:
        return compound, {}, {}, notes, None
    by_name = {d.name: d for d in zone.buildings}
    wings = [e for e in recipe.get("wings") or [] if isinstance(e, dict)]
    entry_id = (recipe.get("entrance") or {}).get("wing")
    pool = list(compound.parts)
    gate_part = next((p for p in pool if p.gate), None)
    gate_design = by_name.get(gate_part.building) if gate_part is not None else None

    def kind_of(part):
        d = by_name.get(part.building)
        return d.kind if d is not None else ""

    def names_wing(part, entry):
        w = ctx.lib.wings.get(entry.get("wing")) or {}
        return kind_phrases_hit(kind_of(part), tuple(
            str(k).lower() for k in w.get("kinds") or []))

    # a plan of several buildings that names its hall as the gate means the
    # hall: where the recipe enters by a gatehouse, that wing is its own
    if gate_part is not None and len(pool) > 1:
        entry_wing = next((e for e in wings if e.get("wing") == entry_id), None)
        if entry_wing is not None and not names_wing(gate_part, entry_wing) \
                and any(names_wing(gate_part, e) for e in wings):
            gate_part = None

    assigns = []          # [(wing entry, P1 part or None)] in recipe order
    for e in [w for w in wings if w.get("wing") == entry_id] + \
             [w for w in wings if w.get("wing") != entry_id]:
        part = None
        if e.get("wing") == entry_id and gate_part is not None:
            part, gate_part = gate_part, None
            pool.remove(part)
        else:
            part = next((p for p in pool if names_wing(p, e)), None)
            if part is not None:
                pool.remove(part)
        assigns.append((e, part))
    for p in pool:
        notes.append((f"compound {compound.name}",
                      f"part {p.building} dropped: recipe {recipe['id']} has "
                      f"no wing for a {kind_of(p) or 'building'}"))
    names = []
    for (e, part) in assigns:
        if part is not None:
            names.append(part.building)
            continue
        base, k = str(e.get("wing") or "Wing"), 2
        name = base
        while name in names or name in by_name:
            name, k = f"{base} {k}", k + 1
        names.append(name)

    entry_e = assigns[0][0] if assigns and assigns[0][0].get("wing") == entry_id \
        else None
    shape = RECIPE_SHAPES[recipe["shape"]]
    sides = [e.get("side", "south") for e in wings]
    parts = []
    for (e, _part), name in zip(assigns, names):
        if shape == "enclosure" and e.get("slot"):
            slot_kind, fields = _parse_slot(e["slot"], f"recipe {recipe['id']}")
            parts.append(CompoundPart(building=name, at=e["slot"],
                                      gate=e is entry_e,
                                      slot_kind=slot_kind, **fields))
        elif shape == "enclosure":
            parts.append(CompoundPart(building=name,
                                      at=f"edge:{e.get('side', 'south')}:center",
                                      gate=e is entry_e,
                                      slot_kind="edge", side=e.get("side", "south"),
                                      offset="center"))
        elif shape == "row":
            parts.append(CompoundPart(building=name, at="row", gate=True,
                                      linked=True, slot_kind="row",
                                      index=len(parts)))
        else:
            if e is entry_e:
                parts.append(CompoundPart(building=name, at="spine:hub",
                                          gate=True, slot_kind="hub"))
            else:
                col = "left" if e.get("side") in ("north", "west") else "right"
                parts.append(CompoundPart(
                    building=name, at=f"spine:{col}", slot_kind="spine", side=col,
                    index=sum(1 for q in parts
                              if q.slot_kind == "spine" and q.side == col)))
    new = dataclasses.replace(
        compound, shape=shape, parts=parts,
        walls=("walkable" if recipe.get("walls") == "walkable" else "none")
        if shape == "enclosure" else compound.walls,
        courtyard=(recipe.get("yard") or compound.courtyard)
        if shape == "enclosure" else compound.courtyard,
        frontage=sides[0] if shape == "row" and sides else compound.frontage,
        axis=("ew" if set(sides) <= {"north", "south"} else "ns")
        if shape == "spine" else compound.axis,
        hub_pos="start" if shape == "spine" else compound.hub_pos)
    new.from_recipe = recipe["id"]   # the later passes leave it as it stands
    if shape == "spine" and new.spine_width:
        # report 015: the corridor's junction with each side part is the
        # middle of the part's entrance wall (see assembler.junction_entry)
        ctx.junction_entry.update(p.building for p in parts
                                  if p.slot_kind == "spine")

    cap = _wing_cap(ctx, zone, kind)
    designs, wingmap, sources = {}, {}, {}
    for (e, part), name in zip(assigns, names):
        w = ctx.lib.wings.get(e.get("wing"))
        if w is None:
            continue
        # a wing no P1 part claimed takes the gate's wealth and household,
        # never its room names: those belong to the gate's own wing, and a
        # same-family match would turn the stables' Tack room into the
        # gate's Pantry (names-regen, report 015 follow-up)
        own = by_name.get(part.building) if part is not None else None
        b = own if part is not None else gate_design
        designs[name] = library_plan.wing_design(ctx.lib, w, name, b, ctx.band,
                                                 _wing_own_cap(ctx, zone, w, cap),
                                                 kind, named_by=own)
        wingmap[name] = w
        sources[name] = by_name.get(part.building) if part is not None else None
    library_plan.split_wing_sleepers(ctx.lib, designs, wingmap, sources, notes,
                                     f"compound {compound.name}")
    _move_farm_residents(ctx.lib, designs, notes, f"compound {compound.name}")
    if isinstance(recipe.get("basement"), dict) and recipe["basement"].get("rooms"):
        # rl-25: the recipe's cellar on the wing its stair room sits in —
        # or back onto that wing's ground when the basements switch is off
        library_plan.attach_recipe_basement(ctx.lib, designs, recipe["basement"],
                                            ctx.plan_data.get("basements", True))
    new.recipe_data = {"wings": wingmap, "extra": designs, "recipe": recipe}
    # bl-03: a fitting built entry stamps the compound instead (chosen once,
    # here, so the footprint the zone packs and the layout agree)
    from . import stamp
    entry, pmap, why = stamp.choose(ctx, zone, new, designs, wingmap, recipe)
    new.recipe_data["built"] = (entry, pmap, why)
    return new, designs, wingmap, notes, recipe


def expand_recipe(zone, compound):
    """(compound, notes): the recipe's compound when the compound's kind
    matches a building recipe (rl-10), else the compound itself. The zone
    expands once, before it measures, positions and places, so every pass
    agrees on the one compound; the later expansions are no-ops."""
    compound, _extra, _wings, notes, _recipe = _recipe_compound(zone, compound)
    return compound, notes


def _family_or_courtyard(ctx, purpose):
    """The family a purpose furnishes from, or the courtyard family when the
    purpose names none or one the library has no room or recipe for."""
    fam = ctx.lib.family_of(purpose)
    if fam is None:
        return "courtyard"
    stored = [r for r in ctx.rooms
              if r.get("family") == fam and not r.get("retired")]
    composed = [r for r in ctx.groups["recipes"].values()
                if r.get("family") == fam and not r.get("retired")]
    return fam if stored or composed else "courtyard"


def outdoor_programme(ctx, recipe):
    """[{"name", "purpose", "family"}]: every outdoor item the recipe lists,
    in its order, whatever its ``between`` scope (report 015 cause 3: the
    open ground of a compound is shared by its wings, so "wings" and "all"
    items both stand in it). An item without a purpose is a courtyard; one
    without a name takes its purpose's."""
    out = []
    for o in (recipe or {}).get("outdoor") or []:
        if not isinstance(o, dict):
            continue
        purpose = o.get("purpose") if isinstance(o.get("purpose"), str) \
            else "courtyard"
        name = o.get("name") if isinstance(o.get("name"), str) and o.get("name") \
            else purpose.replace("_", " ").capitalize()
        out.append({"name": name, "purpose": purpose,
                    "family": _family_or_courtyard(ctx, purpose)})
    return out


def _court_family(ctx, recipe):
    """The family the recipe's first outdoor item furnishes the open ground
    with (the courtyard family when the recipe keeps quiet or names one the
    library has nothing for)."""
    items = outdoor_programme(ctx, recipe)
    return items[0]["family"] if items else "courtyard"


def build_tier(ctx, compound, designs):
    """The build's wealth tier: the gate wing's, the way the stamp chooses
    its entry (modest when it names none the library knows)."""
    gate = next((p for p in compound.parts if p.gate), None) \
        or next((p for p in compound.parts if p.slot_kind == "hub"), None) \
        or (compound.parts[0] if compound.parts else None)
    d = (designs or {}).get(gate.building) if gate is not None else None
    w = getattr(d, "wealth", None)
    return w if w in ctx.lib.tiers else "modest"


def part_plans(zone, compound, templates, extra=None):
    """{building: (design, inward side, {side: (w, h)})} — each part's design
    with the entrance side the compound gives it, plus its footprint under
    every entrance side it could end up with (a gate's flips outward), so
    the compound can size its bands for the widest case and place with the
    exact one. ``extra`` adds designs the zone's own buildings don't carry
    (a recipe's wings, rl-10) — and stands in front of the zone's own for a
    part a recipe claims: the wing's rooms size the part, the P1 building's
    name and wealth ride along inside the wing's design."""
    out = {}
    for part in compound.parts:
        design = (extra or {}).get(part.building) or _design_of(zone, part.building)
        if design is None:
            continue
        if compound.shape == "row":
            inward = compound.frontage      # every entrance faces the front
            sides = [inward]
        elif compound.shape in ("spine", "cluster"):
            inward = _spine_side(part, compound.axis)
            sides = [inward]
            outward = _spine_outward(part, compound.axis)
            for s in (outward if isinstance(outward, tuple) else (outward,)):
                if s != inward:
                    sides.append(s)
        else:
            inward = _inward_side(part)
            sides = [inward]
            if part.slot_kind in ("edge", "corner"):
                sides.append(_outward_side(part))
        fps = {}
        for s in dict.fromkeys(sides):
            fps[s] = building_footprint(
                dataclasses.replace(design, entrance_side=s), templates)
        out[part.building] = (design, inward, fps)
    return out


def _side_parts(compound):
    """({side: [CompoundPart in run order]}, {corner: CompoundPart}): corners
    first and last on their two sides, edge parts between them in
    start -> center -> end order."""
    corners = {p.corner: p for p in compound.parts if p.slot_kind == "corner"}
    sides = {}
    for side in SIDE_ORDER:
        edges = sorted((p for p in compound.parts
                        if p.slot_kind == "edge" and p.side == side),
                       key=lambda p: ({"start": 0, "center": 1, "end": 2}
                                      .get(p.offset, 1), p.building))
        first, last = SIDE_CORNERS[side]
        seq = ([corners[first]] if first in corners else []) + edges + \
              ([corners[last]] if last in corners else [])
        sides[side] = seq
    return sides, corners


def _host_of(part, compound):
    return next((p for p in compound.parts
                 if p.building == part.host and p.slot_kind != "attached"), None)


def _inside_rows(compound):
    """{row: [parts]}: the courtyard's inside parts in three rows (north,
    middle, south); a part attached to an inside part rides in its host's
    row. The middle row runs west-slotted, center, east-slotted."""
    rows = {"north": [], "middle": [], "south": []}
    order = {"west": 0, "": 1, "center": 1, "east": 2}

    def row_of(part):
        host = _host_of(part, compound) if part.slot_kind == "attached" else part
        if host is not None and host.slot_kind == "inside":
            return "north" if host.side == "north" else \
                   "south" if host.side == "south" else "middle"
        return None

    for p in compound.parts:
        r = row_of(p)
        if r is not None:
            rows[r].append(p)
    rows["middle"].sort(key=lambda p: order.get(
        p.side if p.slot_kind == "inside" else _host_of(p, compound).side, 1))
    return rows


def _fp(plans, part, side=None):
    """The part's (w, h) under its final entrance side (or a given one)."""
    design, inward, fps = plans[part.building]
    return fps[side or inward]


def _row_groups(row, plans):
    """A row as placement groups: a host and the parts attached to its east
    or west share one span; a part attached north or south rides above or
    below its host. Returns [{width, height, host, east: [], west: [],
    over: [], under: []}] in left-to-right order."""
    groups = []
    by_host = {}
    in_row = {p.building for p in row}
    for p in row:
        fp = _fp(plans, p)
        if p.slot_kind == "attached" and p.host in in_row:
            continue     # rides with its host (added once, below), never a group of its own
        g = {"width": fp[0], "height": fp[1], "part": p, "east": [], "west": [],
             "over": [], "under": []}
        groups.append(g)
        by_host[p.building] = g
    for p in row:
        if p.slot_kind != "attached" or p.host not in by_host:
            continue
        fp = _fp(plans, p)
        g = by_host[p.host]
        if p.side in ("east", "west"):
            g[p.side].append(p)
            g["width"] += fp[0]
            continue
        g["over" if p.side == "north" else "under"].append(p)
    # the height holds the host with its taller side wing (centred on it) and
    # the deepest part above and below it, as _place_rows stacks them
    for g in groups:
        host_h = _fp(plans, g["part"])[1]
        side_h = max([_fp(plans, q)[1] for q in g["east"] + g["west"]], default=0)
        g["height"] = max(host_h, side_h) + _stack_depth(plans, g["over"]) \
            + _stack_depth(plans, g["under"])
    return groups


def _stack_depth(plans, parts):
    """The depth the parts above (or below) a host take: the deepest one."""
    return max([_fp(plans, q)[1] for q in parts], default=0)


def _perimeter_attached(compound):
    """Parts attached to a perimeter part: they reach into the courtyard."""
    out = []
    for p in compound.parts:
        if p.slot_kind != "attached":
            continue
        host = _host_of(p, compound)
        if host is not None and host.slot_kind in ("corner", "edge"):
            out.append((p, host))
    return out


def _plan_geometry(zone, compound, templates, plans):
    """The enclosure's shape from its parts: the four side bands, the
    courtyard the inside parts need (with walking room round every one),
    and the outer size that follows from both."""
    sides, corners = _side_parts(compound)
    clear = COURTYARD_CLEAR[compound.courtyard]

    def widest_band(parts, axis):
        best = MIN_BAND
        for p in parts:
            for fp in plans[p.building][2].values():
                best = max(best, fp[axis])
        return best

    # wings that share their walls leave no band on a side without one
    host = _shared_host(compound)

    def band(parts, axis):
        return 0 if host is not None and not parts else widest_band(parts, axis)

    geo = {"west": band(sides["west"], 0), "east": band(sides["east"], 0),
           "north": band(sides["north"], 1), "south": band(sides["south"], 1),
           "clear": clear}

    # the courtyard: rows of inside parts (attached parts riding with their
    # host), clear ground round everything, wide enough for the edge parts
    # on each side and a wall run either side of them
    rows = _inside_rows(compound)
    need_w, row_heights = 0, []
    live_rows = [rows[r] for r in ("north", "middle", "south") if rows[r]]
    for row in live_rows:
        groups = _row_groups(row, plans)
        w = sum(g["width"] for g in groups) + (len(groups) - 1) * clear
        need_w = max(need_w, w + 2 * clear)
        row_heights.append(max(g["height"] for g in groups))
    need_h = sum(row_heights) + (len(live_rows) - 1) * clear + 2 * clear \
        if live_rows else 2 * clear
    # parts hanging off the perimeter reach into the courtyard: their side
    # needs its clear margin plus their depth
    for (p, host) in _perimeter_attached(compound):
        fp = _fp(plans, p)
        inward = OPPOSITE_SIDE[_outward_side(host)]
        if inward in ("north", "south"):
            need_h += fp[1] + 1
        else:
            need_w += fp[0] + 1
    # edge parts sit on their side with a wall run either side of each
    for side in ("north", "south"):
        edges = [p for p in sides[side] if p.slot_kind == "edge"]
        if edges:
            widest = sum(max(fp[0] for fp in plans[p.building][2].values())
                         for p in edges)
            need_w = max(need_w, widest + (len(edges) + 1) * MIN_WALL_RUN)
    for side in ("east", "west"):
        edges = [p for p in sides[side] if p.slot_kind == "edge"]
        if edges:
            widest = sum(max(fp[1] for fp in plans[p.building][2].values())
                         for p in edges)
            need_h = max(need_h, widest + (len(edges) + 1) * MIN_WALL_RUN)

    geo["court_w"] = max(need_w + 2, COURTYARD_FLOOR + 2 * clear)
    geo["court_h"] = max(need_h + 2, COURTYARD_FLOOR + 2 * clear)
    if host is not None:
        # the host fills its side and the others start at its outer wall
        deep = geo[host.side]
        tall = max([fp[1] for p in sides["east"] + sides["west"]
                    for fp in plans[p.building][2].values()], default=0)
        geo["court_w"] = max(max(fp[0] for fp in plans[host.building][2].values()),
                             COURTYARD_FLOOR + 2 * clear)
        geo["court_h"] = max(tall - deep + 1, COURTYARD_FLOOR + 2 * clear)
    geo["outer"] = (geo["west"] + geo["court_w"] + geo["east"],
                    geo["south"] + geo["court_h"] + geo["north"])
    return geo


def compound_footprint(zone, compound, templates):
    """The (w, h) block the compound occupies — one place so the zone packer
    and the layout agree, like building_footprint for a building. A compound
    whose kind matches a building recipe is measured as the recipe's
    (rl-10); the expansion is deterministic, so every caller agrees."""
    compound, extra, _wings, _notes, _recipe = _recipe_compound(zone, compound)
    entry = _built_entry(compound)
    if entry is not None:
        return tuple(entry["footprint"])
    plans = part_plans(zone, compound, templates, extra)
    if not plans:
        return (MIN_BAND * 3, MIN_BAND * 3)
    if compound.shape == "row":
        return _row_geometry(compound, plans)[0]
    if compound.shape in ("spine", "cluster"):
        return _spine_geometry(compound, plans)[0]
    return _plan_geometry(zone, compound, templates, plans)["outer"]


# ------------------------------------------------------------------ row

FRONT_DEPTH = {"street": 3, "walkway": 3, "parking": 5, "none": 0}
VEHICLE_WORDS = ("cart", "wagon", "car", "van", "truck", "vehicle",
                 "transport", "coach", "carriage", "dray", "pod")


def _vehicle_template(templates):
    """The catalogue's parked-vehicle piece, biggest first (a cart over a
    scooter), or None."""
    hits = [t for t in templates.values()
            if any(w in t.name.lower() or w in " ".join(t.tags).lower()
                   for w in VEHICLE_WORDS)]
    return max(hits, key=lambda t: (t.size[0] * t.size[1], t.name)) if hits else None


def _row_geometry(compound, plans):
    """The row's own frame: parts side by side along the axis the frontage
    faces, butted directly against a linked predecessor (the builder joins
    them with a door) and one cell clear of the rest (no door between
    strangers), the front strip in front of them. Returns ((w, h), placements,
    front rect or None)."""
    frontage = compound.frontage
    along_x = frontage in ("north", "south")
    parts = sorted((p for p in compound.parts if p.slot_kind == "row"),
                   key=lambda p: (p.index, p.building))
    fps, pos, cursor = {}, {}, 0
    for i, p in enumerate(parts):
        fp = plans[p.building][2][frontage]
        fps[p.building] = fp
        if i:
            cursor += 0 if parts[i].linked else 1
        pos[p.building] = (cursor, fp)
        cursor += fp[0] if along_x else fp[1]
    depth = max((fp[1] if along_x else fp[0]) for fp in fps.values()) if fps else MIN_BAND
    length = cursor
    front_d = FRONT_DEPTH[compound.front]
    if along_x:
        # the strip lies between the row and the frontage edge of the block
        front = Rect(0, 0 if frontage == "south" else depth,
                     max(1, length), front_d) if front_d else None
        block = (max(1, length), depth + front_d)
    else:
        front = Rect(0 if frontage == "west" else depth, 0,
                     front_d, max(1, length)) if front_d else None
        block = (depth + front_d, max(1, length))
    return block, (parts, fps, pos, depth, front), front


def _place_row(compound, rect, plans, geo):
    """The row's parts inside its block rect: same frame, shifted."""
    (parts, fps, pos, depth, front) = geo
    frontage = compound.frontage
    along_x = frontage in ("north", "south")
    front_d = FRONT_DEPTH[compound.front]
    out = {}
    for p in parts:
        (a, fp) = pos[p.building]
        if along_x:
            y = 0 if frontage == "north" else front_d
            out[p.building] = Rect(rect.x + a, rect.y + y, fp[0], fp[1])
        else:
            x = 0 if frontage == "east" else front_d
            out[p.building] = Rect(rect.x + x, rect.y + a, fp[0], fp[1])
    frect = front.shifted(rect.x, rect.y) if front is not None else None
    return out, frect


# ------------------------------------------------------------------ spine

def _spine_side(part, axis):
    """The side a spine part's entrance faces: into the spine."""
    if part.slot_kind == "hub":
        return {"ns": "south", "ew": "west"}[axis]
    if part.slot_kind == "spine_end":
        if axis == "ns":
            return "north" if part.side == "start" else "south"
        return "east" if part.side == "start" else "west"
    if axis == "ns":
        return "east" if part.side == "left" else "west"
    return "north" if part.side == "left" else "south"


def _spine_outward(part, axis):
    """The side a spine part's outside entrance faces (the gate into the
    block)."""
    if part.slot_kind == "hub":
        return {"ns": ("south", "north"), "ew": ("west", "east")}[axis]
    if part.slot_kind == "spine_end":
        return {"ns": ("south", "north"), "ew": ("west", "east")}[axis]
    if axis == "ns":
        return "west" if part.side == "left" else "east"
    return "south" if part.side == "left" else "north"


def _spine_geometry(compound, plans):
    """The spine's own frame: a walled corridor (the spine, spineWidth wide)
    with parts butted along it on the left and right, end parts capping it,
    and an optional hub part at its centre or one end. ``cluster`` is the
    width-0 special case: no corridor, the parts pack round the hub. All the
    geometry runs in a north-south frame and transposes for an east-west
    axis. Returns ((w, h), geo, [corridor rects])."""
    sw = compound.spine_width
    hub = next((p for p in compound.parts if p.slot_kind == "hub"), None)
    lefts = sorted((p for p in compound.parts
                    if p.slot_kind == "spine" and p.side == "left"),
                   key=lambda p: (p.index, p.building))
    rights = sorted((p for p in compound.parts
                     if p.slot_kind == "spine" and p.side == "right"),
                    key=lambda p: (p.index, p.building))
    cap_s = next((p for p in compound.parts
                  if p.slot_kind == "spine_end" and p.side == "start"), None)
    cap_n = next((p for p in compound.parts
                  if p.slot_kind == "spine_end" and p.side == "end"), None)

    def fp(part, side=None):
        """The part's size in this frame: (across, along). An east-west spine
        is laid out north-south and transposed, so a footprint turns with it;
        unturned, a live inn's wing landed on its neighbour and the corridor
        started inside the hub, cut off from it."""
        design, inward, fps = plans[part.building]
        w, h = fps[side or _spine_side(part, compound.axis)]
        return (h, w) if compound.axis == "ew" else (w, h)

    # every part's cross extent (its depth into its column) and along extent
    cross_of = {p.building: fp(p)[0] for p in lefts + rights}
    along_of = {p.building: fp(p)[1] for p in lefts + rights}
    ld = max([cross_of[p.building] for p in lefts] + [0])
    rd = max([cross_of[p.building] for p in rights] + [0])
    hub_w = hub_a = 0
    if hub is not None:
        hub_w, hub_a = fp(hub)[0], fp(hub)[1]
    cross = max(ld + sw + rd, 2 * max(ld, rd) + sw if hub else 0, hub_w + 2)
    scx = (cross - sw) // 2
    # along a corridor one clear cell keeps strangers apart, since the corridor
    # is the way in. A cluster has none: the doors between touching parts are
    # the only way past the hub, so its parts butt
    gap = 1 if sw else 0

    placements, corridors = {}, []

    def put(part, rect):
        placements[part.building] = rect

    # the start cap, then the spine's first row
    y = 0
    if cap_s is not None:
        f = fp(cap_s)
        put(cap_s, Rect(scx + sw // 2 - f[0] // 2, y, f[0], f[1]))
        y += f[1] + gap
    spine_y0 = y

    # where the hub sits on the along axis, from the columns' extent alone
    col_span = max(sum(along_of[p.building] + gap for p in lefts),
                   sum(along_of[p.building] + gap for p in rights))
    hub_rect = None
    if hub is not None:
        if compound.hub_pos == "start":
            hub_y = spine_y0
        elif compound.hub_pos == "end":
            hub_y = spine_y0 + col_span
        else:
            hub_y = spine_y0 + max(0, (col_span - hub_a) // 2)
        hub_x = scx + sw // 2 - hub_w // 2
        if not sw and not (lefts and rights):
            # one column: over it, not astride the line, or a narrow hub
            # shares too little wall for a door
            hub_x = scx - hub_w if lefts else scx
        hub_rect = Rect(hub_x, hub_y, hub_w, hub_a)
        put(hub, hub_rect)

    # the columns, stacked with one clear cell between parts (no doors
    # between strangers), skipping the hub's rows either side
    def column(parts_list, side):
        cy = spine_y0
        for p in parts_list:
            # skip past a hub at the start or the centre (the columns then
            # begin north of it); a hub at the end caps the far side, so the
            # columns stay south of it — hub_y = spine_y0 + col_span leaves
            # them exactly the span they need
            if hub_rect is not None and compound.hub_pos != "end" \
                    and cy < hub_rect.y1 + 1 + gap:
                cy = hub_rect.y1 + 1 + gap
            c = cross_of[p.building]
            a = along_of[p.building]
            put(p, Rect(scx - c if side == "left" else scx + sw, cy, c, a))
            cy += a + gap
        return cy

    col_end = max(column(lefts, "left"), column(rights, "right"))
    top = col_end - 1
    if hub_rect is not None:
        top = max(top, hub_rect.y1)
    run_top = top   # where the corridor ends: the end cap's near edge

    # the end cap above everything
    if cap_n is not None:
        f = fp(cap_n)
        put(cap_n, Rect(scx + sw // 2 - f[0] // 2, top + 1, f[0], f[1]))
        top = top + 1 + f[1] - 1

    # the spine run(s), split around a centre hub, never running through the
    # end cap (its own door faces the corridor's last cells)
    if sw > 0:
        runs = [(spine_y0, run_top)]
        if hub_rect is not None and compound.hub_pos == "center":
            runs = [(spine_y0, hub_rect.y - 1), (hub_rect.y1 + 1, run_top)]
        elif hub_rect is not None and compound.hub_pos == "start":
            runs = [(hub_rect.y1 + 1, run_top)]
        elif hub_rect is not None and compound.hub_pos == "end":
            runs = [(spine_y0, hub_rect.y - 1)]
        for (a0, a1) in runs:
            if a1 >= a0:
                corridors.append(Rect(scx, a0, sw, a1 - a0 + 1))

    rects = list(placements.values()) + corridors
    x0 = min(r.x for r in rects)
    y0 = min(r.y for r in rects)
    geo = {"placements": {n: r.shifted(-x0, -y0) for n, r in placements.items()},
           "corridors": [r.shifted(-x0, -y0) for r in corridors],
           "hub": hub, "order": lefts + rights + [cap_s, cap_n],
           "cross": cross}
    all_rects = list(geo["placements"].values()) + geo["corridors"]
    if compound.axis == "ew":
        geo["placements"] = {n: _transpose(r) for n, r in geo["placements"].items()}
        geo["corridors"] = [_transpose(r) for r in geo["corridors"]]
    # attached parts hang off their host's wall on a map side, so they go on
    # after the transpose; they are part of the frame, so the block (and the
    # compound region) holds them. A part may hang off another attached part
    attached = [p for p in compound.parts if p.slot_kind == "attached"]
    while attached:
        ready = [p for p in attached if p.host in geo["placements"]]
        if not ready:
            break
        for p in ready:
            geo["placements"][p.building] = _attached_rect(
                geo["placements"][p.host], p.side, _fp(plans, p))
            attached.remove(p)
    rects = list(geo["placements"].values()) + geo["corridors"]
    x0 = min(r.x for r in rects)
    y0 = min(r.y for r in rects)
    geo["placements"] = {n: r.shifted(-x0, -y0) for n, r in geo["placements"].items()}
    geo["corridors"] = [r.shifted(-x0, -y0) for r in geo["corridors"]]
    all_rects = list(geo["placements"].values()) + geo["corridors"]
    w = max(r.x1 for r in all_rects) + 1
    h = max(r.y1 for r in all_rects) + 1
    return (w, h), geo, geo["corridors"]


def _transpose(rect):
    """A rect in the mirrored frame: (x, y, w, h) -> (y, x, h, w)."""
    return Rect(rect.y, rect.x, rect.h, rect.w)


# ------------------------------------------------------------------ placing

def _final_side(part, gates):
    if part in gates:
        return _outward_side(part)
    return _inward_side(part)


def _place_perimeter(part, plans, geo, rect, side):
    """The part's rect with its final entrance orientation, flush with its
    slot. Bands were sized for the widest orientation, so a narrower part
    leaves a pocket of open ground inside the walls — harmless."""
    fp = plans[part.building][2][side]
    w, h = fp
    if part.slot_kind == "corner":
        west, north = CORNER_WEST_NORTH[part.corner]
        x = rect.x if west else rect.x1 - w + 1
        y = rect.y1 - h + 1 if north else rect.y
        return Rect(x, y, w, h)
    if part.side in ("north", "south"):
        span0, span1 = rect.x + geo["west"], rect.x1 - geo["east"]
        x = span0 if part.offset == "start" else \
            span1 - w + 1 if part.offset == "end" else (span0 + span1 - w + 1) // 2
        y = rect.y1 - h + 1 if part.side == "north" else rect.y
        return Rect(x, y, w, h)
    span0, span1 = rect.y + geo["south"], rect.y1 - geo["north"]
    y = span0 if part.offset == "start" else \
        span1 - h + 1 if part.offset == "end" else (span0 + span1 - h + 1) // 2
    x = rect.x1 - w + 1 if part.side == "east" else rect.x
    return Rect(x, y, w, h)


CORNER_WEST_NORTH = {"nw": (True, True), "ne": (False, True),
                     "sw": (True, False), "se": (False, False)}


def _place_rows(compound, plans, geo, court):
    """{building: Rect} for the inside parts and the parts attached to them:
    rows stacked north to middle to south, groups side by side with clear
    ground between, attached parts beside, above or below their host."""
    clear = geo["clear"]
    rows = _inside_rows(compound)
    live = [(name, rows[name]) for name in ("north", "middle", "south") if rows[name]]
    out = {}
    if not live:
        return out
    shapes = []
    for (_name, row) in live:
        groups = _row_groups(row, plans)
        w = sum(g["width"] for g in groups) + (len(groups) - 1) * clear
        h = max(g["height"] for g in groups)
        shapes.append((groups, w, h))
    total = sum(h for (_g, _w, h) in shapes) + (len(shapes) - 1) * clear
    # the north row sits the clear margin below the courtyard's top — the
    # courtyard is sized with walking room round every row, and the parts on
    # the north perimeter need open ground at their doors' approaches, which
    # the flush row would take (an inside part's wall would stand on it)
    y = court.y1 - clear - shapes[0][2] + 1
    for i, (groups, w, _h) in enumerate(shapes):
        x = court.x + max(0, (court.w - w) // 2)
        for g in groups:
            p = g["part"]
            fp = _fp(plans, p)
            west_total = sum(_fp(plans, q)[0] for q in g["west"])
            under = _stack_depth(plans, g["under"])
            # centred on its taller side wing (rounded up, so the wing never
            # reaches below the row); the parts above get the rest
            side_h = max([_fp(plans, q)[1] for q in g["east"] + g["west"]], default=0)
            gy = y + under + (max(fp[1], side_h) - fp[1] + 1) // 2
            out[p.building] = Rect(x + west_total, gy, fp[0], fp[1])
            wx = x + west_total
            for q in g["west"]:
                qfp = _fp(plans, q)
                wx -= qfp[0]
                out[q.building] = Rect(wx, gy + (fp[1] - qfp[1]) // 2, qfp[0], qfp[1])
            for q in g["east"]:
                qfp = _fp(plans, q)
                out[q.building] = Rect(out[p.building].x1 + 1,
                                       gy + (fp[1] - qfp[1]) // 2, qfp[0], qfp[1])
            for q in g["over"]:
                qfp = _fp(plans, q)
                out[q.building] = Rect(out[p.building].x + (fp[0] - qfp[0]) // 2,
                                       out[p.building].y1 + 1, qfp[0], qfp[1])
            for q in g["under"]:
                qfp = _fp(plans, q)
                out[q.building] = Rect(out[p.building].x + (fp[0] - qfp[0]) // 2,
                                       out[p.building].y - qfp[1], qfp[0], qfp[1])
            x += g["width"] + clear
        if i + 1 < len(shapes):
            y = y - clear - shapes[i + 1][2]
    # the wings one host carries on perpendicular sides can meet in the corner
    # beside it; what cannot be parted is left for _place_enclosure to name
    for (groups, _w, _h) in shapes:
        for g in groups:
            _part_wings(out, g, clear)
    return out


def _part_wings(out, g, clear):
    """Part the wings one host carries on perpendicular sides, in place in
    ``out`` ({building: Rect}): a side wing that meets a wing above or below
    the host is brought inside the host's own length when it fits there, else
    those wings slide along their row off the side wing's columns, never past
    the clear margin the courtyard keeps between groups. Returns the pairs of
    buildings that still share a cell, in the group's order — the host, then
    east, west, over, under; a group that cannot be parted is left exactly as
    it was placed, a half-parted host being worse than an honest failure."""
    names = [g["part"].building]
    names += [q.building for k in ("east", "west", "over", "under") for q in g[k]]
    names = [n for n in names if n in out]
    host = out.get(g["part"].building)
    if host is None:
        return []
    placed = {n: out[n] for n in names}      # what cannot be parted stays as placed
    for _pass in range(4):     # a slide made for one side wing may meet another's columns
        again = False
        for q in g["east"] + g["west"]:
            side = out.get(q.building)
            if side is None:
                continue
            over = [o for o in g["over"] if o.building in out
                    and out[o.building].intersects(side)]
            under = [u for u in g["under"] if u.building in out
                     and out[u.building].intersects(side)]
            if not over and not under:
                continue
            # the band the side wing fits into: the host's own top and bottom,
            # clear of the wings above and below it meets
            lo = max([host.y] + [out[u.building].y1 + 1 for u in under])
            hi = min([host.y1] + [out[o.building].y - 1 for o in over])
            if lo <= hi - side.h + 1:
                ny = min(max(side.y, lo), hi - side.h + 1)   # the least move into the band
                if ny != side.y:
                    out[q.building] = Rect(side.x, ny, side.w, side.h)
                    again = True
                continue
            for x in over + under:
                wing = out[x.building]
                if q in g["east"]:    # slid away from an east wing, one cell left of it
                    nx = min(wing.x, side.x - wing.w)
                    too_far = host.x - nx > clear
                else:                 # slid toward a west wing, one cell right of it
                    nx = max(wing.x, side.x1 + 1)
                    too_far = nx + wing.w - 1 - host.x1 > clear
                if too_far or nx == wing.x:
                    continue
                out[x.building] = Rect(nx, wing.y, wing.w, wing.h)
                again = True
        if not again:
            break
    if any(out[a].intersects(out[b])
           for i, a in enumerate(names) for b in names[i + 1:]):
        out.update(placed)      # as placed: a half-parted host is worse than none
    return [(a, b) for i, a in enumerate(names) for b in names[i + 1:]
            if out[a].intersects(out[b])]


def _wall_spans(compound, placed, geo, rect):
    """The perimeter gaps between consecutive perimeter parts as (side, lo,
    hi) spans. A corner with no part turns the corner: the horizontal run
    reaches to the block edge across the corner square, the vertical run
    starts three cells in, so the two join (one cell apart) without
    overlapping."""
    sides, corners = _side_parts(compound)
    spans = []
    for side in SIDE_ORDER:
        horizontal = side in ("south", "north")
        seq = [placed[p.building] for p in sides[side] if p.building in placed]
        pts = [(r.x, r.x1) if horizontal else (r.y, r.y1) for r in seq]
        first_c, last_c = SIDE_CORNERS[side]
        if horizontal:
            lo0 = rect.x if first_c not in corners else pts[0][1] + 1
            hi0 = rect.x1 if last_c not in corners else pts[-1][0] - 1
        else:
            # a missing corner: the horizontal side takes the corner's outer
            # WALL_WIDTH cells, so this side starts/ends that far in
            lo0 = rect.y + WALL_WIDTH if first_c not in corners else pts[0][1] + 1
            hi0 = rect.y1 - WALL_WIDTH if last_c not in corners else pts[-1][0] - 1
        if not pts:
            if lo0 <= hi0:
                spans.append((side, lo0, hi0))
            continue
        if lo0 < pts[0][0]:
            spans.append((side, lo0, pts[0][0] - 1))
        for (a0, a1), (b0, _b1) in zip(pts, pts[1:]):
            if a1 + 1 < b0:
                spans.append((side, a1 + 1, b0 - 1))
        if pts[-1][1] < hi0:
            spans.append((side, pts[-1][1] + 1, hi0))
    return spans


def _span_rect(side, lo, hi, rect):
    """The corridor rect for one span: WALL_WIDTH thick on the perimeter line."""
    if side == "south":
        return Rect(lo, rect.y, hi - lo + 1, WALL_WIDTH)
    if side == "north":
        return Rect(lo, rect.y1 - WALL_WIDTH + 1, hi - lo + 1, WALL_WIDTH)
    if side == "west":
        return Rect(rect.x, lo, WALL_WIDTH, hi - lo + 1)
    return Rect(rect.x1 - WALL_WIDTH + 1, lo, WALL_WIDTH, hi - lo + 1)


def _lean_on(host, placed, compound, front_door):
    """Stand the east and west wings against the host's ends, in place in
    ``placed``: from the host's outer wall inward, each slid along it until
    its own front door (``front_door(part, rect)``, as the build will make
    it) either is the door the two will share or clears the host altogether."""
    hr = placed[host.building]
    for p in compound.parts:
        if p.slot_kind != "edge" or p.side not in ("east", "west"):
            continue
        r = placed[p.building]
        x = hr.x1 + 1 if p.side == "east" else hr.x - r.w
        step = 1 if host.side == "south" else -1
        at = hr.y if host.side == "south" else hr.y1 - r.h + 1
        placed[p.building] = Rect(x, at, r.w, r.h)
        for k in range(hr.h - MIN_WALL_RUN):
            q = Rect(x, at + step * k, r.w, r.h)
            door = front_door(p, q)
            if door is not None and (not hr.y <= door[1] <= hr.y1
                                     or tuple(door) in shared_wall_cells(q, hr)):
                placed[p.building] = q
                break


def _passage_word(rdata):
    """What a recipe calls the passages that join its wings."""
    return ((rdata or {}).get("recipe") or {}).get("passage") or "Wall"


def _yard_doors(out, placed):
    """A door from each of a recipe's passages onto the yard, in the middle
    of its inward wall or as near it as open ground lies: a wing's own
    partition may stand where the passage meets it, and the passage must
    still lead somewhere."""
    court = out.courtyard
    solid = set()
    for r in list(placed.values()) + [c.rect for c in out.corridors]:
        solid |= r.cells()
    for c in out.corridors:
        r = c.rect
        cells = []
        for x in range(r.x + 1, r.x1):
            cells += [((x, r.y), (x, r.y - 1)), ((x, r.y1), (x, r.y1 + 1))]
        for y in range(r.y + 1, r.y1):
            cells += [((r.x, y), (r.x - 1, y)), ((r.x1, y), (r.x1 + 1, y))]
        # the yard side only: ground inside the block and off every wall
        inward = [(cell, n) for (cell, n) in cells
                  if out.rect.contains_cell(n) and n not in solid]
        if inward:
            cx, cy = r.center()
            gx, gy = court.center()
            c.doors.add(min(inward, key=lambda q: (
                abs(q[0][0] - cx) + abs(q[0][1] - cy),
                abs(q[1][0] - gx) + abs(q[1][1] - gy), q[0]))[0])


def _pick_gates(compound, plans, geo, rect, mouths):
    """The marked gate parts, else the edge part nearest a road mouth, else
    the first edge part, else the first corner part."""
    gates = [p for p in compound.parts if p.gate]
    if gates:
        return gates
    edges = [p for p in compound.parts if p.slot_kind == "edge"]
    if edges and mouths:
        best = None
        for p in edges:
            for (mside, (mx, my)) in mouths:
                if mside != _outward_side(p):
                    continue
                fp = plans[p.building][2][_final_side(p, ())]
                cx, cy = _perimeter_center(p, fp, geo, rect)
                d = abs(cx - mx) + abs(cy - my)
                if best is None or d < best[0]:
                    best = (d, p)
        if best is not None:
            return [best[1]]
    if edges:
        return [edges[0]]
    corners = [p for p in compound.parts if p.slot_kind == "corner"]
    return [corners[0]] if corners else []


def _perimeter_center(part, fp, geo, rect):
    w, h = fp
    if part.slot_kind == "corner":
        west, north = CORNER_WEST_NORTH[part.corner]
        x = rect.x + w / 2.0 if west else rect.x1 - w / 2.0
        y = rect.y1 - h / 2.0 if north else rect.y + h / 2.0
        return (x, y)
    return rect.center()


def place_compound(zone, compound, rect, templates, rng, furnish, mouths=None):
    """Lay the compound out inside `rect` (its block). Returns a CompoundOut
    whose parts are BuildingOuts the caller appends to the zone's buildings;
    ``furnish(b)`` furnishes one part's rooms (the zone's own _furnish).
    ``mouths`` are the zone's road mouths as (side, (cx, cy)) clusters, used
    to pick the default gate."""
    from .layout_zone import BuildingOut

    compound, extra, wings, notes, recipe = _recipe_compound(zone, compound)
    out = CompoundOut(compound, rect)
    out.failures.extend(notes)
    rdata = None
    if recipe is not None:
        from . import assembler
        ctx = assembler.active()
        rdata = {"wings": wings, "extra": extra, "recipe": recipe,
                 "family": _court_family(ctx, recipe)}
        out.court_family = rdata["family"]
        out.programme = outdoor_programme(ctx, recipe)
        out.tier = build_tier(ctx, compound, extra)
    entry = _built_entry(compound)
    if entry is not None:
        return _place_built(zone, compound, rect, templates, furnish, out,
                            rdata, entry, compound.recipe_data["built"][1])
    plans = part_plans(zone, compound, templates, extra)
    if not plans:
        out.failures.append((f"compound {compound.name}", "no part buildings"))
        return out
    if compound.shape == "row":
        return _place_row_compound(zone, compound, rect, templates, rng,
                                   furnish, mouths, out, plans, rdata)
    if compound.shape in ("spine", "cluster"):
        return _place_spine_compound(zone, compound, rect, templates, rng,
                                     furnish, mouths, out, plans, rdata)
    return _place_enclosure(zone, compound, rect, templates, rng,
                            furnish, mouths, out, plans, rdata)


def _built_entry(compound):
    """The built entry chosen for an expanded recipe compound, or None."""
    rd = getattr(compound, "recipe_data", None) or {}
    built = rd.get("built")
    return built[0] if built else None


def _stamp_side(compound, part, gate):
    """The side a stamped part's entrance faces: the side the live layout
    turns it to (the gate outward, a perimeter part into the courtyard, a
    spine part into the spine, an attached wing away from its host)."""
    if compound.shape == "enclosure":
        return _final_side(part, [gate])
    if part is gate:
        outward = _spine_outward(part, compound.axis)
        if isinstance(outward, tuple):
            outward = outward[{"start": 0, "center": 0, "end": 1}.get(
                compound.hub_pos, 0) if part.slot_kind == "hub" else 0]
        return outward
    if part.slot_kind in ("spine", "spine_end", "hub"):
        return _spine_side(part, compound.axis)
    return part.side or "south"


def _place_built(zone, compound, rect, templates, furnish, out, rdata, entry,
                 pmap):
    """bl-03: the compound stamped from its built entry — every part where
    the entry has it, rooms, doors and stairs as frozen, pieces resolved for
    this world — then the same door bookkeeping the live layout does (the
    auto-connect cells between touching parts and corridors, the gate's
    courtyard door) and the entry's courtyard room."""
    from .layout_zone import BuildingOut
    from . import assembler, fixed_rooms, stamp
    ctx = assembler.active()
    by_id = {r["id"]: r for r in fixed_rooms.active(ctx.rooms)}
    O = (rect.x, rect.y)
    extra = rdata["extra"]
    wings = rdata["wings"]
    gate = stamp.gate_part(entry, pmap, compound)
    out.gates = [gate]
    out.gate_side = _stamp_side(compound, gate, gate)
    materials = [d.wall for d in extra.values()]
    out.wall_material = max(set(materials), key=materials.count) \
        if materials else "stone"
    for i, c in enumerate(entry.get("corridors") or []):
        x, y, w, h = c["rect"]
        word = _passage_word(rdata) if compound.shape == "enclosure" else "Spine"
        co = CorridorOut(f"{compound.name} {word}" + (f" {i + 1}" if i else ""),
                         Rect(O[0] + x, O[1] + y, w, h), c.get("wall") or out.wall_material)
        co.doors = {(O[0] + d[0], O[1] + d[1]) for d in c.get("doors") or []}
        out.corridors.append(co)
    if compound.shape == "enclosure":
        # the open ground as the live enclosure measures it (its bands are
        # the parts' widest turns, not the rects they stand in), when that
        # geometry gives the entry's own footprint; else read off the wings
        out.courtyard = stamp.courtyard_rect(entry, O)
        # measuring assembles the parts live; a stamped building's story is
        # the entry's, so whatever that measuring noted is not kept
        saved = (dict(ctx.fallbacks), dict(ctx.spot_built),
                 dict(ctx.storey_notes))
        try:
            plans = part_plans(zone, compound, templates, extra)
        finally:
            ctx.fallbacks, ctx.spot_built, ctx.storey_notes = saved
        if plans and all(p.building in plans for p in compound.parts):
            geo = _plan_geometry(zone, compound, templates, plans)
            if tuple(geo["outer"]) == tuple(entry["footprint"]):
                out.courtyard = Rect(O[0] + geo["west"], O[1] + geo["south"],
                                     geo["court_w"], geo["court_h"])
    epart = entry["entrance"]["part"]
    for part in compound.parts:
        ew = pmap[part.building]
        side = _stamp_side(compound, part, gate)
        design = extra[part.building]
        is_gate = ew["part"] == epart
        bl = stamp.wing_layout(ctx, design, ew, O, side,
                               entrance=entry["entrance"] if is_gate else None,
                               by_id=by_id, wing=wings.get(part.building),
                               templates=templates)
        b = BuildingOut(None, bl.rect, None)
        b.layout = bl
        b.lot = bl.rect
        b.compound = compound.name
        if entry.get("basement") and ew["part"] == stamp.cellar_part(entry):
            bl.stamped_cellar = stamp.cellar(ctx, bl.design, entry["basement"], O,
                                             by_id, bl.stamp_names)
        if compound.shape == "enclosure" and part is gate:
            _add_courtyard_door(b, OPPOSITE_SIDE[side], templates)
        out.parts.append(b)
    rects = [(b.layout, b.layout.rect) for b in out.parts]
    for i, (bl_a, ra) in enumerate(rects):
        for (bl_b, rb) in rects[i + 1:]:
            for cell in shared_wall_cells(ra, rb):
                if ra.contains_cell(cell):
                    _door_into_room(bl_a, cell)
                if rb.contains_cell(cell):
                    _door_into_room(bl_b, cell)
        for corridor in out.corridors:
            for cell in shared_wall_cells(ra, corridor.rect):
                if ra.contains_cell(cell):
                    _door_into_room(bl_a, cell)
    for b in out.parts:
        furnish(b)
    # every outdoor room the entry froze, each under its own name, purpose
    # and the build's tier (an older entry's unnamed items take the recipe's)
    out.courts = stamp.outdoor(entry, O, by_id, out.programme, out.tier)
    if compound.shape == "enclosure" and out.programme:
        court_cells = set()
        for c in out.courts:
            court_cells |= Rect(c["at"][0], c["at"][1], c["room"]["size"][0],
                                c["room"]["size"][1]).cells()
        out.paths = wing_routes(out, avoid=court_cells)
    ctx.stamped[compound.name] = entry["id"]
    return out


def _ring_pin(r, side):
    """(side, offset): r's `side` wall's middle cell as a wing pin — the cell
    `_add_courtyard_door` would open — or None when that cell is a corner
    (no door opens in a corner)."""
    from .layout_building import _entrance_cell
    return _ring_pin_of_cell(r, _entrance_cell(r, side))


def _ring_pin_of_cell(r, cell):
    """The (side, offset) pin a cell on r's ring is — the 0-based count from
    the first non-corner cell of its side — or None on a corner or off the
    ring (wing mode refuses a corner pin, so one is never asked for)."""
    x, y = cell
    if y == r.y1 and r.x < x < r.x1:
        return ("north", x - r.x - 1)
    if y == r.y and r.x < x < r.x1:
        return ("south", x - r.x - 1)
    if x == r.x1 and r.y < y < r.y1:
        return ("east", y - r.y - 1)
    if x == r.x and r.y < y < r.y1:
        return ("west", y - r.y - 1)
    return None


def _wing_door_pins(rects, corridors):
    """{name: [(side, offset)]}: for every placed rect, a wing pin per ring
    cell another part or corridor meets it on — the cells the builder's
    auto-connect opens between touching ground, so the wing opens them itself
    and its furniture keeps them clear by construction."""
    out = {}
    for name, r in rects.items():
        doors = []
        neighbours = [ro for other, ro in rects.items() if other != name]
        neighbours += [c.rect for c in corridors]
        for ro in neighbours:
            for cell in shared_wall_cells(r, ro):
                if not r.contains_cell(cell):
                    continue
                pin = _ring_pin_of_cell(r, cell)
                if pin is not None and pin not in doors:
                    doors.append(pin)
        out[name] = doors
    return out


def _wing_or_plain(ctx, wing_design, r, doors, rng, templates):
    """One recipe wing's BuildingLayout: assembled in wing mode against the
    rect the compound placed it in — which it must fill exactly — with its
    doors pinned to the cells the compound will meet it on. A wing that
    cannot do that falls back to the plain build of its own design (the
    plain footprint is what sized the rect, so it fits by construction),
    the reason recorded the way the assembler ever records one. The layout
    comes out marked ``wing_mode`` — True when the wing build filled its
    rect, False when it fell back — so a report can say which happened
    (read it elsewhere with ``getattr(bl, "wing_mode", None)``: a part that
    never went through here has no mark)."""
    from . import assembler
    bl = assembler.wing_build(wing_design, (r.x, r.y), (r.w, r.h),
                              None, doors, templates)
    if bl is not None and bl.rect == r:
        bl.wing_mode = True
        return bl
    if bl is not None:
        ctx.fallbacks.setdefault(wing_design.name,
                                 f"the wing fills {bl.rect.w}x{bl.rect.h} of "
                                 f"the {r.w}x{r.h} it was placed in")
    bl = layout_building(wing_design, (r.x, r.y), rng, templates)
    if getattr(bl, "assembled", False):
        # the plain assembly took the wing's place (the rect is its own
        # footprint): the wing ask's fallback note is stale, not the part's
        # story — the part stands assembled
        ctx.fallbacks.pop(wing_design.name, None)
    if bl is not None:
        bl.wing_mode = False
        if getattr(bl, "assembled", False):
            _clear_doorways(bl, doors, templates)
    return bl


def _clear_doorways(bl, pins, templates):
    """Shift the furniture an assembled fallback stands in front of the doors
    the compound will open (``pins``, (side, offset) on the building's ring):
    its rooms are furnished before those doors are known. A piece moves to
    the nearest spot of its room, along the wall it stood on where it can,
    that leaves every door and every other piece as reachable as it was. One
    with no such spot is left out, a bed excepted: that one stays, for the
    checks to report."""
    ring = bl.rect
    for side, k in pins:
        cell = {"south": (ring.x + 1 + k, ring.y), "north": (ring.x + 1 + k, ring.y1),
                "west": (ring.x, ring.y + 1 + k), "east": (ring.x1, ring.y + 1 + k)}[side]
        room = _door_room(bl, cell)
        if room is None or room.furniture is None:
            continue
        inner = door_inner_cell(ring, cell)
        doors = [door_inner_cell(room.rect, d) for d in sorted(room.doors)] + [inner]
        stair = getattr(bl, "stair_cell", None)
        while not _move_off(room, inner, doors, stair, templates):
            if _leave_out(bl, room, inner, templates) is None:
                break
        else:
            room.furniture.reserved = set(room.furniture.reserved) | {inner}


def _record_move(room, size, old, new):
    """The room's own record with the piece at ``old`` standing at ``new``
    (None: gone), so a building frozen from this layout keeps the doorway
    clear when it is stamped. The record is the library's: a copy changes."""
    if room.record is None:
        return
    ox, oy = room.rect.x + 1, room.rect.y + 1
    at = [old[0] - ox, old[1] - oy]
    pieces = [dict(q) for q in room.record.get("pieces") or []]
    piece = next((q for q in pieces if list(q.get("at") or [0, 0]) == at), None)
    if piece is None:
        return
    record = dict(room.record)
    if new is None:
        pieces.remove(piece)
    else:
        piece["at"] = [new[0] - ox, new[1] - oy]
        # no door opens onto the piece where it stands now
        w, h = room.rect.w - 2, room.rect.h - 2
        inside = {"south": lambda k: (k, 0), "north": lambda k: (k, h - 1),
                  "west": lambda k: (0, k), "east": lambda k: (w - 1, k)}
        full = _footprint(tuple(piece["at"]), size)
        record["doors"] = {side: [k for k in ks if inside[side](k) not in full]
                           for side, ks in (record.get("doors") or {}).items()}
    record["pieces"] = pieces
    room.record = record


def _leave_out(bl, room, inner, templates):
    """Take the solid piece on ``inner`` out of the room and the building's
    furniture lines: its name, or None for a bed."""
    lay = room.furniture
    name, pos = next((n, p) for (n, p) in lay.placements
                     if templates[n].walkability <= 0
                     and inner in _footprint(p, lay.size_of(n, p, templates)))
    if templates[name].for_sleep:
        return None
    _record_move(room, None, pos, None)
    lay.placements = [q for q in lay.placements if q != (name, pos)]
    lay.turns.pop((name, pos), None)
    line = next((f for f in bl.furniture
                 if f.template == name and f.room == room.base_name), None)
    if line is not None:
        bl.furniture = [f for f in bl.furniture if f is not line]
        bl.design = dataclasses.replace(
            bl.design, furniture=[f for f in bl.design.furniture if f is not line])
    return name


def _move_off(room, inner, doors, stair, templates):
    """Move the solid piece on ``inner`` elsewhere in ``room``: True when
    the cell is clear afterwards. ``doors``: the cells inside every door."""
    lay = room.furniture
    floor = set(room.rect.interior().cells())

    def cells(name, pos):
        return _footprint(pos, lay.size_of(name, pos, templates))

    solid = [(n, p) for (n, p) in lay.placements if templates[n].walkability <= 0]
    piece = next(((n, p) for (n, p) in solid if inner in cells(n, p)), None)
    if piece is None:
        return True
    name, pos = piece
    others = [cells(n, p) for (n, p) in solid if (n, p) != piece]
    taken = set().union(*others)
    # a pallet or a rug is walked over, but nothing is put down on it
    full = taken.union(*(cells(n, p) for (n, p) in lay.placements if (n, p) != piece))
    keep = set(doors) | ({stair} if stair in floor else set())

    def beside(piece_cells, ground):
        return any((x + dx, y + dy) in ground for (x, y) in piece_cells
                   for (dx, dy) in SIDE_DX_DY.values())

    def walk(blocked):
        seen, todo = {inner}, [inner]
        while todo:
            x, y = todo.pop()
            for dx, dy in SIDE_DX_DY.values():
                c = (x + dx, y + dy)
                if c in floor and c not in blocked and c not in seen:
                    seen.add(c)
                    todo.append(c)
        return seen

    old = cells(name, pos)
    before = walk(taken)
    reached = [o for o in others if beside(o, before)]

    def walls(cs):
        return {s for s, (dx, dy) in SIDE_DX_DY.items()
                if any((x + dx, y + dy) not in floor for (x, y) in cs)}

    best = None
    for at in sorted(floor):
        new = {(x + at[0] - pos[0], y + at[1] - pos[1]) for (x, y) in old}
        if not new <= floor or new & full or new & keep:
            continue
        ground = walk(taken | new)
        if not keep <= ground or not beside(new, ground) \
                or not all(beside(o, ground) for o in reached):
            continue
        rank = (not walls(old) & walls(new), not walls(new),
                abs(at[0] - pos[0]) + abs(at[1] - pos[1]), at)
        if best is None or rank < best:
            best = rank
    if best is None:
        return False
    at = best[-1]
    _record_move(room, lay.size_of(name, pos, templates), pos, at)
    lay.placements = [(n, at) if (n, p) == piece else (n, p) for (n, p) in lay.placements]
    if piece in lay.turns:
        lay.turns[(name, at)] = lay.turns.pop(piece)
    _turn_to_wall(lay, name, at, room.rect.interior(), templates)
    return True


def _turn_to_wall(lay, name, at, inner, templates):
    """Turn a piece that was moved to another wall to back that one, on the
    same cells."""
    from .layout_room import TURN_SIDES, back_of, turned
    if back_of(templates[name]) is None:
        return
    size = templates[name].size
    now = lay.rot(name, at)
    w, h = turned(size, now)
    on = {"north": at[1] + h - 1 == inner.y1, "south": at[1] == inner.y,
          "east": at[0] + w - 1 == inner.x1, "west": at[0] == inner.x}
    if on[TURN_SIDES[now]]:
        return
    for rot, side in enumerate(TURN_SIDES):
        if on[side] and turned(size, rot) == (w, h):
            lay.turns.pop((name, at), None)
            if rot:
                lay.turns[(name, at)] = rot
            return


def _ring_cell(rect, cell):
    """Whether ``cell`` lies on ``rect``'s ring but is not one of its corners."""
    x, y = cell
    return rect.contains_cell(cell) and \
        (x in (rect.x, rect.x1) or y in (rect.y, rect.y1)) and not \
        (x in (rect.x, rect.x1) and y in (rect.y, rect.y1))


def _corridor_opens(layout, corridors):
    """The cells a part's front door asks of the corridors it touches: the cell
    facing ``layout.entrance_door``, one step outward across the wall — only
    where a corridor's ring holds that cell as a non-corner cell, and only
    where the builder would not open it itself (the middle cell of a shared
    wall, which ``shared_wall_cells`` names)."""
    door = getattr(layout, "entrance_door", None)
    if door is None:
        return set()
    x, y = door
    r = layout.rect
    if y == r.y and x not in (r.x, r.x1):
        facing = (x, y - 1)
    elif y == r.y1 and x not in (r.x, r.x1):
        facing = (x, y + 1)
    elif x == r.x and y not in (r.y, r.y1):
        facing = (x - 1, y)
    elif x == r.x1 and y not in (r.y, r.y1):
        facing = (x + 1, y)
    else:
        return set()
    cells = set()
    for crect in corridors:
        if _ring_cell(crect, facing) and facing not in shared_wall_cells(r, crect):
            cells.add(facing)
    return cells


def _part_layout(zone, part, r, sides, templates, wings, extra, pins, rng):
    """One part's BuildingLayout on the rect the compound placed it in — built
    the way _build_parts builds it: in wing mode for a recipe's wing, with the
    doors pinned where the compound will meet it, else the plain build."""
    from . import assembler
    design = extra.get(part.building) or _design_of(zone, part.building)
    side = sides.get(part.building, design.entrance_side)
    d = dataclasses.replace(design, entrance_side=side)
    if part.building in wings:
        return _wing_or_plain(assembler.active(), d, r, pins.get(part.building) or [],
                              rng, templates)
    return layout_building(d, (r.x, r.y), rng, templates)


def _lay_parts(zone, compound, placed, sides, templates, corridors, rng,
               rdata=None, doors_extra=None, failures=None):
    """[(part, BuildingOut)]: every placed part laid out on its rect, in the
    compound's part order and from ``rng`` — the order and the draws the build
    makes — with the auto-connect door cells between touching parts and
    corridors recorded on the rooms behind them. Nothing is furnished yet.
    A part whose layout rect moved under re-resolution is re-placed in
    ``placed``; ``failures``, when given, collects what went wrong."""
    from .layout_zone import BuildingOut

    wings = (rdata or {}).get("wings") or {}
    extra = (rdata or {}).get("extra") or {}
    pins = _wing_door_pins(placed, corridors) if wings else {}
    laid = []
    for part in compound.parts:
        r = placed.get(part.building)
        if r is None:
            if failures is not None:
                failures.append((f"compound {compound.name} part {part.building}",
                                 "no slot placed it"))
            continue
        b = BuildingOut(None, r, None)
        b.layout = _part_layout(zone, part, r, sides, templates, wings, extra,
                                pins, rng)
        b.lot = r
        b.compound = getattr(compound, "name", None)
        if b.layout.rect != r:
            if failures is not None:
                failures.append((f"compound {compound.name} part {part.building}",
                                 "its layout rect moved under re-resolution"))
            placed[part.building] = r = b.layout.rect
        for cell in (doors_extra or {}).get(part.building, []):
            _door_into_room(b.layout, cell)
        laid.append((part, b))
    rects = [(b.layout, b.layout.rect) for (_p, b) in laid]
    for i, (bl_a, ra) in enumerate(rects):
        for (bl_b, rb) in rects[i + 1:]:
            for cell in shared_wall_cells(ra, rb):
                if ra.contains_cell(cell):
                    _door_into_room(bl_a, cell)
                if rb.contains_cell(cell):
                    _door_into_room(bl_b, cell)
        for corridor in corridors:
            for cell in shared_wall_cells(ra, corridor.rect):
                if ra.contains_cell(cell):
                    _door_into_room(bl_a, cell)
    return laid


def _build_parts(zone, compound, out, placed, sides, plans, templates, rng,
                 furnish, doors_extra=None, rdata=None):
    """Every part's BuildingOut under its final orientation, furnished, with
    the auto-connect door cells the builder will open between touching
    parts and corridors recorded on the rooms behind them. A recipe's wings
    (rl-10) build in wing mode against the rects they landed in, one door
    pinned per cell the compound will meet them on."""
    for (_part, b) in _lay_parts(zone, compound, placed, sides, templates,
                                 out.corridors, rng, rdata, doors_extra,
                                 out.failures):
        out.parts.append(b)
    # a part whose own front door faces a corridor's wall asks the corridor
    # to open opposite it; a part whose door already is the middle cell of
    # the wall they share gains nothing (the builder opens that itself)
    for b in out.parts:
        for cell in _corridor_opens(b.layout, [c.rect for c in out.corridors]):
            for corridor in out.corridors:
                if _ring_cell(corridor.rect, cell):
                    corridor.doors.add(cell)
    for b in out.parts:
        furnish(b)


def _place_row_compound(zone, compound, rect, templates, rng, furnish,
                        mouths, out, plans, rdata=None):
    """A row: parts side by side facing the frontage, a street, walkway or
    parking strip in front. Every part's entrance opens onto the strip, so
    every part is its own gate; linked neighbours butt (and join by a door),
    the rest keep one clear cell (no door between strangers)."""
    _block, geo, front = _row_geometry(compound, plans)
    placed, frect = _place_row(compound, rect, plans, geo)
    sides = {p.building: compound.frontage
             for p in compound.parts if p.slot_kind == "row"}
    for p in compound.parts:   # an attached part keeps its own side
        if p.slot_kind == "attached":
            host_r = placed.get(p.host)
            if host_r is not None:
                fp = _fp(plans, p)
                placed[p.building] = _attached_rect(host_r, p.side, fp)
                sides[p.building] = p.side
    materials = [d.wall for d in zone.buildings if d.name in plans]
    out.wall_material = max(set(materials), key=materials.count) if materials else "stone"
    if frect is not None:
        out.front_rect, out.front_kind = frect, compound.front
        if compound.front == "parking":
            veh = _vehicle_template(templates)
            slots = []
            if veh is not None:
                vw, vh = veh.size
                along_x = frect.w >= frect.h
                n = max(0, ((frect.w if along_x else frect.h) - 2) // (vw + 1))
                for i in range(n):
                    if along_x:
                        pos = (frect.x + 1 + i * (vw + 1),
                               frect.y + max(0, (frect.h - vh) // 2))
                    else:
                        pos = (frect.x + max(0, (frect.w - vw) // 2),
                               frect.y + 1 + i * (vh + 1))
                    if pos[0] + vw <= frect.x1 and pos[1] + vh <= frect.y1:
                        slots.append((veh.name, pos))
            out.parking = (f"{compound.name} Parking", frect, slots)
    out.gates = [p for p in compound.parts if p.slot_kind == "row"]
    out.gate_side = compound.frontage
    _build_parts(zone, compound, out, placed, sides, plans, templates, rng,
                 furnish, rdata=rdata)
    return out


def _attached_rect(host_r, side, fp):
    """A part attached to its host's side, sharing that wall."""
    if side == "east":
        return Rect(host_r.x1 + 1, host_r.y + (host_r.h - fp[1]) // 2, fp[0], fp[1])
    if side == "west":
        return Rect(host_r.x - fp[0], host_r.y + (host_r.h - fp[1]) // 2, fp[0], fp[1])
    if side == "north":
        return Rect(host_r.x + (host_r.w - fp[0]) // 2, host_r.y1 + 1, fp[0], fp[1])
    return Rect(host_r.x + (host_r.w - fp[0]) // 2, host_r.y - fp[1], fp[0], fp[1])


def _place_spine_compound(zone, compound, rect, templates, rng, furnish,
                          mouths, out, plans, rdata=None):
    """A spine: a walled corridor with parts butted along it (each touching
    it, so the builder's auto-connect gives every one a door onto it), end
    parts capping it and an optional hub at its centre or an end. The hub —
    or the first part — faces outward and is the block's gate."""
    _block, geo, _corr = _spine_geometry(compound, plans)
    placed = {n: r.shifted(rect.x, rect.y)
              for n, r in geo["placements"].items()}
    sides = {p.building: _spine_side(p, compound.axis)
             for p in compound.parts
             if p.slot_kind in ("spine", "spine_end", "hub")}
    materials = [d.wall for d in zone.buildings if d.name in plans]
    out.wall_material = max(set(materials), key=materials.count) if materials else "stone"
    for i, r in enumerate(geo["corridors"]):
        out.corridors.append(CorridorOut(f"{compound.name} Spine"
                                         + (f" {i + 1}" if i else ""),
                                         r.shifted(rect.x, rect.y),
                                         out.wall_material))
    for p in compound.parts:   # wings branch off any part (placed by the geometry)
        if p.slot_kind == "attached" and p.building in placed:
            sides[p.building] = p.side
    # the gate: the hub when there is one (facing away from the spine at its
    # end, or south/west from the centre), else the first part
    hub = geo["hub"]
    gate = hub or next((p for p in geo["order"] if p is not None), None)
    if gate is not None:
        outward = _spine_outward(gate, compound.axis)
        if isinstance(outward, tuple):
            pick = {"start": 0, "center": 0, "end": 1}[compound.hub_pos] \
                if gate is hub else 0
            outward = outward[pick]
        sides[gate.building] = outward
        out.gates = [gate]
        out.gate_side = outward
    _settle_gate(zone, compound, out, placed, sides, plans, templates, rng,
                 rect, rdata)
    _build_parts(zone, compound, out, placed, sides, plans, templates, rng,
                 furnish, rdata=rdata)
    if out.programme:
        # a spine recipe's outdoor items (agri.station's grow terrace) stand
        # on the block's open ground beside the parts: the whole block is
        # the "courtyard" here, the parts and the corridor blocked off
        _fill_courtyard(out)
    return out


def _settle_gate(zone, compound, out, placed, sides, plans, templates, rng,
                 rect, rdata):
    """Slide a spine's gate — its hub — across the spine's end until the cell
    the builder opens between the gate and the corridor has floor behind it:
    not a room's wall, not a piece nobody can walk over. The gate faces away
    from the spine, so that cell is its only link to it, and the geometry
    centres the hub on the corridor, which puts the cell on the gate's middle
    row whether or not a room opens there. A gate whose junction already
    opens is left exactly where it is, so no build that passes today moves.

    Each position is judged on the hub exactly as the build will make it
    (bl-04, review F7 and C4): every part laid out in the compound's order
    from a copy of the rng, so a hub listed after another part is not judged
    on a layout drawn from a different point in the stream; then furnished in
    that order the way the zone furnishes them, so the "piece nobody can walk
    over" half sees the furniture that will stand there — the assembler's,
    laid with the layout, or the furnisher's, laid after the door cells are
    known — not an empty room.
    """
    hosted = {p.host for p in compound.parts if p.slot_kind == "attached"}

    def opens(bl, links):
        return all(_floor_behind(bl, cell)
                   and not _solid_behind(templates, bl, cell)
                   for (_corridor, cell) in links)

    for hub in [p for p in compound.parts if p.slot_kind == "hub"]:
        r = placed.get(hub.building)
        if r is None or hub.building in hosted:
            continue
        links = _junctions(r, out.corridors)
        if not links:
            continue
        bl = _hub_as_built(zone, compound, hub, placed, sides, templates,
                           out.corridors, rng, rdata)
        if opens(bl, links):
            continue
        dx, dy = (1, 0) if compound.axis == "ns" else (0, 1)
        others = [ro for n, ro in placed.items() if n != hub.building]
        linked = [c for (c, _cell) in links]
        across = rect.w if compound.axis == "ns" else rect.h
        for k in range(1, across):   # nearest first: +1, -1, +2, -2, ...
            done = False
            for slide in (k, -k):
                slid = r.shifted(dx * slide, dy * slide)
                if not rect.contains_rect(slid):
                    continue
                if any(slid.intersects(ro) for ro in others) or \
                        any(slid.intersects(c.rect) for c in out.corridors):
                    continue
                links2 = _junctions(slid, out.corridors)
                if {c for (c, _cell) in links2} != set(linked):
                    continue
                moved = dict(placed)
                moved[hub.building] = slid
                bl = _hub_as_built(zone, compound, hub, moved, sides,
                                   templates, out.corridors, rng, rdata)
                if opens(bl, links2):
                    placed[hub.building] = slid
                    done = True
                    break
            if done:
                break


def _hub_as_built(zone, compound, hub, placed, sides, templates, corridors,
                  rng, rdata):
    """The hub's BuildingLayout as _build_parts will make it with the parts
    standing at ``placed``: every part laid out in order from a copy of
    ``rng`` (the real one is never drawn from), the auto-connect doors
    recorded, then the parts up to and including the hub furnished in order
    from that same copy, the way the zone's furnisher does it."""
    from .layout_zone import _furnish
    probe = random.Random()
    probe.setstate(rng.getstate())
    laid = _lay_parts(zone, compound, dict(placed), sides, templates,
                      corridors, probe, rdata)
    for (part, b) in laid:
        if _furnish(None, b, zone, templates, probe):
            _furnish(None, b, zone, templates, probe)
        if part is hub:
            return b.layout
    return None


def _place_enclosure(zone, compound, rect, templates, rng, furnish,
                     mouths, out, plans, rdata=None):
    from .layout_zone import BuildingOut
    from . import assembler

    geo = _plan_geometry(zone, compound, templates, plans)
    out.courtyard = Rect(rect.x + geo["west"], rect.y + geo["south"],
                         geo["court_w"], geo["court_h"])

    gates = _pick_gates(compound, plans, geo, rect, mouths)
    out.gates = gates
    out.gate_side = _outward_side(gates[0]) if gates else ""
    walls = compound.walls
    if not gates and walls != "none":
        # walls with no part to be the gate would seal the courtyard shut
        walls = "none"
        out.failures.append((f"compound {compound.name}",
                             "walls left open: no part can be the gate"))

    # ---- perimeter parts, each with its final orientation
    placed = {}
    for part in compound.parts:
        if part.slot_kind in ("corner", "edge"):
            side = _final_side(part, gates)
            placed[part.building] = _place_perimeter(part, plans, geo, rect, side)

    host = _shared_host(compound)
    if host is not None:
        sides = {p.building: _final_side(p, gates) for p in compound.parts}

        def front_door(part, r):
            probe = random.Random()
            probe.setstate(rng.getstate())
            at = {**placed, part.building: r}
            return _part_layout(zone, part, r, sides, templates,
                                (rdata or {}).get("wings") or {},
                                (rdata or {}).get("extra") or {},
                                _wing_door_pins(at, []), probe).entrance_door

        _lean_on(host, placed, compound, front_door)

    # ---- inside parts and their attached parts in the courtyard
    inside = _place_rows(compound, plans, geo, out.courtyard)
    for (p, host) in _perimeter_attached(compound):
        if p.building in inside:
            continue
        hrect = placed[host.building]
        fp = _fp(plans, p)
        if p.side == "east":
            r = Rect(hrect.x1 + 1, hrect.y + (hrect.h - fp[1]) // 2, fp[0], fp[1])
        elif p.side == "west":
            r = Rect(hrect.x - fp[0], hrect.y + (hrect.h - fp[1]) // 2, fp[0], fp[1])
        elif p.side == "north":
            r = Rect(hrect.x + (hrect.w - fp[0]) // 2, hrect.y1 + 1, fp[0], fp[1])
        else:
            r = Rect(hrect.x + (hrect.w - fp[0]) // 2, hrect.y - fp[1], fp[0], fp[1])
        inside[p.building] = r
    placed.update(inside)
    # a pair of parts that still shares a cell is named here, not left to the
    # builder to refuse the world over; the parts stay as they were placed
    placed_names = [p.building for p in compound.parts if p.building in placed]
    for i, a in enumerate(placed_names):
        for b in placed_names[i + 1:]:
            if placed[a].intersects(placed[b]):
                out.failures.append((f"compound {compound.name} parts {a} and {b}",
                                     "their rects overlap"))

    # ---- the walls between the perimeter parts
    materials = [d.wall for d in zone.buildings if d.name in plans]
    out.wall_material = max(set(materials), key=materials.count) if materials else "stone"
    spans = _wall_spans(compound, placed, geo, rect)
    if walls == "walkable":
        for i, (side, lo, hi) in enumerate(spans):
            if hi - lo + 1 < MIN_WALL_RUN:
                continue   # too short to walk; the parts nearly touch already
            name = f"{compound.name} {_passage_word(rdata)}" + (f" {i + 1}" if i else "")
            out.corridors.append(CorridorOut(name, _span_rect(side, lo, hi, rect),
                                             out.wall_material))
        if rdata is not None:
            _yard_doors(out, placed)
    elif walls == "solid":
        for i, (side, lo, hi) in enumerate(spans):
            if side in ("south", "north"):
                y = rect.y if side == "south" else rect.y1
                out.wall_strips.append(WallStrip((lo, y), (hi - lo + 1, 1)))
            else:
                x = rect.x if side == "west" else rect.x1
                out.wall_strips.append(WallStrip((x, lo), (1, hi - lo + 1)))

    # ---- the parts themselves: their layouts under the same orientation
    # (the resolved footprint is deterministic, so each rect matches the
    # one the walls were spanned from), the gate's courtyard door added. A
    # recipe's wings (rl-10) assemble in wing mode against their rects, the
    # gate's courtyard door pinned among its doors
    wings = (rdata or {}).get("wings") or {}
    extra = (rdata or {}).get("extra") or {}
    pins = _wing_door_pins(placed, out.corridors) if wings else {}
    ctx = assembler.active() if wings else None
    for part in compound.parts:
        r = placed.get(part.building)
        if r is None:
            out.failures.append((f"compound {compound.name} part {part.building}",
                                 "no slot placed it"))
            continue
        design = extra.get(part.building) or _design_of(zone, part.building)
        side = _final_side(part, gates)
        d = dataclasses.replace(design, entrance_side=side)
        b = BuildingOut(None, r, None)
        if part.building in wings:
            doors = list(pins.get(part.building) or [])
            if part in gates:
                court = _ring_pin(r, OPPOSITE_SIDE[side])
                if court is not None and court not in doors:
                    doors.append(court)
            b.layout = _wing_or_plain(ctx, d, r, doors, rng, templates)
        else:
            b.layout = layout_building(d, (r.x, r.y), rng, templates)
        b.lot = r
        b.compound = compound.name
        if b.layout.rect != r:
            out.failures.append((f"compound {compound.name} part {part.building}",
                                 "its layout rect moved under re-resolution"))
            r = b.layout.rect
        if part in gates:
            _add_courtyard_door(b, OPPOSITE_SIDE[side], templates)
        out.parts.append(b)

    # every door the builder's auto-connect will open between touching
    # parts and walls: the room behind each one learns its cell now, so
    # the furniture keeps the walkway clear. A facing pair's cells belong
    # one to each side; a shared-line cell belongs to both.
    rects = [(b.layout, b.layout.rect) for b in out.parts]
    for i, (bl_a, ra) in enumerate(rects):
        for (bl_b, rb) in rects[i + 1:]:
            for cell in shared_wall_cells(ra, rb):
                if ra.contains_cell(cell):
                    _door_into_room(bl_a, cell)
                if rb.contains_cell(cell):
                    _door_into_room(bl_b, cell)
        for corridor in out.corridors:
            for cell in shared_wall_cells(ra, corridor.rect):
                if ra.contains_cell(cell):
                    _door_into_room(bl_a, cell)
    for b in out.parts:
        furnish(b)
    _fill_courtyard(out)
    return out


def _largest_clear_rect(court, blocked):
    """The largest axis-aligned rectangle of courtyard cells off ``blocked``,
    as (x, y, w, h), or None when no cell is clear. The classic histogram
    sweep: column heights of consecutive clear cells, row by row."""
    best = None

    def note(x, y, w, h):
        nonlocal best
        if w and h and (best is None or w * h > best[2] * best[3]):
            best = (x, y, w, h)

    heights = {x: 0 for x in range(court.x, court.x1 + 1)}
    for y in range(court.y, court.y1 + 1):
        for x in range(court.x, court.x1 + 1):
            heights[x] = 0 if (x, y) in blocked else heights[x] + 1
        stack = []           # (start x, height) of bars still open
        for x in range(court.x, court.x1 + 2):
            h = heights.get(x, 0)
            start = x
            while stack and stack[-1][1] >= h:
                sx, sh = stack.pop()
                note(sx, y - sh + 1, x - sx, sh)
                start = sx
            if h:
                stack.append((start, h))
    return best


def _courtyard_room(ctx, name, fw, fh, family="courtyard", tier=None,
                    avoid=()):
    """A `family` room that fits fw x fh: the largest stored active room
    that fits (turned when that helps) — among those whose wealth list holds
    ``tier`` when any does, and ids not in ``avoid`` before the rest — else
    one composed on the spot to the band holding the rectangle's area. None
    when neither gives one."""
    from . import fixed_rooms, room_composer

    def fits(r):
        for turn in (0, 1):
            t = fixed_rooms.rotate(r, turn) if turn else r
            if t["size"][0] <= fw and t["size"][1] <= fh:
                return t
        return None

    stored = []
    for r in ctx.rooms:
        if r.get("family") != family or r.get("retired"):
            continue
        t = fits(r)
        if t is not None:
            stored.append(t)
    if tier is not None:
        mine = [r for r in stored if tier in (r.get("wealth") or [])]
        if mine:
            stored = mine
    if stored:
        return max(stored, key=lambda r: (r["id"] not in avoid,
                                          r["size"][0] * r["size"][1], r["id"]))
    band = fixed_rooms.band_for(family, fw, fh)
    if band is None:
        return None
    recipes = [r for r in ctx.groups["recipes"].values()
               if r.get("family") == family and not r.get("retired")
               and band in (r.get("sizeBands") or [])]
    for recipe in sorted(recipes, key=lambda r: str(r.get("layout"))):
        for clearance in ("roomy", "tight", "grand"):
            rooms, _reason = room_composer.compose(
                recipe, ctx.groups, clearance, "flush",
                f"{ctx.world_seed}|courtyard|{name}|{recipe['layout']}",
                size_band=band)
            for r in rooms:
                t = fits(r)
                if t is not None:
                    return t
    return None


def court_region_name(comp, i=0):
    """The region name of the compound's ``i``-th outdoor room: the recipe
    item's own name under the compound's ("<compound> Inn yard"), else
    "<compound> Courtyard" for a compound without a recipe."""
    courts = getattr(comp, "courts", None) or []
    name = courts[i].get("name") if i < len(courts) else None
    if comp.programme is None or not name:
        name = "Courtyard" if i == 0 else f"Courtyard {i + 1}"
    return f"{comp.name} {name}"


def wing_entrance_cells(out):
    """(start, [target]): the courtyard cell outside the gate's courtyard
    door, and the courtyard cell in front of every other part's entrance —
    the cells a route through the open ground must join. (None, []) when
    the compound has no gate door."""
    start = gate_courtyard_cell(out)
    if start is None or out.courtyard is None:
        return None, []
    gate = out.gates[0].building if out.gates else None
    targets = []
    for b in out.parts:
        if b.layout.design.name == gate:
            continue
        door = getattr(b.layout, "entrance_door", None)
        if door is None:
            continue
        dx, dy = SIDE_DX_DY[b.layout.entrance_side]
        cell = (door[0] + dx, door[1] + dy)
        if out.courtyard.contains_cell(cell) and cell != start:
            targets.append(cell)
    return start, targets


def _route_blocked(out):
    blocked = set()
    for b in out.parts:
        blocked |= b.layout.rect.cells()
    for c in out.corridors:
        blocked |= c.rect.cells()
    return blocked


def wing_routes(out, avoid=()):
    """[Rect]: 1-wide path legs joining the gate's courtyard door to every
    other wing's entrance across the open ground — one L per wing, the bend
    taken on whichever side crosses no part, wall or ``avoid`` cell (the
    horizontal leg first on a tie) — as disjoint rects of the routes'
    cells, so no two path regions overlap."""
    start, targets = wing_entrance_cells(out)
    if start is None or not targets:
        return []
    court = out.courtyard
    blocked = _route_blocked(out) | set(avoid)
    route = set()
    for cell in targets:
        best = None
        for first in ("x", "y"):
            (x0, y0), (x1, y1) = start, cell
            if first == "x":
                pieces = [Rect(min(x0, x1), y0, abs(x1 - x0) + 1, 1),
                          Rect(x1, min(y0, y1), 1, abs(y1 - y0) + 1)]
            else:
                pieces = [Rect(x0, min(y0, y1), 1, abs(y1 - y0) + 1),
                          Rect(min(x0, x1), y1, abs(x1 - x0) + 1, 1)]
            cells = set().union(*(r.cells() for r in pieces))
            bad = sum(1 for c in cells
                      if c in blocked or not court.contains_cell(c))
            if best is None or bad < best[0]:
                best = (bad, pieces)
        if best[0]:
            continue        # no clear L: the walk ring still joins them
        for r in best[1]:
            route |= r.cells()
    return _disjoint_rects(route)


def _disjoint_rects(cells):
    """[Rect] covering ``cells`` exactly, none overlapping another: each
    row's runs, a run merged down into the one below it when the two span
    the same columns. Sorted, so the same cells always give the same rects."""
    runs = []
    for y in sorted({c[1] for c in cells}):
        xs = sorted(c[0] for c in cells if c[1] == y)
        start = prev = xs[0]
        for x in xs[1:] + [None]:
            if x is not None and x == prev + 1:
                prev = x
                continue
            runs.append((start, prev, y))
            if x is not None:
                start = prev = x
    open_, out = {}, []
    for (x0, x1, y) in runs:
        key = (x0, x1)
        if key in open_ and open_[key][1] == y - 1:
            open_[key] = (open_[key][0], y)
        else:
            if key in open_:
                out.append((x0, x1) + open_[key])
            open_[key] = (y, y)
    for (x0, x1), (y0, y1) in open_.items():
        out.append((x0, x1, y0, y1))
    return [Rect(x0, y0, x1 - x0 + 1, y1 - y0 + 1)
            for (x0, x1, y0, y1) in sorted(out, key=lambda r: (r[2], r[0]))]


def _fill_courtyard(out):
    """Furnish the compound's open ground from the room library, when the
    room assembler is on: one library room per outdoor item of the recipe
    (its family, name and purpose; the build's wealth tier), else one
    courtyard room for a compound without a recipe. Each lands centred in
    its share of the largest clear rectangle of open ground, kept a walk
    ring away from every part, wall and earlier item (their doors and
    entrance approaches stay clear) and off the routes that join the wing
    entrances, which a recipe enclosure draws as its paths. The composition
    draws from its own seeded rng, so the enclosure's own randomness is
    untouched either way."""
    from . import assembler, library_rooms

    ctx = assembler.active()
    if ctx is None or out.courtyard is None:
        return
    court = out.courtyard
    blocked = set()
    for b in out.parts:
        blocked |= {c for c in b.layout.rect.cells()
                    if court.contains_cell(c)}
    for c in out.corridors:
        blocked |= {c for c in c.rect.cells() if court.contains_cell(c)}
    # the courtyard's own boundary is a walk too: no piece stands on it, so
    # every part door and the gate's approach stay clear and the ground
    # stays passable around the furnishing
    ring = {c for c in court.cells()
            if c[0] in (court.x, court.x1) or c[1] in (court.y, court.y1)}
    # ...and a walk ring around every part and wall inside
    for (x, y) in set(blocked):
        for nb in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if court.contains_cell(nb):
                ring.add(nb)
    # a compound without a recipe keeps its one courtyard at the largest
    # room of any tier; a recipe that lists no outdoor item one at its tier
    tier = None if out.programme is None else out.tier
    items = out.programme or [
        {"name": "Courtyard",
         "purpose": library_rooms.purpose_for_family(
             ctx.lib, out.court_family) or "courtyard",
         "family": out.court_family}]
    routes = set()
    if out.programme and out.compound.shape == "enclosure":
        # a clear route between the wing entrances: the paths are drawn
        # first and the outdoor rooms stay off them
        out.paths = wing_routes(out)
        for r in out.paths:
            routes |= r.cells()
    courts, used = [], []
    for i, item in enumerate(items):
        free = _largest_clear_rect(court, blocked | ring | routes)
        if free is None:
            break
        fx, fy, fw, fh = free
        left = len(items) - i
        if left > 1:
            # share the rectangle along its long side, a walk between
            if fw >= fh:
                fw = max(1, (fw - (left - 1)) // left)
            else:
                fh = max(1, (fh - (left - 1)) // left)
        room = _courtyard_room(ctx, f"{out.name}|{i}" if i else out.name,
                               fw, fh, item["family"], tier, avoid=used)
        if room is None and left > 1:
            # the share was too small: the whole clear rectangle instead
            fx, fy, fw, fh = free
            room = _courtyard_room(ctx, f"{out.name}|{i}" if i else out.name,
                                   fw, fh, item["family"], tier, avoid=used)
        if room is None:
            continue
        rw, rh = room["size"]
        at = (fx + (fw - rw) // 2, fy + (fh - rh) // 2)
        courts.append({"room": room, "at": at, "name": item["name"],
                       "purpose": item["purpose"], "family": item["family"],
                       "tier": tier})
        used.append(room["id"])
        for x in range(at[0] - 1, at[0] + rw + 1):
            for y in range(at[1] - 1, at[1] + rh + 1):
                if court.contains_cell((x, y)):
                    blocked.add((x, y))
    out.courts = courts


def _floor_behind(bl, cell):
    """Whether the cell one step into the building from ``cell`` — a non-corner
    ring cell of the layout's rect — can be walked: it is on no room's ring
    unless that room already opens it."""
    inner = door_inner_cell(bl.rect, cell)
    for room in bl.rooms:
        r = room.rect
        if r.contains_cell(inner) and inner not in room.doors and \
                (inner[0] in (r.x, r.x1) or inner[1] in (r.y, r.y1)):
            return False
    return True


def _solid_behind(templates, bl, cell):
    """Whether a piece nobody can walk over stands on the cell one step inside
    the building from ``cell`` — a non-corner ring cell of the layout's rect.
    A room not furnished yet has nothing standing there (_settle_gate judges
    furnished layouts, so that is only a hand-built layout's case)."""
    inner = door_inner_cell(bl.rect, cell)
    for room in bl.rooms:
        if room.furniture is None:
            continue
        for (tname, pos) in room.furniture.placements:
            if templates[tname].walkability == 0 and inner in _footprint(
                    tuple(pos), turned(templates[tname].size,
                                       room.furniture.rot(tname, pos))):
                return True
    return False


def _junctions(r, corridors):
    """[(corridor, cell)]: for each corridor that shares a wall with ``r``, the
    cell on ``r``'s side that the builder opens between them."""
    return [(c, tuple(cell)) for c in corridors
            for cell in shared_wall_cells(r, c.rect) if r.contains_cell(cell)]


def _door_into_room(bl, cell):
    """Record an auto-connect door cell on the building and the room whose
    wall it sits on, so the room's furniture keeps it clear. The room's door
    is recorded only where floor lies behind the cell — the builder opens the
    cell on the building whatever the spec says, and a door onto a room's
    wall would show a hole into its corner, not a passage."""
    extra = list(getattr(bl, "extra_doors", []))
    if cell not in extra:
        extra.append(cell)
    bl.extra_doors = extra
    x, y = cell
    if _ring_cell(bl.rect, cell) and not _floor_behind(bl, cell):
        return
    for room in bl.rooms:
        if room.rect.contains_cell(cell) and \
                (x in (room.rect.x, room.rect.x1) or y in (room.rect.y, room.rect.y1)):
            room.doors.add(cell)
            return


def _door_room(bl, cell):
    """The room a door on ``cell`` — a ring cell of the layout's rect —
    would serve: the one room whose wall holds the cell off its corners,
    with the cell just inside it on that room's floor. None when the cell is
    a room's corner, the inside cell is another room's wall, or no room
    stands there."""
    if not _ring_cell(bl.rect, cell):
        return None
    inner = door_inner_cell(bl.rect, cell)
    owner = None
    for room in bl.rooms:
        if not room.rect.contains_cell(cell):
            continue
        if not _ring_cell(room.rect, cell) or owner is not None:
            return None
        owner = room
    if owner is None or not owner.rect.interior().contains_cell(inner):
        return None
    return owner if _floor_behind(bl, cell) else None


def _courtyard_door_cell(bl, side, templates=None):
    """The cell of the gate's courtyard door on its ``side`` wall (report
    015): the wall's middle cell when a room can open it — what every build
    that already worked keeps — else the cell nearest the middle of the
    entrance room's stretch of that wall (the hall the front door opens
    into), else of any room's, never a room's corner, never a cell with a
    piece standing just inside it. The middle cell when nothing qualifies."""
    from .layout_building import _entrance_cell
    r = bl.rect
    mid = _entrance_cell(r, side)

    def usable(cell):
        room = _door_room(bl, cell)
        if room is None:
            return None
        if templates is not None and _solid_behind(templates, bl, cell):
            return None
        return room

    if usable(mid) is not None:
        return mid
    if side in ("north", "south"):
        y = r.y1 if side == "north" else r.y
        cells = [(x, y) for x in range(r.x + 1, r.x1)]
    else:
        x = r.x1 if side == "east" else r.x
        cells = [(x, y) for y in range(r.y + 1, r.y1)]
    front = getattr(bl, "entrance_door", None)
    best = None
    for cell in cells:
        room = usable(cell)
        if room is None:
            continue
        rr = room.rect
        centre = (rr.x + rr.x1) / 2 if side in ("north", "south") \
            else (rr.y + rr.y1) / 2
        at = cell[0] if side in ("north", "south") else cell[1]
        key = (not (front is not None and _ring_cell(rr, front)
                    or front in room.doors),
               abs(at - centre), cell)
        if best is None or key < best[0]:
            best = (key, cell)
    return best[1] if best is not None else mid


def _add_courtyard_door(b, side, templates=None):
    """The gate part's second door, on its courtyard-facing wall (see
    _courtyard_door_cell), given to the building region and the room behind
    it, so the room's furniture keeps the walkway clear. It is the layout's
    first extra door: gate_courtyard_cell reads it from there."""
    cell = _courtyard_door_cell(b.layout, side, templates)
    extra = list(getattr(b.layout, "extra_doors", []))
    if cell in extra:
        extra.remove(cell)
    extra.insert(0, cell)
    b.layout.extra_doors = extra
    room = _door_room(b.layout, cell)
    if room is not None:
        room.doors.add(cell)


def gate_courtyard_cell(compound_out):
    """The courtyard cell just outside the first gate's courtyard door, or
    None when the compound has no gate."""
    if not compound_out.gates:
        return None
    gate = compound_out.gates[0]
    extra = None
    for b in compound_out.parts:
        if b.layout.design.name == gate.building:
            extra = getattr(b.layout, "extra_doors", None)
            break
    if not extra:
        return None
    inward = OPPOSITE_SIDE[_outward_side(gate)]
    dx, dy = SIDE_DX_DY[inward]
    return (extra[0][0] + dx, extra[0][1] + dy)


def courtyard_paths(compound_out, targets):
    """1-wide path rects from the gate's courtyard door to each target cell
    (an inside part's entrance approach): one L shape each, clipped to the
    courtyard and clear of the parts and walls."""
    start = gate_courtyard_cell(compound_out)
    if start is None or not targets:
        return []
    court = compound_out.courtyard
    blocked = set()
    for b in compound_out.parts:
        blocked |= b.layout.rect.cells()
    for c in compound_out.corridors:
        blocked |= c.rect.cells()
    for placed in compound_out.courts:
        # the furnished courtyard's pieces block path ground the way the
        # parts' cells do, so no path is drawn through a bench or a tree
        room, (ox, oy) = placed["room"], placed["at"]
        for p in room["pieces"]:
            px, py = p["at"]
            pw, ph = p["size"]
            blocked |= {(ox + px + i, oy + py + j)
                        for i in range(pw) for j in range(ph)}
    out = []
    for cell in targets:
        cells = _l_shape(start, cell)
        keep = [c for c in cells if court.contains_cell(c) and c not in blocked]
        if keep:
            xs = [c[0] for c in keep]
            ys = [c[1] for c in keep]
            out.append(Rect(min(xs), min(ys), max(xs) - min(xs) + 1,
                            max(ys) - min(ys) + 1))
    # drop pieces that overlap an earlier one (crossing paths share ground)
    merged = []
    for r in out:
        if not any(r.intersects(o) for o in merged):
            merged.append(r)
    return merged


def _l_shape(a, b):
    (x0, y0), (x1, y1) = a, b
    cells = [(x, y0) for x in range(min(x0, x1), max(x0, x1) + 1)]
    cells += [(x1, y) for y in range(min(y0, y1) + 1, max(y0, y1) + 1)]
    return cells
