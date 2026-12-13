"""The doors where a compound meets itself: an auto-connect cell goes on the
room behind it only where floor lies behind it, a spine's corridor opens
opposite a part's front door, and a spine's gate slides until the cell the
builder opens between it and the corridor has floor behind it — hand-built
layouts and rects, no world run."""
import random
import types
import unittest
from unittest import mock

from worldgen import layout_compound
from worldgen.layout_building import BuildingLayout, RoomOut
from worldgen.layout_compound import (CorridorOut, _corridor_opens,
                                      _door_into_room, _settle_gate)
from worldgen.layout_room import RoomLayout
from worldgen.model import Rect


def layout(rect, entrance_side="south", entrance_door=None):
    design = types.SimpleNamespace(entrance_side=entrance_side, furniture=[])
    bl = BuildingLayout(design, rect)
    bl.entrance_door = entrance_door
    return bl


class TestDoorIntoRoom(unittest.TestCase):
    def test_with_floor_behind_the_building_and_the_room_both_gain_it(self):
        bl = layout(Rect(0, 0, 8, 6))
        hall = RoomOut("Hall", Rect(1, 0, 6, 4))
        bl.rooms = [hall]
        _door_into_room(bl, (3, 0))
        self.assertIn((3, 0), bl.extra_doors)
        self.assertIn((3, 0), hall.doors)

    def test_with_a_rooms_wall_behind_the_room_does_not_gain_it(self):
        # the clinic's shape: the cell is the Consultation room's corner,
        # and the room's own west wall stands one step inside it
        bl = layout(Rect(0, 0, 8, 6))
        consultation = RoomOut("Consultation", Rect(1, 2, 4, 4))
        bl.rooms = [consultation]
        _door_into_room(bl, (1, 5))
        self.assertIn((1, 5), bl.extra_doors)
        self.assertNotIn((1, 5), consultation.doors)


class TestCorridorOpens(unittest.TestCase):
    PART = Rect(0, 0, 5, 4)          # y in [0, 3]
    CORRIDOR = Rect(0, -2, 7, 2)     # y in [-2, -1]: one cell south of the part

    def test_a_front_door_facing_a_corridors_wall_gets_the_facing_cell(self):
        bl = layout(self.PART, entrance_door=(1, 0))
        self.assertEqual(_corridor_opens(bl, [self.CORRIDOR]), {(1, -1)})

    def test_a_front_door_already_on_the_middle_cell_gets_nothing(self):
        # (2, 0) is the middle of the wall the part and the corridor share,
        # so the builder opens the facing pair itself
        bl = layout(self.PART, entrance_door=(2, 0))
        self.assertEqual(_corridor_opens(bl, [self.CORRIDOR]), set())

    def test_a_front_door_facing_open_ground_gets_nothing(self):
        bl = layout(self.PART, entrance_door=(1, 0))
        self.assertEqual(_corridor_opens(bl, [Rect(20, 20, 5, 5)]), set())

    def test_a_front_door_facing_a_corridors_corner_gets_nothing(self):
        # the 1-wide corridor's north-east corner sits at (1, -1)
        bl = layout(self.PART, entrance_door=(1, 0))
        self.assertEqual(_corridor_opens(bl, [Rect(1, -2, 1, 2)]), set())

    def test_a_corner_or_interior_front_door_asks_for_nothing(self):
        bl = layout(self.PART, entrance_door=(0, 0))
        self.assertEqual(_corridor_opens(bl, [self.CORRIDOR]), set())
        bl = layout(self.PART, entrance_door=(2, 2))
        self.assertEqual(_corridor_opens(bl, [self.CORRIDOR]), set())


