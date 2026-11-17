"""Room size targets: modest homes stay modest under the tighter constants.
A 2-room cottage's bedroom keeps its interior at or under 24 cells with no
interior side past 7; a 3-room farmhouse (Main, bedroom, kitchen) fits the
(12, 12) footprint its content needs, every room meeting its room_needs,
with nothing dropped; a medium-share bedroom in a small 2-room building
keeps its interior at or under 30 cells. Fixed plans, fixed seeds — the
room rects come from the plan's furniture alone, so the builds are
seed-independent; the seeds are pinned so a regression cannot hide behind
a lucky draw."""
import unittest

import worldgen
from tests.test_room_sizing import cottage_plan
from worldgen.layout_building import room_needs
from worldgen.model import parse_plan

SEEDS = (1, 2, 3)


def farmhouse_plan():
    """A 3-room small farmhouse: the Main Room with a Bedroom and a Kitchen
    off it, each with the furniture a modest home carries."""
    plan = cottage_plan()
    plan["buildings"][0]["name"] = "Farmhouse"
    plan["buildings"][0]["rooms"] = [
        {"name": "Main Room", "share": "medium", "purpose": "living"},
        {"name": "Bedroom", "share": "small", "purpose": "sleeping"},
        {"name": "Kitchen", "share": "small", "purpose": "cooking"}]
    plan["buildings"][0]["connections"] = [["Main Room", "Bedroom"],
                                           ["Main Room", "Kitchen"]]
    plan["buildings"][0]["furniture"] = [
        {"template": "Hearth", "room": "Main Room", "count": 1, "hint": "wall:north"},
        {"template": "Oak Table", "room": "Main Room", "count": 1, "hint": "center"},
        {"template": "Stool", "room": "Main Room", "count": 2, "hint": "around:Oak Table"},
        {"template": "Straw Bed", "room": "Bedroom", "count": 1, "hint": "wall:north"},
        {"template": "Chest", "room": "Bedroom", "count": 1, "hint": "corner"},
        {"template": "Hearth", "room": "Kitchen", "count": 1, "hint": "wall:north"},
        {"template": "Chest", "room": "Kitchen", "count": 1, "hint": "corner"}]
    plan["zones"][0]["buildings"][0]["name"] = "Farmhouse"
    plan["npcs"][0]["home"] = "Farmhouse"
    plan["player"]["home"] = "Farmhouse"
    return plan


def medium_bedroom_plan():
    """A small 2-room building whose bedroom is a medium share: the share
    must not inflate the room past its furniture."""
    plan = cottage_plan()
    plan["buildings"][0]["rooms"] = [
        {"name": "Main Room", "share": "medium", "purpose": "living"},
        {"name": "Bedroom", "share": "medium", "purpose": "sleeping"}]
    plan["buildings"][0]["furniture"] = [
        {"template": "Hearth", "room": "Main Room", "count": 1, "hint": "wall:north"},
        {"template": "Oak Table", "room": "Main Room", "count": 1, "hint": "center"},
        {"template": "Stool", "room": "Main Room", "count": 2, "hint": "around:Oak Table"},
        {"template": "Straw Bed", "room": "Bedroom", "count": 1, "hint": "wall:north"},
        {"template": "Chest", "room": "Bedroom", "count": 1, "hint": "beside:Straw Bed"}]
    return plan


def _building(world, name):
    return next(b for b in world.buildings if b.layout.design.name == name)


def _room(building, name):
    return next(r for r in building.layout.rooms if r.base_name == name)


class TestRoomSizeTargets(unittest.TestCase):
    def test_cottage_bedroom_stays_small(self):
        """The Bedroom's interior is at most 24 cells (6x4), no interior
        side past 7, and every piece of furniture places."""
        for seed in SEEDS:
            with self.subTest(seed=seed):
                world = worldgen.run(cottage_plan(), seed=seed)
                cottage = _building(world, "Longmead Cottage")
                bedroom = _room(cottage, "Bedroom")
                r = bedroom.rect
                self.assertLessEqual((r.w - 2) * (r.h - 2), 24, (r.w, r.h))
                self.assertLessEqual(max(r.w, r.h) - 2, 7, (r.w, r.h))
                self.assertEqual(world.metrics["objects"]["unplaced"], [])

    def test_three_room_farmhouse_fits_its_content(self):
        """The farmhouse's footprint stays within (12, 12), every room's
        rect covers its room_needs area and min side, and nothing drops."""
        plan = farmhouse_plan()
        tmap = {t.name: t for t in parse_plan(plan).templates}
        for seed in SEEDS:
            with self.subTest(seed=seed):
                world = worldgen.run(plan, seed=seed)
                house = _building(world, "Farmhouse")
                w, h = house.layout.rect.w, house.layout.rect.h
                # per axis: a tuple compare would pass (11, 20)
                self.assertLessEqual(w, 12, (w, h))
                self.assertLessEqual(h, 12, (w, h))
                needs = room_needs(house.layout.design, tmap, house.layout.furniture)
                for room in house.layout.rooms:
                    area, min_side = needs[room.base_name]
                    self.assertGreaterEqual(
                        room.rect.w * room.rect.h, area,
                        f"{room.base_name} smaller than its furniture")
                    self.assertGreaterEqual(
                        min(room.rect.w, room.rect.h), min_side,
                        f"{room.base_name} thinner than its tallest piece")
                self.assertEqual(house.layout.dropped, [])
                self.assertEqual(world.metrics["objects"]["unplaced"], [])

    def test_medium_share_bedroom_keeps_its_furniture_size(self):
        """A medium-share bedroom in a small 2-room building: the share is
        no floor on the room, so its interior stays at or under 30 cells."""
        for seed in SEEDS:
            with self.subTest(seed=seed):
                world = worldgen.run(medium_bedroom_plan(), seed=seed)
                cottage = _building(world, "Longmead Cottage")
                bedroom = _room(cottage, "Bedroom")
                r = bedroom.rect
                self.assertLessEqual((r.w - 2) * (r.h - 2), 30, (r.w, r.h))
                self.assertEqual(world.metrics["objects"]["unplaced"], [])


if __name__ == "__main__":
    unittest.main()
