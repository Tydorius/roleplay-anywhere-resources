"""Library buildings that stand as one: the wings of an L or a U share their
walls, a courtyard is closed by passages with towers on its corners, and no
large building of the shipped place packs is a scatter of huts in a field (a
player's castle was, 2026-12-26)."""
import copy
import json
import os
import unittest
from types import SimpleNamespace

from tests.test_library_wings import GOOD_BUILDING, shipped, yard_lib
from tests.test_recipes_med_ind import build
from worldgen import layout_compound as LC
from worldgen import library as L
from worldgen.layout_building import RoomOut
from worldgen.layout_room import RoomLayout
from worldgen.model import ObjectTemplate, Rect

PACKS = os.path.join(os.path.dirname(__file__), "..", "..", "code-mod-loader",
                     "examples", "place-packs", "data")


def groups(rects):
    """The rects as groups that touch: walls shared, or side by side for at
    least the three cells a door needs."""
    def touch(a, b):
        x = min(a.x1, b.x1) - max(a.x, b.x) + 1
        y = min(a.y1, b.y1) - max(a.y, b.y) + 1
        return (x >= 3 and y >= 0) or (y >= 3 and x >= 0)
    left, out = list(rects), []
    while left:
        group, todo = [], [left.pop()]
        while todo:
            r = todo.pop()
            group.append(r)
            near = [q for q in left if touch(r, q)]
            left = [q for q in left if q not in near]
            todo += near
        out.append(group)
    return out


def compound(world):
    return next(c for c in world.compounds if getattr(c.compound, "from_recipe", None))


class TestTheChecker(unittest.TestCase):
    def errors(self, **changes):
        lib = yard_lib()
        b = {**copy.deepcopy(GOOD_BUILDING), **changes}
        lib.buildings[b["id"]] = b
        return " ".join(L.check(lib)[0])

    def wings(self, *slots):
        wings = copy.deepcopy(GOOD_BUILDING["wings"])
        return wings + [{"wing": "a.east", "side": "south", "slot": s} for s in slots]

    def test_towers_and_passages_are_allowed(self):
        self.assertEqual(self.errors(
            walls="walkable", yard="small", passage="Wall passage",
            wings=self.wings("corner:nw", "inside:center", "edge:south:end")), "")

    def test_a_slot_must_exist_and_be_free(self):
        self.assertIn("unknown slot", self.errors(wings=self.wings("corner:top")))
        self.assertIn("used twice", self.errors(wings=self.wings("corner:nw", "corner:nw")))

    def test_only_an_l_or_a_u_shares_its_walls(self):
        self.assertIn("shared walls", self.errors(walls="shared"))
        self.assertIn("walls must be", self.errors(walls="moat"))


class TestDoorways(unittest.TestCase):
    """A ready-made room learns of a joining door after it is furnished: the
    piece in front of it moves along, or is left out when it cannot."""

    def room(self, *pieces):
        self.templates = {
            n: ObjectTemplate(name=n, size=size, extras=extras,
                              walkability=1 if n == "Pallet" else 0)
            for n, size, _at, extras in pieces}
        room = RoomOut("Room", Rect(0, 0, 7, 5))     # floor 1-5 by 1-3
        room.doors = {(3, 0)}
        room.furniture = RoomLayout()
        room.furniture.placements = [(n, at) for n, _s, at, _e in pieces]
        room.record = {"pieces": [{"role": n, "at": [at[0] - 1, at[1] - 1]}
                                  for n, _s, at, _e in pieces],
                       "doors": {"west": [0, 1, 2]}}
        return SimpleNamespace(rect=room.rect, rooms=[room], stair_cell=None, furniture=[],
                               design=None), room

    def clear(self, bl):
        LC._clear_doorways(bl, [("west", 1)], self.templates)     # inside it: (1, 2)

    def test_a_piece_moves_along_its_wall(self):
        bl, room = self.room(("Chest", (1, 1), (1, 2), {}))
        self.clear(bl)
        self.assertIn(room.furniture.placements, ([("Chest", (1, 1))], [("Chest", (1, 3))]))

    def test_a_piece_is_not_put_down_on_a_pallet(self):
        bl, room = self.room(("Chest", (1, 1), (1, 2), {}), ("Pallet", (1, 1), (1, 1), {}))
        self.clear(bl)
        self.assertEqual(room.furniture.placements[0], ("Chest", (1, 3)))
        # and the room's record, which the library keeps, says the same
        self.assertEqual(room.record["pieces"][0]["at"], [0, 2])
        self.assertEqual(room.record["doors"], {"west": [0, 1]})

    def test_a_piece_with_nowhere_to_go_is_left_out(self):
        bl, room = self.room(("Engine", (4, 3), (1, 1), {}))
        self.clear(bl)
        self.assertEqual(room.furniture.placements, [])

    def test_a_bed_is_never_left_out(self):
        bl, room = self.room(("Vast bed", (4, 3), (1, 1), {"forSleep": True}))
        self.clear(bl)
        self.assertEqual(room.furniture.placements, [("Vast bed", (1, 1))])


