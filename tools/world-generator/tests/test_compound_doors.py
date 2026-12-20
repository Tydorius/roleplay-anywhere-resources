"""Report 015, Part 2 cause 2 and the follow-up's item 2: every door a
recipe compound's building opens leads into a room. Each opening on a
building's ring — its entrance, the gate's courtyard door, the cells the
builder opens where a part meets a neighbour or the spine's corridor, a
side exit — stands on a non-corner cell of one room's wall, with that
room's floor just inside it and no solid piece there. A compound entered
through an airlock opens to the outside only through the airlock: no room
but the airlock opens outward, and the spine's corridor opens only into the
building's own parts.

One class per recipe, every band and wealth tier at seed 1 in a village
(the freeze gate's configurations), so the runner can spread them out.
Since 2026-12-19 the agri station enters through station.entry's airlock
(Michael's call), so both stations are held to the airlock rule."""
import unittest

from worldgen import checks, freeze
from worldgen import library as L
from worldgen.layout_room import object_cells
from worldgen.model import door_inner_cell
from worldgen.exits import has_airlock

_LIB = L.load(L.LIB_DIR)


def _recipe_compound(world):
    return next((c for c in getattr(world, "compounds", None) or []
                 if getattr(c.compound, "from_recipe", None)), None)


def _on_ring(rect, cell):
    x, y = cell
    return rect.contains_cell(cell) and (x in (rect.x, rect.x1)
                                         or y in (rect.y, rect.y1))


def _corner(rect, cell):
    return cell[0] in (rect.x, rect.x1) and cell[1] in (rect.y, rect.y1)


def door_problems(world):
    """Every building opening of the world's recipe compound that leads into
    no room, as one line each; [] when every door is sound."""
    comp = _recipe_compound(world)
    if comp is None:
        return ["no recipe compound in the world"]
    openings = checks.compute_openings(world)
    solid = set()
    for o in world.objects:
        if world.templates[o.template].walkability <= 0:
            solid |= object_cells(world, o)
    inside = set()
    for b in comp.parts:
        inside |= b.layout.rect.cells()
    for c in comp.corridors:
        inside |= c.rect.cells()
    sealed = has_airlock(comp.parts)
    out = []
    for b in comp.parts:
        bl = b.layout
        r = bl.rect
        name = bl.design.name
        for cell in sorted(openings.get(name, ())):
            if not _on_ring(r, cell):
                continue
            if _corner(r, cell):
                out.append(f"{name} {cell}: on the building's corner")
                continue
            inner = door_inner_cell(r, cell)
            rooms = [rm for rm in bl.rooms
                     if rm.rect.interior().contains_cell(inner)]
            if not rooms:
                out.append(f"{name} {cell}: no room's floor inside it")
                continue
            room = rooms[0]
            if not _on_ring(room.rect, cell) or _corner(room.rect, cell):
                out.append(f"{name} {cell}: not on a wall of {room.base_name}")
                continue
            if inner in solid:
                out.append(f"{name} {cell}: a solid piece inside it in "
                           f"{room.base_name}")
                continue
            if sealed:
                outer = (2 * cell[0] - inner[0], 2 * cell[1] - inner[1])
                purpose = {d.name: (d.purpose or "").lower()
                           for d in bl.design.rooms}.get(room.base_name, "")
                if outer not in inside and purpose != "airlock":
                    out.append(f"{name} {cell}: opens outside from "
                               f"{room.base_name}, past the airlock")
    if sealed:
        for c in comp.corridors:
            r = c.rect
            name = getattr(c, "name", None) or "corridor"
            for cell in sorted(openings.get(name, ())):
                if not _on_ring(r, cell):
                    continue
                x, y = cell
                outer = [(x - 1, y)] if x == r.x else []
                outer += [(x + 1, y)] if x == r.x1 else []
                outer += [(x, y - 1)] if y == r.y else []
                outer += [(x, y + 1)] if y == r.y1 else []
                if any(o not in inside for o in outer):
                    out.append(f"{name} {cell}: the corridor opens outside, "
                               f"past the airlock")
    return out


def _test(recipe, band, wealth):
    def test(self):
        plan = freeze.freeze_plan(_LIB.buildings[recipe], band, wealth,
                                  lib=_LIB, settlement="village")
        world, _trace = freeze.layout(plan, 1)
        self.assertEqual(door_problems(world), [])
    return test


for _rid, _rd in _LIB.buildings.items():
    _attrs = {}
    for _band in _rd.get("bands") or []:
        for _wealth in _LIB.tiers:
            _attrs[f"test_{_band}_{_wealth}"] = _test(_rid, _band, _wealth)
    _cls = "TestDoors_" + "".join(ch if ch.isalnum() else "_" for ch in _rid)
    globals()[_cls] = type(_cls, (unittest.TestCase,), _attrs)


if __name__ == "__main__":
    unittest.main()
