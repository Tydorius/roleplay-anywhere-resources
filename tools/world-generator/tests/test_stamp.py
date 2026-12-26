"""bl-03: the stamp path (design 14). A recipe compound with a fitting built
entry stands exactly as the entry froze it — every part, room, door and
stair where the entry has them — and its pieces are resolved for this world.
The proof is the round trip: each of the seven entries frozen from real
builds (tests/fixtures/built) is stamped into its own harness world, the
build passes the freeze gate (validator clean, nothing dropped), and freezing
the stamped build gives the entry back unchanged. Then the misses: a world
with no fitting entry, or with built buildings switched off, assembles live
and says why."""
import argparse
import copy
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from worldgen import freeze
from worldgen import library as L
from worldgen import stamp
from worldgen.model import Rect

BUILT_FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "fixtures", "built")


def fixture(name):
    with open(os.path.join(BUILT_FIXTURES, f"entry-{name}.json"),
              encoding="utf-8") as f:
        return json.load(f)


_REAL_LOAD = L.load


def with_built(*entries):
    """``library.load`` patched to hold ``entries``, and none of the shipped
    ones, as its built entries."""
    def load(*a, **k):
        lib = _REAL_LOAD(*a, **k)
        lib.built = {}
        for e in entries:
            lib.built[e["id"]] = copy.deepcopy(e)
        return lib
    return mock.patch.object(L, "load", load)


def stamp_gate(entry, seed=None, spy=None):
    """The freeze gate run on the entry's own configuration with the entry
    in the library: the gate's result, plus the compounds stamped."""
    calls = []
    from worldgen import layout_compound
    real = layout_compound._place_built

    def place(*a, **k):
        calls.append(a[1].name)
        return real(*a, **k)
    with with_built(entry), mock.patch.object(layout_compound, "_place_built", place):
        r = freeze.gate(entry["recipe"], entry["band"], entry["wealth"],
                        entry["seed"] if seed is None else seed,
                        settlement=entry["settlement"], built=True)
    r["stamped_calls"] = calls
    return r


def without(entry, *keys):
    return {k: v for k, v in entry.items() if k not in keys}


class RoundTrip(object):
    """Stamp one fixture, gate the build, freeze it again."""
    NAMES = ()

    def check(self, name):
        want = fixture(name)
        r = stamp_gate(want)
        self.assertTrue(r["stamped_calls"], f"{name}: the compound was assembled live")
        self.assertTrue(r["ok"], f"{name}: {r['errors']}")
        self.assertEqual(r["validator_errors"], 0)
        self.assertTrue(all(p["wing_mode"] for p in r["parts"]), r["parts"])
        self.assertEqual(r["fallbacks"], {})
        self.assertIsNotNone(r["entry"], r["entry_blocked"])
        self.assertEqual(r["entry"], want)

    def test_round_trip(self):
        for name in self.NAMES:
            with self.subTest(name=name):
                self.check(name)


class TestRoundTripCourtyards(RoundTrip, unittest.TestCase):
    NAMES = ("inn.courtyard.medieval.modest.village.1",
             "inn.courtyard.medieval.wealthy.village.1")


class TestRoundTripCastle(RoundTrip, unittest.TestCase):
    NAMES = ("castle.courtyard.medieval.modest.village.1",
             "merchant.house.medieval.poor.village.1")


class TestRoundTripSpines(RoundTrip, unittest.TestCase):
    NAMES = ("agri.station.scifi.modest.village.1",
             "clinic.spine.modern.modest.village.1",
             "farmstead.industrial.industrial.modest.village.1")


class TestFreshPieces(unittest.TestCase):
    """The entry fixes the rooms, never the objects: another seed stamps the
    same building (the frozen entry is the same but for its seed) with its
    pieces resolved again for that world."""

    def test_other_seed_same_building(self):
        want = fixture("inn.courtyard.medieval.modest.village.1")
        r = stamp_gate(want, seed=2)
        self.assertTrue(r["stamped_calls"])
        self.assertTrue(r["ok"], r["errors"])
        self.assertIsNotNone(r["entry"], r["entry_blocked"])
        self.assertEqual(without(r["entry"], "id", "seed"),
                         without(want, "id", "seed"))


