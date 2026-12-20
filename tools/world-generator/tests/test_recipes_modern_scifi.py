"""Report 015's programme gaps for the modern and sci-fi recipes, with the
defaults Michael approved on 2026-12-19:

- the ranch keeps one machine-shed wing and gains a livestock barn wing
  (stalls, a feed store, a calving pen); stalls stand in livestock barns
  and nowhere else on a farm;
- the clinic's care rooms take their own purposes (consulting: desk, chairs
  and an examination couch; treatment: treatment table, trolley and sink)
  and its service wing a WC;
- the agri station enters through an airlock and holds one grow dome; both
  stations gain a support wing (galley, hygiene, medbay), which on the
  research station replaces one of its two lab wings.

The data tests are fast; the build tests lay out each recipe once (seed 1,
a village, modest), one class each so the runner can spread them out."""
import random
import unittest

from worldgen import assembler, freeze, library_rooms
from worldgen import library as L

_LIB = L.load(L.LIB_DIR)


def _rooms(wing_id):
    return {r["name"]: r["purpose"] for r in _LIB.wings[wing_id]["rooms"]}


def _wing_ids(recipe):
    return [w["wing"] for w in _LIB.buildings[recipe]["wings"]]


class TestRecipeData(unittest.TestCase):
    def test_the_ranch_has_one_machine_wing_and_one_livestock_barn(self):
        wings = _wing_ids("ranch.courtyard")
        self.assertEqual(wings.count("ranch.sheds"), 1)
        self.assertEqual(wings.count("ranch.barn"), 1)
        self.assertEqual(_rooms("ranch.barn"),
                         {"Livestock barn": "livestock_barn",
                          "Feed store": "feed_store",
                          "Calving pen": "calving_pen"})
        self.assertEqual(_LIB.wings["ranch.barn"]["entrance"]["room"], "Livestock barn")

    def test_the_clinic_care_rooms_have_their_own_purposes(self):
        self.assertEqual(_rooms("clinic.care"),
                         {"Consultation room": "consulting",
                          "Treatment room": "treatment"})
        self.assertEqual(_rooms("clinic.service").get("WC"), "water_closet")

    def test_the_agri_station_enters_through_an_airlock(self):
        b = _LIB.buildings["agri.station"]
        self.assertEqual(b["entrance"]["wing"], "station.entry")
        self.assertIn("airlock", _rooms("station.entry").values())
        wings = _wing_ids("agri.station")
        self.assertEqual(wings.count("agri.dome"), 1)
        self.assertIn("station.quarters", wings)
        self.assertIn("station.support", wings)

    def test_the_research_station_trades_a_lab_for_support(self):
        wings = _wing_ids("station.research")
        self.assertEqual(wings.count("station.lab"), 1)
        self.assertEqual(wings.count("station.support"), 1)

    def test_the_support_wing_holds_galley_hygiene_and_medbay(self):
        self.assertEqual(_rooms("station.support"),
                         {"Galley": "galley", "Hygiene": "washroom",
                          "Medbay": "medbay"})

    def test_the_new_purposes_map_to_their_families(self):
        fam = _LIB.family_of
        self.assertEqual(fam("livestock_barn"), "livestock")
        self.assertEqual(fam("calving_pen"), "livestock")
        self.assertEqual(fam("feed_store"), "granary")
        for p in ("consulting", "treatment", "medbay"):
            self.assertEqual(fam(p), "clinic", p)

    def test_purpose_fit_keeps_desks_in_consulting_and_basins_in_treatment(self):
        fit = _LIB.vocab["purposeFit"]
        self.assertEqual(fit["consulting"]["requires"], ["desk"])
        self.assertEqual(fit["treatment"]["requires"], ["wash.basin"])
        self.assertIn("desk", fit["treatment"]["forbids"])
        self.assertEqual(fit["livestock_barn"]["requires"], ["animal.stall"])
        self.assertIn("animal.stall", fit["calving_pen"]["forbids"])

    def test_the_library_checks_clean(self):
        errors, _warnings, _infos = L.check(_LIB)
        self.assertEqual(errors, [])


class TestStallsStayInLivestockBarns(unittest.TestCase):
    """The ``!`` exclusion in purpose bindings keeps feed.stall out of
    threshing, machine and hay barns, yards and pens."""

    NO_STALLS = ("barn", "threshing_floor", "cart_shed", "implement_shed",
                 "machine_shed", "hayloft", "milking_parlour", "yard",
                 "farmyard", "paddock", "fold", "pen_room", "pigsty",
                 "pig_pen", "henhouse", "chicken_house", "coop_room")

    def test_no_barn_or_yard_binding_offers_a_stall(self):
        for purpose in self.NO_STALLS:
            for role in (_LIB.purposes[purpose].get("roles") or {}):
                for band in ("medieval", "industrial", "modern"):
                    for tier in _LIB.tiers:
                        for size in ([1, 2], [2, 1], [2, 2], [3, 2]):
                            ids = {o["id"] for o in L.candidates(
                                _LIB, purpose, role, size, band, tier)}
                            self.assertNotIn("feed.stall", ids,
                                             f"{purpose} {role} {band} {tier}")

    def test_pick_object_honours_the_exclusion(self):
        for seed in range(40):
            obj, _ = library_rooms.pick_object(
                _LIB, "machine_shed", "storage.hay", [2, 1], "modern", "modest",
                random.Random(seed))
            self.assertIsNotNone(obj)
            self.assertNotEqual(obj["id"], "feed.stall")

    def test_a_livestock_barn_binds_its_stalls(self):
        obj, _ = library_rooms.pick_object(
            _LIB, "livestock_barn", "animal.stall", [1, 2], "modern", "wealthy",
            random.Random(1))
        self.assertEqual(obj["id"], "feed.stall")

    def test_a_list_of_only_exclusions_is_an_error(self):
        lib = L.load(L.LIB_DIR)
        lib.purposes["machine_shed"]["roles"]["storage.hay"] = ["!feed.stall"]
        errors, _w, _i = L.check(lib)
        self.assertTrue(any("not only exclusions" in e for e in errors), errors)


