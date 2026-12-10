"""A compound's wings rise no further than the height rules let them in the
settlement the compound stands in — and a zone that names no settlement (a
crossroads, farmland, a noble estate) stands outside every one. Before this
the layout raised KeyError: None for a recipe compound in such a zone: the
height table has no row for "no settlement"."""
import types
import unittest

from worldgen.layout_compound import _wing_cap
from worldgen.phases import STOREY_CAPS, _storey_cap

MEDIEVAL = types.SimpleNamespace(band="medieval")


class TestAWingOutsideEverySettlement(unittest.TestCase):
    def test_a_zone_that_names_no_settlement_takes_the_outside_cap(self):
        zone = types.SimpleNamespace(kind="crossroads")
        # the inn's row covers a hamlet, a village and the outside alike
        self.assertEqual(_wing_cap(MEDIEVAL, zone, "inn"), 2)
        # a kind with no row of its own takes the band's default
        self.assertEqual(_wing_cap(MEDIEVAL, zone, "no such kind"), 1)

    def test_it_does_not_raise(self):
        """the bug: KeyError: None from the height table's default row"""
        for kind in ("crossroads", "ruins", "farmland", "noble estate", ""):
            with self.subTest(zone=kind):
                _wing_cap(MEDIEVAL, types.SimpleNamespace(kind=kind), "inn")

    def test_every_band_caps_the_outside_as_its_table_says(self):
        zone = types.SimpleNamespace(kind="ruins")
        for band, table in STOREY_CAPS.items():
            with self.subTest(band=band):
                ctx = types.SimpleNamespace(band=band)
                self.assertEqual(_wing_cap(ctx, zone, "no such kind"),
                                 table["default"]["outside"])
                self.assertEqual(_wing_cap(ctx, zone, "inn"),
                                 _storey_cap(band, "inn", "outside"))


class TestAWingInsideASettlement(unittest.TestCase):
    def test_the_zone_names_the_settlement_by_its_biggest_size_word(self):
        """as before: only the zone that names none is new"""
        for kind, size in (("village crossroads", "village"), ("hamlet", "hamlet"),
                           ("a town by the river", "town"), ("city", "city"),
                           ("a village in a town's shadow", "town")):
            with self.subTest(kind=kind):
                zone = types.SimpleNamespace(kind=kind)
                self.assertEqual(_wing_cap(MEDIEVAL, zone, "no such kind"),
                                 STOREY_CAPS["medieval"]["default"][size])


if __name__ == "__main__":
    unittest.main()
