"""The freeze harness and the build gate (bl-02a, design 14): the smallest
plan builds every recipe from its gate part alone — wings, storeys and cellar
included, with no model call — and the gate pushes that plan through the
builder and the validator. A clean recipe passes, a known gap fails (a
compound wing falls back from wing mode and an upper floor is then
unreachable on foot), the run trace pairs each attempt with its assembler
context, and the command exits by what it judged. Nothing here freezes
anything: library/built stays as it is.

A layout of one recipe world costs 13–25 seconds, so the pipeline runs few:
the gate tests lay out two configurations, the command's own tests run over
canned results, and the trace tests use the village fixture."""
import contextlib
import copy
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

import worldgen
from worldgen import __main__ as wgmain
from worldgen import api, assembler, freeze, library as L

FIXTURES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "fixtures")
BUILT_FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "fixtures", "built")


def shipped():
    return L.load(L.LIB_DIR)


def village_plan():
    with open(os.path.join(FIXTURES, "village.json"), encoding="utf-8") as f:
        return json.load(f)


def first_difference(want, have, path="entry"):
    """The first place two entries differ, as one short line — dicts key for
    key, lists item for item — or None when they are equal. The fixtures are
    the truth: a difference is a wrong port, never a wrong fixture."""
    if isinstance(want, dict) and isinstance(have, dict):
        for k in want:
            if k not in have:
                return f"{path}: key {k!r} missing"
        for k in have:
            if k not in want:
                return f"{path}: extra key {k!r}"
        for k in want:
            diff = first_difference(want[k], have[k], f"{path}.{k}")
            if diff:
                return diff
        return None
    if isinstance(want, list) and isinstance(have, list):
        if len(want) != len(have):
            return f"{path}: {len(want)} items, not {len(have)}"
        for i, (a, b) in enumerate(zip(want, have)):
            diff = first_difference(a, b, f"{path}[{i}]")
            if diff:
                return diff
        return None
    return None if want == have else f"{path}: {want!r}, not {have!r}"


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
                # wealth and seed, a gap the gate reports; what must
                # hold is that the recipe built at all
                self.assertTrue(comp.parts, f"{rid} [{band}]: no parts")


class TestGate(unittest.TestCase):
    def test_a_clean_recipe_passes(self):
        r = freeze.gate("merchant.house", "medieval", "modest", 1)
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual(r["errors"], [])
        self.assertTrue(r["zip"], "a clean build ships a zip")
        self.assertEqual(len(r["footprint"]), 2)
        self.assertTrue(r["parts"])
        for p in r["parts"]:
            self.assertIs(p["wing_mode"], True, p["name"])

    def test_a_plain_built_wing_builds_clean_with_its_upper_floor(self):
        # the gate part's wing fell back from wing mode to a plain build,
        # and its upper floor's build-time door then opened onto a wall —
        # the door now opens into floor, so the plain build ships too
        r = freeze.gate("farmstead.l", "medieval", "modest", 1)
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual(r["errors"], [])

    def test_a_storeys_build_time_door_opens_into_floor(self):
        # the four-storey keep: every upper storey's build-time door opens
        # into floor, so the builder's flood reaches each storey
        r = freeze.gate("castle.courtyard", "medieval", "modest", 1)
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual(r["errors"], [])

    def test_a_spines_parts_are_reached_through_their_own_doors(self):
        # a walled spine's parts open on their own front doors: the corridor
        # opens opposite each of them, and no part is left cut off
        r = freeze.gate("clinic.spine", "modern", "modest", 1)
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual(r["errors"], [])
        self.assertFalse(any("part" in f for f in r["failures"]), r["failures"])

    def test_the_agri_station_builds_clean_through_its_airlock(self):
        # 2026-12-19: the station enters through station.entry's airlock and
        # keeps one grow dome, with the crew support wing beside it
        r = freeze.gate("agri.station", "scifi", "modest", 1)
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual(r["errors"], [])
        self.assertEqual({p["name"] for p in r["parts"]},
                         {"agri.station gate", "agri.dome", "station.support",
                          "station.quarters"})


