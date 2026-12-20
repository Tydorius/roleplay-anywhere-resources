"""Report 015's programme fixes for the medieval and industrial recipes
(approved 2026-12-19): the castle gets a kitchen range in place of its
stables; the keep and the manor's family wing open on a stair hall that
holds the stair, so the lord's chamber is never the way upstairs; and the
industrial farmstead has one dairy (in the sheds), a scullery in the
farmhouse and a byre where the sheds' hayloft was. The recipes load and
check, and a build of each furnishes the new rooms."""
import shutil
import tempfile
import unittest

from worldgen import api, freeze
from worldgen import library as L
from worldgen.library_plan import wing_floor_rooms


_BUILDS = {}


def build(recipe, band, wealth, seed=1):
    """(world, ok): one freeze configuration laid out and built once."""
    key = (recipe, band, wealth, seed)
    if key not in _BUILDS:
        lib = L.load()
        plan = freeze.freeze_plan(lib.buildings[recipe], band, wealth, lib=lib)
        trace = []
        tmp = tempfile.mkdtemp(prefix="worldgen-recipes-")
        try:
            s = api._layout_and_build(plan, seed=seed, out_dir=tmp,
                                      extra_exts=("floors",),
                                      emit=lambda *a, **k: None, trace=trace)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        world, _ctx = trace[-1]
        _BUILDS[key] = (world, bool(s["ok"]))
    return _BUILDS[key]


def part(world, wing):
    return next(b.layout for b in world.buildings
                if b.layout is not None and b.layout.design.name == wing)


def gate(world, recipe):
    return next(b.layout for b in world.buildings
                if b.layout is not None
                and b.layout.design.name == f"{recipe} gate")


def rooms_of(layout):
    return {r.base_name: r for r in layout.rooms}


class TestRecipes(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.lib = L.load(L.LIB_DIR)

    def wing_rooms(self, wid):
        return {r["name"]: r["purpose"] for r in self.lib.wings[wid]["rooms"]}

    def test_the_library_checks_clean(self):
        self.assertEqual(L.check(self.lib)[0], [])

    def test_the_castle_kitchens_take_the_west_side(self):
        sides = {w["wing"]: w["side"]
                 for w in self.lib.buildings["castle.courtyard"]["wings"]}
        self.assertEqual(sides.get("castle.kitchens"), "west")
        self.assertNotIn("stables.yard", sides)
        self.assertIn("stables.yard", self.lib.wings)   # kept in the library
        self.assertEqual(self.wing_rooms("castle.kitchens"),
                         {"Kitchen": "kitchen", "Buttery": "storage",
                          "Larder": "pantry"})

    def test_the_keep_and_family_wing_open_on_a_stair_hall(self):
        for wid, hall in (("castle.keep", "Stair hall"),
                          ("manor.family", "Landing")):
            with self.subTest(wing=wid):
                w = self.lib.wings[wid]
                self.assertEqual(w["entrance"]["room"], hall)
                self.assertEqual(self.wing_rooms(wid)[hall], "hallway")
                # the stair hall is on the ground, with every room off it
                floors = wing_floor_rooms(self.lib, w, w["storeys"])
                self.assertIn(hall, [r["name"] for r in floors[1]])
                self.assertTrue(all(hall in c for c in w["connections"]))

    def test_the_lords_chamber_is_never_the_way_upstairs(self):
        # the keep's great chamber sits on the top floor, nobody climbs
        # through it; the manor's stays down beside the landing
        keep = self.lib.wings["castle.keep"]
        floors = wing_floor_rooms(self.lib, keep, keep["storeys"])
        self.assertEqual([r["name"] for r in floors[keep["storeys"]]],
                         ["Great chamber"])
        fam = self.lib.wings["manor.family"]
        floors = wing_floor_rooms(self.lib, fam, fam["storeys"])
        self.assertIn("Great chamber", [r["name"] for r in floors[1]])

    def test_the_industrial_farmstead_has_one_dairy(self):
        b = self.lib.buildings["farmstead.industrial"]
        wings = [w["wing"] for w in b["wings"]]
        self.assertEqual(wings, ["farm.house.industrial", "farm.sheds.industrial"])
        self.assertEqual(b["entrance"]["wing"], "farm.house.industrial")
        house = self.wing_rooms("farm.house.industrial")
        sheds = self.wing_rooms("farm.sheds.industrial")
        self.assertEqual(house.get("Scullery"), "scullery")
        self.assertNotIn("dairy", house.values())
        self.assertEqual(sheds.get("Dairy"), "dairy")
        self.assertEqual(sheds.get("Byre"), "byre")
        self.assertNotIn("hayloft", sheds.values())
        self.assertEqual(self.lib.family_of("byre"), "stable")
        # the medieval farmstead keeps the shared farmhouse, dairy and all
        self.assertEqual(self.wing_rooms("farm.house").get("Dairy"), "dairy")


class TestCastleBuild(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.world, cls.ok = build("castle.courtyard", "medieval", "modest")

    def test_it_builds_clean(self):
        self.assertTrue(self.ok)

    def test_the_kitchen_range_is_furnished(self):
        rooms = rooms_of(part(self.world, "castle.kitchens"))
        for name in ("Kitchen", "Buttery", "Larder"):
            with self.subTest(room=name):
                self.assertIn(name, rooms)
                self.assertTrue(rooms[name].furniture.placements, name)

    def test_the_keep_stair_stands_in_the_stair_hall(self):
        keep = part(self.world, "castle.keep")
        hall = rooms_of(keep)["Stair hall"]
        self.assertIsNotNone(keep.stair_cell)
        self.assertTrue(hall.rect.interior().contains_cell(keep.stair_cell),
                        (keep.stair_cell, hall.rect))
        self.assertIn(keep.entrance_door, hall.doors)


class TestFarmsteadBuild(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.world, cls.ok = build("farmstead.industrial", "industrial", "modest")

    def test_it_builds_clean(self):
        self.assertTrue(self.ok)

    def test_the_new_rooms_are_furnished(self):
        house = rooms_of(gate(self.world, "farmstead.industrial"))
        sheds = rooms_of(part(self.world, "farm.sheds.industrial"))
        for rooms, name in ((house, "Scullery"), (sheds, "Byre"),
                            (sheds, "Dairy")):
            with self.subTest(room=name):
                self.assertIn(name, rooms)
                self.assertTrue(rooms[name].furniture.placements, name)
        self.assertNotIn("Dairy", house)
        self.assertNotIn("Hayloft", sheds)


if __name__ == "__main__":
    unittest.main()