class TestBindPurpose(unittest.TestCase):
    class _Ctx:
        lib = _LIB

    def test_a_purpose_that_opts_in_furnishes_itself(self):
        for p in ("consulting", "treatment", "medbay", "feed_store"):
            self.assertEqual(assembler._bind_purpose(self._Ctx, _LIB.family_of(p), p), p)

    def test_others_bind_under_their_family(self):
        self.assertEqual(assembler._bind_purpose(self._Ctx, "barn", "machine_shed"), "barn")
        self.assertEqual(assembler._bind_purpose(self._Ctx, "clinic", "surgery"), "clinic")
        self.assertEqual(assembler._bind_purpose(self._Ctx, "livestock", "livestock_barn"),
                         "livestock_barn")


# ---------------------------------------------------------------- builds

def _noun_ids(band):
    """Object id by its band noun, longest first, to read a template name
    ("Aluminium treatment table") back to its library object."""
    out = []
    for o in _LIB.objects.values():
        noun = (o.get("names") or {}).get(band) or o["names"]["*"]
        out.append((noun.lower(), o["id"]))
    return sorted(out, key=lambda t: -len(t[0]))


def _objects_by_room(world, band):
    nouns = _noun_ids(band)
    rooms = {}
    for o in world.objects:
        name = o.template.lower()
        oid = next((i for n, i in nouns if name.endswith(n)), None)
        rooms.setdefault(o.region, []).append(oid)
    return rooms


def _build(recipe, band, wealth="modest"):
    plan = freeze.freeze_plan(_LIB.buildings[recipe], band, wealth,
                              lib=_LIB, settlement="village")
    world, _trace = freeze.layout(plan, 1)
    return world, _objects_by_room(world, band)


def _room(rooms, suffix):
    hits = [k for k in rooms if k and k.endswith(" " + suffix)]
    return [i for k in hits for i in rooms[k]]


class TestRanchBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world, cls.rooms = _build("ranch.courtyard", "modern")

    def test_the_livestock_barn_has_stalls_and_feed(self):
        barn = _room(self.rooms, "Livestock barn")
        self.assertGreaterEqual(barn.count("feed.stall"), 2)
        self.assertIn("feed.trough", barn)

    def test_stalls_stand_nowhere_else(self):
        for region, ids in self.rooms.items():
            if region and region.endswith(" Livestock barn"):
                continue
            self.assertNotIn("feed.stall", ids, region)

    def test_the_calving_pen_and_feed_store_are_furnished(self):
        self.assertIn("pen.panel", _room(self.rooms, "Calving pen"))
        self.assertTrue(_room(self.rooms, "Feed store"))


class TestClinicBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world, cls.rooms = _build("clinic.spine", "modern")

    def test_consulting_has_a_desk_and_an_examination_couch(self):
        got = _room(self.rooms, "Consultation room")
        self.assertIn("medical.exam_table", got)
        self.assertTrue(any(i and i.startswith("desk.") for i in got), got)

    def test_treatment_has_its_table_trolley_and_sink(self):
        got = _room(self.rooms, "Treatment room")
        self.assertIn("medical.treatment_table", got)
        self.assertIn("medical.trolley", got)
        self.assertTrue(any(i and i.startswith("sink.") for i in got), got)

    def test_the_service_wing_has_a_wc(self):
        got = _room(self.rooms, "WC")
        self.assertTrue(any(i and i.startswith("toilet.") for i in got), got)


def _station_tests(recipe):
    class T(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            cls.world, cls.rooms = _build(recipe, "scifi")

        def test_the_support_rooms_are_furnished(self):
            galley = _room(self.rooms, "Galley")
            self.assertTrue(any(i and (i.startswith("stove.") or i.startswith("oven."))
                                for i in galley), galley)
            hygiene = _room(self.rooms, "Hygiene")
            self.assertTrue(any(i and i.startswith("toilet.") for i in hygiene), hygiene)
            medbay = _room(self.rooms, "Medbay")
            self.assertTrue(any(i in ("medical.autodoc", "medical.treatment_table")
                                for i in medbay), medbay)

        def test_it_has_an_airlock(self):
            self.assertTrue(_room(self.rooms, "Airlock") or
                            any(k and k.endswith(" Airlock") for k in self.rooms))
    T.__name__ = T.__qualname__ = "TestBuild_" + recipe.replace(".", "_")
    return T


TestBuild_agri_station = _station_tests("agri.station")
TestBuild_station_research = _station_tests("station.research")


if __name__ == "__main__":
    unittest.main()
