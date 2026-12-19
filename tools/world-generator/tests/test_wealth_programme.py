"""Report 015: wealth changes a building's programme, not just its materials.
A wing room may carry ``minWealth`` (dropped below that tier) or
``maxWealth`` (dropped above it). The checker validates both fields and
checks every tier's programme; the wing design cuts the rooms at the
building's tier before the floors split; the shipped inn has 2, 3, 4 and 6
guest rooms over the four tiers, its extra chambers upstairs until the
upper storey would crowd; the castle
barracks grows a sergeant's room and more; and an elite inn freezes and
stamps back unchanged."""
import copy
import unittest

from worldgen import freeze
from worldgen import library as L
from worldgen import library_plan as LP
from worldgen.model import BuildingDesign

from tests.test_library_wings import GOOD_WING, bare, shipped


def errors_of(lib, wing):
    errs = []
    L._check_wing(lib, wing, errs.append, lambda m: None, lambda m: None)
    return errs


def gated_wing():
    w = copy.deepcopy(GOOD_WING)
    w["rooms"] = [
        {"name": "Chamber", "purpose": "bedroom", "share": "small"},
        {"name": "Parlour", "purpose": "living_room", "share": "small",
         "minWealth": "wealthy"},
        {"name": "Shed", "purpose": "storage", "share": "small",
         "maxWealth": "poor"}]
    w["connections"] = [["Chamber", "Parlour"], ["Chamber", "Shed"]]
    return w


def all_rooms(d):
    return list(d.rooms) + [r for s in d.upper for r in s.rooms]


