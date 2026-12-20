"""names-regen (report 015 follow-up, "Room renames start during wing
planning"): a wing keeps its recipe's room names unless an input plan named
them. ``wing_design`` reconciles a wing's rooms with the names of the P1
building it stands for, and a wing no P1 part claimed used to be handed the
gate's design for that — so the stables' "Tack room" came out as the gate's
"Pantry" and the clinic's "Staff room" as a second "Waiting room". A wing
nobody claimed now keeps the recipe's names (it still takes the gate's
wealth and household), and a plan's own names land on the room they were
meant for: the same name first, then the same purpose, then the family."""
import copy
import unittest

from worldgen import assembler, freeze, layout_compound, library_plan, model
from worldgen import library as L

_LIB = L.load(L.LIB_DIR)


def _expand(plan):
    """The recipe compound's (designs, wings) for a plan, its first zone's
    first compound expanded under an active assembler."""
    parsed = model.parse_plan(plan)
    assembler.activate(parsed, plan, "s", {})
    try:
        zone = next(z for z in parsed.zones
                    if any(c.zone == z.name for c in parsed.compounds))
        comp = next(c for c in parsed.compounds if c.zone == zone.name)
        new, designs, wings, _notes, _recipe = \
            layout_compound._recipe_compound(zone, comp)
    finally:
        assembler.deactivate()
    return designs, wings


def _names(design):
    return [r.name for r in design.rooms] + \
        [r.name for u in design.upper for r in u.rooms]


def _programme(design, wing):
    """The names the wing's own programme gives a design of its storeys —
    the recipe's rooms plus any filler chamber the storey split adds. The
    wing is cut to the design's programme tier first (wealth tiers, report
    015), as ``wing_design`` does, so a poor inn has no elite chambers."""
    tier = getattr(design, "programme_tier", None)
    if tier in _LIB.tiers:
        wing = L.wing_at_tier(wing, tier, _LIB.tiers)
    floors = library_plan.wing_floor_rooms(_LIB, wing, max(1, design.storeys))
    return [r["name"] for f in sorted(floors) for r in floors[f]]


class TestRecipeNamesKept(unittest.TestCase):

    def test_every_configuration_keeps_its_wing_names(self):
        """Every recipe, band and wealth tier the freeze gate builds (the 44
        configurations at seed 1): the freeze plan's gate names the entrance
        wing's rooms exactly, and no other wing has a P1 part, so every wing
        must carry exactly its programme's names."""
        seen = 0
        for rid, rd in _LIB.buildings.items():
            for band in rd.get("bands") or []:
                for wealth in _LIB.tiers:
                    plan = freeze.freeze_plan(rd, band, wealth, lib=_LIB)
                    designs, wings = _expand(plan)
                    if not designs:
                        continue
                    seen += 1
                    for name, wing in wings.items():
                        with self.subTest(recipe=rid, band=band, wealth=wealth,
                                          wing=wing["id"]):
                            self.assertEqual(
                                sorted(_names(designs[name])),
                                sorted(_programme(designs[name], wing)))
        self.assertEqual(seen, 44)

    def test_the_reported_rooms(self):
        rd = _LIB.buildings["inn.courtyard"]
        designs, wings = _expand(freeze.freeze_plan(rd, "medieval", "modest",
                                                    lib=_LIB))
        by_wing = {w["id"]: _names(designs[n]) for n, w in wings.items()}
        self.assertIn("Tack room", by_wing["stables.loft"])
        self.assertNotIn("Pantry", by_wing["stables.loft"])
        self.assertIn("Store room", by_wing["brew.house"])
        rd = _LIB.buildings["clinic.spine"]
        designs, wings = _expand(freeze.freeze_plan(rd, "modern", "modest",
                                                    lib=_LIB))
        by_wing = {w["id"]: _names(designs[n]) for n, w in wings.items()}
        self.assertIn("Staff room", by_wing["clinic.service"])
        self.assertNotIn("Waiting room", by_wing["clinic.service"])


class TestPlanNamesStayOnTheirWing(unittest.TestCase):

    def _plan(self, gate_rooms):
        rd = _LIB.buildings["inn.courtyard"]
        plan = copy.deepcopy(freeze.freeze_plan(rd, "medieval", "modest",
                                                lib=_LIB))
        gate = plan["buildings"][0]
        gate["rooms"] = [{"name": n, "share": "medium", "purpose": "p", "use": u}
                         for n, u in gate_rooms]
        gate["entrance"]["room"] = gate_rooms[0][0]
        return plan

    def test_a_plan_name_lands_on_its_wing_alone(self):
        """The model names the gate's store "Buttery": the entrance wing's
        storage room takes it, and the stables (no P1 part) keep their
        recipe's Tack room."""
        entry = _LIB.wings[_LIB.buildings["inn.courtyard"]["entrance"]["wing"]]
        rooms = [(r["name"], r["purpose"]) for r in entry["rooms"]]
        store = next(i for i, (_n, u) in enumerate(rooms)
                     if _LIB.family_of(u) == _LIB.family_of("storage"))
        rooms[store] = ("Buttery", rooms[store][1])
        designs, wings = _expand(self._plan(rooms))
        by_wing = {w["id"]: _names(designs[n]) for n, w in wings.items()}
        self.assertIn("Buttery", by_wing[entry["id"]])
        self.assertIn("Tack room", by_wing["stables.loft"])
        self.assertNotIn("Buttery", by_wing["stables.loft"])

    def test_purpose_beats_family(self):
        """Two P1 rooms of one family: each wing room takes the one of its
        own purpose, whatever order the plan lists them in."""
        wing = {"id": "t", "storeys": 1,
                "rooms": [{"name": "Staff room", "purpose": "lounge",
                           "share": "small"},
                          {"name": "Waiting room", "purpose": "common_room",
                           "share": "medium"}]}
        self.assertEqual(_LIB.family_of("lounge"),
                         _LIB.family_of("common_room"))
        b = model.BuildingDesign(name="C", rooms=[
            model.RoomSpec(name="Foyer", share="medium", purpose="p",
                           use="common_room"),
            model.RoomSpec(name="Crew room", share="small", purpose="p",
                           use="lounge")])
        d = library_plan.wing_design(_LIB, wing, "C", b, "modern", 1)
        self.assertEqual(sorted(_names(d)), ["Crew room", "Foyer"])
        self.assertEqual(
            {r.use: r.name for r in d.rooms},
            {"lounge": "Crew room", "common_room": "Foyer"})

    def test_named_by_none_keeps_recipe_names_and_wealth(self):
        wing = _LIB.wings["stables.loft"]
        b = model.BuildingDesign(name="G", wealth="rich", rooms=[
            model.RoomSpec(name="Pantry", share="small", purpose="p",
                           use="storage")])
        d = library_plan.wing_design(_LIB, wing, "S", b, "medieval", 2,
                                     named_by=None)
        self.assertIn("Tack room", _names(d))
        self.assertNotIn("Pantry", _names(d))
        named = library_plan.wing_design(_LIB, wing, "S", b, "medieval", 2)
        self.assertEqual(d.wealth, named.wealth)
        self.assertIn("Pantry", _names(named))


if __name__ == "__main__":
    unittest.main()