class TestMisses(unittest.TestCase):

    def test_too_few_beds_assembles_live(self):
        # the harness worlds house nobody, so the shortfall is made by the
        # entry's bed count dropping below zero residents
        e = fixture("clinic.spine.modern.modest.village.1")
        with mock.patch.object(stamp, "_capacity", lambda entry: -1):
            r = stamp_gate(e)
        self.assertEqual(r["stamped_calls"], [])
        self.assertTrue(r["ok"], r["errors"])

    def test_capacity(self):
        self.assertEqual(stamp._capacity({"sleeps": {"singles": 3, "couples": 2}}), 7)
        self.assertEqual(stamp._capacity({}), 0)

    def test_switched_off(self):
        e = fixture("clinic.spine.modern.modest.village.1")
        lib = L.load(L.LIB_DIR)
        plan = freeze.freeze_plan(lib.buildings[e["recipe"]], e["band"], e["wealth"],
                                  lib=lib, settlement=e["settlement"], built=True)
        plan["built"] = False
        import worldgen
        from worldgen import layout_compound
        calls = []
        real = layout_compound._place_built

        def place(*a, **k):
            calls.append(1)
            return real(*a, **k)
        with with_built(e), mock.patch.object(layout_compound, "_place_built", place):
            world = worldgen.run(plan, seed=1, extensions=("floors",))
        self.assertEqual(calls, [])
        self.assertEqual(world.stamped, {})

    def test_world_notes(self):
        e = fixture("clinic.spine.modern.modest.village.1")
        lib = L.load(L.LIB_DIR)
        plan = freeze.freeze_plan(lib.buildings[e["recipe"]], e["band"], e["wealth"],
                                  lib=lib, settlement=e["settlement"], built=True)
        import worldgen
        with with_built(e):
            world = worldgen.run(copy.deepcopy(plan), seed=1, extensions=("floors",))
        self.assertEqual(list(world.stamped.values()), [e["id"]])
        self.assertEqual(world.stamp_misses, {})
        wrong = dict(e, id="clinic.other", wealth="wealthy")
        with with_built(wrong):
            world = worldgen.run(copy.deepcopy(plan), seed=1, extensions=("floors",))
        self.assertEqual(world.stamped, {})
        self.assertEqual(len(world.stamp_misses), 1)
        self.assertIn("no built entry", next(iter(world.stamp_misses.values())))


def _shipped(entry):
    def test(self):
        from tests.test_compound_doors import door_problems
        lib = L.load(L.LIB_DIR)
        plan = freeze.freeze_plan(lib.buildings[entry["recipe"]], entry["band"],
                                  entry["wealth"], lib=lib,
                                  settlement=entry["settlement"], built=True)
        world, _trace = freeze.layout(plan, entry["seed"])
        self.assertEqual(list(world.stamped.values()), [entry["id"]])
        self.assertEqual(door_problems(world), [])
    return test


# One class per recipe: every entry the library ships is stamped into its own
# world, and every door it opens leads onto a room's free floor.
for _e in L.load(L.LIB_DIR).built.values():
    _name = "TestShipped_" + "".join(c if c.isalnum() else "_" for c in _e["recipe"])
    if _name not in globals():
        globals()[_name] = type(_name, (unittest.TestCase,), {})
    setattr(globals()[_name], f"test_{_e['band']}_{_e['wealth']}", _shipped(_e))
del _e


