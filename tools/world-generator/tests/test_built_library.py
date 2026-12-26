"""Built buildings (bl-01, bl-02b-1, design 14): the loader reads
``library/built`` first-wins with ``_`` drafts skipped, the structural
checker carries what a real build has — parts and rects, inline rooms,
doors inside the storey they open, outward doors, the basement's own frame
— and seven entries read off real builds of this code check clean. The
entries the library ships are checked too."""
import contextlib
import copy
import io
import json
import os
import tempfile
import unittest
from collections import defaultdict

from worldgen import __main__ as wgmain
from worldgen import fixed_rooms as F
from worldgen import library as L
from worldgen import room_groups as RG


def shipped():
    return L.load(L.LIB_DIR)


def bare():
    """A library with only the vocabulary, to break entries in on purpose."""
    lib = L.Library("memory")
    lib.vocab = copy.deepcopy(shipped().vocab)
    return lib


FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "fixtures", "built")
INN = "inn.courtyard.medieval.modest.village.1"
REAL_NAMES = ("agri.station.scifi.modest.village.1",
              "castle.courtyard.medieval.modest.village.1",
              "clinic.spine.modern.modest.village.1",
              "farmstead.industrial.industrial.modest.village.1",
              "inn.courtyard.medieval.modest.village.1",
              "inn.courtyard.medieval.wealthy.village.1",
              "merchant.house.medieval.poor.village.1")


def real(name):
    """A real build's entry: tests/fixtures/built/entry-<name>.json, each
    read off a build of this code and compared with its spec.json."""
    with open(os.path.join(FIXTURES, f"entry-{name}.json"),
              encoding="utf-8") as f:
        return json.load(f)


_CACHED = None


def checked(entry):
    """``check_built`` over the entry placed in the shipped library (the
    library, rooms and groups read once for the whole module):
    ([errors], [warnings]) for this entry alone."""
    global _CACHED
    if _CACHED is None:
        _CACHED = (shipped(), F.load(), RG.load())
    lib, rooms, groups = _CACHED
    lib.built[entry["id"]] = entry
    # the file a library keeps it in: its own band's (bl-04 compares them)
    lib.built_files[entry["id"]] = f"{entry.get('band')}.json"
    errors, warnings = [], []
    L.check_built(lib, errors.append, warnings.append,
                  rooms=rooms, groups=groups)
    del lib.built[entry["id"]], lib.built_files[entry["id"]]
    pre = f"built {entry['id']}"
    return ([e for e in errors if e.startswith(pre)],
            [w for w in warnings if w.startswith(pre)])


def probed(entry):
    """``check_built`` over an entry that may be too broken to name itself:
    under a fixed key, in the cached library. Returns every line the checker
    reports, and lets anything the checker raises reach the caller."""
    global _CACHED
    if _CACHED is None:
        _CACHED = (shipped(), F.load(), RG.load())
    lib, rooms, groups = _CACHED
    lib.built["probe.entry"] = entry
    band = entry.get("band") if isinstance(entry, dict) else None
    lib.built_files["probe.entry"] = f"{band}.json" if isinstance(band, str) \
        else "probe"
    errors, warnings = [], []
    L.check_built(lib, errors.append, warnings.append,
                  rooms=rooms, groups=groups)
    del lib.built["probe.entry"], lib.built_files["probe.entry"]
    return errors + warnings


def string_leaves(obj, path=()):
    """Every string in a nested JSON structure, with the path to it."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            yield from string_leaves(value, path + (key,))
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            yield from string_leaves(value, path + (i,))
    elif isinstance(obj, str):
        yield path, obj


def nodes(obj, path=()):
    """Every node of a nested JSON structure below the root — a list, an
    object, a number or a boolean included — with the path to it."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            yield path + (key,)
            yield from nodes(value, path + (key,))
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            yield path + (i,)
            yield from nodes(value, path + (i,))


# real shipped fixed rooms, sized to fit a small footprint
HALL = "washroom.small.b.tight.flush"      # 3x4, poor-modest
GARRET = "bedroom.tiny.b.tight.flush"      # 2x3, sleeps one single, poor-modest
CHAMBER = "bedroom.tiny.a.roomy.flush"     # 2x2, sleeps one single, poor-wealthy
YARD = "courtyard.small.a.tight.flush"     # 3x5, poor-modest
CELLAR = "cellar.small.b.tight"            # 4x4, poor-modest
BARN = "barn.small.b.roomy.flush"          # 8x4, poor-wealthy
LOFT = "barn.small.d.tight.flush"          # 8x4, poor-modest


def built_lib():
    """A library with the recipe a built entry freezes: a two-storey front
    wing beside a one-storey sleeping wing, a row on the south side."""
    lib = bare()
    for wid, purpose, storeys, sleeps in (("a.front", "common_rooms", 2, "none"),
                                          ("a.sleep", "sleeping", 1, "residents")):
        lib.wings[wid] = {
            "id": wid, "purpose": purpose, "kinds": ["test house"],
            "bands": ["medieval"], "storeys": storeys, "entry": "south",
            "rooms": [{"name": "Room", "purpose": "bedroom", "share": "small"}],
            "connections": [], "entrance": {"room": "Room"}, "sleeps": sleeps}
    lib.buildings["test.house"] = {
        "id": "test.house", "kinds": ["test house"], "bands": ["medieval"],
        "shape": "row",
        "wings": [{"wing": "a.front", "side": "south"},
                  {"wing": "a.sleep", "side": "south"}],
        "entrance": {"wing": "a.front"}}
    return lib


# The stair stands on the Hall's floor and on the Garret's above it; the
# Yard stands on the open ground the wings leave in the footprint's east.
GOOD_BUILT = {
    "id": "test.house.medieval.modest.village.1",
    "recipe": "test.house", "band": "medieval", "wealth": "modest",
    "settlement": "village",
    "seed": 7, "source": "freeze", "shape": "row", "footprint": [22, 12],
    "sleeps": {"singles": 2, "couples": 0},
    "entrance": {"part": "gate", "room": "Hall", "cell": [3, 11]},
    "wings": [
        {"wing": "a.front", "part": "gate", "rect": [0, 0, 11, 12], "storeys": [
            {"rooms": [{"name": "Hall", "room": HALL, "use": "washroom",
                        "at": [2, 7], "turn": 0, "mirror": False},
                       {"name": "Bath", "room": HALL, "use": "washroom",
                        "at": [7, 7], "turn": 0, "mirror": False}],
             "doors": [{"a": "Hall", "b": "Bath", "cells": [[5, 8], [6, 8]]}],
             "stairs": {"up": [3, 8]}},
            {"rooms": [{"name": "Garret", "room": GARRET, "use": "guest_room",
                        "at": [2, 7], "turn": 0, "mirror": False}],
             "doors": [],
             "stairs": {"down": [3, 8]}}]},
        {"wing": "a.sleep", "part": "sleep", "rect": [11, 0, 5, 12], "storeys": [
            {"rooms": [{"name": "Chamber", "room": CHAMBER, "use": "bedroom",
                        "at": [12, 7], "turn": 0, "mirror": False}],
             "doors": []}]}],
    "outdoor": [{"name": "Yard", "room": YARD, "at": [18, 3], "turn": 0}],
    "basement": {
        "entry": "stair", "part": "gate", "footprint": [8, 6], "at": [2, 6],
        "rooms": [{"name": "Cellar", "room": CELLAR, "use": "cellar",
                   "at": [0, 0], "turn": 0, "mirror": False}],
        "doors": [],
        "stairs": {"ground": [3, 7], "cellar": [1, 1]}}
}


class TestBuiltLoader(unittest.TestCase):
    def test_a_missing_folder_loads_no_entries(self):
        with tempfile.TemporaryDirectory(dir=".") as d:
            lib = L.load(d)
        self.assertEqual(lib.built, {})
        self.assertEqual(lib.built_files, {})

    def test_duplicate_ids_are_reported_first_wins(self):
        # the temp folder must share a drive with the library: relpath cannot
        # span drives on Windows
        with tempfile.TemporaryDirectory(dir=".") as d:
            os.makedirs(os.path.join(d, "built"))
            for name in ("medieval.json", "more.json"):
                with open(os.path.join(d, "built", name), "w", encoding="utf-8") as f:
                    json.dump({"built": [{"id": "dup.house.medieval.modest.village.1"}]}, f)
            lib = L.load(d)
        self.assertEqual(list(lib.built), ["dup.house.medieval.modest.village.1"])
        self.assertTrue(any("built id 'dup.house.medieval.modest.village.1'" in e
                            for e in lib.dupes), lib.dupes)
        self.assertIn("built id 'dup.house.medieval.modest.village.1' in "
                      "more.json and medieval.json", lib.dupes)

    def test_underscore_drafts_are_ignored(self):
        with tempfile.TemporaryDirectory(dir=".") as d:
            os.makedirs(os.path.join(d, "built"))
            with open(os.path.join(d, "built", "draft.json"), "w", encoding="utf-8") as f:
                json.dump({"built": [{"id": "_draft.house.medieval.modest.village.1"},
                                     {"id": "real.house.medieval.modest.village.1"}]}, f)
            lib = L.load(d)
        self.assertEqual(list(lib.built), ["real.house.medieval.modest.village.1"])