class TestEntry(unittest.TestCase):
    """The entry a configuration that builds clean yields (bl-02b-2): the
    seven real entries bl-02b-1 froze from this same code, reproduced key
    for key, and the elite builds whose parts the assembler gave up on,
    which yield no entry and say which part. One real build per
    configuration, made once for the class and shared by the tests."""

    SEVEN = [
        ("inn.courtyard", "medieval", "modest", 1),
        ("inn.courtyard", "medieval", "wealthy", 1),
        ("castle.courtyard", "medieval", "modest", 1),
        ("clinic.spine", "modern", "modest", 1),
        ("agri.station", "scifi", "modest", 1),
        ("farmstead.industrial", "industrial", "modest", 1),
        ("merchant.house", "medieval", "poor", 1),
    ]
    ABANDONED = [
        ("agri.station", "scifi", "elite", 1, "station.quarters"),
        ("ranch.courtyard", "modern", "elite", 1, "ranch.courtyard gate"),
        ("merchant.house", "medieval", "elite", 1, "merchant.living"),
    ]

    @classmethod
    def setUpClass(cls):
        cls.gates = {config: freeze.gate(*config) for config in cls.SEVEN}
        # these three elite builds abandoned a part until a master bedroom
        # with no one assigned learnt to ask for its least bed (report 015
        # follow-up item 1); with that retry off they abandon it again, which
        # keeps the refusal of an unassembled part under test
        with mock.patch.dict(assembler._EMPTY_BEDS, clear=True):
            cls.gates.update({c[:4]: freeze.gate(*c[:4])
                              for c in cls.ABANDONED})

    def test_the_seven_real_entries_are_reproduced(self):
        for rid, band, wealth, seed in self.SEVEN:
            with self.subTest(config=f"{rid} {band} {wealth} {seed}"):
                r = self.gates[(rid, band, wealth, seed)]
                self.assertTrue(r["ok"], r["errors"])
                self.assertEqual(r["settlement"], "village")
                path = os.path.join(
                    BUILT_FIXTURES,
                    f"entry-{rid}.{band}.{wealth}.{r['settlement']}.{seed}.json")
                with open(path, encoding="utf-8") as f:
                    want = json.load(f)
                diff = first_difference(want, r["entry"])
                self.assertIsNone(
                    diff, f"{rid} {band} {wealth} seed {seed}: {diff} "
                          "(the port is wrong, not the fixture)")

    def test_a_build_whose_part_was_not_assembled_yields_no_entry(self):
        for rid, band, wealth, seed, part in self.ABANDONED:
            with self.subTest(recipe=rid):
                r = self.gates[(rid, band, wealth, seed)]
                self.assertTrue(r["ok"], r["errors"])
                self.assertIsNone(r["entry"])
                self.assertTrue(
                    any(f"part {part}" in line
                        and "placed without a room record" in line
                        for line in r["entry_blocked"]),
                    r["entry_blocked"])

    def test_an_entrance_opens_outward_only_once(self):
        e = self.gates[("inn.courtyard", "medieval", "modest", 1)]["entry"]
        doors = [d for w in e["wings"] for st in w["storeys"]
                 for d in st["doors"]]
        cells = [c for d in doors for c in d["cells"]]
        self.assertNotIn(e["entrance"]["cell"], cells)
        # report 015: the courtyard door off the Taproom's corner
        self.assertIn({"a": "Taproom", "b": None, "cells": [[24, 6]]}, doors)


class TestEntryRefusals(unittest.TestCase):
    """Builds the entry cannot carry, each refused whole and named (bl-02b-3,
    bl-02b-4): a bulkhead-only cellar, whose plane is sized to the part's lot
    and may start elsewhere than the part; a part the recipe's wings do not
    name, which has no wing id to carry; and a zone that names no settlement.
    One real layout of the inn, made once for the class; each test puts the
    world back as it found it."""

    @classmethod
    def setUpClass(cls):
        lib = shipped()
        cls.recipe = lib.buildings["inn.courtyard"]
        plan = freeze.freeze_plan(cls.recipe, "medieval", "modest", lib=lib)
        cls.world, _trace = freeze.layout(plan, 1)
        cls.compound = next(c for c in cls.world.compounds
                            if c.compound.from_recipe == "inn.courtyard")
        cls.lib = L.load()

    def entry(self):
        return freeze.entry(self.world, self.recipe, "medieval", "modest", 1, self.lib)

    def test_a_bulkhead_only_cellar_yields_no_entry(self):
        floors = [f for f in self.world.floors
                  if f.building == "inn.courtyard gate" and f.storey == 0]
        self.assertEqual(len(floors), 1, "the inn's cellar is its gate wing's")
        floor = floors[0]
        was = floor.main_is_bulkhead
        try:
            floor.main_is_bulkhead = True
            entry, reasons = self.entry()
        finally:
            floor.main_is_bulkhead = was
        self.assertIsNone(entry)
        self.assertEqual(reasons, ["part inn.courtyard gate storey 0: a bulkhead-only "
                                   "cellar's plane is not yet carried by the entry"])
        # and put back, the same world yields its entry again
        self.assertIsNotNone(self.entry()[0])

    def test_a_part_the_recipes_wings_do_not_name_yields_no_entry(self):
        wings = self.compound.compound.recipe_data["wings"]
        part = "stables.loft"
        self.assertIn(part, wings, "the recipe names the wing this part was built from")
        saved = wings[part]
        try:
            del wings[part]
            entry, reasons = self.entry()
        finally:
            wings[part] = saved
        self.assertIsNone(entry)
        self.assertEqual(reasons, [f"part {part}: the recipe's wings do not name it, "
                                   "so it has no wing id"])
        self.assertIsNotNone(self.entry()[0])

    def test_a_zone_that_names_no_settlement_yields_no_entry(self):
        """the settlement is read from the zone the build stands in"""
        kinds = self.world.zone_kinds
        saved = kinds.get("Crossroads")
        try:
            kinds["Crossroads"] = "ruins"
            entry, reasons = self.entry()
        finally:
            kinds["Crossroads"] = saved
        self.assertIsNone(entry)
        self.assertEqual(reasons, ["zone 'Crossroads' names no settlement, so the "
                                   "entry cannot say which height its wings were "
                                   "built for"])
        self.assertIsNotNone(self.entry()[0])


