"""Report 015 Part 2 cause 3 (and its follow-up, "Fix first" item 3): a
recipe's outdoor programme reaches placement and emission. Every outdoor
item of the recipe is placed — whatever its ``between`` scope — from its own
purpose's family, under its own name, at the build's wealth tier; a spine
recipe's items stand on its block's open ground; a recipe enclosure keeps a
clear route between its wing entrances; and a stamped build carries the
same names and purposes as a live one."""
import os
import shutil
import tempfile
import unittest
from collections import deque
from unittest import mock

from worldgen import api, assembler, freeze, stamp
from worldgen import library as L
from worldgen import layout_compound as LC
from worldgen.model import Rect


_BUILDS = {}


def build(recipe, band, wealth, seed=1, spy_picks=False):
    """(world, ctx, ok, picks): the freeze plan of one configuration laid out
    and built once (cached per configuration); ``picks`` are the (piece id,
    tier) of every exact pick the build made, when ``spy_picks``."""
    key = (recipe, band, wealth, seed, spy_picks)
    if key in _BUILDS:
        return _BUILDS[key]
    lib = L.load()
    plan = freeze.freeze_plan(lib.buildings[recipe], band, wealth, lib=lib)
    trace, picks = [], []
    real = assembler._pick_exact

    def pick(ctx, purpose, piece, tier, cond, rng, sides=()):
        picks.append((id(piece), purpose, tier))
        return real(ctx, purpose, piece, tier, cond, rng, sides)
    tmp = tempfile.mkdtemp(prefix="worldgen-outdoor-")
    try:
        if spy_picks:
            with mock.patch.object(assembler, "_pick_exact", pick):
                s = api._layout_and_build(plan, seed=seed, out_dir=tmp,
                                          extra_exts=("floors",),
                                          emit=lambda *a, **k: None,
                                          trace=trace)
        else:
            s = api._layout_and_build(plan, seed=seed, out_dir=tmp,
                                      extra_exts=("floors",),
                                      emit=lambda *a, **k: None, trace=trace)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    world, ctx = trace[-1]
    _BUILDS[key] = (world, ctx, bool(s["ok"]), picks)
    return _BUILDS[key]


def compound(world, recipe):
    return next(c for c in world.compounds
                if getattr(c.compound, "from_recipe", None) == recipe)


class TestSelector(unittest.TestCase):
    """outdoor_programme reads every item, not only the first "all" one."""

    @classmethod
    def setUpClass(cls):
        _world, cls.ctx, _ok, _p = build("farmstead.industrial", "industrial",
                                         "poor")
        cls.lib = cls.ctx.lib

    def items(self, rid):
        return LC.outdoor_programme(self.ctx, self.lib.buildings[rid])

    def test_a_between_wings_item_keeps_its_family(self):
        self.assertEqual(self.items("farmstead.industrial"),
                         [{"name": "Farmyard", "purpose": "farmyard",
                           "family": "yard"}])
        self.assertEqual(LC._court_family(
            self.ctx, self.lib.buildings["farmstead.industrial"]), "yard")

    def test_every_item_is_read_in_order(self):
        self.assertEqual(
            [(i["name"], i["family"]) for i in self.items("ranch.courtyard")],
            [("Riding paddock", "yard"), ("Feed yard", "yard")])

    def test_a_recipe_without_items_and_an_unknown_purpose(self):
        self.assertEqual(self.items("clinic.spine"), [])
        got = LC.outdoor_programme(
            self.ctx, {"outdoor": [{"name": "Moat", "purpose": "moat"},
                                   {"purpose": "garden"}]})
        self.assertEqual(got, [
            {"name": "Moat", "purpose": "moat", "family": "courtyard"},
            {"name": "Garden", "purpose": "garden", "family": "garden"}])

    def test_the_room_prefers_the_build_tier_and_a_new_record(self):
        room = LC._courtyard_room(self.ctx, "t", 11, 11, "courtyard", "elite")
        self.assertIn("elite", room["wealth"])
        room = LC._courtyard_room(self.ctx, "t", 11, 11, "courtyard", "poor")
        self.assertIn("poor", room["wealth"])
        first = LC._courtyard_room(self.ctx, "t", 7, 7, "yard", "poor")
        second = LC._courtyard_room(self.ctx, "t", 7, 7, "yard", "poor",
                                    avoid=[first["id"]])
        self.assertNotEqual(first["id"], second["id"])