class TestBuiltChecker(unittest.TestCase):
    def check(self, mutate=None):
        """GOOD_BUILT (a deep copy, ``mutate`` applied) against built_lib(),
        its built errors alone."""
        lib = built_lib()
        b = copy.deepcopy(GOOD_BUILT)
        if mutate:
            mutate(b)
        lib.built[b.get("id") or GOOD_BUILT["id"]] = b
        return [e for e in L.check(lib, sources_path=None)[0]
                if e.startswith("built ")]

    def test_the_good_entry_checks_clean(self):
        self.assertEqual(self.check(), [])

    def test_an_unknown_recipe(self):
        e = self.check(lambda b: b.update(recipe="no.such",
                                          id="no.such.medieval.modest.village.1"))
        self.assertTrue(any("recipe 'no.such' is not in the building library"
                            in x for x in e), e)

    def test_a_band_the_recipe_does_not_serve(self):
        e = self.check(lambda b: b.update(band="scifi",
                                          id="test.house.scifi.modest.village.1"))
        self.assertTrue(any("band 'scifi' is not one of recipe" in x for x in e), e)

    def test_a_wealth_outside_the_tiers(self):
        e = self.check(lambda b: b.update(wealth="rich",
                                          id="test.house.medieval.rich.village.1"))
        self.assertTrue(any("wealth must be one of" in x for x in e), e)

    def test_an_id_off_the_scheme(self):
        e = self.check(lambda b: b.update(id="test.house.modest.medieval.village.1"))
        self.assertTrue(any("id must be <recipe>.<band>.<wealth>.<settlement>.<tag>"
                            in x for x in e), e)

    def test_a_settlement_outside_the_sizes(self):
        for bad in (None, "", "farm", "Town", "outside"):
            def m(b):
                if bad is None:
                    b.pop("settlement")
                else:
                    b["settlement"] = bad
            with self.subTest(settlement=bad):
                e = self.check(m)
                self.assertIn(f"built {GOOD_BUILT['id']}: settlement must be one "
                              f"of {L.BUILT_SETTLEMENTS}, not {bad!r}", e)

    def test_an_id_without_its_settlement(self):
        """the scheme before an entry named its settlement: refused, so no
        entry is stamped under it"""
        def m(b):
            b["id"] = "test.house.medieval.modest.1"
        e = self.check(m)
        self.assertEqual(e, ["built test.house.medieval.modest.1: id must be "
                             "<recipe>.<band>.<wealth>.<settlement>.<tag>, like "
                             "'test.house'.'medieval'.'modest'.'village'.<tag>"])

    def test_an_id_naming_another_settlement(self):
        def m(b):
            b["id"] = "test.house.medieval.modest.town.1"
        e = self.check(m)
        self.assertEqual(e, ["built test.house.medieval.modest.town.1: id must be "
                             "<recipe>.<band>.<wealth>.<settlement>.<tag>, like "
                             "'test.house'.'medieval'.'modest'.'village'.<tag>"])

    def test_an_id_whose_settlement_is_no_size(self):
        """the example names a placeholder, never the bad value itself"""
        def m(b):
            b.update(settlement="farm")
        e = self.check(m)
        self.assertEqual(
            e, ["built test.house.medieval.modest.village.1: settlement must be "
                "one of ('city', 'town', 'village', 'hamlet'), not 'farm'",
                "built test.house.medieval.modest.village.1: id must be "
                "<recipe>.<band>.<wealth>.<settlement>.<tag>, like "
                "'test.house'.'medieval'.'modest'.<settlement>.<tag>"])

    def test_the_sizes_are_the_height_rules_own(self):
        """and a building outside every settlement may take a hamlet's entry:
        no band caps the two differently"""
        from worldgen.model import SETTLEMENT_SIZES
        from worldgen.phases import STOREY_CAPS
        self.assertEqual(L.BUILT_SETTLEMENTS, SETTLEMENT_SIZES)
        for band, table in STOREY_CAPS.items():
            with self.subTest(band=band):
                self.assertEqual(table["default"]["hamlet"],
                                 table["default"]["outside"])
                for where, _phrases, _cap in table["kinds"]:
                    if where is not None:
                        self.assertEqual("hamlet" in where, "outside" in where, where)

    def test_a_wing_set_that_is_not_the_recipes(self):
        e = self.check(lambda b: b["wings"].pop())
        self.assertTrue(any("do not cover the recipe's wings" in x for x in e), e)

    def test_a_wing_with_the_wrong_storey_count(self):
        def m(b):
            b["wings"][0]["storeys"].append(b["wings"][0]["storeys"][-1])
        e = self.check(m)
        self.assertTrue(any("storeys must be a list of 1 to 2 storey(s), not 3"
                            in x for x in e), e)

    def test_an_unknown_room_reference(self):
        def m(b):
            b["wings"][1]["storeys"][0]["rooms"][0]["room"] = "flying.room.a.flush"
        e = self.check(m)
        self.assertTrue(any("room 'flying.room.a.flush' is not in the room library"
                            in x for x in e), e)

    def test_a_retired_room_reference(self):
        lib = built_lib()
        lib.built[GOOD_BUILT["id"]] = copy.deepcopy(GOOD_BUILT)
        rooms = [dict(r, retired=True) if r.get("id") == CHAMBER else r
                 for r in F.load()]
        errors = []
        L.check_built(lib, errors.append, lambda _w: None, rooms=rooms)
        self.assertTrue(any(f"room '{CHAMBER}' is retired" in x for x in errors),
                        errors)

    def test_a_room_outside_the_footprint(self):
        def m(b):
            b["wings"][1]["storeys"][0]["rooms"][0]["at"] = [11, 11]
        e = self.check(m)
        self.assertTrue(any("runs outside the footprint" in x for x in e), e)

    def test_a_bad_turn(self):
        def m(b):
            b["wings"][1]["storeys"][0]["rooms"][0]["turn"] = 4
        e = self.check(m)
        self.assertTrue(any("turn must be 0-3" in x for x in e), e)

    def test_overlapping_rooms_on_a_storey(self):
        def m(b):
            b["wings"][1]["storeys"][0]["rooms"][0]["at"] = [2, 7]
        e = self.check(m)
        self.assertTrue(any("'a.front Hall' and 'a.sleep Chamber' overlap" in x
                            for x in e), e)

    def test_a_door_naming_a_room_of_another_storey(self):
        def m(b):
            b["wings"][0]["storeys"][0]["doors"][0]["b"] = "Garret"
        e = self.check(m)
        self.assertTrue(any("'Garret' names no room of this storey" in x
                            for x in e), e)

    def test_a_door_cell_outside_the_footprint(self):
        def m(b):
            b["wings"][0]["storeys"][0]["doors"][0]["cells"] = [[5, 8], [26, 8]]
        e = self.check(m)
        self.assertTrue(any("cell [26, 8] is not a cell inside the footprint"
                            in x for x in e), e)

    def test_stairs_on_the_wrong_storeys(self):
        def m(b):
            b["wings"][1]["storeys"][0]["stairs"] = {"up": [9, 2]}
        e = self.check(m)
        self.assertTrue(any("a one-storey wing carries neither" in x for x in e), e)

        def m2(b):
            del b["wings"][0]["storeys"][0]["stairs"]["up"]
        e2 = self.check(m2)
        self.assertTrue(any("storey 0: needs stairs.up" in x for x in e2), e2)

    def test_an_entrance_part_the_recipe_does_not_name(self):
        def m(b):
            b["entrance"]["part"] = "sleep"
        e = self.check(m)
        self.assertTrue(any("is not the recipe's entrance wing" in x for x in e), e)

    def test_an_entrance_cell_off_the_edge(self):
        e = self.check(lambda b: b["entrance"].update(cell=[3, 5]))
        self.assertTrue(any("is not on the footprint's edge" in x for x in e), e)

    def test_an_outdoor_room_overlapping_a_wing(self):
        e = self.check(lambda b: b["outdoor"][0].update(at=[2, 7]))
        self.assertTrue(any("outdoor 'Yard' overlaps 'a.front Hall'" in x
                            for x in e), e)

    def test_a_basement_entry_value(self):
        e = self.check(lambda b: b["basement"].update(entry="hatch"))
        self.assertTrue(any('entry must be "stair" or "bulkhead"' in x
                            for x in e), e)

    def test_a_bulkhead_cell_inside_a_wing_room(self):
        def m(b):
            b["basement"]["bulkhead"] = {"cell": [2, 7], "cellar": [1, 1]}
        e = self.check(m)
        self.assertTrue(any("lies in wing room" in x for x in e), e)

    def test_a_sleeps_mismatch(self):
        e = self.check(lambda b: b.update(sleeps={"singles": 5, "couples": 0}))
        self.assertTrue(any("is not the placed bedrooms'" in x for x in e), e)

    def test_missing_sleeps_is_an_error(self):
        lib = built_lib()
        b = copy.deepcopy(GOOD_BUILT)
        del b["sleeps"]
        lib.built[b["id"]] = b
        e = [x for x in L.check(lib, sources_path=None)[0]
             if x.startswith("built ")]
        self.assertTrue(any("sleeps is required" in x for x in e), e)

    def test_a_bad_source(self):
        e = self.check(lambda b: b.update(source="dream"))
        self.assertTrue(any("source must be one of" in x for x in e), e)

    def test_a_retired_entry_still_checks(self):
        def m(b):
            b.update(retired=True, wealth="rich", id="test.house.medieval.rich.village.1")
        e = self.check(m)
        self.assertTrue(any("wealth must be one of" in x for x in e), e)