class TestSettlement(unittest.TestCase):
    """An entry names the settlement it was built in (bl-02b-4): the height
    rules cap a wing by the size of the settlement it stands in, so the same
    recipe is a different building in a town — and before, both builds took
    one id. One real build of the merchant house in a town, made once for the
    class."""

    @classmethod
    def setUpClass(cls):
        cls.town = freeze.gate("merchant.house", "medieval", "poor", 1,
                               settlement="town")

    def test_a_town_build_names_its_town(self):
        r = self.town
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual(r["settlement"], "town")
        self.assertEqual(r["entry"]["settlement"], "town")
        self.assertEqual(r["entry"]["id"], "merchant.house.medieval.poor.town.s1")

    def test_the_living_wing_rises_a_storey_in_a_town(self):
        """the same recipe, wealth and seed: one storey in the village entry,
        two in the town's"""
        village = staged_entry("merchant.house", "medieval", "poor", 1)
        town = self.town["entry"]

        def storeys(entry):
            return {w["part"]: len(w["storeys"]) for w in entry["wings"]}
        self.assertEqual(storeys(village),
                         {"merchant.house gate": 1, "merchant.living": 1})
        self.assertEqual(storeys(town),
                         {"merchant.house gate": 1, "merchant.living": 2})

    def test_a_size_that_is_none_is_refused_before_anything_is_built(self):
        with self.assertRaises(ValueError) as caught:
            freeze.freeze_plan(shipped().buildings["merchant.house"], "medieval",
                               "poor", settlement="farm")
        self.assertEqual(str(caught.exception), "no settlement size 'farm' "
                                                 "(sizes: city, town, village, hamlet)")


def staged_entry(recipe, band, wealth, seed):
    """One of the fixtures bl-02b-1 froze, renamed to another tag: an entry
    in memory the checker passes, with no build behind it."""
    with open(os.path.join(BUILT_FIXTURES,
                           f"entry-{recipe}.{band}.{wealth}.village.1.json"),
              encoding="utf-8") as f:
        e = json.load(f)
    e["id"], e["seed"] = f"{recipe}.{band}.{wealth}.{e['settlement']}.s{seed}", seed
    return e