class TestSettleGate(unittest.TestCase):
    """A north-south spine: the corridor (3 wide) butts the gate's top wall,
    so the junction — the middle cell of the corridor's end — is (13, 20)
    and the cell behind it (13, 21). _part_layout is replaced with a builder
    that lays a room (and its furniture) relative to whatever rect it is
    asked about, so a slid gate carries its rooms with it."""
    GATE = Rect(10, 20, 8, 6)           # x 10..17, y 20..25
    CORRIDOR = Rect(12, 17, 3, 3)       # x 12..14, one cell north of the gate
    BLOCK = Rect(0, 0, 40, 40)

    def settle(self, rooms_of, block=None, others=(), parts=None,
               templates=None):
        """Run _settle_gate over the gate and its corridor; ``rooms_of`` maps a
        rect to [(name, rect, placements)]. Returns (placed, asked, rng,
        the rng's state before)."""
        asked = []

        def part_layout(zone, part, r, sides, tmpl, wings, extra, pins, rng):
            asked.append(r)
            design = types.SimpleNamespace(entrance_side="south", furniture=[])
            bl = BuildingLayout(design, r)
            for (name, rr, placements) in rooms_of(r):
                room = RoomOut(name, rr)
                if placements:
                    furniture = RoomLayout()
                    furniture.placements = list(placements)
                    room.furniture = furniture
                bl.rooms.append(room)
            return bl

        compound = types.SimpleNamespace(
            axis="ns",
            parts=parts or [types.SimpleNamespace(slot_kind="hub",
                                                  building="gate")])
        out = types.SimpleNamespace(
            corridors=[CorridorOut("Spine", self.CORRIDOR, "stone")])
        placed = {"gate": self.GATE}
        placed.update(dict(others))
        rng = random.Random(1)
        before = rng.getstate()
        with mock.patch.object(layout_compound, "_part_layout",
                               side_effect=part_layout):
            _settle_gate(None, compound, out, placed, {}, None,
                         templates or {}, rng, block or self.BLOCK, None)
        return placed, asked, rng, before

    def test_a_junction_that_already_opens_leaves_the_gate_alone(self):
        # the room sits clear of the cell behind the junction (13, 21)
        placed, asked, _rng, _before = self.settle(
            lambda r: [("Hall", Rect(r.x + 2, r.y + 2, 4, 3), [])])
        self.assertIs(placed["gate"], self.GATE)
        self.assertEqual(asked, [self.GATE])

    def test_a_rooms_wall_on_the_middle_row_slides_the_gate_two_cells(self):
        # the research station's shape: the room's top wall stands behind the
        # junction at slides 0, 1 and -1 — floor two cells along
        placed, asked, _rng, _before = self.settle(
            lambda r: [("Hub", Rect(r.x + 2, r.y + 1, 4, 3), [])])
        self.assertEqual(placed["gate"], Rect(12, 20, 8, 6))
        self.assertEqual(asked[-1], Rect(12, 20, 8, 6))

    def test_a_solid_piece_behind_the_junction_counts_as_blocked(self):
        # floor, but a piece nobody can walk over stands on it
        templates = {"vat": types.SimpleNamespace(walkability=0, size=(1, 1))}

        def rooms_of(r):
            room = Rect(r.x + 1, r.y, 6, 6)
            return [("Vat farm", room, [("vat", (room.x + 2, room.y + 1))])]

        placed, _asked, _rng, _before = self.settle(rooms_of,
                                                    templates=templates)
        self.assertEqual(placed["gate"], Rect(11, 20, 8, 6))

    def test_the_nearest_slide_wins(self):
        # +1 and -2 both leave the cell free; +1 is nearer
        placed, _asked, _rng, _before = self.settle(
            lambda r: [("Hub", Rect(r.x + 3, r.y + 1, 2, 3), [])])
        self.assertEqual(placed["gate"], Rect(11, 20, 8, 6))

    def test_a_slide_outside_the_block_is_not_taken(self):
        # only +2 opens, and the block ends where the gate does, so no slide
        # is even built
        placed, asked, _rng, _before = self.settle(
            lambda r: [("Hub", Rect(r.x + 2, r.y + 1, 4, 3), [])],
            block=Rect(10, 15, 8, 12))
        self.assertIs(placed["gate"], self.GATE)
        self.assertEqual(asked, [self.GATE])

    def test_a_slide_onto_a_neighbouring_part_is_not_taken(self):
        # only +2 opens, and a part stands where it would land; the block
        # (x 8..19) admits exactly the four slides of 1 and 2
        placed, _asked, _rng, _before = self.settle(
            lambda r: [("Hub", Rect(r.x + 2, r.y + 1, 4, 3), [])],
            block=Rect(8, 15, 12, 12),
            others=(("wing", Rect(18, 20, 4, 6)),))
        self.assertIs(placed["gate"], self.GATE)

    def test_no_slide_opens_the_gate_stays(self):
        # the block (x 8..19) admits exactly the four slides of 1 and 2
        placed, asked, _rng, _before = self.settle(
            lambda r: [("Hub", Rect(r.x + 1, r.y + 1, 6, 4), [])],
            block=Rect(8, 15, 12, 12))
        self.assertIs(placed["gate"], self.GATE)
        self.assertEqual(len(asked), 5)   # the probe and all four slides

    def test_a_hub_an_attached_part_hangs_off_is_never_asked_about(self):
        placed, asked, _rng, _before = self.settle(
            lambda r: [("Hub", Rect(r.x + 2, r.y + 1, 4, 3), [])],
            parts=[types.SimpleNamespace(slot_kind="hub", building="gate"),
                   types.SimpleNamespace(slot_kind="attached", host="gate")])
        self.assertEqual(asked, [])
        self.assertIs(placed["gate"], self.GATE)

    def test_the_real_rng_is_untouched(self):
        placed, _asked, rng, before = self.settle(
            lambda r: [("Hub", Rect(r.x + 2, r.y + 1, 4, 3), [])])
        self.assertEqual(placed["gate"], Rect(12, 20, 8, 6))
        self.assertEqual(rng.getstate(), before)


