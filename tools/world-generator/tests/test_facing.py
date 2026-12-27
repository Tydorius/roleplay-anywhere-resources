"""Furniture in fixed rooms turns the right way once it is placed: the rooms
call low y north, the world and the game call it south, so a piece on a room's
north wall ships with its back to the world's south. Chairs face their table,
and the seats of a hearth stand in front of the fire."""
import random
import unittest

from worldgen import assembler, facing, fixed_rooms, library
from worldgen.layout_room import TURN_SIDES


def _room(size, *pieces, **more):
    out = []
    for role, at, sz, *back in pieces:
        p = {"role": role, "at": list(at), "size": list(sz), "group": "g"}
        if back:
            p["back"] = back[0]
        out.append(p)
    return dict({"family": "common_room", "size": list(size), "pieces": out}, **more)


class TestQuarterTurns(unittest.TestCase):
    def test_low_y_is_the_worlds_south(self):
        # rot 0 draws the back at the top of the screen, the world's high y
        self.assertEqual(facing.quarter_turns("south"), 0)
        self.assertEqual(facing.quarter_turns("east"), 1)
        self.assertEqual(facing.quarter_turns("north"), 2)
        self.assertEqual(facing.quarter_turns("west"), 3)

    def test_a_turn_never_changes_the_cells_covered(self):
        obj = {"size": [2, 1], "back": "north"}
        self.assertEqual(facing.rot_for(obj, 0, ["east", "north"]), 2)
        self.assertEqual(facing.rot_for(obj, 1, ["north", "west"]), 3)
        self.assertEqual(facing.rot_for(obj, 1, ["north"]), 1)
        self.assertEqual(facing.rot_for({"size": [1, 1]}, 2, ["east"]), 0)

    def test_a_bedroll_lies_with_its_head_to_the_wall(self):
        roll = {"size": [1, 2], "forSleep": True}
        self.assertEqual(facing.rot_for(roll, 0, ["north"]), 2)
        self.assertEqual(facing.rot_for(roll, 1, ["west"]), 3)


class TestSides(unittest.TestCase):
    def first(self, room):
        return [s[0] if s else None for s in facing.sides(room)]

    def test_chairs_turn_their_backs_away_from_the_table(self):
        got = self.first(_room((7, 7), ("table.dining", (3, 3), (1, 1)),
                               ("seat", (3, 2), (1, 1)), ("seat", (3, 4), (1, 1)),
                               ("seat", (2, 3), (1, 1)), ("seat", (4, 3), (1, 1))))
        self.assertEqual(got[1:], ["north", "south", "west", "east"])

    def test_a_chair_faces_its_table_even_on_a_wall(self):
        got = self.first(_room((7, 7), ("table.dining", (0, 1), (2, 1)),
                               ("seat", (0, 2), (1, 1))))
        self.assertEqual(got[1], "south")

    def test_a_desk_turns_its_front_to_its_chair(self):
        got = self.first(_room((7, 7), ("desk", (3, 3), (2, 1)),
                               ("seat", (3, 2), (1, 1))))
        self.assertEqual(got, ["south", "north"])

    def test_a_piece_on_a_wall_backs_it(self):
        got = self.first(_room((7, 7), ("weapons", (3, 6), (1, 1))))
        self.assertEqual(got, ["south"])

    def test_in_a_corner_the_back_goes_where_the_front_is_free(self):
        room = _room((5, 5), ("storage.small", (0, 0), (1, 1)),
                     ("storage.big", (0, 1), (1, 2), "west"))
        self.assertEqual(facing.sides(room)[0][0], "west")

    def test_a_piece_moved_to_another_wall_backs_that_one(self):
        got = self.first(_room((5, 5), ("weapons", (0, 2), (1, 1), "north")))
        self.assertEqual(got, ["west"])

    def test_a_stored_back_stands(self):
        got = self.first(_room((5, 5), ("sleep", (0, 0), (1, 2), "north")))
        self.assertEqual(got, ["north"])

    def test_every_stored_seat_at_a_table_faces_one(self):
        bad = []
        for room in fixed_rooms.active(fixed_rooms.load()):
            want = facing.sides(room)
            pieces = room["pieces"]
            for i, p in enumerate(pieces):
                if p["role"] not in fixed_rooms.SEAT_ROLES or p.get("back"):
                    continue
                x, y = p["at"]
                w, h = p["size"]
                touching = {s for s in fixed_rooms.SIDES for q in pieces
                            if q["role"].startswith("table.") and q["group"] == p["group"]
                            and any(fixed_rooms._covered_by(c, [q]) for c in
                                    fixed_rooms._side_cells_of(x, y, w, h, s))}
                if touching and fixed_rooms.OPPOSITE[want[i][0]] not in touching:
                    bad.append((room["id"], p["at"]))
        self.assertEqual(bad, [])


class TestFireside(unittest.TestCase):
    ROOM = (6, 6)

    def hearth(self, *more):
        return _room(self.ROOM, ("heat", (2, 0), (2, 1), "north"),
                     ("seat.lounge", (1, 0), (1, 1)), ("seat.lounge", (4, 0), (1, 1)),
                     *more)

    def test_seats_stand_clear_of_the_fire_and_face_it(self):
        room = facing.fireside(self.hearth(), [(0, 3)])
        self.assertEqual([p["at"] for p in room["pieces"][1:]], [[2, 2], [3, 2]])
        self.assertEqual([s[0] for s in facing.sides(room)[1:]], ["south", "south"])

    def test_the_stored_room_is_left_alone(self):
        stored = self.hearth()
        facing.fireside(stored)
        self.assertEqual(stored, self.hearth())

    def test_a_kept_cell_stays_empty(self):
        room = facing.fireside(self.hearth(), [(2, 2)])
        self.assertNotIn([2, 2], [p["at"] for p in room["pieces"]])

    def test_a_seat_never_cuts_the_room_off(self):
        # one cell wide in front of the fire: a seat there would close it
        room = _room((1, 6), ("heat", (0, 0), (1, 1), "north"),
                     ("seat.lounge", (0, 1), (1, 1)))
        self.assertEqual(facing.fireside(room, [(0, 5)])["pieces"][1]["at"], [0, 1])

    def test_outdoors_nothing_moves(self):
        room = self.hearth()
        room["outdoor"] = True
        self.assertIs(facing.fireside(room), room)


class TestPlaced(unittest.TestCase):
    """The assembler's own pick, for a real object on each wall."""

    def test_a_backed_object_points_its_back_at_its_wall(self):
        lib = library.load()
        rack = next(o for o in lib.objects.values() if o["id"] == "rack.weapon")
        for side, world in (("north", "south"), ("south", "north"),
                            ("east", "east"), ("west", "west")):
            rot = facing.rot_for(rack, random.Random(0).randrange(4), [side])
            self.assertEqual(TURN_SIDES[rot], world)
        self.assertEqual(assembler._plan_side("north"), "south")


if __name__ == "__main__":
    unittest.main()