class TestWrite(unittest.TestCase):
    """``freeze.write`` over entries staged in memory into a temporary
    folder: the files it leaves, the merge, and what the checker refuses
    or only warns about."""

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="worldgen-freeze-write-")
        self.addCleanup(shutil.rmtree, self.folder, True)

    def load(self, name, folder=None):
        with open(os.path.join(folder or self.folder, name),
                  encoding="utf-8") as f:
            return json.load(f)

    def fresh(self):
        """A staging folder no test has touched."""
        return tempfile.mkdtemp(prefix="worldgen-freeze-write-")

    def staged(self, folder, name, built, text=None):
        """A file as a hand edit leaves it: ``text`` as it stands, or
        ``built`` as the entries of ``{"built": [...]}``."""
        with open(os.path.join(folder, name), "w", encoding="utf-8",
                  newline="") as f:
            f.write(text if text is not None
                    else json.dumps({"built": built}, indent=2) + "\n")

    def bytes(self, folder, name):
        with open(os.path.join(folder, name), "rb") as f:
            return f.read()

    def test_one_file_per_band_holds_its_entries_sorted_by_id(self):
        a = staged_entry("merchant.house", "medieval", "poor", 2)
        b = staged_entry("inn.courtyard", "medieval", "modest", 2)
        c = staged_entry("clinic.spine", "modern", "modest", 2)
        folder = os.path.join(self.folder, "fresh")  # the write makes it
        out = freeze.write([a, b, c], folder)
        self.assertEqual([i for i, _ in out["written"]],
                         [a["id"], b["id"], c["id"]])
        self.assertEqual(out["refused"], [])
        self.assertEqual(sorted(os.listdir(folder)),
                         ["medieval.json", "modern.json"])
        self.assertEqual(self.load("medieval.json", folder),
                         {"built": sorted([a, b], key=lambda e: e["id"])})
        self.assertEqual(self.load("modern.json", folder), {"built": [c]})

    def test_a_second_write_merges_into_the_file_and_keeps_its_entries(self):
        a = staged_entry("merchant.house", "medieval", "poor", 2)
        b = staged_entry("inn.courtyard", "medieval", "wealthy", 2)
        freeze.write([a], self.folder)
        out = freeze.write([b], self.folder)
        self.assertEqual([i for i, _ in out["written"]], [b["id"]])
        ids = [e["id"] for e in self.load("medieval.json")["built"]]
        self.assertEqual(ids, sorted([a["id"], b["id"]]))

    def test_the_same_id_with_other_content_is_refused_until_overwritten(self):
        a = staged_entry("merchant.house", "medieval", "poor", 2)
        other = copy.deepcopy(a)
        other["footprint"] = [a["footprint"][0], 66]
        freeze.write([a], self.folder)
        out = freeze.write([other], self.folder)
        self.assertEqual(out["written"], [])
        (bid, lines), = out["refused"]
        self.assertEqual(bid, a["id"])
        self.assertTrue(lines[0].startswith(f"built {a['id']}:"), lines)
        self.assertIn("other content", lines[0])
        self.assertEqual(self.load("medieval.json")["built"], [a])
        out = freeze.write([other], self.folder, overwrite=True)
        self.assertEqual([i for i, _ in out["written"]], [a["id"]])
        self.assertEqual(out["refused"], [])
        self.assertEqual(self.load("medieval.json")["built"], [other])

    def test_an_entry_the_checker_refuses_is_not_written(self):
        a = staged_entry("merchant.house", "medieval", "poor", 2)
        a["wealth"] = "opulent"
        out = freeze.write([a], self.folder)
        self.assertEqual(out["written"], [])
        (bid, lines), = out["refused"]
        self.assertEqual(bid, a["id"])
        self.assertTrue(any("wealth must be one of" in line for line in lines),
                        lines)
        self.assertEqual(os.listdir(self.folder), [])

    def test_an_entry_the_checker_only_warns_about_is_written(self):
        a = staged_entry("merchant.house", "medieval", "poor", 2)
        a["footprint"] = [a["footprint"][0], 66]
        out = freeze.write([a], self.folder)
        self.assertEqual(out["refused"], [])
        (bid, warnings), = out["written"]
        self.assertEqual(bid, a["id"])
        self.assertTrue(any("past 64 cells" in w for w in warnings), warnings)
        self.assertEqual(self.load("medieval.json")["built"], [a])

    # ---- what already stands in the folder (write-01: the review's F4)

    LEFT = ("medieval.json is left as it stands: something staged in it cannot "
            "be merged")
    UNREAD = ("cannot read: Expecting property name enclosed in double quotes: "
              "line 1 column 2 (char 1)")

    def bad_entry(self):
        """A real entry with one room reference that names no fixed room."""
        bad = staged_entry("inn.courtyard", "medieval", "modest", 2)
        bad["wings"][2]["storeys"][0]["rooms"][1]["room"] = "no.such.room"
        return bad

    def test_a_staged_file_that_is_not_json_is_reported_and_left_as_it_stands(
            self):
        """before write-01, the command ended in JSONDecodeError"""
        a = staged_entry("merchant.house", "medieval", "poor", 2)
        folder = self.fresh()
        self.staged(folder, "medieval.json", None, text="{not json")
        out = freeze.write([a], folder)
        self.assertEqual(out["written"], [])
        self.assertEqual(out["refused"], [(a["id"], [self.LEFT])])
        self.assertEqual(out["bad"], [("medieval.json", None, [self.UNREAD])])
        self.assertEqual(self.bytes(folder, "medieval.json"), b"{not json")

    def test_a_staged_file_whose_built_is_no_list(self):
        """before write-01: a TypeError, or — for an empty object — a silent
        overwrite of the file"""
        for text, shown in (('{"built": {}}', "{}"), ('{"built": "x"}', "'x'"),
                            ("[1, 2]", "[1, 2]")):
            with self.subTest(text=text):
                folder = self.fresh()
                self.staged(folder, "medieval.json", None, text=text)
                a = staged_entry("merchant.house", "medieval", "poor", 2)
                out = freeze.write([a], folder)
                self.assertEqual(out["written"], [])
                self.assertEqual(out["bad"], [("medieval.json", None, [
                    'a staged file is a JSON object whose "built" holds a '
                    f"list of entries, not {shown}"])])
                self.assertEqual(self.bytes(folder, "medieval.json"),
                                 text.encode("utf-8"))

    def test_a_staged_entry_with_no_string_id(self):
        """before write-01: a KeyError, or a TypeError"""
        for odd in ("a bare string", {"recipe": "merchant.house"},
                    {"id": ["x"]}, {"id": ""}):
            with self.subTest(entry=odd):
                folder = self.fresh()
                self.staged(folder, "medieval.json", [odd])
                a = staged_entry("merchant.house", "medieval", "poor", 2)
                out = freeze.write([a], folder)
                self.assertEqual(out["written"], [])
                self.assertEqual(out["bad"], [("medieval.json", None, [
                    f"an entry is no object with a string id, not {odd!r}"])])

    def test_an_id_staged_twice_in_one_file(self):
        """before write-01, the later one quietly took the first's place"""
        a = staged_entry("merchant.house", "medieval", "poor", 2)
        folder = self.fresh()
        self.staged(folder, "medieval.json", [a, copy.deepcopy(a)])
        b = staged_entry("inn.courtyard", "medieval", "modest", 2)
        out = freeze.write([b], folder)
        self.assertEqual(out["written"], [])
        self.assertEqual(out["bad"], [("medieval.json", a["id"],
                                       ["staged twice in medieval.json"])])
        self.assertEqual(out["refused"], [(b["id"], [self.LEFT])])

    def test_a_staged_entry_the_checker_refuses_is_not_carried_along(self):
        """before write-01, it was written back beside a good one, and the
        command said `written 1, refused 0`"""
        good = staged_entry("merchant.house", "medieval", "poor", 2)
        bad = self.bad_entry()
        folder = self.fresh()
        self.staged(folder, "medieval.json", [good, bad])
        before = self.bytes(folder, "medieval.json")
        c = staged_entry("castle.courtyard", "medieval", "modest", 2)
        out = freeze.write([c], folder)
        self.assertEqual(out["written"], [])
        self.assertEqual(out["refused"], [(c["id"], [self.LEFT])])
        (name, bid, lines), = out["bad"]
        self.assertEqual((name, bid), ("medieval.json", bad["id"]))
        chamber = repr("Keepers' chamber")
        self.assertEqual(lines, [
            f"built {bad['id']} wing sleeping.inn part sleeping.inn storey 0 "
            "room " + chamber + ": room 'no.such.room' is not in the room "
            "library",
            f"built {bad['id']}: sleeps {{'singles': 5, 'couples': 1}} is not "
            "the placed bedrooms' {'singles': 5, 'couples': 0}"])
        self.assertEqual(self.bytes(folder, "medieval.json"), before)

    def test_a_bad_staged_entry_is_reported_though_nothing_new_is_its_band(
            self):
        bad = self.bad_entry()
        folder = self.fresh()
        self.staged(folder, "medieval.json", [bad])
        c = staged_entry("clinic.spine", "modern", "modest", 2)
        out = freeze.write([c], folder)
        self.assertEqual([i for i, _ in out["written"]], [c["id"]])
        self.assertEqual(out["refused"], [])
        self.assertEqual([bid for _n, bid, _l in out["bad"]], [bad["id"]])
        self.assertEqual(sorted(os.listdir(folder)),
                         ["medieval.json", "modern.json"])
        self.assertEqual(self.load("medieval.json", folder)["built"], [bad])

    def test_overwrite_replaces_a_staged_entry_the_checker_refuses(self):
        bad = self.bad_entry()
        folder = self.fresh()
        self.staged(folder, "medieval.json", [bad])
        good = staged_entry("inn.courtyard", "medieval", "modest", 2)
        out = freeze.write([good], folder, overwrite=True)
        self.assertEqual([i for i, _ in out["written"]], [good["id"]])
        self.assertEqual(out["refused"], [])
        self.assertEqual(out["bad"], [])
        self.assertEqual(self.load("medieval.json", folder)["built"], [good])

    def test_a_comment_entry_stands_as_it_did(self):
        """an entry whose id opens with an underscore is the loader's own
        comment: kept, as before, and never checked"""
        note = {"id": "_note", "text": "a hand edit"}
        a = staged_entry("merchant.house", "medieval", "poor", 2)
        folder = self.fresh()
        self.staged(folder, "medieval.json", [note, a])
        b = staged_entry("inn.courtyard", "medieval", "modest", 2)
        out = freeze.write([b], folder)
        self.assertEqual(out["bad"], [])
        self.assertEqual([i for i, _ in out["written"]], [b["id"]])
        self.assertEqual(self.load("medieval.json", folder)["built"],
                         [note, b, a])

    def test_the_staged_file_is_written_with_lf_line_endings(self):
        """on Windows the file was written CRLF, and a file staged by hand
        stayed CRLF through a merge"""
        a = staged_entry("merchant.house", "medieval", "poor", 2)
        freeze.write([a], self.folder)
        raw = self.bytes(self.folder, "medieval.json")
        self.assertNotIn(b"\r", raw)
        with open(os.path.join(self.folder, "medieval.json"), "w",
                  encoding="utf-8", newline="") as f:
            f.write(raw.decode("utf-8").replace("\n", "\r\n"))
        b = staged_entry("inn.courtyard", "medieval", "modest", 2)
        out = freeze.write([b], self.folder)
        self.assertEqual(out["bad"], [])
        self.assertNotIn(b"\r", self.bytes(self.folder, "medieval.json"))
        self.assertEqual([e["id"] for e in self.load("medieval.json")["built"]],
                         sorted([a["id"], b["id"]]))


    def test_the_staged_file_is_two_space_indented(self):
        """bl-04: every library file is two-space indented
        (library/AUTHORING.md); write used one space"""
        a = staged_entry("merchant.house", "medieval", "poor", 2)
        freeze.write([a], self.folder)
        text = self.bytes(self.folder, "medieval.json").decode("utf-8")
        self.assertEqual(text, json.dumps({"built": [a]}, indent=2) + "\n")
        self.assertTrue(text.startswith('{\n  "built": [\n    {\n'), text[:40])

    def test_an_entry_staged_in_another_bands_file_is_not_merged(self):
        """bl-04: an entry's band is compared with the file it stands in"""
        a = staged_entry("merchant.house", "medieval", "poor", 2)
        c = staged_entry("clinic.spine", "modern", "modest", 2)
        self.staged(self.folder, "medieval.json", [c])
        out = freeze.write([a], self.folder)
        self.assertEqual([(n, i) for n, i, _l in out["bad"]],
                         [("medieval.json", c["id"])])
        self.assertTrue(any("stands in medieval.json" in line
                            for line in out["bad"][0][2]), out["bad"])
        self.assertEqual([i for i, _l in out["refused"]], [a["id"]])