class TestHelpers(unittest.TestCase):

    def test_gate_side(self):
        e = {"footprint": [10, 8], "entrance": {"cell": [4, 0]}}
        self.assertEqual(stamp._gate_side(e), "south")
        e["entrance"]["cell"] = [4, 7]
        self.assertEqual(stamp._gate_side(e), "north")
        e["entrance"]["cell"] = [0, 3]
        self.assertEqual(stamp._gate_side(e), "west")
        e["entrance"]["cell"] = [9, 3]
        self.assertEqual(stamp._gate_side(e), "east")
        e["entrance"]["cell"] = [4, 4]
        self.assertIsNone(stamp._gate_side(e))

    def test_candidates_skip_retired_and_other_asks(self):
        class Lib:
            built = {}
        base = {"recipe": "r", "band": "b", "wealth": "modest", "settlement": "village"}
        Lib.built = {"a": dict(base, id="a"), "b": dict(base, id="b", retired=True),
                     "c": dict(base, id="c", wealth="poor"),
                     "d": dict(base, id="d", settlement="town")}
        self.assertEqual([e["id"] for e in stamp.candidates(Lib, "r", "b", "modest",
                                                             "village")], ["a"])

    def test_courtyard_rect(self):
        # a full-width wing stands on its own edge only, never on the sides
        e = {"footprint": [20, 16],
             "wings": [{"rect": [0, 0, 20, 5]}, {"rect": [0, 5, 6, 7]},
                       {"rect": [14, 5, 6, 7]}, {"rect": [6, 12, 8, 4]}]}
        self.assertEqual(stamp.courtyard_rect(e, (100, 50)),
                         Rect(106, 55, 8, 7))

    def test_settlement_of(self):
        class Z:
            kind = "farming village"
        self.assertEqual(stamp.settlement_of(Z), "village")
        Z.kind = "wilderness"
        self.assertEqual(stamp.settlement_of(Z), "hamlet")


class TestSwitch(unittest.TestCase):
    """bl-03b: a settings file records the built-buildings choice; the CLI's
    --no-built overrides it on generate and layout alike."""

    def test_make_and_check_carry_the_choice(self):
        from worldgen import settings
        self.assertIs(settings.make(mode="quick", idea="x")["built"], True)
        self.assertIs(settings.make(mode="quick", idea="x", built=False)["built"], False)
        old = {"kind": settings.KIND, "version": 1, "idea": "x"}
        self.assertIs(settings.check(old)["built"], True,
                      "an older settings file stamps built buildings")

    def test_the_file_rules_unless_the_flag_is_given(self):
        from worldgen import settings
        from worldgen.__main__ import _generate_args
        tmp = tempfile.mkdtemp(prefix="worldgen-built-settings-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        path = os.path.join(tmp, "settings.json")
        settings.write(path, settings.make(mode="quick", idea="a world", built=False))

        def ns(**kw):
            base = {"settings": path, "idea": None, "seed": None, "ext": [],
                    "library": None, "item_library": None, "room_assembler": None,
                    "no_floors": False, "basements": None, "built": None}
            base.update(kw)
            return argparse.Namespace(**base)

        self.assertIs(_generate_args(ns())["built"], False)
        settings.write(path, settings.make(mode="quick", idea="a world"))
        self.assertIs(_generate_args(ns())["built"], True)
        self.assertIs(_generate_args(ns(built=False))["built"], False)
        self.assertIs(_generate_args(ns(settings=None, idea="a world"))["built"], True)
        self.assertIs(_generate_args(ns(settings=None, idea="a world",
                                        built=False))["built"], False)

    def test_layout_flag_reaches_relayout(self):
        from worldgen import __main__ as cli
        seen = {}

        def relayout(*a, **k):
            seen.update(k)
            raise cli.api.Cancelled("stop")
        with mock.patch.object(cli.api, "relayout", relayout):
            cli.main(["layout", "--plan", "p.json", "--out", "o", "--no-built"])
            self.assertIs(seen["built"], False)
            cli.main(["layout", "--plan", "p.json", "--out", "o"])
            self.assertIs(seen["built"], True)


if __name__ == "__main__":
    unittest.main()
