"""The per-run debug log: a generate run leaves a debug.log in its out dir —
the header (mode, seed), the model phases' starts and ends, the layout's
attempt and done lines, every line stamped; relayout writes its own log; and
the logger itself is a silent no-op with nothing started and never raises on
an unwritable out dir."""
import os
import re
import tempfile
import unittest

from tests.test_model import ScriptedClient, canned_replies
from worldgen import api, debuglog

FIXTURES = os.path.join(os.path.dirname(__file__), "..", "fixtures")


def _read_log(out_dir):
    with open(os.path.join(out_dir, "debug.log"), encoding="utf-8") as f:
        return f.read()


def _events(text):
    """The log lines without their timestamps: what each line says."""
    return [line.split(" ", 1)[1] for line in text.rstrip("\n").split("\n")]


class TestGenerateLeavesADebugLog(unittest.TestCase):
    def setUp(self):
        self.addCleanup(debuglog.stop)

    def test_generate_log_holds_header_phases_and_done(self):
        client = ScriptedClient(canned_replies())
        with tempfile.TemporaryDirectory() as tmp:
            api.generate("a mill village", client=client, seed=3, cast=False,
                         out_dir=tmp, library=False)
            text = _read_log(tmp)
        for line in text.rstrip("\n").split("\n"):
            self.assertRegex(line, r"^\d\d:\d\d:\d\d\.\d\d\d ", "every line is stamped")
        events = _events(text)
        self.assertIn("mode=generate", events)
        self.assertIn("seed=3", events)
        self.assertIn('idea="a mill village"', events)
        self.assertTrue(any(e.startswith("phase P1 start") for e in events),
                        "no phase start line")
        self.assertTrue(any(e.startswith("phase P1 done ") for e in events),
                        "no phase done line")
        self.assertTrue(any(e.startswith("layout.done ") for e in events),
                        "no layout.done line")
        self.assertTrue(any(e.startswith("done ") for e in events), "no done line")

    def test_a_clean_run_still_logs_its_one_attempt(self):
        # the canned village-scale layout drops nothing: one attempt, one line
        client = ScriptedClient(canned_replies())
        with tempfile.TemporaryDirectory() as tmp:
            api.generate("a mill village", client=client, seed=1, cast=False,
                         out_dir=tmp, library=False)
            text = _read_log(tmp)
        attempts = [e for e in _events(text) if e.startswith("attempt ")]
        self.assertEqual(len(attempts), 1, attempts)
        self.assertRegex(attempts[0], r"^attempt 1 done \d+\.\d+s dropped=0$")

    def test_relayout_writes_its_own_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            api.relayout(os.path.join(FIXTURES, "village.json"), seed=5, out_dir=tmp)
            text = _read_log(tmp)
        events = _events(text)
        self.assertIn("mode=relayout", events)
        self.assertIn("seed=5", events)
        self.assertTrue(any(e.startswith("plan=") for e in events), "no plan line")
        self.assertTrue(any(e.startswith("attempt 1 done ") for e in events))
        self.assertTrue(any(e.startswith("layout.done ") for e in events))
        self.assertTrue(any(e.startswith("done ") for e in events))


class TestTheLoggerItself(unittest.TestCase):
    def setUp(self):
        self.addCleanup(debuglog.stop)

    def test_log_without_a_started_log_is_a_silent_no_op(self):
        debuglog.log("nothing", a=1)
        debuglog.write("raw line")
        debuglog.stop()
        debuglog.log("still nothing")

    def test_an_unwritable_out_dir_never_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            blocker = os.path.join(tmp, "not-a-dir")
            with open(blocker, "w", encoding="utf-8") as f:
                f.write("in the way")
            debuglog.start(blocker, [("mode", "generate")])
            debuglog.log("event", x=1)
            self.assertFalse(os.path.exists(os.path.join(blocker, "debug.log")))


if __name__ == "__main__":
    unittest.main()