class TestFarmyard(unittest.TestCase):
    """The industrial farm's farmyard (``between: "wings"``) is a yard, and a
    route joins the house's yard door to the sheds' entrance."""

    @classmethod
    def setUpClass(cls):
        cls.world, cls.ctx, cls.ok, _p = build("farmstead.industrial",
                                               "industrial", "poor")
        cls.comp = compound(cls.world, "farmstead.industrial")

    def test_the_build_is_clean(self):
        self.assertTrue(self.ok)
        m = self.world.metrics
        self.assertEqual(m["region_overlaps"], [])
        self.assertEqual(m["object_overlaps"], [])
        self.assertEqual(m["reachability"], 1.0)

    def test_the_farmyard_is_a_yard_under_its_name(self):
        self.assertEqual(len(self.comp.courts), 1)
        c = self.comp.courts[0]
        self.assertEqual(c["room"]["family"], "yard")
        self.assertEqual((c["name"], c["purpose"], c["tier"]),
                         ("Farmyard", "farmyard", "poor"))
        self.assertIn("poor", c["room"]["wealth"])
        names = {r.name for r in self.world.regions}
        self.assertIn(f"{self.comp.name} Farmyard", names)
        self.assertNotIn(f"{self.comp.name} Courtyard", names)

    def test_a_clear_route_joins_the_wing_entrances(self):
        start, targets = LC.wing_entrance_cells(self.comp)
        self.assertIsNotNone(start)
        self.assertTrue(targets)
        path = set()
        for r in self.comp.paths:
            path |= set(r.cells())
        solid = set(self.world.solid_walls)
        self.assertFalse(path & solid, "a piece stands on the route")
        # the path cells alone join the gate door to every wing entrance
        seen, todo = {start}, deque([start])
        while todo:
            x, y = todo.popleft()
            for nb in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if nb in path and nb not in seen:
                    seen.add(nb)
                    todo.append(nb)
        for t in targets:
            self.assertIn(t, seen)
        for i, a in enumerate(self.comp.paths):
            for b in self.comp.paths[i + 1:]:
                self.assertFalse(a.intersects(b), (a, b))


class TestRanchSecondPlacement(unittest.TestCase):
    """The ranch's riding paddock and feed yard both stand in the yard, each
    under its own name, and emission picks their pieces at the build's tier,
    not the record's highest."""

    @classmethod
    def setUpClass(cls):
        cls.world, cls.ctx, cls.ok, cls.picks = build(
            "ranch.courtyard", "modern", "poor", spy_picks=True)
        cls.comp = compound(cls.world, "ranch.courtyard")

    def test_both_items_are_placed_apart(self):
        self.assertTrue(self.ok)
        self.assertEqual([c["name"] for c in self.comp.courts],
                         ["Riding paddock", "Feed yard"])
        rects = [Rect(c["at"][0], c["at"][1], *c["room"]["size"])
                 for c in self.comp.courts]
        self.assertFalse(rects[0].intersects(rects[1]))
        for c in self.comp.courts:
            self.assertEqual(c["room"]["family"], "yard")
            self.assertTrue(self.comp.courtyard.contains_rect(
                Rect(c["at"][0], c["at"][1], *c["room"]["size"])))
        self.assertNotEqual(self.comp.courts[0]["room"]["id"],
                            self.comp.courts[1]["room"]["id"])

    def test_each_item_emits_its_own_region_and_pieces(self):
        for c in self.comp.courts:
            name = f"{self.comp.name} {c['name']}"
            reg = next((r for r in self.world.regions if r.name == name), None)
            self.assertIsNotNone(reg, name)
            self.assertEqual(reg.kind, "yard")
            self.assertEqual((reg.rect.x, reg.rect.y), tuple(c["at"]))
            objs = [o for o in self.world.objects if o.region == name]
            self.assertTrue(objs, name)
            for o in objs:
                self.assertTrue(reg.rect.contains_cell(o.pos))

    def test_emission_picks_at_the_build_tier(self):
        pieces = {id(p) for c in self.comp.courts
                  for p in c["room"].get("pieces") or []}
        tiers = {t for (pid, _purpose, t) in self.picks if pid in pieces}
        self.assertEqual(tiers, {"poor"})


