"""Report 015, follow-up item 1: an elite wing whose master bedroom has no
one assigned to it fell the whole wing back to the old cutter (unfurnished,
doorless, `failures: none`). The master bedroom asked for a small grand
elite room for zero sleepers; every stored grand elite master bedroom is
large, past the band walk from small, and the recipes count their bed by
couples, so composing for zero couples gave no bed. A sleeping room nobody
sleeps in now asks again for its least bed. The four elite configurations
the review found now assemble every part and freeze an entry."""
import unittest

from worldgen import assembler, freeze
from worldgen import library as L

CONFIGS = (("merchant.house", "medieval"), ("ranch.courtyard", "modern"),
           ("station.research", "scifi"), ("agri.station", "scifi"))


class TestEliteWingsAssemble(unittest.TestCase):

    def test_the_four_elite_configurations(self):
        lib = L.load(L.LIB_DIR)
        for rid, band in CONFIGS:
            with self.subTest(recipe=rid):
                plan = freeze.freeze_plan(lib.buildings[rid], band, "elite", lib=lib,
                                          settlement="village")
                world, trace = freeze.layout(plan, 1)
                d = freeze.diagnose(world, trace)
                self.assertEqual(d["fallbacks"], {})
                self.assertTrue(all(p["assembled"] for p in d["parts"]), d["parts"])

    def test_gate_freezes_an_entry(self):
        r = freeze.gate("station.research", "scifi", "elite", 1)
        self.assertTrue(r["ok"], r["errors"])
        self.assertIsNotNone(r["entry"], r["entry_blocked"])


class TestTable(unittest.TestCase):

    def test_least_beds(self):
        self.assertEqual(assembler._EMPTY_BEDS["bedroom.master"], (0, 1))
        self.assertEqual(assembler._EMPTY_BEDS["bedroom"], (1, 0))


if __name__ == "__main__":
    unittest.main()