class TestShippedRecipe(unittest.TestCase):
    def test_a_real_recipe_freezes_clean(self):
        lib = shipped()
        lib.built["farmstead.l.medieval.modest.village.1"] = {
            "id": "farmstead.l.medieval.modest.village.1",
            "recipe": "farmstead.l", "band": "medieval", "wealth": "modest",
            "settlement": "village",
            "seed": 3, "source": "freeze", "shape": "l", "footprint": [20, 16],
            "sleeps": {"singles": 1, "couples": 0},
            "entrance": {"part": "farmstead.l gate", "room": "Bedchamber",
                         "cell": [1, 0]},
            "wings": [
                {"wing": "farm.house", "part": "farmstead.l gate",
                 "rect": [0, 0, 6, 6], "storeys": [
                    {"rooms": [{"name": "Bedchamber", "room": CHAMBER,
                                "use": "bedroom", "at": [1, 1],
                                "turn": 0, "mirror": False}],
                     "doors": []}]},
                {"wing": "farm.barn", "part": "farm.barn",
                 "rect": [0, 8, 14, 8], "storeys": [
                    {"rooms": [{"name": "Barn", "room": BARN, "use": "barn",
                                "at": [2, 10], "turn": 0, "mirror": False}],
                     "doors": [], "stairs": {"up": [4, 12]}},
                    {"rooms": [{"name": "Hayloft", "room": LOFT,
                                "use": "hayloft", "at": [2, 10],
                                "turn": 0, "mirror": False}],
                     "doors": [], "stairs": {"down": [4, 12]}}]}],
            "outdoor": []}
        e = [x for x in L.check(lib, sources_path=None)[0]
             if x.startswith("built ")]
        self.assertEqual(e, [], "\n".join(e))

    def test_the_shipped_entries_check_clean_in_every_band(self):
        lib = shipped()
        self.assertEqual({e["band"] for e in lib.built.values()},
                         {"medieval", "industrial", "modern", "scifi"})
        e = [x for x in L.check(lib, sources_path=None)[0]
             if x.startswith("built ")]
        self.assertEqual(e, [], "\n".join(e))


class TestRealEntries(unittest.TestCase):
    """The seven entries a prototype read off real builds of this code (every
    room and door compared with each build's spec.json): each checks clean —
    the brief's promise that the format carries what a build has."""

    def test_the_agri_station_checks_clean(self):
        self.assertEqual(checked(real("agri.station.scifi.modest.village.1")), ([], []))

    def test_the_castle_courtyard_checks_clean(self):
        errors, warnings = checked(real("castle.courtyard.medieval.modest.village.1"))
        self.assertEqual(errors, [])
        # walls, towers and all it is 65 cells across, and says so
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn("footprint side 65", warnings[0])

    def test_the_clinic_spine_checks_clean(self):
        self.assertEqual(checked(real("clinic.spine.modern.modest.village.1")), ([], []))

    def test_the_spines_carry_their_corridor(self):
        """the only thing that joins a spine's parts: its rect, its wall and
        the cells the layout opened, as the build's spec has them"""
        clinic = real("clinic.spine.modern.modest.village.1")["corridors"]
        # report 015: every side part's front door is the middle of the
        # wall it shares with the corridor — the cell the builder opens
        # itself — so the corridor asks for no door of its own
        self.assertEqual(clinic, [{"rect": [17, 7, 35, 3], "wall": "timber",
                                   "doors": []}])
        agri = real("agri.station.scifi.modest.village.1")["corridors"]
        self.assertEqual(agri, [{"rect": [14, 14, 40, 3], "wall": "timber",
                                 "doors": []}])

    def test_a_courtyard_carries_its_passages_and_a_joined_house_none(self):
        for name in REAL_NAMES:
            if name.startswith(("clinic.spine", "agri.station")):
                continue
            with self.subTest(entry=name):
                corridors = real(name)["corridors"]
                if name.startswith(("castle.", "inn.")):
                    self.assertTrue(corridors)
                    self.assertTrue(all(c["doors"] for c in corridors),
                                    "a passage with no way onto the yard")
                else:
                    self.assertEqual(corridors, [])

    def test_every_real_entry_names_its_settlement(self):
        """the freeze builds in a village, and each entry says so — in its
        field and in its id"""
        for name in REAL_NAMES:
            with self.subTest(entry=name):
                entry = real(name)
                self.assertEqual(entry["settlement"], "village")
                self.assertTrue(entry["id"].endswith(".village.s1"), entry["id"])

    def test_the_farmstead_industrial_checks_clean(self):
        self.assertEqual(checked(real("farmstead.industrial.industrial.modest.village.1")), ([], []))

    def test_the_inn_at_medieval_modest_checks_clean(self):
        self.assertEqual(checked(real(INN)), ([], []))

    def test_the_inn_at_medieval_wealthy_checks_clean(self):
        self.assertEqual(checked(real("inn.courtyard.medieval.wealthy.village.1")), ([], []))

    def test_the_merchant_house_checks_clean(self):
        """the living wing stands at one storey where its recipe has two —
        the height rules cap a merchant house at one storey where it is
        built, and the entry carries what was built."""
        entry = real("merchant.house.medieval.poor.village.1")
        living = [w for w in entry["wings"] if w["wing"] == "merchant.living"]
        self.assertEqual([len(w["storeys"]) for w in living], [1])
        self.assertEqual(shipped().wings["merchant.living"]["storeys"], 2)
        self.assertEqual(checked(entry), ([], []))

    def test_one_wing_id_standing_twice(self):
        """a recipe wing may stand twice: the clinic's two care wings were
        both built from clinic.care. The wing ids repeat; the parts tell them
        apart. (The agri station stood its dome twice until 2026-12-19; now
        its gate is station.entry and each wing stands once.)"""
        agri = real("agri.station.scifi.modest.village.1")
        self.assertEqual([(w["wing"], w["part"]) for w in agri["wings"]],
                         [("station.entry", "agri.station gate"),
                          ("agri.dome", "agri.dome"),
                          ("station.support", "station.support"),
                          ("station.quarters", "station.quarters")])
        clinic = real("clinic.spine.modern.modest.village.1")
        self.assertEqual([(w["wing"], w["part"]) for w in clinic["wings"]],
                         [("clinic.entry", "clinic.spine gate"),
                          ("clinic.care", "clinic.care"),
                          ("clinic.care", "clinic.care 2"),
                          ("clinic.service", "clinic.service")])
        for name in ("agri.station.scifi.modest.village.1", "clinic.spine.modern.modest.village.1"):
            with self.subTest(entry=name):
                self.assertEqual(checked(real(name)), ([], []))

    def test_the_same_room_name_on_two_wings_or_two_storeys(self):
        """a name need not be unique beyond its own storey: the inn has a
        Landing on two storeys, and a Pantry may stand in two wings. The
        inn's brewhouse store used to come out as a second Pantry by
        mistake (names-regen keeps its recipe's "Store room"), so the copy
        here names it Pantry on purpose."""
        entry = copy.deepcopy(real(INN))

        def rename(node, old, new):
            if isinstance(node, dict):
                return {k: rename(v, old, new) for k, v in node.items()}
            if isinstance(node, list):
                return [rename(v, old, new) for v in node]
            return new if node == old else node
        entry["wings"] = [rename(w, "Store room", "Pantry")
                          if w["wing"] == "brew.house" else w
                          for w in entry["wings"]]
        spots = defaultdict(list)
        for w in entry["wings"]:
            for i, st in enumerate(w["storeys"]):
                for r in st["rooms"]:
                    spots[r["name"]].append((w["part"], i))
        repeated = [s for s in spots.values() if len(s) > 1]
        self.assertTrue(any(len({p for p, _i in s}) > 1 for s in repeated),
                        spots)      # on two wings
        self.assertTrue(any(len({i for _p, i in s}) > 1 for s in repeated),
                        spots)      # on two storeys
        self.assertEqual(checked(entry), ([], []))
        self.assertEqual(checked(real(INN)), ([], []))

    def test_a_synthetic_room_with_no_pieces(self):
        """the assembler's filler rooms carry a record but no pieces — that
        is what synthetic means, and it is not an error."""
        entry = real(INN)
        bare_rooms = [r for w in entry["wings"] for st in w["storeys"]
                      for r in st["rooms"]
                      if r.get("synthetic") and not r["inline"].get("pieces")]
        self.assertTrue(bare_rooms)
        self.assertEqual(checked(real(INN)), ([], []))

    def test_a_ring_corner_door_cell(self):
        """rooms tile a building, so a room's ring corner is often the middle
        of a wall — the inn's Taproom used to open its courtyard door on one.
        Report 015: a door now stands on a room's wall off its corners, so
        no door cell of the frozen inn is the Taproom's corner, and the
        entry still checks clean."""
        entry = real(INN)
        tap = entry["wings"][0]["storeys"][0]["rooms"][0]
        x, y = tap["at"]
        w, h = tap["inline"]["size"]
        corners = {(x - 1, y - 1), (x + w, y - 1),
                   (x - 1, y + h), (x + w, y + h)}
        cells = {tuple(c) for w2 in entry["wings"] for st in w2["storeys"]
                 for d in st.get("doors") or [] for c in d["cells"]}
        self.assertFalse(cells & corners, (cells, corners))
        self.assertEqual(checked(real(INN)), ([], []))

    def test_a_bulkhead_beside_the_stair_entry(self):
        """the inn's cellar has an inside stair and a delivery hatch beside
        it — a second, outside entry is allowed with entry "stair"."""
        for name in (INN, "inn.courtyard.medieval.wealthy.village.1"):
            with self.subTest(entry=name):
                entry = real(name)
                self.assertEqual(entry["basement"]["entry"], "stair")
                self.assertIn("bulkhead", entry["basement"])
                self.assertEqual(checked(real(name)), ([], []))