class TestTheCastle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world, cls.ok = build("castle.courtyard", "medieval", "modest")
        cls.comp = compound(cls.world)
        cls.rects = {b.layout.design.name: b.layout.rect for b in cls.comp.parts}

    def test_it_builds_clean(self):
        self.assertTrue(self.ok, self.world.failures)

    def test_everything_but_the_keep_is_one_building(self):
        ring = [r for n, r in self.rects.items() if n != "castle.keep"]
        ring += [c.rect for c in self.comp.corridors]
        self.assertEqual(len(groups(ring)), 1)

    def test_a_tower_stands_on_every_corner(self):
        block = self.comp.rect
        for x, y in ((block.x, block.y), (block.x1, block.y),
                     (block.x, block.y1), (block.x1, block.y1)):
            self.assertTrue(any(r.contains_cell((x, y)) for n, r in self.rects.items()
                                if "tower" in n), (x, y))

    def test_the_keep_stands_in_the_yard(self):
        self.assertTrue(self.comp.courtyard.contains_rect(self.rects["castle.keep"]))

    def test_every_passage_opens_on_the_yard(self):
        solid = set().union(*(r.cells() for r in self.rects.values()),
                            *(c.rect.cells() for c in self.comp.corridors))
        for c in self.comp.corridors:
            out = [(x + dx, y + dy) for (x, y) in c.doors
                   for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))]
            self.assertTrue(any(self.comp.rect.contains_cell(n) and n not in solid
                                for n in out), c.name)


class TestTheHouses(unittest.TestCase):
    def test_the_wings_of_an_l_and_a_u_share_their_walls(self):
        for recipe in ("merchant.house", "manor.u", "farmstead.l"):
            with self.subTest(recipe=recipe):
                world, ok = build(recipe, "medieval", "modest")
                self.assertTrue(ok, world.failures)
                self.assertEqual(
                    len(groups([b.layout.rect for b in compound(world).parts])), 1)


class TestTheShippedBuildings(unittest.TestCase):
    """The data itself, so a pack built from an old library is caught too."""

    def assert_joined(self, name, rects, footprint):
        # what stands clear of the edge (a keep in its yard) may stand alone
        w, h = footprint
        loose = [g for g in groups(rects)
                 if any(r.x == 0 or r.y == 0 or r.x1 == w - 1 or r.y1 == h - 1 for r in g)]
        self.assertEqual(len(loose), 1, f"{name}: {len(loose)} separate buildings")

    def test_every_stored_building_is_one(self):
        for bid, e in shipped().built.items():
            if e.get("retired"):
                continue
            with self.subTest(entry=bid):
                self.assert_joined(bid, [Rect(*w["rect"]) for w in e["wings"]]
                                   + [Rect(*c["rect"]) for c in e.get("corridors") or []],
                                   e["footprint"])

    def test_every_packed_building_is_one(self):
        for band in sorted(os.listdir(PACKS)):
            with open(os.path.join(PACKS, band, "places.json"), encoding="utf-8") as f:
                places = json.load(f)["places"]
            for p in places:
                with self.subTest(place=p["id"]):
                    w, h = p["size"]
                    self.assert_joined(p["id"], [
                        r for r in (Rect(*q["position"], *q["size"])
                                    for q in p["regions"] if q.get("wall"))
                        if r.x < w and r.y < h], p["size"])


if __name__ == "__main__":
    unittest.main()
