"""Built buildings (bl-01, design 14): the loader reads ``library/built``
first-wins with ``_`` drafts skipped, the structural checker rejects the
entries it exists to reject, and a real recipe frozen against the shipped
fixed rooms checks clean. The shipped library itself ships no built folder
yet — bl-02 fills it."""
import copy
import json
import os
import tempfile
import unittest

from worldgen import fixed_rooms as F
from worldgen import library as L


def shipped():
    return L.load(L.LIB_DIR)


def bare():
    """A library with only the vocabulary, to break entries in on purpose."""
    lib = L.Library("memory")
    lib.vocab = copy.deepcopy(shipped().vocab)
    return lib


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


GOOD_BUILT = {
    "id": "test.house.medieval.modest.1",
    "recipe": "test.house", "band": "medieval", "wealth": "modest",
    "seed": 7, "source": "freeze", "footprint": [12, 12],
    "sleeps": {"singles": 2, "couples": 0},
    "entrance": {"wing": "a.front", "room": "Hall", "cell": [5, 11]},
    "wings": [
        {"wing": "a.front", "storeys": [
            {"rooms": [{"name": "Hall", "room": HALL, "use": "washroom",
                        "at": [1, 1], "turn": 0, "mirror": False}],
             "stairs": {"up": [2, 2]}},
            {"rooms": [{"name": "Garret", "room": GARRET, "use": "guest_room",
                        "at": [1, 8], "turn": 0, "mirror": False}],
             "stairs": {"down": [2, 2]}}]},
        {"wing": "a.sleep", "storeys": [
            {"rooms": [{"name": "Chamber", "room": CHAMBER, "use": "bedroom",
                        "at": [8, 1], "turn": 0, "mirror": False}]}]}],
    "doors": [
        {"a": ["a.front", "Hall"], "b": ["a.sleep", "Chamber"],
         "cells": [[6, 2], [8, 2]]}],
    "outdoor": [{"name": "Yard", "room": YARD, "at": [4, 6], "turn": 0}],
    "basement": {
        "entry": "stair", "footprint": [8, 6],
        "rooms": [{"name": "Cellar", "room": CELLAR, "use": "cellar",
                   "at": [0, 0], "turn": 0, "mirror": False}],
        "stairs": {"ground": [3, 3], "cellar": [1, 1]}}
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
                    json.dump({"built": [{"id": "dup.house.medieval.modest.1"}]}, f)
            lib = L.load(d)
        self.assertEqual(list(lib.built), ["dup.house.medieval.modest.1"])
        self.assertTrue(any("built id 'dup.house.medieval.modest.1'" in e
                            for e in lib.dupes), lib.dupes)

    def test_underscore_drafts_are_ignored(self):
        with tempfile.TemporaryDirectory(dir=".") as d:
            os.makedirs(os.path.join(d, "built"))
            with open(os.path.join(d, "built", "draft.json"), "w", encoding="utf-8") as f:
                json.dump({"built": [{"id": "_draft.house.medieval.modest.1"},
                                     {"id": "real.house.medieval.modest.1"}]}, f)
            lib = L.load(d)
        self.assertEqual(list(lib.built), ["real.house.medieval.modest.1"])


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
                                          id="no.such.medieval.modest.1"))
        self.assertTrue(any("recipe 'no.such' is not in the building library"
                            in x for x in e), e)

    def test_a_band_the_recipe_does_not_serve(self):
        e = self.check(lambda b: b.update(band="scifi",
                                          id="test.house.scifi.modest.1"))
        self.assertTrue(any("band 'scifi' is not one of recipe" in x for x in e), e)

    def test_a_wealth_outside_the_tiers(self):
        e = self.check(lambda b: b.update(wealth="rich",
                                          id="test.house.medieval.rich.1"))
        self.assertTrue(any("wealth must be one of" in x for x in e), e)

    def test_an_id_off_the_scheme(self):
        e = self.check(lambda b: b.update(id="test.house.modest.medieval.1"))
        self.assertTrue(any("id must be <recipe>.<band>.<wealth>.<tag>" in x
                            for x in e), e)

    def test_a_wing_set_that_is_not_the_recipes(self):
        e = self.check(lambda b: b["wings"].pop())
        self.assertTrue(any("do not cover the recipe's wings" in x for x in e), e)

    def test_a_wing_with_the_wrong_storey_count(self):
        def m(b):
            b["wings"][0]["storeys"] = [b["wings"][0]["storeys"][0]]
        e = self.check(m)
        self.assertTrue(any("storeys must be a list of the wing recipe's 2"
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
            b["wings"][1]["storeys"][0]["rooms"][0]["at"] = [2, 2]
        e = self.check(m)
        self.assertTrue(any("'a.front Hall' and 'a.sleep Chamber' overlap" in x
                            for x in e), e)

    def test_a_door_naming_an_unplaced_room(self):
        e = self.check(lambda b: b["doors"][0].update(b=["a.sleep", "Nowhere"]))
        self.assertTrue(any("names no placed room" in x for x in e), e)

    def test_a_door_cell_outside_the_footprint(self):
        def m(b):
            b["doors"][0]["cells"] = [[6, 2], [20, 2]]
        e = self.check(m)
        self.assertTrue(any("cell [20, 2] is not a cell inside the footprint"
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

    def test_an_entrance_wing_the_recipe_does_not_name(self):
        e = self.check(lambda b: b["entrance"].update(wing="a.sleep"))
        self.assertTrue(any("is not the recipe's entrance wing" in x for x in e), e)

    def test_an_entrance_cell_off_the_edge(self):
        e = self.check(lambda b: b["entrance"].update(cell=[5, 5]))
        self.assertTrue(any("is not on the footprint's edge" in x for x in e), e)

    def test_an_outdoor_room_overlapping_a_wing(self):
        e = self.check(lambda b: b["outdoor"][0].update(at=[1, 1]))
        self.assertTrue(any("outdoor 'Yard' overlaps 'a.front Hall'" in x
                            for x in e), e)

    def test_a_basement_entry_value(self):
        e = self.check(lambda b: b["basement"].update(entry="hatch"))
        self.assertTrue(any('entry must be "stair" or "bulkhead"' in x
                            for x in e), e)

    def test_a_bulkhead_cell_outside_the_outdoor_rooms(self):
        def m(b):
            b["basement"]["entry"] = "bulkhead"
            b["basement"]["bulkhead"] = {"cell": [0, 11]}
        e = self.check(m)
        self.assertTrue(any("lies in no outdoor room" in x for x in e), e)

    def test_a_sleeps_mismatch(self):
        e = self.check(lambda b: b.update(sleeps={"singles": 5, "couples": 0}))
        self.assertTrue(any("is not the placed bedrooms'" in x for x in e), e)

    def test_missing_sleeps_warns(self):
        lib = built_lib()
        b = copy.deepcopy(GOOD_BUILT)
        del b["sleeps"]
        lib.built[b["id"]] = b
        _e, warnings, _i = L.check(lib, sources_path=None)
        self.assertTrue(any("sleeps is absent" in w for w in warnings), warnings)

    def test_a_bad_source(self):
        e = self.check(lambda b: b.update(source="dream"))
        self.assertTrue(any("source must be one of" in x for x in e), e)

    def test_a_retired_entry_still_checks(self):
        def m(b):
            b.update(retired=True, wealth="rich", id="test.house.medieval.rich.1")
        e = self.check(m)
        self.assertTrue(any("wealth must be one of" in x for x in e), e)


class TestShippedRecipe(unittest.TestCase):
    def test_a_real_recipe_freezes_clean(self):
        lib = shipped()
        lib.built["farmstead.l.medieval.modest.1"] = {
            "id": "farmstead.l.medieval.modest.1",
            "recipe": "farmstead.l", "band": "medieval", "wealth": "modest",
            "seed": 3, "source": "freeze", "footprint": [20, 16],
            "sleeps": {"singles": 1, "couples": 0},
            "entrance": {"wing": "farm.house", "room": "Bedchamber",
                         "cell": [0, 1]},
            "wings": [
                {"wing": "farm.house", "storeys": [
                    {"rooms": [{"name": "Bedchamber", "room": CHAMBER,
                                "use": "bedroom", "at": [1, 1],
                                "turn": 0, "mirror": False}]}]},
                {"wing": "farm.barn", "storeys": [
                    {"rooms": [{"name": "Barn", "room": BARN, "use": "barn",
                                "at": [2, 10], "turn": 0, "mirror": False}],
                     "stairs": {"up": [4, 12]}},
                    {"rooms": [{"name": "Hayloft", "room": LOFT, "use": "hayloft",
                                "at": [2, 10], "turn": 0, "mirror": False}],
                     "stairs": {"down": [4, 12]}}]}],
            "doors": [], "outdoor": []}
        e = [x for x in L.check(lib, sources_path=None)[0]
             if x.startswith("built ")]
        self.assertEqual(e, [], "\n".join(e))

    def test_the_shipped_library_has_no_built_entries(self):
        lib = shipped()
        self.assertEqual(lib.built, {})


if __name__ == "__main__":
    unittest.main()