class TestSettleGateJudgesTheBuiltLayout(unittest.TestCase):
    """bl-04 (review F7 and C4): the slide is judged on the hub as the build
    makes it — laid out after the parts listed before it, from the same point
    in the rng's stream, and furnished the way the zone furnishes it."""
    GATE = Rect(10, 20, 8, 6)
    CORRIDOR = Rect(12, 17, 3, 3)
    WING = Rect(30, 20, 4, 6)
    BLOCK = Rect(0, 0, 40, 40)

    def run_both(self, blocked_by_draw):
        """Settle a hub listed after a wing that draws from the rng, then lay
        the parts out the way _build_parts does. The hub's room blocks the
        junction whenever ``blocked_by_draw(the hub's draw, rect)`` holds.
        Returns (placed, the draws the probes saw, the draw the build saw)."""
        draws = {"probe": [], "build": []}
        phase = ["probe"]

        def part_layout(zone, part, r, sides, tmpl, wings, extra, pins, rng):
            design = types.SimpleNamespace(entrance_side="south", furniture=[],
                                           name=part.building)
            bl = BuildingLayout(design, r)
            if part.building == "wing":
                rng.random()
                rng.random()
                return bl
            v = rng.random()
            draws[phase[0]].append(v)
            top = r.y + 1 if blocked_by_draw(v, r) else r.y + 2
            bl.rooms.append(RoomOut("Hub", Rect(r.x + 2, top, 4, 3)))
            return bl

        compound = types.SimpleNamespace(
            name="Station", axis="ns",
            parts=[types.SimpleNamespace(slot_kind="spine", building="wing"),
                   types.SimpleNamespace(slot_kind="hub", building="gate")])
        out = types.SimpleNamespace(
            corridors=[CorridorOut("Spine", self.CORRIDOR, "stone")])
        placed = {"gate": self.GATE, "wing": self.WING}
        rng = random.Random(7)
        with mock.patch.object(layout_compound, "_part_layout",
                               side_effect=part_layout):
            _settle_gate(None, compound, out, placed, {}, None, {}, rng,
                         self.BLOCK, None)
            phase[0] = "build"
            laid = layout_compound._lay_parts(None, compound, dict(placed), {},
                                              {}, out.corridors, rng)
        gate_bl = dict((p.building, b) for p, b in laid)["gate"].layout
        return placed, draws, gate_bl

    def test_a_hub_listed_second_is_judged_on_the_draw_the_build_makes(self):
        placed, draws, _bl = self.run_both(lambda v, r: False)
        self.assertEqual(draws["probe"], draws["build"])

    def test_the_slide_holds_on_the_layout_the_build_makes(self):
        # the hub's room covers the junction's floor exactly when the hub's
        # own draw is the one the build makes and it stands unslid: judged on
        # the build's draw, the gate slides, and the built junction opens
        expected = random.Random(7)
        expected.random()
        expected.random()
        built_draw = expected.random()
        placed, _draws, bl = self.run_both(
            lambda v, r: v == built_draw and r == self.GATE)
        self.assertNotEqual(placed["gate"], self.GATE)
        for (_c, cell) in layout_compound._junctions(placed["gate"],
                                                     [CorridorOut("Spine", self.CORRIDOR, "stone")]):
            self.assertTrue(layout_compound._floor_behind(bl, cell))

    def test_a_piece_the_furnisher_lays_behind_the_junction_slides_the_gate(self):
        # the plain build leaves the rooms unfurnished at layout time; the
        # piece that blocks the junction only stands there once furnished
        templates = {"vat": types.SimpleNamespace(walkability=0, size=(1, 1))}

        def part_layout(zone, part, r, sides, tmpl, wings, extra, pins, rng):
            design = types.SimpleNamespace(entrance_side="south", furniture=[])
            bl = BuildingLayout(design, r)
            bl.rooms.append(RoomOut("Vat farm", Rect(r.x + 1, r.y, 6, 6)))
            return bl

        def furnish(out, b, zone, tmpl, rng):
            for room in b.layout.rooms:
                if room.furniture is None:
                    room.furniture = RoomLayout()
                    room.furniture.placements = [
                        ("vat", (room.rect.x + 2, room.rect.y + 1))]
            return []

        compound = types.SimpleNamespace(
            name="Station", axis="ns",
            parts=[types.SimpleNamespace(slot_kind="hub", building="gate")])
        out = types.SimpleNamespace(
            corridors=[CorridorOut("Spine", self.CORRIDOR, "stone")])
        placed = {"gate": self.GATE}
        from worldgen import layout_zone
        with mock.patch.object(layout_compound, "_part_layout",
                               side_effect=part_layout), \
                mock.patch.object(layout_zone, "_furnish",
                                  side_effect=furnish):
            _settle_gate(None, compound, out, placed, {}, None, templates,
                         random.Random(1), self.BLOCK, None)
        self.assertEqual(placed["gate"], Rect(11, 20, 8, 6))