class TestCheck(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.lib = bare()

    def test_a_gated_wing_checks_clean(self):
        self.assertEqual(errors_of(self.lib, gated_wing()), [])

    def test_an_unknown_tier_is_refused(self):
        w = gated_wing()
        w["rooms"][1]["minWealth"] = "rich"
        self.assertTrue(any("minWealth must be one of" in e
                            for e in errors_of(self.lib, w)))
        w = gated_wing()
        w["rooms"][2]["maxWealth"] = 2
        self.assertTrue(any("maxWealth must be one of" in e
                            for e in errors_of(self.lib, w)))

    def test_min_above_max_is_refused(self):
        w = gated_wing()
        w["rooms"][1]["maxWealth"] = "modest"
        self.assertTrue(any("is above its maxWealth" in e
                            for e in errors_of(self.lib, w)))

    def test_the_entrance_room_may_not_be_gated(self):
        w = gated_wing()
        w["rooms"][0]["minWealth"] = "modest"
        self.assertTrue(any("can't carry minWealth" in e
                            for e in errors_of(self.lib, w)))

    def test_a_room_reached_only_through_a_gated_one_is_refused_at_that_tier(self):
        w = gated_wing()
        w["rooms"].append({"name": "Closet", "purpose": "storage",
                           "share": "small"})
        w["connections"].append(["Parlour", "Closet"])
        errs = errors_of(self.lib, w)
        self.assertIn("wing test.chamber: room Closet can't be reached from "
                      "the entrance at poor", errs)
        self.assertNotIn("wing test.chamber: room Closet can't be reached "
                         "from the entrance at wealthy", errs)

    def test_a_tier_with_no_bed_is_refused(self):
        w = gated_wing()
        w["rooms"][0]["purpose"] = "living_room"
        w["rooms"][1]["purpose"] = "bedroom"
        self.assertIn("wing test.chamber: sleeps 'residents' but no room to "
                      "sleep in at poor", errors_of(self.lib, w))

    def test_nine_rooms_at_one_tier_is_refused_eight_at_each_is_not(self):
        w = gated_wing()
        for k in range(6):
            w["rooms"].append({"name": f"Store {k}", "purpose": "storage",
                               "share": "small", "minWealth": "modest"})
            w["connections"].append(["Chamber", f"Store {k}"])
        # poor holds 2 rooms, modest 7, wealthy and elite 8
        self.assertEqual(errors_of(self.lib, w), [])
        w["rooms"].append({"name": "Store 9", "purpose": "storage",
                           "share": "small", "minWealth": "elite"})
        w["connections"].append(["Chamber", "Store 9"])
        self.assertEqual(errors_of(self.lib, w),
                         ["wing test.chamber: one to eight rooms at elite"])

    def test_the_shipped_library_checks_clean(self):
        lib = shipped()
        errs = []
        for w in lib.wings.values():
            L._check_wing(lib, w, errs.append, lambda m: None, lambda m: None)
        self.assertEqual(errs, [])


class TestFits(unittest.TestCase):
    TIERS = ["poor", "modest", "wealthy", "elite"]

    def test_min_and_max(self):
        fits = L.wing_room_fits
        self.assertEqual([fits({"minWealth": "wealthy"}, t, self.TIERS)
                          for t in self.TIERS], [False, False, True, True])
        self.assertEqual([fits({"maxWealth": "modest"}, t, self.TIERS)
                          for t in self.TIERS], [True, True, False, False])
        self.assertEqual([fits({"minWealth": "modest", "maxWealth": "wealthy"},
                               t, self.TIERS)
                          for t in self.TIERS], [False, True, True, False])
        self.assertTrue(all(fits({}, t, self.TIERS) for t in self.TIERS))

    def test_an_ungated_wing_comes_back_as_it_is(self):
        self.assertIs(L.wing_at_tier(GOOD_WING, "poor", self.TIERS), GOOD_WING)

    def test_connections_to_dropped_rooms_go_with_them(self):
        w = L.wing_at_tier(gated_wing(), "modest", self.TIERS)
        self.assertEqual([r["name"] for r in w["rooms"]], ["Chamber"])
        self.assertEqual(w["connections"], [])


class TestDesign(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.lib = shipped()

    def design(self, wing, wealth, cap=4, **kw):
        b = BuildingDesign(name="P1", wealth=wealth)
        return LP.wing_design(self.lib, wing, "Wing", b, "medieval", cap, **kw)

    def test_a_room_is_dropped_below_its_tier(self):
        names = {t: sorted(r.name for r in all_rooms(self.design(gated_wing(), t)))
                 for t in self.lib.tiers}
        self.assertEqual(names, {"poor": ["Chamber", "Shed"],
                                 "modest": ["Chamber"],
                                 "wealthy": ["Chamber", "Parlour"],
                                 "elite": ["Chamber", "Parlour"]})

    def test_the_tier_argument_overrides_the_buildings(self):
        d = self.design(gated_wing(), "poor", tier="elite")
        self.assertIn("Parlour", [r.name for r in all_rooms(d)])
        self.assertEqual(d.programme_tier, "elite")

    def test_no_building_gates_at_modest(self):
        d = LP.wing_design(self.lib, gated_wing(), "Wing", None, "medieval", 1)
        self.assertEqual([r.name for r in all_rooms(d)], ["Chamber"])
        self.assertEqual(d.programme_tier, "modest")

    def test_the_inn_has_two_three_four_and_six_guest_rooms(self):
        inn = self.lib.wings["sleeping.inn"]
        got = {}
        for t in self.lib.tiers:
            d = self.design(inn, t, cap=2)
            got[t] = sum(1 for r in all_rooms(d) if r.use == "guest_room")
            # the keepers stay by the door, the guest rooms go upstairs — but
            # an upper storey is asked for fewer rooms than the ground holds,
            # so the last extra chambers stay by the landing
            down = ["Landing", "Keepers' chamber"] + {
                "modest": ["Guest chamber 2"],
                "wealthy": ["Guest chamber 2", "Guest chamber 3"],
                "elite": ["Guest chamber 3", "Guest chamber 4",
                          "Guest chamber 5"]}.get(t, [])
            self.assertEqual([r.name for r in d.rooms], down, t)
            self.assertTrue(all(r.use == "guest_room" for r in d.upper[0].rooms), t)
            self.assertEqual(len(d.upper[0].rooms), 2 if t != "elite" else 3, t)
        self.assertEqual(got, {"poor": 2, "modest": 3, "wealthy": 4, "elite": 6})

    def test_the_barracks_grows_with_the_castle_not_with_its_own_step(self):
        w = self.lib.wings["castle.barracks"]
        got = {t: sorted(r.name for r in all_rooms(self.design(w, t)))
               for t in self.lib.tiers}
        self.assertEqual(got["modest"], ["Armoury", "Barracks room"])
        self.assertEqual(got["wealthy"], ["Armoury", "Barracks room",
                                          "Sergeant's room"])
        self.assertEqual(got["elite"], ["Armoury", "Barracks room",
                                        "Barracks room 2", "Guardroom",
                                        "Sergeant's room"])
        # furnished a step down (design 8.3), programmed at the castle's tier
        d = self.design(w, "elite")
        self.assertEqual((d.wealth, d.programme_tier), ("wealthy", "elite"))


class TestFixtures(unittest.TestCase):
    """The re-frozen wealthy inn fixture places all four of its guest rooms
    (two of them by the landing), and sleeps more than the modest one."""

    def test_the_wealthy_inn_fixture_has_four_guest_rooms(self):
        from tests.test_stamp import fixture
        e = fixture("inn.courtyard.medieval.wealthy.village.1")
        inn = next(w for w in e["wings"] if w["wing"] == "sleeping.inn")
        names = [x.get("name") for st in inn["storeys"] for x in st["rooms"]]
        self.assertEqual(sorted(n for n in names
                                if n.startswith(("Guest", "Best"))),
                         ["Best chamber", "Guest chamber", "Guest chamber 2",
                          "Guest chamber 3"])
        modest = fixture("inn.courtyard.medieval.modest.village.1")
        self.assertGreater(e["sleeps"]["singles"], modest["sleeps"]["singles"])


class TestFreezeStamp(unittest.TestCase):
    """An elite inn freezes with its six guest chambers, and stamps back
    unchanged."""

    @classmethod
    def setUpClass(cls):
        cls.gate = freeze.gate("inn.courtyard", "medieval", "elite", 1)

    def test_the_elite_inn_freezes_clean_with_six_guest_rooms(self):
        r = self.gate
        self.assertTrue(r["ok"], r["errors"])
        self.assertIsNotNone(r["entry"], r.get("entry_blocked"))
        inn = next(w for w in r["entry"]["wings"] if w["wing"] == "sleeping.inn")
        uses = [x.get("use") or x.get("name") for st in inn["storeys"]
                for x in st["rooms"]]
        names = [x.get("name") for st in inn["storeys"] for x in st["rooms"]]
        self.assertEqual(sum(1 for n in names if "chamber" in n.lower()
                             and "Keepers" not in n), 6, (names, uses))

    def test_the_elite_inn_stamps_back_unchanged(self):
        from tests.test_stamp import stamp_gate
        want = self.gate["entry"]
        self.assertIsNotNone(want)
        r = stamp_gate(want)
        self.assertTrue(r["stamped_calls"], "the compound was assembled live")
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual(r["fallbacks"], {})
        self.assertEqual(r["entry"], want)


if __name__ == "__main__":
    unittest.main()