class TestRealEntryRules(unittest.TestCase):
    """Every rule the new format adds, broken one thing at a time on a real
    entry — each mutation expects exactly the errors that must follow."""

    def broken(self, name, mutate):
        """A fresh copy of the fixture with one thing broken: its built
        errors alone."""
        entry = real(name)
        mutate(entry)
        return checked(entry)[0]

    # ---- parts and rects

    def test_a_wing_without_its_part(self):
        e = self.broken(INN, lambda b: b["wings"][1].pop("part"))
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "stables.loft: part must be the wing's own "
                             "name, not None"])

    def test_two_wings_on_one_part(self):
        def m(b):
            b["wings"][2]["part"] = b["wings"][1]["part"]
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "sleeping.inn part 'stables.loft': two wings "
                             "stand on one part (with wing stables.loft)"])

    def test_a_wing_id_that_is_not_a_wing(self):
        for bad in ("clinic.service 2", "clinic.care 3", "no.such.wing"):
            with self.subTest(wing=bad):
                def m(b):
                    b["wings"][3]["wing"] = bad
                e = self.broken("clinic.spine.modern.modest.village.1", m)
                self.assertEqual(e, [
                    "built clinic.spine.modern.modest.village.s1: wings "
                    "['clinic.entry', 'clinic.care', 'clinic.care', "
                    f"{bad!r}] do not cover the recipe's wings "
                    "['clinic.entry', 'clinic.care', 'clinic.care', "
                    "'clinic.service']",
                    f"built clinic.spine.modern.modest.village.s1 wing {bad} part "
                    "clinic.service: is not in the wing library"])

    def test_a_wing_rect_off_the_footprint(self):
        def m(b):
            b["wings"][0]["rect"] = [0, 0, 58, 7]
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate: rect "
                             "[0, 0, 58, 7] is not inside the footprint "
                             "[57, 45]"])

    def test_two_wing_rects_overlapping(self):
        def m(b):
            b["wings"][3]["rect"] = [26, 6, 9, 39]
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1: the "
                             "rects of parts 'inn.courtyard gate' and "
                             "'brew.house' overlap",
                             "built inn.courtyard.medieval.modest.village.s1: "
                             "outdoor 'Inn yard' overlaps the rect of part "
                             "'brew.house'"])

    def test_a_wing_with_more_storeys_than_its_recipe(self):
        def m(b):
            st = next(w for w in b["wings"] if w["wing"] == "merchant.living")
            st["storeys"] = st["storeys"] * 3
        e = self.broken("merchant.house.medieval.poor.village.1", m)
        self.assertEqual(e, [
            "built merchant.house.medieval.poor.village.s1 wing merchant.living part "
            "merchant.living: storeys must be a list of 1 to 2 storey(s), "
            "not 3",
            "built merchant.house.medieval.poor.village.s1: sleeps {'singles': 1, "
            "'couples': 1} is not the placed bedrooms' {'singles': 0, "
            "'couples': 0}"])

    def test_a_room_outside_its_wings_rect(self):
        def m(b):
            b["wings"][1]["rect"] = [48, 11, 9, 10]   # the wing stops at y=20
        e = self.broken(INN, m)
        self.assertEqual(e, [
            "built inn.courtyard.medieval.modest.village.s1 wing stables.loft part "
            "stables.loft storey 0 room 'Stable': its outer rect "
            "[48, 17, 9, 9] is not inside the wing's rect [48, 11, 9, 10]",
            "built inn.courtyard.medieval.modest.village.s1 wing stables.loft part "
            "stables.loft storey 1 room 'Loft': its outer rect "
            "[48, 16, 9, 10] is not inside the wing's rect [48, 11, 9, 10]"])

    def test_an_entrance_naming_no_wing(self):
        e = self.broken(INN, lambda b: b["entrance"].update(part="no.such.part"))
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1: entrance "
                             "part 'no.such.part' names no wing of the entry"])

    def test_an_entrance_part_whose_wing_is_not_the_recipes(self):
        e = self.broken(INN, lambda b: b["entrance"].update(part="brew.house"))
        self.assertEqual(e, [
            "built inn.courtyard.medieval.modest.village.s1: the entrance part's wing "
            "'brew.house' is not the recipe's entrance wing 'inn.front'",
            "built inn.courtyard.medieval.modest.village.s1: entrance room 'Taproom' "
            "is not a placed ground-storey room of part 'brew.house'"])

    # ---- rooms

    def test_a_room_with_both_a_reference_and_an_inline_record(self):
        def m(b):
            b["basement"]["rooms"][1]["room"] = b["basement"]["rooms"][0]["room"]
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 basement "
                             "room 'Store': carries both a room reference and "
                             "an inline record"])

    def test_a_room_with_neither_a_reference_nor_an_inline_record(self):
        e = self.broken(INN, lambda b: b["basement"]["rooms"][1].pop("inline"))
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 basement "
                             "room 'Store': carries neither a room reference "
                             "nor an inline record"])

    def test_a_room_name_repeating_on_one_storey(self):
        def m(b):
            st = b["wings"][0]["storeys"][0]
            st["rooms"].append(dict(st["rooms"][0]))    # the Taproom, twice
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0: "
                             "room name 'Taproom' repeats on this storey"])

    def test_a_room_without_a_use(self):
        def m(b):
            b["wings"][0]["storeys"][0]["rooms"][1].pop("use")
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0 room "
                             "'Kitchen': needs a use (only a synthetic room "
                             "may go without)"])

    def test_synthetic_must_be_true_or_false(self):
        def m(b):
            b["basement"]["rooms"][1]["synthetic"] = "yes"
        e = self.broken(INN, m)
        self.assertEqual(e, [
            "built inn.courtyard.medieval.modest.village.s1 basement room 'Store': "
            "synthetic must be true or false, not 'yes'",
            "built inn.courtyard.medieval.modest.village.s1 basement room 'Store': "
            "needs a use (only a synthetic room may go without)"])

    def test_a_use_of_another_family(self):
        def m(b):
            b["wings"][0]["storeys"][0]["rooms"][1]["use"] = "bedroom"
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0 room "
                             "'Kitchen': use 'bedroom' serves family "
                             "'bedroom', but the room is a 'kitchen' room"])

    def test_an_unknown_inline_family(self):
        def m(b):
            b["wings"][0]["storeys"][0]["rooms"][0]["inline"]["family"] = "no.such"
        e = self.broken(INN, m)
        self.assertEqual(e, [
            "built inn.courtyard.medieval.modest.village.s1 wing inn.front part "
            "inn.courtyard gate storey 0 room 'Taproom': inline family "
            "'no.such' is not one of the vocabulary's families",
            "built inn.courtyard.medieval.modest.village.s1 wing inn.front part "
            "inn.courtyard gate storey 0 room 'Taproom': use 'taproom' "
            "serves family 'common_room', but the room is a 'no.such' room"])

    # ---- inline records

    def test_an_inline_size_out_of_range(self):
        def m(b):
            b["wings"][0]["storeys"][0]["rooms"][0]["inline"]["size"] = [12, 60]
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0 room "
                             "'Taproom': inline size must be [w, h], 1-40 "
                             "cells, not [12, 60]"])

    def test_a_piece_off_the_floor(self):
        def m(b):
            b["wings"][0]["storeys"][0]["rooms"][0]["inline"]["pieces"][0]["at"] = [50, 0]
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0 room "
                             "'Taproom' piece 'light.small': at [50, 0] size "
                             "[1, 1] stands outside the floor [12, 5]"])

    def test_a_piece_naming_no_group(self):
        def m(b):
            b["wings"][0]["storeys"][0]["rooms"][0]["inline"]["pieces"][0]["group"] \
                = "no.such.group"
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0 room "
                             "'Taproom' piece 'light.small': group "
                             "'no.such.group' names no group of the groups "
                             "table"])

    def test_a_piece_without_a_role(self):
        def m(b):
            b["wings"][0]["storeys"][0]["rooms"][0]["inline"]["pieces"][0].pop("role")
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0 room "
                             "'Taproom' piece None: role must be a string, "
                             "not None"])

    def test_empty_pieces_on_a_room_that_is_not_synthetic(self):
        def m(b):
            b["wings"][0]["storeys"][0]["rooms"][0]["inline"]["pieces"] = []
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0 room "
                             "'Taproom': pieces may be empty only on a "
                             "synthetic room"])

    def test_pieces_absent_on_a_room_that_is_not_synthetic(self):
        def m(b):
            del b["wings"][0]["storeys"][0]["rooms"][0]["inline"]["pieces"]
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0 room "
                             "'Taproom': pieces is required on a room that "
                             "is not synthetic"])

    def test_a_synthetic_room_may_go_without_pieces(self):
        def m(b):
            rooms = [r for w in b["wings"] for st in w["storeys"]
                     for r in st["rooms"]] + b["basement"]["rooms"]
            for r in rooms:
                if r.get("synthetic") and "inline" in r:
                    r["inline"].pop("pieces", None)
        self.assertEqual(self.broken(INN, m), [])

    def test_a_piece_that_is_not_an_object(self):
        def m(b):
            b["wings"][0]["storeys"][0]["rooms"][0]["inline"]["pieces"] = [None]
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0 room "
                             "'Taproom': a piece is not a JSON object"])

    def test_a_door_offset_off_its_wall(self):
        def m(b):
            b["wings"][0]["storeys"][0]["rooms"][0]["inline"]["doors"]["north"] = [12]
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0 room "
                             "'Taproom': doors north offsets [12] must lie on "
                             "the north wall of [12, 5] without repeats"])

    def test_a_repeated_door_offset(self):
        def m(b):
            b["wings"][0]["storeys"][0]["rooms"][0]["inline"]["doors"]["north"] = [1, 1]
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0 room "
                             "'Taproom': doors north offsets [1, 1] must lie "
                             "on the north wall of [12, 5] without repeats"])

    # ---- doors

    def test_a_top_level_doors_list(self):
        e = self.broken(INN, lambda b: b.update(doors=[]))
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1: doors "
                             "belong inside their storey"])

    def test_a_door_naming_a_room_of_another_storey(self):
        def m(b):
            b["wings"][0]["storeys"][0]["doors"][0]["b"] = "Landing"
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0 door "
                             "'Taproom'-'Landing': 'Landing' names no room of "
                             "this storey"])

    def test_a_pair_with_one_cell(self):
        def m(b):
            b["wings"][0]["storeys"][0]["doors"][0]["cells"] = [[30, 5]]
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0 door "
                             "'Taproom'-'Kitchen': a door between two rooms "
                             "opens two cells, one on each ring, not [[30, 5]]"])

    def test_an_outward_door_with_two_cells(self):
        def m(b):
            b["wings"][0]["storeys"][0]["doors"][2]["cells"] = [[30, 6], [30, 7]]
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0 door "
                             "'Taproom': an outward door opens one cell, not "
                             "[[30, 6], [30, 7]]"])

    def test_a_cell_off_its_rooms_ring(self):
        def m(b):
            b["wings"][0]["storeys"][0]["doors"][2]["cells"] = [[29, 3]]
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0 door "
                             "'Taproom': cell [29, 3] is not on room "
                             "'Taproom''s ring"])

    def test_a_cell_outside_the_footprint(self):
        def m(b):
            b["wings"][0]["storeys"][0]["doors"][2]["cells"] = [[60, 6]]
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0 door "
                             "'Taproom': cell [60, 6] is not a cell inside "
                             "the footprint"])

    def test_a_pair_whose_cells_are_not_neighbours(self):
        def m(b):
            b["wings"][0]["storeys"][0]["doors"][0]["cells"] = [[30, 4], [31, 5]]
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0 door "
                             "'Taproom'-'Kitchen': cells [[30, 4], [31, 5]] "
                             "are not neighbours (one step apart)"])

    def test_a_repeated_pair(self):
        def m(b):
            st = b["wings"][0]["storeys"][0]
            st["doors"].append(dict(st["doors"][0]))
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0 door "
                             "'Taproom'-'Kitchen': repeats an earlier pair",
                             "built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0 door "
                             "'Taproom'-'Kitchen': cell [30, 5] is opened twice",
                             "built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0 door "
                             "'Taproom'-'Kitchen': cell [31, 5] is opened twice"])

    def test_a_door_joining_a_room_to_itself(self):
        def m(b):
            b["wings"][0]["storeys"][0]["doors"].append(
                {"a": "Taproom", "b": "Taproom", "cells": [[17, 1], [17, 2]]})
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 wing "
                             "inn.front part inn.courtyard gate storey 0 door "
                             "'Taproom'-'Taproom': a door cannot join a room "
                             "to itself"])

    def test_a_door_on_the_entrance_cell(self):
        def m(b):
            b["wings"][0]["storeys"][0]["doors"][2]["cells"] = [[23, 0]]
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1: entrance "
                             "cell [23, 0] is also a door cell"])

    # ---- the basement

    def test_a_basement_without_its_at(self):
        e = self.broken(INN, lambda b: b["basement"].pop("at"))
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 basement: "
                             "at must be [x, y], not None"])

    def test_a_basement_at_off_the_footprint(self):
        def m(b):
            b["basement"]["at"] = [40, 0]
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 basement: "
                             "at [40, 0] puts the basement's footprint [27, 7] "
                             "outside the building's [57, 45]"])

    def test_a_bulkhead_entry_needs_its_cell(self):
        def m(b):
            b["basement"]["entry"] = "bulkhead"
            b["basement"].pop("bulkhead", None)
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 basement: "
                             "a bulkhead entry needs its cell"])

    def test_a_bulkhead_cell_inside_a_wing_room(self):
        def m(b):
            b["basement"]["bulkhead"]["cell"] = [20, 3]
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 basement: "
                             "bulkhead cell [20, 3] lies in wing room "
                             "'inn.front Taproom''s rect",
                             "built inn.courtyard.medieval.modest.village.s1 basement: "
                             "the bulkhead cell [20, 3] stands over cellar cell "
                             "[3, 3], but its stair lands at [13, 4]: a bulkhead "
                             "lands right under its hatch"])

    # ---- cellar-stairs: the basement's part, its stairs under the ground

    def test_a_basement_without_its_part(self):
        e = self.broken(INN, lambda b: b["basement"].pop("part"))
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 basement: "
                             "part is required — the wing the cellar lies under"])

    def test_a_basement_part_naming_no_wing(self):
        e = self.broken(INN, lambda b: b["basement"].update(part="cellar wing"))
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 basement: "
                             "part 'cellar wing' names none of the entry's wings"])

    def test_a_cellar_stair_not_under_its_ground_stair(self):
        # the kitchen stair moved a cell east: it now stands over [16, 2],
        # not over the cellar stair at [15, 2]
        def m(b):
            b["basement"]["stairs"]["ground"] = [33, 2]
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 basement: "
                             "stairs.cellar [15, 2] is not under stairs.ground "
                             "[33, 2] (at [17, 0] puts [16, 2] under it): a "
                             "stair's two ends stand on one cell"])

    def test_a_ground_stair_outside_the_cellars_part(self):
        def m(b):
            b["basement"]["part"] = "stables.loft"
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 basement: "
                             "stairs.ground [32, 2] is outside part 'stables.loft''s "
                             "rect [48, 11, 9, 15]"])

    def test_a_cellar_stair_on_no_cellar_floor(self):
        # [0, 0] is the basement's wall corner; the ground stair follows it so
        # only the floor rule speaks
        def m(b):
            b["basement"]["stairs"]["cellar"] = [0, 0]
            b["basement"]["stairs"]["ground"] = [17, 0]
        e = self.broken(INN, m)
        self.assertIn("built inn.courtyard.medieval.modest.village.s1 basement: "
                      "stairs.cellar [0, 0] is on no cellar room's floor", e)

    def test_a_bulkhead_landing_on_the_cellar_stair(self):
        def m(b):
            b["basement"]["bulkhead"]["cellar"] = [15, 2]
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 basement: "
                             "the bulkhead lands on stairs.cellar [15, 2]: each "
                             "stair has a cell of its own"])

    def test_a_bulkhead_past_the_cellar_lands_on_any_cellar_floor(self):
        # the courtyard hatch stands past the plane: its stair may land on
        # any free cellar floor — here another cell of the same room
        def m(b):
            b["basement"]["bulkhead"]["cellar"] = [12, 4]
        self.assertEqual(self.broken(INN, m), [])

    def test_the_real_cellars_stand_under_their_stairs(self):
        for name in (INN, "inn.courtyard.medieval.wealthy.village.1"):
            with self.subTest(name=name):
                self.assertEqual(self.broken(name, lambda b: None), [])

    def test_a_bulkhead_cellar_outside_the_basement(self):
        def m(b):
            b["basement"]["bulkhead"]["cellar"] = [27, 7]
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1 basement: "
                             "bulkhead cellar [27, 7] is not a cell inside "
                             "the basement"])

    # ---- sleeps

    def test_sleeps_absent_is_an_error(self):
        for name in REAL_NAMES:
            with self.subTest(entry=name):
                e = self.broken(name, lambda b: b.pop("sleeps"))
                self.assertEqual(e, [f"built {real(name)['id']}: sleeps is "
                                     f"required — the number a stamp "
                                     f"advertises to cover residents"])

    def test_sleeps_off_the_sum(self):
        def m(b):
            b["sleeps"] = {"singles": 0, "couples": 0}
        e = self.broken(INN, m)
        self.assertEqual(e, ["built inn.courtyard.medieval.modest.village.s1: sleeps "
                             "{'singles': 0, 'couples': 0} is not the placed "
                             "bedrooms' {'singles': 5, 'couples': 1}"])

    # ---- corridors (bl-02b-3): a spine's corridor, its rect, wall and doors

    CLINIC = "clinic.spine.modern.modest.village.1"
    CPRE = f"built {real(CLINIC)['id']}"
    IPRE = f"built {real(INN)['id']}"

    @staticmethod
    def corridor(b, **changes):
        b["corridors"][0].update(changes)

    def test_a_corridor_off_the_footprint(self):
        e = self.broken(self.CLINIC,
                        lambda b: self.corridor(b, rect=[0, 0, 60, 3]))
        self.assertIn(f"{self.CPRE} corridor 0: rect "
                      "[0, 0, 60, 3] is not inside the footprint [52, 17]", e)

    def test_a_corridor_over_a_wing(self):
        e = self.broken(self.CLINIC,
                        lambda b: self.corridor(b, rect=[18, 0, 11, 7]))
        self.assertIn(f"{self.CPRE}: corridor 0 [18, 0, 11, 7] "
                      "overlaps the rect of part 'clinic.care'", e)

    def test_two_corridors_overlapping(self):
        def m(b):
            second = copy.deepcopy(b["corridors"][0])
            second.update(rect=[17, 8, 35, 2], doors=[])  # one row over the first
            b["corridors"].append(second)
        e = self.broken(self.CLINIC, m)
        self.assertIn(f"{self.CPRE}: the rects of corridors "
                      "0 and 1 overlap", e)

    def test_a_corridor_door_off_its_edge(self):
        e = self.broken(self.CLINIC, lambda b: self.corridor(b, doors=[[25, 8]]))
        self.assertEqual(e, [f"{self.CPRE} corridor 0: door "
                             "[25, 8] is not on the corridor's own edge"])

    def test_a_corridor_door_outside_the_footprint(self):
        e = self.broken(self.CLINIC, lambda b: self.corridor(b, doors=[[60, 7]]))
        self.assertEqual(e, [f"{self.CPRE} corridor 0: door "
                             "[60, 7] is not a cell inside the footprint"])

    def test_a_corridor_door_opened_twice(self):
        e = self.broken(self.CLINIC,
                        lambda b: self.corridor(b, doors=[[25, 9], [25, 9]]))
        self.assertEqual(e, [f"{self.CPRE} corridor 0: door "
                             "[25, 9] is opened twice"])

    def test_a_corridor_without_its_wall(self):
        for wall in (None, "", "  "):
            with self.subTest(wall=wall):
                def m(b):
                    if wall is None:
                        b["corridors"][0].pop("wall")
                    else:
                        self.corridor(b, wall=wall)
                e = self.broken(self.CLINIC, m)
                self.assertEqual(e, [f"{self.CPRE} corridor 0: wall "
                                     "must be the corridor's wall material, "
                                     f"not {wall!r}"])

    def test_corridors_that_are_not_a_list(self):
        for bad in ("x", {"rect": [17, 7, 26, 3]}):
            with self.subTest(corridors=bad):
                def m(b):
                    b["corridors"] = bad
                e = self.broken(self.CLINIC, m)
                self.assertEqual(e, [f"{self.CPRE}: corridors must "
                                     f"be a list, not {bad!r}"])

    def test_a_corridor_that_is_not_an_object(self):
        def m(b):
            b["corridors"] = ["spine"]
        e = self.broken(self.CLINIC, m)
        self.assertEqual(e, [f"{self.CPRE} corridor 0: is not a JSON "
                             "object",
                             f"{self.CPRE}: a spine recipe's entry "
                             "needs its corridor — without it the parts do not touch"])

    def test_a_spine_entry_with_no_corridor(self):
        for m in (lambda b: b.__setitem__("corridors", []),
                  lambda b: b.__setitem__("corridors", None),
                  lambda b: b.pop("corridors")):
            with self.subTest(mutation=m):
                e = self.broken(self.CLINIC, m)
                self.assertEqual(e, [f"{self.CPRE}: a spine recipe's "
                                     "entry needs its corridor — without it the "
                                     "parts do not touch"])

    def test_an_outdoor_room_on_a_corridor(self):
        def m(b):
            b["corridors"] = [{"rect": [25, 13, 11, 11], "wall": "timber",
                               "doors": []}]
        e = self.broken(INN, m)
        self.assertEqual(e, [f"{self.IPRE}: outdoor "
                             "'Inn yard' overlaps corridor 0"])

    # ---- where a stair stands, and what a storey holds (checker-02)

    SLEEP = IPRE + " wing sleeping.inn part sleeping.inn storey 0"

    def test_a_stair_in_another_wing(self):
        def m(b):
            b["wings"][2]["storeys"][0]["stairs"]["up"] = [51, 18]
        e = self.broken(INN, m)
        self.assertIn(f"{self.SLEEP}: stairs.up [51, 18] is outside the "
                      "wing's rect [0, 11, 13, 15]", e)

    def test_a_stair_on_open_ground(self):
        """inside the wing's rect, on no room's floor"""
        def m(b):
            b["wings"][2]["storeys"][0]["stairs"]["up"] = [12, 22]
        e = self.broken(INN, m)
        self.assertIn(f"{self.SLEEP}: stairs.up [12, 22] is on no room's "
                      "floor", e)

    def test_a_stair_on_a_door_cell(self):
        """a door's cell lies in a wall: the line names the door, not the
        missing floor"""
        def m(b):
            st = b["wings"][2]["storeys"][0]
            st["stairs"]["up"] = list(st["doors"][0]["cells"][0])
        e = self.broken(INN, m)
        self.assertIn(f"{self.SLEEP}: stairs.up [6, 19] is a cell a door "
                      "opens", e)
        self.assertNotIn(f"{self.SLEEP}: stairs.up [6, 19] is on no room's "
                         "floor", e)

    def test_stairs_that_are_no_object(self):
        """read as none before: on a one-storey wing, where no stair is
        wanted, the value passed unspoken"""
        e = self.broken(INN, lambda b: b["wings"][0]["storeys"][0].update(
            stairs=[]))
        self.assertIn(f"{self.IPRE} wing inn.front part inn.courtyard gate "
                      "storey 0: stairs must be an object holding stair "
                      "cells, not []", e)

    def test_a_stair_cell_that_is_not_a_cell(self):
        for bad in ([8], "8,18", [[8], [18]]):
            with self.subTest(cell=bad):
                def m(b):
                    b["wings"][2]["storeys"][0]["stairs"]["up"] = bad
                e = self.broken(INN, m)
                self.assertIn(f"{self.SLEEP}: stairs.up must be an [x, y] "
                              f"cell, not {bad!r}", e)

    def test_a_cell_opened_by_two_doors(self):
        """an outward door on a cell a pair already opened"""
        def m(b):
            st = b["wings"][0]["storeys"][0]
            st["doors"].append({"a": "Kitchen", "b": None,
                                "cells": [list(st["doors"][0]["cells"][1])]})
        e = self.broken(INN, m)
        self.assertIn(f"{self.IPRE} wing inn.front part inn.courtyard gate "
                      "storey 0 door 'Kitchen': cell [31, 5] is opened twice",
                      e)

    def test_an_empty_storey(self):
        def m(b):
            b["wings"][2]["storeys"][1]["rooms"] = []
        e = self.broken(INN, m)
        self.assertIn(f"{self.IPRE} wing sleeping.inn part sleeping.inn "
                      "storey 1: a storey holds at least one room", e)

    def test_a_shape_that_is_not_the_recipes(self):
        e = self.broken(INN, lambda b: b.pop("shape"))
        self.assertIn(f"{self.IPRE}: shape must be the recipe's ('courtyard'), "
                      "not None", e)
        e = self.broken(INN, lambda b: b.update(shape="spine"))
        self.assertIn(f"{self.IPRE}: shape must be the recipe's ('courtyard'), "
                      "not 'spine'", e)

    def test_a_retired_that_is_not_true_or_false(self):
        e = self.broken(INN, lambda b: b.update(retired="yes"))
        self.assertIn(f"{self.IPRE}: retired must be true or false, not 'yes'",
                      e)

    def test_a_turn_or_a_mirror_on_an_inline_room(self):
        """placed as it stands: an inline room is turned by nobody"""
        for stray in ("turn", "mirror"):
            with self.subTest(stray=stray):
                def m(b):
                    b["wings"][0]["storeys"][0]["rooms"][0][stray] = 1
                e = self.broken(INN, m)
                self.assertIn(f"{self.IPRE} wing inn.front part "
                              "inn.courtyard gate storey 0 room 'Taproom': an "
                              f"inline room is placed as it stands: it carries "
                              f"no {stray}", e)

    def test_a_bulkhead_that_is_no_object(self):
        for bad in ([], "cell", True):
            with self.subTest(bulkhead=bad):
                def m(b):
                    b["basement"]["bulkhead"] = bad
                e = self.broken(INN, m)
                self.assertIn(f"{self.IPRE} basement: bulkhead must be an "
                              "object holding a cell and a cellar cell, "
                              f"not {bad!r}", e)

    def test_an_outdoor_room_on_a_wings_walls(self):
        """the review's C1: on the gate wing's south wall ring, where its
        doors open — no room's floor, so nothing refused it before"""
        def m(b):
            b["outdoor"][0]["at"] = [25, 6]
        e = self.broken(INN, m)
        self.assertIn(f"{self.IPRE}: outdoor 'Inn yard' overlaps the rect of "
                      "part 'inn.courtyard gate'", e)