class TestGrowTerrace(unittest.TestCase):
    """The agri station's grow terrace stands on the spine block's open
    ground, off the parts and the corridor."""

    @classmethod
    def setUpClass(cls):
        cls.world, cls.ctx, cls.ok, _p = build("agri.station", "scifi",
                                               "modest")
        cls.comp = compound(cls.world, "agri.station")

    def test_the_terrace_is_placed_and_emitted(self):
        self.assertTrue(self.ok)
        self.assertEqual(len(self.comp.courts), 1)
        c = self.comp.courts[0]
        self.assertEqual((c["name"], c["purpose"], c["room"]["family"]),
                         ("Grow terrace", "garden", "garden"))
        r = Rect(c["at"][0], c["at"][1], *c["room"]["size"])
        for b in self.comp.parts:
            self.assertFalse(r.intersects(b.layout.rect))
        for k in self.comp.corridors:
            self.assertFalse(r.intersects(k.rect))
        names = {x.name for x in self.world.regions}
        self.assertIn(f"{self.comp.name} Grow terrace", names)
        self.assertEqual(self.world.metrics["region_overlaps"], [])
        self.assertEqual(self.world.metrics["reachability"], 1.0)


class TestStampedOutdoor(unittest.TestCase):
    """stamp.outdoor reads every frozen item with its name and purpose; an
    older entry's unnamed item takes the recipe's at the same place."""

    def setUp(self):
        _w, ctx, _ok, _p = build("farmstead.industrial", "industrial", "poor")
        self.ids = {r["id"]: r for r in ctx.rooms}

    def test_every_item_with_its_name(self):
        entry = {"outdoor": [
            {"name": "Riding paddock", "purpose": "paddock",
             "room": "yard.large.a.roomy.flush", "at": [3, 4]},
            {"name": "Feed yard", "purpose": "farmyard",
             "room": "yard.medium.b.tight.flush", "at": [3, 18], "turn": 1}]}
        got = stamp.outdoor(entry, (10, 20), self.ids, None, "poor")
        self.assertEqual([(c["name"], c["purpose"], c["at"], c["tier"])
                          for c in got],
                         [("Riding paddock", "paddock", (13, 24), "poor"),
                          ("Feed yard", "farmyard", (13, 38), "poor")])
        self.assertEqual(got[1]["room"]["id"], "yard.medium.b.tight.flush")

    def test_an_unnamed_item_takes_the_recipes(self):
        entry = {"outdoor": [{"room": "garden.small.a.roomy.flush",
                              "at": [0, 0]}]}
        prog = [{"name": "Grow terrace", "purpose": "garden",
                 "family": "garden"}]
        got = stamp.outdoor(entry, (0, 0), self.ids, prog, "modest")
        self.assertEqual((got[0]["name"], got[0]["purpose"]),
                         ("Grow terrace", "garden"))


class TestStampedBuild(unittest.TestCase):
    """A stamped ranch carries both outdoor rooms, their names and purposes,
    and the route; freezing it again gives the entry back."""

    def test_the_ranch_round_trips_with_both_items(self):
        from tests.test_stamp import stamp_gate
        r = freeze.gate("ranch.courtyard", "modern", "poor", 1)
        self.assertTrue(r["ok"], r["errors"])
        entry = r["entry"]
        self.assertIsNotNone(entry, r["entry_blocked"])
        self.assertEqual([(o["name"], o.get("purpose"))
                          for o in entry["outdoor"]],
                         [("Riding paddock", "paddock"),
                          ("Feed yard", "farmyard")])
        again = stamp_gate(entry)
        self.assertTrue(again["stamped_calls"])
        self.assertTrue(again["ok"], again["errors"])
        self.assertEqual(again["entry"], entry)


if __name__ == "__main__":
    unittest.main()