class TestTrace(unittest.TestCase):
    def test_the_trace_pairs_each_attempt_with_its_world(self):
        world, trace = freeze.layout(village_plan(), 1)
        self.assertTrue(trace)
        self.assertIs(trace[-1][0], world)
        self.assertIsInstance(trace[-1][1].cache, dict)

    def test_the_context_is_none_with_the_assembler_off(self):
        trace = []
        worldgen.run(village_plan(), seed=1, room_assembler=False, trace=trace)
        self.assertTrue(trace)
        self.assertIsNone(trace[-1][1])

    def test_run_without_a_trace_still_returns_the_world(self):
        world = worldgen.run(village_plan(), seed=1, room_assembler=True)
        self.assertTrue(world.buildings)

    def test_a_build_hands_back_only_the_winning_world(self):
        trace = []
        with tempfile.TemporaryDirectory() as tmp:
            api._layout_and_build(village_plan(), seed=1, out_dir=tmp,
                                  trace=trace)
        self.assertTrue(trace)
        self.assertTrue(all(w is trace[0][0] for w, _c in trace))
        self.assertIsInstance(trace[0][1].cache, dict)


def canned(ok, **kw):
    """One gate result as the command reads it — no layout run behind it."""
    r = {"recipe": "inn.courtyard", "band": "medieval", "wealth": "poor",
         "settlement": "village", "seed": 1, "ok": ok, "footprint": [40, 30],
         "validator_errors": 0,
         "zip": "Freezevale.scenario.zip" if ok else None,
         "errors": [] if ok else [
             "ERROR room 'Loft (upper floor)' cannot be reached on foot"],
         "parts": [{"name": "inn.courtyard gate", "assembled": True,
                    "wing_mode": ok, "storeys": 1, "rect": [0, 0, 40, 7]}],
         "failures": [] if ok else [
             "compound inn.courtyard gate Compound: a part no slot placed"],
         "fallbacks": {} if ok else {
             "inn.courtyard gate": "the wing fills 20x9 of the 40x7 it was "
                                  "placed in"},
         "out": None}
    r.update(kw)
    return r


