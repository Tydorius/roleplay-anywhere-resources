"""Two bugs from the live Bramblewick Barony run, the first world built from
the editor (2026-11-02). Thornrose Court is an enclosure with the Old Hall
inside and an East Wing and West Wing attached to its sides; the builder
refused the world.
- A part attached east or west of an inside part was counted into its host's
  row group twice, so the Old Hall shifted east by a West Wing and the East
  Wing went through the courtyard wall (its upper floor then fell off the map).
- The East Wing is a unit building whose design names a shared room
  "Corridor", and the unit layout adds its own "Corridor" spine: two regions
  named "East Wing Corridor".

A third bug, of the same family (Thornwick Hall, 2026-12-07): every wing was
centred on its host, and an east wing's overhang met a north wing's in the
corner beside the hall — the builder refused the world and nothing was
written. The wings are parted now, and a pair that cannot be parted is named
in the layout's own failures."""
import random
import unittest
from unittest import mock

from tests import util

from worldgen.layout_building import layout_building
from worldgen.layout_compound import _part_wings, _row_groups, _inside_rows, \
    compound_footprint, part_plans, place_compound
from worldgen.layout_map import tmap_of
from worldgen.model import CompoundPart, Rect, parse_plan


def _overlap(a, b):
    return not (a.x1 < b.x or b.x1 < a.x or a.y1 < b.y or b.y1 < a.y)


HOST = CompoundPart(building="Host", slot_kind="inside")


def _wing_group(host, east=(), west=(), over=(), under=()):
    """One hand-made placement group for _part_wings: the host part and its
    wings, each with the slot _row_groups gives it."""
    def wing(name, side):
        return CompoundPart(building=name, slot_kind="attached", host=host.building,
                            side=side)
    return {"part": host, "east": [wing(n, "east") for n in east],
            "west": [wing(n, "west") for n in west],
            "over": [wing(n, "north") for n in over],
            "under": [wing(n, "south") for n in under]}


class TestAttachedWings(unittest.TestCase):
    def setUp(self):
        self.plan = parse_plan(util.load_plan("live/bramblewick-barony.plan.json"))
        self.tmap = tmap_of(self.plan)
        self.zone, self.court = next((z, c) for z in self.plan.zones
                                     for c in (getattr(z, "compounds", None) or [])
                                     if c.name == "Thornrose Court")

    def test_each_attached_part_rides_once_with_its_host(self):
        plans = part_plans(self.zone, self.court, self.tmap)
        groups = _row_groups(_inside_rows(self.court)["middle"], plans)
        self.assertEqual([g["part"].building for g in groups], ["Old Hall"])
        g = groups[0]
        self.assertEqual([p.building for p in g["east"]], ["East Wing"])
        self.assertEqual([p.building for p in g["west"]], ["West Wing"])
        fp = {name: plans[name][2][plans[name][1]] for name in plans}
        self.assertEqual(g["width"], fp["Old Hall"][0] + fp["East Wing"][0] + fp["West Wing"][0])

    def test_the_wings_stay_inside_the_courtyard(self):
        w, h = compound_footprint(self.zone, self.court, self.tmap)
        out = place_compound(self.zone, self.court, Rect(0, 0, w, h), self.tmap,
                             random.Random(1), furnish=lambda b: None)
        self.assertEqual(out.failures, [])
        parts = {b.layout.design.name: b.lot for b in out.parts}
        for name in ("Old Hall", "East Wing", "West Wing"):
            with self.subTest(name):
                r, c = parts[name], out.courtyard
                self.assertTrue(c.x <= r.x and r.x1 <= c.x1 and c.y <= r.y and r.y1 <= c.y1,
                                f"{name} {r} leaves the courtyard {c}")
        names = sorted(parts)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                with self.subTest(pair=(a, b)):
                    self.assertFalse(_overlap(parts[a], parts[b]), f"{a} overlaps {b}")
        for corr in out.corridors:
            for name, r in parts.items():
                if name in ("Old Hall", "East Wing", "West Wing"):
                    self.assertFalse(_overlap(corr.rect, r), f"{name} overlaps {corr.name}")

    def test_a_design_room_called_corridor_is_the_spine(self):
        design = next(b for z in self.plan.zones for b in z.buildings if b.name == "East Wing")
        self.assertIn("Corridor", [r.name for r in design.rooms])
        b = layout_building(design, (0, 0), random.Random(1), self.tmap)
        names = [r.base_name for r in b.rooms]
        self.assertEqual(names.count("Corridor"), 1, names)
        self.assertIn("Common Room", names)
        self.assertIn("Linen Store", names)


