"""Place packs (worldgen/places.py): cutting a building out of a build, the pack's
own checks, and the real thing once — one era's small buildings, cut and checked."""
import copy
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from worldgen import places  # noqa: E402


def scenario():
    """A two-storey house in a yard at (100, 50), and a barn elsewhere."""
    def region(rid, name, pos, size, **k):
        return {"id": rid, "name": name, "position": pos, "size": size,
                "openings": k.pop("openings", []), **k}
    return {
        "regions": [
            region("yard", "gate Compound", [100, 50], [20, 16], ground="dirt"),
            region("house", "gate", [104, 52], [10, 8], wall="timber", ground="wood",
                   openings=[[104, 55]]),
            region("hall", "gate Hall", [104, 52], [10, 8], wall="timber", ground="wood",
                   openings=[[104, 55]]),
            region("barn", "barn", [10, 10], [6, 6], wall="wood"),
            region("up", "gate (upper floor)", [300, 1], [10, 8], wall="timber",
                   pocket={"anchor": "house", "level": 1}),
            region("loft", "gate (upper floor) Loft", [300, 1], [10, 8], wall="timber"),
        ],
        "objectTemplates": [
            {"id": "t1", "name": "gate stairs up", "size": [1, 1], "description": "Steps."},
            {"id": "t2", "name": "gate stairs down", "size": [1, 1], "description": "Steps."},
            {"id": "t3", "name": "Oak chest", "size": [1, 1], "description": "A chest.",
             "tags": ["chest", "storage"]},
            {"id": "t4", "name": "Door", "size": [0, 1], "door": "door"},
            {"id": "t5", "name": "Oak table", "size": [2, 1], "description": "A table."},
        ],
        "entities": [
            {"id": "a", "type": "object", "templateId": "t1", "pos": [106, 54], "size": [1, 1],
             "portal": {"to": "b"}},
            {"id": "b", "type": "object", "templateId": "t2", "pos": [302, 3], "size": [1, 1],
             "portal": {"to": "a"}},
            {"id": "c", "type": "object", "templateId": "t3", "pos": [108, 54], "size": [1, 1]},
            {"id": "d", "type": "object", "templateId": "t4", "pos": [104, 55], "size": [0, 1]},
            {"id": "e", "type": "object", "templateId": "t5", "pos": [12, 12], "size": [2, 1]},
            {"id": "p", "type": "npc", "pos": [106, 56], "size": [1, 1]},
        ],
        "npcTemplates": [
            {"name": "Horses", "stance": "skittish",
             "homes": [{"regionId": "hall", "count": 2}, {"regionId": "up", "count": 4},
                       {"regionId": "barn", "count": 1}]},
        ],
    }


AREA = [100, 50, 20, 16]


class Crop(unittest.TestCase):
    def setUp(self):
        self.place, self.used = places.crop(scenario(), AREA, {"gate": "Main range"})
        self.by = {r["name"]: r for r in self.place["regions"]}

    def test_regions_are_named_for_play_and_moved(self):
        self.assertEqual(list(self.by), ["Grounds", "Main range", "Hall",
                                         "Main range upper floor", "Loft"])
        self.assertEqual(self.by["Main range"]["position"], [4, 2])
        self.assertEqual(self.by["Loft"]["position"], self.by["Main range upper floor"]["position"])
        self.assertGreaterEqual(self.by["Loft"]["position"][0], 20)

    def test_openings_carry_their_side(self):
        self.assertEqual(self.by["Hall"]["openings"], [[4, 5, "w"]])

    def test_walls_are_ones_the_running_game_knows(self):
        self.assertEqual(self.by["Hall"]["wall"], "wood")
        stone, _ = places.crop(scenario(), AREA, wall="stone")
        self.assertEqual({r["wall"] for r in stone["regions"] if "wall" in r}, {"stone"})

    def test_objects_leave_doors_people_and_neighbours_behind(self):
        self.assertEqual([o[0] for o in self.place["objects"]], ["t1", "t2", "t3"])
        self.assertEqual([o[6] for o in self.place["objects"]], [1, 0, -1])

    def test_animals_stay_on_the_ground_floor(self):
        self.assertEqual(self.place["animals"][0]["homes"],
                         [{"region": self.by["Hall"]["id"], "count": 2}])

    def test_a_storey_without_stairs_is_refused(self):
        s = scenario()
        s["entities"] = [e for e in s["entities"] if "portal" not in e]
        with self.assertRaises(places.PlaceError):
            places.crop(s, AREA)

    def test_ground_with_no_building_is_refused(self):
        with self.assertRaises(places.PlaceError):
            places.crop(scenario(), [40, 40, 10, 10])

    def test_too_big_is_refused(self):
        with self.assertRaises(places.PlaceError):
            places.crop(scenario(), [0, 0, 100, 80])


class PackFiles(unittest.TestCase):
    META = {"id": "x", "kinds": ["inn"], "band": "medieval", "wealth": "modest"}

    def pack(self):
        s, pack = scenario(), places.Pack()
        place, used = places.crop(s, AREA)
        pack.add(self.META, place, used, s, {"t3": b"webp"})
        return pack

    def test_containers_ship_without_a_description(self):
        by = {t["name"]: t for t in self.pack().templates}
        self.assertNotIn("description", by["Oak chest"])
        self.assertIn("description", by["Stairs up"])
        self.assertNotIn("tags", by["Oak chest"])

    def test_write_and_read_back(self):
        pack = self.pack()
        with tempfile.TemporaryDirectory() as d:
            pack.write(d)
            again = places.Pack.read(d)
        self.assertEqual(again.places, pack.places)
        self.assertEqual(again.sprites, pack.sprites)
        self.assertEqual(places.check(again), [])

    def test_an_id_is_used_once(self):
        pack, s = self.pack(), scenario()
        place, used = places.crop(s, AREA)
        with self.assertRaises(places.PlaceError):
            pack.add(self.META, place, used, s, {})

    def test_check_names_a_bad_wall_a_stray_object_and_a_lost_sprite(self):
        pack = self.pack()
        pack.places = copy.deepcopy(pack.places)
        pack.places[0]["regions"][1]["wall"] = "timber"
        pack.places[0]["objects"][2][1] = 22
        pack.sprites.clear()
        text = "\n".join(places.check(pack))
        self.assertIn("a wall of 'timber'", text)
        self.assertIn("stands outside the place", text)
        self.assertIn("no sprite file", text)


class Real(unittest.TestCase):
    def test_an_eras_small_buildings_build_and_hold_their_trade(self):
        pack = places.Pack()
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(places.build_small(pack, "medieval", "modest", 1, d), [])
        self.assertEqual(places.check(pack), [])
        self.assertEqual(len(pack.places), len(places.SMALL["medieval"]))
        self.assertTrue(all(max(p["size"]) <= 28 for p in pack.places), "each fits one tile")
        by = {p["id"].split(".")[1]: {pack.templates[o[0]]["name"].lower() for o in p["objects"]}
              for p in pack.places}
        self.assertTrue(any("forge" in n for n in by["smithy"]), by["smithy"])
        self.assertTrue(any("oven" in n for n in by["bakery"]), by["bakery"])
        self.assertTrue(any("altar" in n for n in by["chapel"]), by["chapel"])


if __name__ == "__main__":
    unittest.main()