class TestErrorLines(unittest.TestCase):
    """What the gate keeps of a build's output: its errors, and under a
    heading the items it lists."""

    def test_a_singular_error_line_is_kept_as_it_is(self):
        self.assertEqual(
            freeze._error_lines(["rooms reachable 8/8\n",
                                 "ERROR room 'Loft (upper floor)' cannot be "
                                 "reached on foot\nWARN Pewter chest 5\n"]),
            ["ERROR room 'Loft (upper floor)' cannot be reached on foot"])

    def test_the_items_under_a_heading_are_the_errors(self):
        self.assertEqual(
            freeze._error_lines(["ERRORS: dropped planned content (2):\n",
                                 "  - compound Clinic Compound part Ward: not "
                                 "reachable\n",
                                 "  - compound Clinic Compound part Stores: "
                                 "not reachable\n",
                                 "unplaced (1):\n  - population Rats in the "
                                 "Stores: only 0 of 3 members start in place\n"]),
            ["compound Clinic Compound part Ward: not reachable",
             "compound Clinic Compound part Stores: not reachable"])

    def test_a_heading_with_nothing_under_it_stands_for_itself(self):
        self.assertEqual(freeze._error_lines(["ERRORS: none listed:\nok\n"]),
                         ["ERRORS: none listed:"])

    def test_errors_are_kept_once_and_only_the_first_six(self):
        chunks = ["ERROR one\nERROR one\n"] + [f"ERROR {n}\n" for n in range(2, 12)]
        self.assertEqual(freeze._error_lines(chunks),
                         ["ERROR one"] + [f"ERROR {n}" for n in range(2, 7)])


