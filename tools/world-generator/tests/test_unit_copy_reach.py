"""Every copy of a unit building keeps its inner rooms, even copies included.

Found with the tighter room sizing (November 2026): the copies are stamped
turned to face the corridor, but the copy was sized in its design's own
entrance orientation, so the turned split could starve the copy's innermost
room to a one-cell sliver — no interior, its furniture landing in the next
room or off the storey plane. Odd copies' slivers opened into their neighbour
and passed the reachability flood; even copies on a sealed upper storey were
cut off, and the vendored builder rejected the misplaced furniture. The copy
is now sized in the orientation it is stamped in. The plan here is the
apartment fixture trimmed to four flats over two storeys, its unit a
three-room chain whose innermost bathroom is the room that starved."""
import copy
import random
import unittest

import worldgen
from tests import util
from worldgen import layout_building as lb, layout_room as lr, model


def plan():
    """The apartment fixture trimmed to one small block: four flats, two
    storeys, each flat a living room with a bedroom and bathroom behind it."""
    data = copy.deepcopy(util.load_plan("apartment-block.plan.json"))
    z = next(z for z in data["zones"] if any(b.get("units") for b in z.get("buildings", [])))
    for b in z["buildings"]:
        if b.get("units"):
            b["storeys"] = 2
            b["units"] = dict(b["units"], count=4, perStorey=4)
    data["templates"].append({
        "name": "Bathroom cabinet", "size": [1, 1], "walkability": 0,
        "tags": ["storage"], "forSleep": False,
        "description": "A wall cabinet over the sink.",
        "physicalDescription": "chipped white cabinet with a mirrored door",
        "rule": "on the wall, clear of the door"})
    g = next(b for b in data["buildings"] if b.get("name") == "Grendel Flats")
    g["unit"] = {
        "rooms": [
            {"name": "Living Room", "share": "medium", "purpose": "the flat's living space"},
            {"name": "Bedroom", "share": "small", "purpose": "the flat's bedroom"},
            {"name": "Bathroom", "share": "small", "purpose": "the flat's bathroom"}],
        "connections": [["Living Room", "Bedroom"], ["Bedroom", "Bathroom"]],
        "entrance": {"room": "Living Room", "side": "south"},
        "furniture": [
            {"template": "Kitchenette", "room": "Living Room", "count": 1,
             "hint": "wall:north"},
            {"template": "Deal table", "room": "Living Room", "count": 1,
             "hint": "center"},
            {"template": "Board bed", "room": "Bedroom", "count": 2,
             "hint": "wall:north"},
            {"template": "Bathroom cabinet", "room": "Bathroom", "count": 1,
             "hint": "wall:north"}]}
    # the block now carries eight flats, not twenty-four
    for p in [data["player"]] + data["npcs"]:
        if p.get("home") and "Apartment" in p["home"]:
            p["home"] = "Grendel Flats Apartment 2"
    return data


class TestUnitCopyInnerRooms(unittest.TestCase):
    def setUp(self):
        self.tm = {t.name: t for t in model.parse_plan(plan()).templates}

    def test_every_copys_inner_room_is_reachable(self):
        w = worldgen.run(plan(), seed=1, extensions=("floors",))
        self.assertEqual(w.metrics["reachability"], 1.0, w.metrics["rooms"]["unreachable"])
        bathrooms = {r.name for r in w.regions
                     if r.name and r.name.startswith("Apartment") and "Bathroom" in r.name}
        self.assertEqual(len(bathrooms), 8, sorted(bathrooms))   # 4 copies x 2 storeys

    def test_every_copys_rooms_hold_their_furniture_and_width(self):
        parsed = model.parse_plan(plan())
        design = next(b for z in parsed.zones for b in z.buildings if b.units)
        w, h = lb.units_footprint(design, self.tm)
        layout = lb.layout_units(design, model.Rect(0, 0, w, h), random.Random(1), self.tm)
        self.assertGreaterEqual(len(layout.unit_outs), 4)
        needs = lb.room_needs(design.units.design, self.tm)
        rng = random.Random(1)
        for uo in layout.unit_outs:
            for room in uo.layout.rooms:
                furniture = [f for f in uo.layout.furniture if f.room == room.base_name]
                room.furniture = lr.layout_room(room.rect, sorted(room.doors), furniture,
                                                self.tm, rng)
                with self.subTest(room=f"{uo.name} {room.base_name}"):
                    # no starved sliver: the room is as wide as its furniture needs
                    self.assertGreaterEqual(min(room.rect.w, room.rect.h),
                                            needs[room.base_name][1], room.rect)
                    # and its furniture stays inside it, not in the next room
                    for (tname, pos) in room.furniture.placements:
                        self.assertTrue(room.rect.contains_cell(pos),
                                        f"{tname} at {pos} left {room.base_name}")


if __name__ == "__main__":
    unittest.main()