class TestWrongShapes(unittest.TestCase):
    """checker-01 (the review's F3): a value of the wrong shape in a built
    entry is reported, never raised. A list or an object where a string
    belonged — a use, a family, a group, a room reference, a room's name, a
    door's room, a wing's id, the entrance room, an outdoor room's name —
    once reached a lookup as a key, and one such value ended the whole
    command in a traceback that named neither the entry nor the finding."""

    PRE = f"built {real(INN)['id']}"
    GATE = ("wings", 0, "storeys", 0)
    TAPROOM = GATE + ("rooms", 0)
    FRONT = PRE + " wing inn.front part inn.courtyard gate storey 0"

    def broken(self, path, value):
        """The inn entry with the value at ``path`` replaced: every line the
        checker reports for it."""
        entry = copy.deepcopy(real(INN))
        node = entry
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value
        return probed(entry)

    def test_no_wrong_shaped_string_raises(self):
        """every string of the inn entry, each replaced by a list and by an
        object: the checker reports, it never raises. Before checker-01, 310
        of these raised TypeError: unhashable type"""
        n = 0
        for path, _was in string_leaves(real(INN)):
            for bad in ([], {}):
                n += 1
                where = ".".join(map(str, path))
                with self.subTest(path=where, value=bad):
                    try:
                        self.broken(path, bad)
                    except Exception as exc:
                        self.fail(f"{where} = {bad!r} raised "
                                  f"{type(exc).__name__}: {exc}")
        self.assertEqual(n, 782, "391 strings, each replaced twice")

    def test_a_use_that_is_not_a_string(self):
        for bad in ([], {}):
            with self.subTest(use=bad):
                e = self.broken(self.TAPROOM + ("use",), bad)
                self.assertIn(f"{self.FRONT} room 'Taproom': use {bad!r} "
                              "names no purpose", e)

    def test_an_inline_family_that_is_not_a_string(self):
        e = self.broken(self.TAPROOM + ("inline", "family"), [])
        self.assertIn(f"{self.FRONT} room 'Taproom': inline family [] is "
                      "not one of the vocabulary's families", e)

    def test_a_piece_group_that_is_not_a_string(self):
        e = self.broken(self.TAPROOM + ("inline", "pieces", 0, "group"), {})
        self.assertIn(f"{self.FRONT} room 'Taproom' "
                      "piece 'light.small': group {} names no group of the "
                      "groups table", e)

    def test_a_room_reference_that_is_not_a_string(self):
        e = self.broken(("wings", 2, "storeys", 0, "rooms", 1, "room"), [])
        chamber = repr("Keepers' chamber")
        self.assertIn(f"{self.PRE} wing sleeping.inn part sleeping.inn "
                      f"storey 0 room {chamber}: a room reference must name "
                      "a fixed room, not []", e)

    def test_a_room_without_a_name(self):
        """a list, an object, a missing name: a room names itself with a
        string or not at all"""
        for bad in ([], {}, None):
            with self.subTest(name=bad):
                e = self.broken(self.TAPROOM + ("name",), bad)
                self.assertIn(f"{self.FRONT}: a room needs a name: a string, "
                              f"not {bad!r}", e)

    def test_a_doors_rooms_that_are_not_strings(self):
        e = self.broken(self.GATE + ("doors", 0, "a"), [])
        self.assertIn(f"{self.FRONT} door []-'Kitchen': [] names no room of "
                      "this storey", e)
        e = self.broken(self.GATE + ("doors", 0, "b"), {})
        self.assertIn(f"{self.FRONT} door "
                      "'Taproom'-{}: {} names no room of this storey".format({}, {}),
                      e)

    def test_a_wing_id_that_is_not_a_string(self):
        e = self.broken(("wings", 0, "wing"), [])
        self.assertIn(f"{self.PRE}: a wing's id must be a string: [[], "
                      "'stables.loft', 'sleeping.inn', 'brew.house']", e)

    def test_an_entrance_room_that_is_not_a_string(self):
        e = self.broken(("entrance", "room"), [])
        self.assertIn(f"{self.PRE}: entrance room [] is not a placed "
                      "ground-storey room of part 'inn.courtyard gate'", e)

    def test_an_outdoor_room_without_a_name(self):
        for bad in ([], None):
            with self.subTest(name=bad):
                e = self.broken(("outdoor", 0, "name"), bad)
                self.assertIn(f"{self.PRE} outdoor {bad!r}: an outdoor room "
                              f"needs a name: a string, not {bad!r}", e)

    @unittest.skipUnless(os.name == "nt", "relpath crosses drives on Windows only")
    def test_a_file_on_another_drive_is_reported_not_raised(self):
        """the review's F8: relpath cannot cross drives"""
        here = os.path.splitdrive(os.getcwd())[0].upper()
        other = "Z:" if here != "Z:" else "Y:"
        path = os.path.join(other + os.sep, "no", "such", "file.json")
        errors = []
        self.assertIsNone(L._read(path, errors))
        self.assertEqual(len(errors), 1, errors)
        self.assertTrue(errors[0].startswith(path + ": cannot read: "), errors[0])

    def test_library_built_reports_the_loaders_own_findings(self):
        """the review's F5: `library check` seeds the checker with what the
        loader found; `library built` did not, so a file that cannot be
        read, an entry that is no object and a duplicate id went unspoken"""
        with tempfile.TemporaryDirectory(dir=".") as d:
            os.makedirs(os.path.join(d, "built"))
            with open(os.path.join(d, "built", "broken.json"), "w",
                      encoding="utf-8") as f:
                f.write("{not json")
            with open(os.path.join(d, "built", "medieval.json"), "w",
                      encoding="utf-8") as f:
                json.dump({"built": [
                    {"id": "dup.house.medieval.modest.village.1"},
                    {"id": "dup.house.medieval.modest.village.1"},
                    "a bare string"]}, f)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = wgmain.main(["library", "built", "--path", d])
        lines = out.getvalue().splitlines()
        self.assertEqual(rc, 1)
        self.assertTrue(any(line.endswith(os.sep + "broken.json" + ": cannot read: "
                                          "Expecting property name enclosed in "
                                          "double quotes: line 1 column 2 (char 1)")
                            for line in lines), lines)
        self.assertIn("ERROR medieval.json: a built entry is not a JSON object",
                      lines)
        # bl-04: a duplicate inside one file names that file once
        self.assertIn("ERROR built id 'dup.house.medieval.modest.village.1' "
                      "twice in medieval.json", lines)

    # ---- checker-03: the same probe, wider — every node, a container, a
    # number or a boolean included

    SHAPES = ([], {}, 5, True, "x", {"_": 1})

    def test_no_node_of_the_inn_raises(self):
        """every node of the inn entry, a list, an object, a number or a
        boolean included, each replaced by six shapes. After checker-01 the
        strings were safe; thirty of these still raised"""
        n = 0
        for path in nodes(real(INN)):
            where = ".".join(map(str, path))
            for bad in self.SHAPES:
                n += 1
                with self.subTest(path=where, value=bad):
                    try:
                        self.broken(path, bad)
                    except Exception as exc:
                        self.fail(f"{where} = {bad!r} raised "
                                  f"{type(exc).__name__}: {exc}")
        # bl-04: the re-frozen inn carries one more door offset (its Loft's);
        # report 015: the modest inn's extra guest chamber and its fillers;
        # cellar-stairs: the basement's part; joined buildings: its passages
        self.assertEqual(n, 12552, "2,092 nodes, each replaced six times")

    def test_a_list_that_is_no_list(self):
        """before checker-03, a number or a boolean in one of these places
        raised TypeError"""
        for path, bad, line in (
                (("wings",), True,
                 f"{self.PRE}: wings must be a list, not True"),
                (("outdoor",), 5,
                 f"{self.PRE}: outdoor must be a list, not 5"),
                (("basement", "rooms"), True,
                 f"{self.PRE} basement: rooms must be a list, not True"),
                (("basement", "doors"), 5,
                 f"{self.PRE} basement: doors must be a list, not 5"),
                (self.GATE + ("doors",), True,
                 f"{self.FRONT}: doors must be a list, not True")):
            with self.subTest(path=path, value=bad):
                self.assertIn(line, self.broken(path, bad))

    def test_a_sleeps_that_was_reported_is_counted_as_none(self):
        """a record's sleeps are refused where its room stands; the sum at
        the entry's end read them anyway, and raised"""
        # report 015: the re-frozen modest inn's upstairs holds no inline
        # bedroom, so the stables loft (two singles) stands in for one
        chamber = ("wings", 1, "storeys", 1, "rooms", 0)
        where = f"{self.PRE} wing stables.loft part stables.loft storey 1"
        e = self.broken(chamber + ("inline", "sleeps"), True)
        self.assertIn(f"{where} room 'Loft': sleeps must be an "
                      "object, not True", e)
        self.assertIn(f"{self.PRE}: sleeps {{'singles': 5, 'couples': 1}} is "
                      "not the placed bedrooms' {'singles': 3, 'couples': 1}",
                      e)
        e = self.broken(chamber + ("inline", "sleeps"),
                        {"singles": "x", "couples": 1})
        self.assertIn(f"{where} room 'Loft': sleeps.singles must be "
                      "an int >= 0, not 'x'", e)
        self.assertIn(f"{self.PRE}: sleeps {{'singles': 5, 'couples': 1}} is "
                      "not the placed bedrooms' {'singles': 3, 'couples': 2}",
                      e)

    def test_a_size_of_booleans_is_refused(self):
        """true is not a number: it passed as 1"""
        piece = self.TAPROOM + ("inline", "pieces", 0)
        for path, line in (
                (self.TAPROOM + ("inline", "size"),
                 f"{self.FRONT} room 'Taproom': inline size must be [w, h], "
                 "1-40 cells, not [True, 2]"),
                (piece + ("size",),
                 f"{self.FRONT} room 'Taproom' piece 'light.small': size must "
                 "be [w, h] with each side at least 1, not [True, 2]"),
                (("footprint",),
                 f"{self.PRE}: footprint must be [w, h], 1-100 cells"),
                (("basement", "footprint"),
                 f"{self.PRE} basement: footprint must be [w, h], 1-100 "
                 "cells"),
                (("wings", 0, "rect"),
                 f"{self.PRE} wing inn.front part inn.courtyard gate: rect "
                 "must be [x, y, w, h], not [True, 2]")):
            with self.subTest(path=path):
                self.assertIn(line, self.broken(path, [True, 2]))

    def test_a_role_that_names_no_role_of_the_vocabulary(self):
        """a piece's group was checked against its table; its role was only
        asked to be a string"""
        e = self.broken(self.TAPROOM + ("inline", "pieces", 0, "role"),
                        "no.such.role")
        self.assertIn(f"{self.FRONT} room 'Taproom' piece 'no.such.role': "
                      "role 'no.such.role' names no role of the vocabulary",
                      e)