class TestWingsOnPerpendicularSides(unittest.TestCase):
    def setUp(self):
        self.plan = parse_plan(util.load_plan("live/thornwick-hall-overlap.plan.json"))
        self.tmap = tmap_of(self.plan)
        self.zone, self.court = next((z, c) for z in self.plan.zones
                                     for c in (getattr(z, "compounds", None) or [])
                                     if c.name == "Thornwick Hall")

    def _place(self):
        w, h = compound_footprint(self.zone, self.court, self.tmap)
        return place_compound(self.zone, self.court, Rect(0, 0, w, h), self.tmap,
                              random.Random(1), furnish=lambda b: None)

    def test_the_real_estate_lays_out_with_no_part_on_another(self):
        out = self._place()
        self.assertEqual(out.failures, [])
        parts = {b.layout.design.name: b.lot for b in out.parts}
        names = sorted(parts)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                with self.subTest(pair=(a, b)):
                    self.assertFalse(_overlap(parts[a], parts[b]), f"{a} overlaps {b}")

    def test_the_estate_lays_out_with_no_region_overlap(self):
        world = util.build_world("live/thornwick-hall-overlap.plan.json")
        self.assertEqual(world.metrics.get("region_overlaps", []), [])
        self.assertEqual(world.metrics["errors"]["dropped"], [])
        for (what, why) in world.failures:
            with self.subTest(line=(what, why)):
                self.assertNotIn("overlap", f"{what} {why}".lower())

    def test_nothing_moves_when_no_wing_reaches_another(self):
        rects = {"Host": Rect(10, 10, 22, 15), "East Wing": Rect(32, 12, 11, 10),
                 "North Wing": Rect(8, 26, 25, 28)}
        g = _wing_group(HOST, east=("East Wing",), over=("North Wing",))
        self.assertEqual(_part_wings(rects, g, 5), [])
        self.assertEqual(rects, {"Host": Rect(10, 10, 22, 15),
                                 "East Wing": Rect(32, 12, 11, 10),
                                 "North Wing": Rect(8, 26, 25, 28)})

    def test_a_side_wing_no_taller_than_its_host_is_kept_to_its_hosts_length(self):
        rects = {"Host": Rect(10, 10, 22, 15), "East Wing": Rect(32, 18, 11, 10),
                 "North Wing": Rect(8, 26, 25, 28)}
        g = _wing_group(HOST, east=("East Wing",), over=("North Wing",))
        self.assertEqual(_part_wings(rects, g, 5), [])
        self.assertEqual(rects, {"Host": Rect(10, 10, 22, 15),
                                 "East Wing": Rect(32, 15, 11, 10),
                                 "North Wing": Rect(8, 26, 25, 28)})

    def test_a_taller_side_wing_makes_the_wings_above_and_below_slide(self):
        rects = {"Host": Rect(10, 10, 22, 15), "East Wing": Rect(32, 7, 11, 20),
                 "North Wing": Rect(8, 26, 25, 28)}
        g = _wing_group(HOST, east=("East Wing",), over=("North Wing",))
        self.assertEqual(_part_wings(rects, g, 5), [])
        self.assertEqual(rects, {"Host": Rect(10, 10, 22, 15),
                                 "East Wing": Rect(32, 7, 11, 20),
                                 "North Wing": Rect(7, 26, 25, 28)})

    def test_the_same_two_cases_on_the_other_three_sides(self):
        # the two cases above, mirrored across the host to west and to below
        scenes = [
            ("west above, kept to the host's length",
             (("West Wing", "west", Rect(-1, 18, 11, 10)),
              ("North Wing", "over", Rect(9, 26, 25, 28))),
             {"West Wing": Rect(-1, 15, 11, 10)}),
            ("west above, the wing above slides",
             (("West Wing", "west", Rect(-1, 7, 11, 20)),
              ("North Wing", "over", Rect(9, 26, 25, 28))),
             {"North Wing": Rect(10, 26, 25, 28)}),
            ("east below, kept to the host's length",
             (("East Wing", "east", Rect(32, 7, 11, 10)),
              ("South Wing", "under", Rect(8, -19, 25, 28))),
             {"East Wing": Rect(32, 10, 11, 10)}),
            ("east below, the wing below slides",
             (("East Wing", "east", Rect(32, 8, 11, 20)),
              ("South Wing", "under", Rect(8, -19, 25, 28))),
             {"South Wing": Rect(7, -19, 25, 28)}),
            ("west below, kept to the host's length",
             (("West Wing", "west", Rect(-1, 7, 11, 10)),
              ("South Wing", "under", Rect(9, -19, 25, 28))),
             {"West Wing": Rect(-1, 10, 11, 10)}),
            ("west below, the wing below slides",
             (("West Wing", "west", Rect(-1, 8, 11, 20)),
              ("South Wing", "under", Rect(9, -19, 25, 28))),
             {"South Wing": Rect(10, -19, 25, 28)}),
        ]
        for (label, wings, moved) in scenes:
            with self.subTest(label):
                rects = {"Host": Rect(10, 10, 22, 15)}
                slots = {}
                for (name, slot, r) in wings:
                    rects[name] = r
                    slots[slot] = slots.get(slot, ()) + (name,)
                g = _wing_group(HOST, **slots)
                self.assertEqual(_part_wings(rects, g, 5), [])
                for (name, _slot, r) in wings:
                    self.assertEqual(rects[name], moved.get(name, r), name)

    def test_a_slide_past_the_clear_margin_is_not_made(self):
        rects = {"Host": Rect(10, 10, 22, 15), "North Wing": Rect(0, 26, 40, 10),
                 "East Wing": Rect(32, 5, 11, 24)}
        g = _wing_group(HOST, east=("East Wing",), over=("North Wing",))
        self.assertEqual(_part_wings(rects, g, 5),
                         [("East Wing", "North Wing")])
        self.assertEqual(rects, {"Host": Rect(10, 10, 22, 15),
                                 "North Wing": Rect(0, 26, 40, 10),
                                 "East Wing": Rect(32, 5, 11, 24)})

    def test_a_wing_that_cannot_be_parted_is_reported(self):
        rects = {"Host": Rect(10, 10, 22, 15), "North Wing": Rect(0, 26, 40, 10),
                 "East Wing": Rect(32, 5, 11, 24), "West Wing": Rect(-1, 5, 11, 24)}
        g = _wing_group(HOST, east=("East Wing",), west=("West Wing",),
                        over=("North Wing",))
        self.assertEqual(_part_wings(rects, g, 5),
                         [("East Wing", "North Wing"), ("West Wing", "North Wing")])
        self.assertEqual(rects, {"Host": Rect(10, 10, 22, 15),
                                 "North Wing": Rect(0, 26, 40, 10),
                                 "East Wing": Rect(32, 5, 11, 24),
                                 "West Wing": Rect(-1, 5, 11, 24)})

    def test_parts_that_overlap_are_named_in_failures(self):
        with mock.patch("worldgen.layout_compound._part_wings",
                        return_value=[("Solar Wing", "Kitchen Court")]):
            out = self._place()
        self.assertIn(("compound Thornwick Hall parts Solar Wing and Kitchen Court",
                       "their rects overlap"), out.failures)

    def test_an_estate_whose_parts_overlap_is_an_error(self):
        with mock.patch("worldgen.layout_compound._part_wings", return_value=[]):
            world = util.build_world("live/thornwick-hall-overlap.plan.json")
        self.assertEqual(world.metrics["errors"]["dropped"],
                         [{"what": "compound Thornwick Hall parts Solar Wing and Kitchen Court",
                           "reason": "their rects overlap"}])


if __name__ == "__main__":
    unittest.main()