class TestCli(unittest.TestCase):
    """The command over canned results — its lines, its tallies and its exit
    codes — with the pipeline itself never run."""

    def cli(self, argv, results=()):
        out = io.StringIO()
        with mock.patch.object(freeze, "sweep", return_value=iter(results)), \
                contextlib.redirect_stdout(out):
            rc = wgmain.main(["library", "freeze"] + argv)
        return rc, out.getvalue()

    def test_a_failing_configuration_fails_the_command(self):
        rc, text = self.cli(
            ["--recipe", "inn.courtyard", "--band", "medieval",
             "--wealth", "poor", "--wealth", "modest", "--seed", "1"],
            [canned(False), canned(True, wealth="modest")])
        self.assertEqual(rc, 1)
        lines = text.splitlines()
        self.assertEqual(lines[0], "freeze: 2 configurations — 1 recipe and "
                                   "band pairs x 2 tiers x 1 settlement x 1 seeds")
        self.assertIn("FAIL  40x30  room 'Loft (upper floor)' cannot be "
                      "reached on foot", lines[1])
        self.assertTrue(lines[1].startswith("inn.courtyard"), lines[1])
        self.assertNotIn("cannot be reached", lines[2])
        self.assertTrue(lines[2].startswith("inn.courtyard"), lines[2])
        self.assertIn("modest    village   seed 1  ok  40x30", lines[2])
        self.assertEqual(lines[3:], ["inn.courtyard [medieval]: 1 of 2 build clean",
                                     "freeze: 1 of 2 build clean"])

    def test_a_clean_run_passes_the_command(self):
        rc, text = self.cli(["--recipe", "inn.courtyard", "--band", "medieval",
                             "--wealth", "modest", "--seed", "1"],
                            [canned(True, wealth="modest")])
        self.assertEqual(rc, 0)
        self.assertNotIn("FAIL", text)
        self.assertTrue(text.endswith("freeze: 1 of 1 build clean\n"), text)

    def test_verbose_shows_how_each_part_was_assembled(self):
        rc, text = self.cli(["--recipe", "inn.courtyard", "--band", "medieval",
                             "--wealth", "poor", "--seed", "1", "--verbose"],
                            [canned(False)])
        self.assertEqual(rc, 1)
        self.assertIn("  part inn.courtyard gate  fallback  1 storey  at 0,0 "
                      "40x7", text)
        self.assertIn("  failure compound inn.courtyard gate Compound: a part "
                      "no slot placed", text)
        self.assertIn("  fallback inn.courtyard gate: the wing fills 20x9 of "
                      "the 40x7 it was placed in", text)

    def test_an_unknown_recipe_judges_nothing(self):
        rc, text = self.cli(["--recipe", "no.such"])
        self.assertEqual(rc, 2)
        self.assertTrue(text.startswith("freeze: no recipe 'no.such' in the "
                                        "building library (recipes: "), text)

    def test_an_unknown_wealth_tier_judges_nothing(self):
        rc, text = self.cli(["--recipe", "inn.courtyard", "--wealth", "rich"])
        self.assertEqual(rc, 2)
        self.assertIn("freeze: no wealth tier 'rich'", text)

    def test_a_band_no_selected_recipe_serves_judges_nothing(self):
        rc, text = self.cli(["--recipe", "inn.courtyard", "--band", "scifi"])
        self.assertEqual(rc, 2)
        self.assertIn("freeze: nothing to check: none of the selected recipes "
                      "serves scifi", text)

    def test_the_settlements_asked_for_are_swept(self):
        rc, text = self.cli(
            ["--recipe", "inn.courtyard", "--band", "medieval",
             "--wealth", "modest", "--seed", "1",
             "--settlement", "hamlet", "--settlement", "town"],
            [canned(True, wealth="modest", settlement="hamlet"),
             canned(True, wealth="modest", settlement="town")])
        self.assertEqual(rc, 0)
        lines = text.splitlines()
        self.assertEqual(lines[0], "freeze: 2 configurations — 1 recipe and "
                                   "band pairs x 1 tiers x 2 settlements x 1 seeds")
        self.assertIn("modest    hamlet    seed 1  ok  40x30", lines[1])
        self.assertIn("modest    town      seed 1  ok  40x30", lines[2])
        self.assertEqual(lines[3], "inn.courtyard [medieval]: 2 of 2 build clean")

    def test_a_settlement_that_is_no_size_judges_nothing(self):
        rc, text = self.cli(["--recipe", "inn.courtyard", "--settlement", "farm"])
        self.assertEqual(rc, 2)
        self.assertIn("freeze: no settlement 'farm' (sizes: city, town, village, "
                      "hamlet)", text)

    def test_the_settlements_asked_for_reach_the_sweep(self):
        out = io.StringIO()
        with mock.patch.object(freeze, "sweep", return_value=iter([])) as swept, \
                contextlib.redirect_stdout(out):
            wgmain.main(["library", "freeze", "--recipe", "inn.courtyard",
                         "--band", "medieval", "--settlement", "town"])
        swept.assert_called_once()
        self.assertEqual(swept.call_args.kwargs["settlements"], ["town"])

    def stage(self, argv, entry, **kw):
        """The command with ``--write`` over one canned clean result."""
        folder = tempfile.mkdtemp(prefix="worldgen-freeze-cli-")
        self.addCleanup(shutil.rmtree, folder, True)
        rc, text = self.cli(argv + ["--write", folder],
                            [canned(True, entry=entry, **kw)])
        return folder, rc, text

    def test_a_clean_staging_passes_the_command(self):
        a = staged_entry("merchant.house", "medieval", "poor", 2)
        folder, rc, text = self.stage(
            ["--recipe", "merchant.house", "--band", "medieval",
             "--wealth", "poor", "--seed", "2"], a, wealth="poor", seed=2)
        self.assertEqual(rc, 0)
        self.assertEqual(sorted(os.listdir(folder)), ["medieval.json"])
        self.assertEqual(text.splitlines()[-1],
                         "entries: 1 written, 0 refused, 0 not merged, "
                         "0 without an entry")

    def test_a_staging_folder_that_cannot_be_merged_fails_the_command(self):
        a = staged_entry("merchant.house", "medieval", "poor", 2)
        folder, rc, text = self.stage(
            ["--recipe", "merchant.house", "--band", "medieval",
             "--wealth", "poor", "--seed", "2"], a, wealth="poor", seed=2)
        self.assertEqual(rc, 0)
        with open(os.path.join(folder, "medieval.json"), "w",
                  encoding="utf-8") as f:
            f.write("{not json")
        b = staged_entry("inn.courtyard", "medieval", "modest", 2)
        with mock.patch.object(freeze, "sweep", return_value=iter([
                canned(True, entry=b, wealth="modest", seed=2)])), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            rc = wgmain.main(["library", "freeze", "--recipe", "inn.courtyard",
                              "--band", "medieval", "--wealth", "modest",
                              "--seed", "2", "--write", folder])
        self.assertEqual(rc, 1)
        with open(os.path.join(folder, "medieval.json"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "{not json")
        self.assertEqual(out.getvalue().splitlines()[-5:], [
            "entries: 0 written, 1 refused, 1 not merged, 0 without an entry",
            "not merged  medieval.json",
            "  cannot read: Expecting property name enclosed in double quotes: "
            "line 1 column 2 (char 1)",
            f"refused {b['id']}  inn.courtyard [medieval]  modest  village  "
            "seed 2",
            "  medieval.json is left as it stands: something staged in it "
            "cannot be merged"])


if __name__ == "__main__":
    unittest.main()