if __name__ == "__main__":
    unittest.main()


class TestBl04Rules(unittest.TestCase):
    """bl-04's geometry rules, each broken once on a real entry: a stair's
    two ends stand on one cell, an inline room's doors stand on its record's
    door offsets, the basement stands under the building (the foundation
    rule, design 8.4), and an entry stands in its own band's file."""

    CASTLE = "castle.courtyard.medieval.modest.village.1"

    def lines(self, entry, fname=None):
        global _CACHED
        if _CACHED is None:
            _CACHED = (shipped(), F.load(), RG.load())
        lib, rooms, groups = _CACHED
        lib.built[entry["id"]] = entry
        lib.built_files[entry["id"]] = fname or f"{entry['band']}.json"
        errors = []
        try:
            L.check_built(lib, errors.append, lambda w: None, rooms=rooms,
                          groups=groups)
        finally:
            del lib.built[entry["id"]], lib.built_files[entry["id"]]
        return [e for e in errors if e.startswith(f"built {entry['id']}")]

    # ---- the stairs

    def test_every_real_entrys_stairs_line_up(self):
        for name in REAL_NAMES:
            entry = real(name)
            for w in entry["wings"]:
                sts = w["storeys"]
                for lo, hi in zip(sts, sts[1:]):
                    with self.subTest(entry=name, part=w["part"]):
                        self.assertEqual(lo["stairs"]["up"],
                                         hi["stairs"]["down"])

    def test_a_landing_beside_the_stair_below_is_refused(self):
        entry = real(self.CASTLE)
        keep = next(w for w in entry["wings"] if len(w["storeys"]) > 2)
        up = keep["storeys"][0]["stairs"]["up"]
        st = keep["storeys"][1]
        # the storey's own up cell: a floor cell no door opens, so the other
        # stair rules still pass and alignment alone is broken
        other = list(st["stairs"]["up"])
        self.assertNotEqual(other, up)
        st["stairs"]["down"] = other
        lines = self.lines(entry)
        self.assertEqual(len(lines), 1, lines)
        self.assertIn(f"storey 1: stairs.down {other} is not over storey 0's "
                      f"stairs.up {up}", lines[0])

    def test_the_rule_holds_storey_over_storey(self):
        entry = real(self.CASTLE)
        keep = next(w for w in entry["wings"] if len(w["storeys"]) > 2)
        self.assertEqual(self.lines(entry), [])
        keep["storeys"][2]["stairs"]["down"] = \
            list(keep["storeys"][2]["stairs"]["up"])
        lines = self.lines(entry)
        self.assertTrue(any("storey 2: stairs.down" in x and
                            "is not over storey 1's stairs.up" in x
                            for x in lines), lines)

    # ---- an inline record's doors

    def inline_door(self, entry):
        """(room dict, side, offset) of a door the entry places on an inline
        room's ring, off its corners."""
        for w in entry["wings"]:
            for st in w["storeys"]:
                inline = {r["name"]: r for r in st["rooms"] if "inline" in r}
                for d in st["doors"]:
                    names = [d["a"]] if d["b"] is None else [d["a"], d["b"]]
                    for n, cell in zip(names, d["cells"]):
                        r = inline.get(n)
                        if r is None:
                            continue
                        w_, h_ = r["inline"]["size"]
                        side, k = L._ring_offset((r["at"][0], r["at"][1],
                                                  w_, h_), cell)
                        if side is not None:
                            return r, side, k, cell
        return None

    def test_every_real_entrys_inline_doors_stand_on_their_offsets(self):
        for name in REAL_NAMES:
            with self.subTest(entry=name):
                self.assertEqual(self.lines(real(name)), [])

    def test_a_door_off_its_records_offsets_is_refused(self):
        entry = real(INN)
        room, side, k, cell = self.inline_door(entry)
        room["inline"]["doors"][side] = [o for o in room["inline"]["doors"][side]
                                         if o != k]
        lines = self.lines(entry)
        self.assertEqual(len(lines), 1, lines)
        self.assertIn(f"room {room['name']!r}: door cell {cell} is offset {k} "
                      f"of its {side} wall", lines[0])

    def test_the_ring_offset_in_a_records_compass(self):
        floor = (5, 5, 3, 2)          # x 5..7, y 5..6
        self.assertEqual(L._ring_offset(floor, [6, 4]), ("north", 1))
        self.assertEqual(L._ring_offset(floor, [7, 7]), ("south", 2))
        self.assertEqual(L._ring_offset(floor, [4, 6]), ("west", 1))
        self.assertEqual(L._ring_offset(floor, [8, 5]), ("east", 0))
        self.assertEqual(L._ring_offset(floor, [4, 4]), (None, None))
        self.assertEqual(L._ring_offset(floor, [6, 6]), (None, None))

    # ---- the foundation rule

    def test_a_basement_reaching_under_open_ground_is_refused(self):
        entry = real(INN)
        base = entry["basement"]
        fp = entry["footprint"]
        # the inn's gate wing runs along the top edge: a basement pushed down
        # off it stands under the yard's open ground beside the wings
        gate = next(w for w in entry["wings"]
                    if w["part"] == entry["entrance"]["part"])
        base["at"] = [gate["rect"][0], gate["rect"][1] + gate["rect"][3]]
        self.assertLessEqual(base["at"][1] + base["footprint"][1], fp[1])
        lines = self.lines(entry)
        self.assertTrue(any("reaches past the building above it" in x
                            and "(the foundation rule)" in x for x in lines),
                        lines)

    def test_a_basement_under_its_wing_passes(self):
        entry = real(INN)
        self.assertEqual([x for x in self.lines(entry)
                          if "foundation" in x], [])

    # ---- the band and its file

    def test_an_entry_in_another_bands_file_is_refused(self):
        entry = real(INN)
        lines = self.lines(entry, fname="industrial.json")
        self.assertEqual(lines, [f"built {entry['id']}: band 'medieval' stands "
                                 "in industrial.json; an entry belongs in "
                                 "built/medieval.json"])

    def test_the_loader_and_the_checker_together(self):
        with tempfile.TemporaryDirectory(dir=".") as d:
            os.makedirs(os.path.join(d, "built"))
            entry = real(INN)
            with open(os.path.join(d, "built", "scifi.json"), "w",
                      encoding="utf-8") as f:
                json.dump({"built": [entry]}, f, indent=2)
            lib = L.load(d)
        self.assertEqual(lib.built_files[entry["id"]].rsplit(os.sep, 1)[-1],
                         "scifi.json")
        lines = self.lines(entry, fname=lib.built_files[entry["id"]])
        self.assertIn(f"built {entry['id']}: band 'medieval' stands in "
                      "scifi.json; an entry belongs in built/medieval.json",
                      lines)
