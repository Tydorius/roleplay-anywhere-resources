"""The doors where a compound meets itself: an auto-connect cell goes on the
room behind it only where floor lies behind it, and a spine's corridor opens
opposite a part's front door — hand-built layouts and rects, no world run."""
import types
import unittest

from worldgen.layout_building import BuildingLayout, RoomOut
from worldgen.layout_compound import _corridor_opens, _door_into_room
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
