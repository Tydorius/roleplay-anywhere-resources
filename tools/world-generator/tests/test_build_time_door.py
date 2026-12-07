"""The build-time door a sealed plane hands the flat builder: the cell over
the ground entrance when floor lies behind it, else the nearest ring cell
with floor behind it — hand-built planes, no world run."""
import unittest

from worldgen.extensions.floors import build_time_door
from worldgen.layout_building import RoomOut
from worldgen.layout_room import RoomLayout
from worldgen.model import ObjectTemplate, Rect

TEMPLATES = {
    "Chest": ObjectTemplate("Chest"),                            # walkability 0
    "Wide Table": ObjectTemplate("Wide Table", size=(2, 1)),     # walkability 0
    "Rug": ObjectTemplate("Rug", size=(2, 2), walkability=1.0),  # walkable
}


def room(name, rect, doors=(), pieces=(), rots=None):
    """One hand-built RoomOut: its rect, its opened door cells and its placed
    pieces as (template, (x, y)) pairs, with optional quarter turns."""
    r = RoomOut(name, rect)
    r.doors = set(doors)
    fl = RoomLayout()
    for (tname, pos) in pieces:
        fl.placements.append((tname, tuple(pos)))
    for (tname, pos), rot in (rots or {}).items():
        fl.turns[(tname, tuple(pos))] = rot
    r.furniture = fl
    return r


def inn_storey():
    """The inn's sleeping floor: two chambers over a landing, the chambers'
    doors on the wall line the landing shares with them."""
    plane = Rect(0, 0, 9, 5)
    a = room("West Chamber", Rect(0, 0, 5, 2), doors={(3, 1)})
    b = room("East Chamber", Rect(4, 0, 5, 2), doors={(6, 1)})
    landing = room("Landing", Rect(0, 1, 9, 4), doors={(3, 1), (6, 1)})
    return plane, [a, b, landing]


class TestBuildTimeDoor(unittest.TestCase):
    def test_a_door_with_floor_behind_it_comes_back_as_it_was(self):
        plane = Rect(0, 0, 7, 5)
        rooms = [room("Landing", plane)]
        self.assertEqual(build_time_door(TEMPLATES, plane, rooms, "south", (3, 0)),
                         (3, 0))

    def test_a_door_over_a_dividing_wall_moves_to_the_nearest_floor(self):
        # the inn's shape: the door sits on the east edge where the wall
        # between chamber and landing, not a room's floor, meets it — it
        # moves along the same edge onto the landing's floor
        plane, rooms = inn_storey()
        self.assertEqual(build_time_door(TEMPLATES, plane, rooms, "east", (8, 1)),
                         (8, 2))

    def test_a_door_with_a_solid_piece_behind_it_moves(self):
        # the barn's shape: a chest stands on the cell inside the door
        plane = Rect(0, 0, 5, 4)
        rooms = [room("Barn Loft", plane, pieces=[("Chest", (1, 1))])]
        self.assertEqual(build_time_door(TEMPLATES, plane, rooms, "west", (0, 1)),
                         (0, 2))

    def test_a_cell_that_is_a_rooms_own_door_counts_as_floor(self):
        plane, rooms = inn_storey()
        self.assertEqual(build_time_door(TEMPLATES, plane, rooms, "south", (3, 0)),
                         (3, 0))

    def test_a_turned_piece_is_tested_by_its_turned_size(self):
        # the table is 2x1 placed at (1, 2) and turned a quarter: it covers
        # (1, 2) and (1, 3), not (1, 2) and (2, 2) — the door at (0, 3) has
        # the turned footprint behind it and moves past it
        plane = Rect(0, 0, 5, 5)
        rooms = [room("Hall", plane, pieces=[("Wide Table", (1, 2))],
                      rots={("Wide Table", (1, 2)): 1})]
        self.assertEqual(build_time_door(TEMPLATES, plane, rooms, "west", (0, 3)),
                         (0, 1))

    def test_with_floor_behind_no_ring_cell_the_door_is_kept(self):
        # a 2x2 plane: every ring cell is a corner, so nothing can be picked
        # and the builder reports the plane as it does today
        plane = Rect(0, 0, 2, 2)
        rooms = [room("Cellar", plane)]
        self.assertEqual(build_time_door(TEMPLATES, plane, rooms, "south", (0, 0)),
                         (0, 0))

    def test_a_corner_is_never_picked(self):
        # only the west-edge cell over the room's opened door has floor;
        # the nearer corner (0, 0) would have floor too, but is a corner
        plane = Rect(0, 0, 5, 5)
        rooms = [room("Consultation", Rect(1, 1, 3, 3), doors={(1, 2)})]
        self.assertEqual(build_time_door(TEMPLATES, plane, rooms, "south", (2, 0)),
                         (0, 2))
