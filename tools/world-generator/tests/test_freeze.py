"""The freeze harness and the build gate (bl-02a, design 14): the smallest
plan builds every recipe from its gate part alone — wings, storeys and cellar
included, with no model call — and the gate pushes that plan through the
builder and the validator. A clean recipe passes, a known gap fails (a
compound wing falls back from wing mode and an upper floor is then
unreachable on foot), the run trace pairs each attempt with its assembler
context, and the CLI exits nonzero when any configuration fails. Nothing
here freezes anything: library/built stays absent, and the wing fallbacks
and the unreachable floors are the next brief's to fix."""
import contextlib
import copy
import io
import unittest

import worldgen
from worldgen import __main__ as wgmain
from worldgen import freeze, library as L

from tests.test_recipe_compounds import inn_plan


def shipped():
    return L.load(L.LIB_DIR)


class TestHarness(unittest.TestCase):
    def test_every_recipe_builds_from_its_gate_alone(self):
        lib = shipped()
        for rid, recipe in lib.buildings.items():
            for band in recipe.get("bands") or []:
                before = copy.deepcopy(recipe)
                plan = freeze.freeze_plan(recipe, band, "modest", lib=lib)
                self.assertEqual(recipe, before,
                                 f"{rid}: freeze_plan mutated the recipe")
                world = worldgen.run(plan, seed=1, extensions=("floors",),
                                     room_assembler=True)
                comp = next((c for c in world.compounds
                             if getattr(c.compound, "from_recipe", None) == rid),
                            None)
                self.assertIsNotNone(comp,
                                     f"{rid} [{band}]: no compound from the recipe")
                # not one part per wing: a wing can lose a part at this
                # wealth and seed (agri.station drops an agri.dome —
                # "no slot placed it"), a gap the gate reports; what must
                # hold is that the recipe built at all
                self.assertTrue(comp.parts, f"{rid} [{band}]: no parts")


class TestGate(unittest.TestCase):
    def test_a_clean_recipe_passes(self):
        r = freeze.gate("merchant.house", "medieval", "modest", 1)
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual(r["errors"], [])

    def test_a_wing_fallbacks_upper_floor_cannot_be_reached(self):
        # the known gap: the gate part's wing falls back from wing mode to
        # a plain build, and an upper floor is then unreachable on foot in
        # the built scenario — flip this test when a compound wing's upper
        # floor can be reached
        r = freeze.gate("farmstead.l", "medieval", "modest", 1)
        self.assertFalse(r["ok"])
        self.assertTrue(any("cannot be reached on foot" in e
                            for e in r["errors"]), r["errors"])
        gate_part = next(p for p in r["parts"] if p["name"] == "farmstead.l gate")
        self.assertIs(gate_part["wing_mode"], False)


class TestTrace(unittest.TestCase):
    def test_the_trace_pairs_each_attempt_with_its_world(self):
        plan = inn_plan()
        plan["extensions"] = ["floors"]
        trace = []
        world = worldgen.run(plan, seed=1, room_assembler=True, trace=trace)
        self.assertTrue(trace)
        self.assertIs(trace[-1][0], world)
        self.assertIsInstance(trace[-1][1].cache, dict)

    def test_the_context_is_none_with_the_assembler_off(self):
        plan = inn_plan()
        plan["extensions"] = ["floors"]
        trace = []
        worldgen.run(plan, seed=1, room_assembler=False, trace=trace)
        self.assertTrue(trace)
        self.assertIsNone(trace[-1][1])

    def test_run_without_a_trace_still_returns_the_world(self):
        plan = inn_plan()
        plan["extensions"] = ["floors"]
        world = worldgen.run(plan, seed=1, room_assembler=True)
        self.assertTrue(world.compounds)


class TestWingMode(unittest.TestCase):
    def test_the_merchant_wings_all_build_in_wing_mode(self):
        lib = shipped()
        r = freeze.diagnose(freeze.freeze_plan(lib.buildings["merchant.house"],
                                               "medieval", "modest", lib=lib), 1)
        self.assertTrue(r["parts"])
        for p in r["parts"]:
            self.assertIs(p["wing_mode"], True, p["name"])

    def test_the_farmstead_gate_part_fell_back(self):
        lib = shipped()
        r = freeze.diagnose(freeze.freeze_plan(lib.buildings["farmstead.l"],
                                               "medieval", "modest", lib=lib), 1)
        gate_part = next(p for p in r["parts"] if p["name"] == "farmstead.l gate")
        self.assertIs(gate_part["wing_mode"], False)


class TestCli(unittest.TestCase):
    def cli(self, recipe):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = wgmain.main(["library", "freeze", "--recipe", recipe,
                              "--wealth", "modest", "--seed", "1"])
        return rc, out.getvalue()

    def test_a_failing_recipe_fails_the_command(self):
        rc, text = self.cli("farmstead.l")
        self.assertEqual(rc, 1)
        self.assertTrue(text.endswith("freeze: 0 of 1 build clean\n"), text)

    def test_a_clean_recipe_passes_the_command(self):
        rc, text = self.cli("merchant.house")
        self.assertEqual(rc, 0)
        self.assertTrue(text.endswith("freeze: 1 of 1 build clean\n"), text)


if __name__ == "__main__":
    unittest.main()
