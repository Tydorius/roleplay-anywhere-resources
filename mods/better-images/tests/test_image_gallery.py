"""Image Gallery: which things of a 1.0 scenario get an image card.

    python -m unittest discover -s mods/better-images/tests
"""
import json, shutil, subprocess, sys, tempfile, threading, unittest, urllib.error, urllib.request
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import image_gallery as ig  # noqa: E402

BACKFILL = Path(__file__).resolve().parent.parent / "backfill_media_names.py"

SCENARIO = {
    "name": "Test",
    "imageSettings": {"promptFormat": "${prompt}, watercolor", "models": {}},
    "objectTemplates": [
        {"id": "otpl_bed", "name": "Bed", "physicalDescription": "A plain bed", "size": [1, 2]},
        {"id": "otpl_door", "name": "Oak door", "physicalDescription": "An oak door", "door": "wood"},
        {"id": "otpl_bike", "name": "Bicycle", "physicalDescription": "A red bicycle", "size": [1, 1],
         "vehicle": "ride", "sheet": "bicycle"},
    ],
    # 0.18 hostile templates (htpl_), migrated by the game, and 1.0 NPC templates (ntpl_)
    "hostileNpcTemplates": [
        {"id": "htpl_wolf", "name": "Dire wolf", "physicalDescription": "Gaunt grey wolf", "animationId": "wolf"},
    ],
    "npcTemplates": [
        {"id": "ntpl_guard", "name": "Guard", "gender": "male", "physicalDescription": "Mailed town guard"},
    ],
    "entities": [
        {"id": "npc_alys", "type": "npc", "name": "Alys", "gender": "female", "physicalDescription": "Innkeeper"},
        {"id": "npc_wolf1", "type": "npc", "name": "Dire wolf 1", "templateId": "htpl_wolf"},
        {"id": "npc_guard1", "type": "npc", "name": "Guard 1", "templateId": "ntpl_guard"},
        {"id": "obj_bed1", "type": "object", "name": "Bed", "templateId": "otpl_bed"},
    ],
}


class ListItems(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "scenario.json").write_text(json.dumps(SCENARIO), "utf-8")
        for iid, kind in [("htpl_wolf", "portrait"), ("otpl_bed", "sprite")]:
            (self.dir / "media" / iid).mkdir(parents=True)
            (self.dir / "media" / iid / f"{iid}-{kind}.webp").write_bytes(b"RIFF")

    def tearDown(self):
        self.tmp.cleanup()

    def items(self):
        r = ig.list_items({"id": "work/x", "dir": self.dir, "data": self.dir / "scenario.json"})
        return {i["id"]: i for i in r["items"]}, r["promptFormat"]

    def test_npc_templates_are_portraits_with_descriptions(self):
        items, _ = self.items()
        wolf, guard = items["htpl_wolf"], items["ntpl_guard"]
        self.assertEqual((wolf["kind"], wolf["name"], wolf["known"]), ("portrait", "Dire wolf", True))
        self.assertEqual(wolf["file"], "htpl_wolf-portrait.webp")
        self.assertEqual(wolf["desc"], "Gaunt grey wolf")       # a creature: no name or gender
        self.assertEqual(wolf["subject"], "creature")
        self.assertEqual(guard["desc"], "Guard (male): Mailed town guard")  # the game's own wording
        self.assertIsNone(guard["file"])

    def test_npcs_spawned_from_a_template_use_its_portrait(self):
        items, _ = self.items()
        self.assertIn("npc_alys", items)
        self.assertNotIn("npc_wolf1", items)
        self.assertNotIn("npc_guard1", items)

    def test_doors_have_no_sprite_and_sheet_vehicles_say_so(self):
        items, _ = self.items()
        self.assertNotIn("otpl_door", items)
        self.assertIsNone(items["otpl_bed"]["note"])
        self.assertIn("vehicle sheet", items["otpl_bike"]["note"])
        self.assertEqual(items["otpl_bed"]["aspect"], round(1.5 / 2.5, 4))

    def test_prompt_format_is_passed_on(self):
        _, fmt = self.items()
        self.assertEqual(fmt, "${prompt}, watercolor")


class PromptFormat(unittest.TestCase):
    """1.0 wraps the description that fills ${DESC} (function i0e in its bundle), for every type."""

    def test_placeholder_and_prefix(self):
        self.assertEqual(ig.format_desc("a bed", "${prompt}, watercolor"), "a bed, watercolor")
        self.assertEqual(ig.format_desc("a bed", "  pixel art "), "pixel art a bed")
        self.assertEqual(ig.format_desc("a bed", ""), "a bed")
        self.assertEqual(ig.format_desc("a bed", None), "a bed")


# ---------------------------------------------------------------- variations: N images per job
def canned_history(pid, n, tag=None):
    """A finished history entry with n saved images (and a temp preview, to be ignored)."""
    imgs = [{"filename": f"anywhere-rpg-portrait_{k:05}_.png", "subfolder": "", "type": "output"} for k in range(n)]
    extra = {"client_id": ig.CLIENT_PREFIX + "test", "create_time": 4102444800000}
    if tag:
        extra["anywhere_rpg_gallery"] = tag
    return {pid: {"prompt": [0, pid, {}, extra, []],
                  "outputs": {"7": {"images": imgs},
                              "9": {"images": [{"filename": "preview.png", "subfolder": "", "type": "temp"}]}},
                  "status": {"status_str": "success", "completed": True, "messages": [
                      ["execution_start", {"timestamp": 1000}], ["execution_success", {"timestamp": 5000}]]}}}


class FakeComfy:
    """Stands in for ig.comfy: canned history; /view returns the file name as the image bytes."""
    def __init__(self, hist):
        self.hist, self.calls = hist, []

    def __call__(self, url, path, body=None, timeout=60):
        self.calls.append(path)
        if path.startswith("/view?"):
            return parse_qs(path[len("/view?"):])["filename"][0].encode()
        if path.startswith("/history/"):
            pid = path.split("/")[2]
            return json.dumps({pid: self.hist[pid]} if pid in self.hist else {}).encode()
        if path.startswith("/history"):
            return json.dumps(self.hist).encode()
        raise AssertionError("unexpected ComfyUI call " + path)

    def views(self):
        return [c for c in self.calls if c.startswith("/view")]


def running_job(pid):
    return {"pid": pid, "url": "http://comfy", "source": "work/x", "id": "npc_alys", "kind": "portrait",
            "state": "running", "position": None, "submitted": 0, "started": 1, "finished": None, "error": None,
            "meta": {"seed": 7}, "imgs": [], "pngs": {}, "misses": 0}


def pending_job(pid, iid="npc_alys"):
    return {**running_job(pid), "id": iid, "state": "pending", "position": 3, "started": None}


class Variations(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.patches = [mock.patch.object(ig, "STATE", root / "state.json"),
                        mock.patch.object(ig, "WORK", root / "work"),
                        mock.patch.dict(ig.JOBS, clear=True)]
        for p in self.patches:
            p.start()
        self.ws = root / "work" / "x"
        (self.ws / "media").mkdir(parents=True)
        (self.ws / "scenario.json").write_text(json.dumps(SCENARIO), "utf-8")
        self.src = {"id": "work/x", "dir": self.ws, "data": self.ws / "scenario.json"}

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def finished(self, n):
        fake = FakeComfy(canned_history("P", n))
        j = running_job("P")
        with mock.patch.object(ig, "comfy", fake):
            ig.finish(j)
        return j, fake

    def test_four_outputs_give_four_candidates_fetched_lazily(self):
        j, fake = self.finished(4)
        self.assertEqual((j["state"], ig.public(j)["count"]), ("done", 4))
        self.assertEqual(fake.views(), [])  # nothing downloaded until the page asks

    def test_result_png_fetches_the_chosen_variation_once(self):
        j, fake = self.finished(4)
        with mock.patch.object(ig, "comfy", fake):
            self.assertEqual(ig.result_png(j, 2), b"anywhere-rpg-portrait_00002_.png")
            ig.result_png(j, 2)
            self.assertEqual(len(fake.views()), 1)
            with self.assertRaises(LookupError):
                ig.result_png(j, 4)

    def test_one_image_is_as_before(self):
        j, fake = self.finished(1)
        self.assertEqual(ig.public(j)["count"], 1)
        with mock.patch.object(ig, "comfy", fake):
            self.assertEqual(ig.result_png(j), b"anywhere-rpg-portrait_00000_.png")

    def test_adopt_keeps_every_variation_and_skips_reviewed(self):
        tag = {"source": "work/x", "id": "npc_alys", "kind": "portrait", "meta": {"seed": 7}}
        with mock.patch.object(ig, "comfy", FakeComfy(canned_history("A", 4, tag))):
            self.assertEqual(ig.adopt(self.src, "http://comfy"), 1)
        self.assertEqual(len(ig.JOBS["A"]["imgs"]), 4)
        self.assertEqual(ig.public(ig.JOBS["A"])["count"], 4)
        ig.mark_reviewed("A")
        ig.JOBS.clear()
        with mock.patch.object(ig, "comfy", FakeComfy(canned_history("A", 4, tag))):
            self.assertEqual(ig.adopt(self.src, "http://comfy"), 0)

    def test_a_retried_result_never_comes_back(self):
        # Retry replaces a result waiting for review; once the new one is discarded, a Reload's
        # adopt() must not bring the replaced one back from ComfyUI's history
        tag = {"source": "work/x", "id": "npc_alys", "kind": "portrait", "meta": {"seed": 7}}
        with mock.patch.object(ig, "comfy", FakeComfy(canned_history("A", 1, tag))):
            self.assertEqual(ig.adopt(self.src, "http://comfy"), 1)
        queue = lambda url, path, body=None, timeout=60: json.dumps({"prompt_id": "B"}).encode()
        with mock.patch.object(ig, "build", return_value=({}, {"seed": 8})), \
                mock.patch.object(ig, "comfy", queue):
            ig.submit({"source": "work/x", "id": "npc_alys", "kind": "portrait"}, {"comfy": "http://comfy"}, replace=True)
        self.assertEqual(set(ig.JOBS), {"B"})
        self.assertIn("A", ig.load_state())
        ig.JOBS.pop("B"); ig.mark_reviewed("B")  # the new result discarded
        with mock.patch.object(ig, "comfy", FakeComfy(canned_history("A", 1, tag))):
            self.assertEqual(ig.adopt(self.src, "http://comfy"), 0)

    def test_keep_index_two_writes_that_image(self):
        j, fake = self.finished(4)
        ig.JOBS["P"] = j
        ig.Handler.store = Path(self.tmp.name) / "store"
        srv = ig.ThreadingHTTPServer(("127.0.0.1", 0), ig.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        post = lambda path, data=b"": urllib.request.urlopen(urllib.request.Request(base + path, data=data, method="POST")).read()
        try:
            with mock.patch.object(ig, "comfy", fake):
                picked = urllib.request.urlopen(base + "/api/result?pid=P&i=2").read()
                first = urllib.request.urlopen(base + "/api/result?pid=P").read()
            self.assertEqual(picked, b"anywhere-rpg-portrait_00002_.png")
            self.assertEqual(first, b"anywhere-rpg-portrait_00000_.png")
            webp = b"RIFF\x00\x00\x00\x00WEBP" + picked  # what the page makes of the picked PNG
            post("/api/save?source=work/x&id=npc_alys&kind=portrait", webp)
            post("/api/forget?pid=P")
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual((self.ws / "media" / "npc_alys" / "npc_alys-portrait.webp").read_bytes(), webp)
        self.assertNotIn("P", ig.JOBS)
        self.assertEqual(ig.load_state(), {"P"})
        self.assertEqual(json.loads((self.ws / "media-names.json").read_text("utf-8")),
                         {"npc_alys": "Alys"})  # the keep also records the template's name


class SubmitGuard(unittest.TestCase):
    """One job per image: submit() refuses a second while one is generating or waiting for review;
    Retry (replace) still swaps a finished result out and discards the old one."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.patches = [mock.patch.object(ig, "STATE", root / "state.json"),
                        mock.patch.dict(ig.JOBS, clear=True)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def no_comfy(self):
        def boom(url, path, body=None, timeout=60):
            raise AssertionError("nothing may reach ComfyUI when submit refuses")
        return boom

    def test_refuses_while_the_same_image_is_generating(self):
        ig.JOBS["P"] = running_job("P")
        with mock.patch.object(ig, "comfy", self.no_comfy()):
            with self.assertRaises(ValueError) as cm:
                ig.submit({"source": "work/x", "id": "npc_alys", "kind": "portrait"}, {"comfy": "http://comfy"})
        self.assertIn("already generating", str(cm.exception))

    def test_refuses_a_finished_result_unless_the_client_replaces_it(self):
        ig.JOBS["P"] = {**running_job("P"), "state": "done"}
        with mock.patch.object(ig, "comfy", self.no_comfy()):
            with self.assertRaises(ValueError) as cm:
                ig.submit({"source": "work/x", "id": "npc_alys", "kind": "portrait"}, {"comfy": "http://comfy"})
        self.assertIn("waiting for review", str(cm.exception))
        # Retry says replace: the old result is discarded and only the new job remains
        queue = lambda url, path, body=None, timeout=60: json.dumps({"prompt_id": "B"}).encode()
        with mock.patch.object(ig, "build", return_value=({}, {"seed": 8})), \
                mock.patch.object(ig, "comfy", queue):
            ig.submit({"source": "work/x", "id": "npc_alys", "kind": "portrait"}, {"comfy": "http://comfy"}, replace=True)
        self.assertEqual(set(ig.JOBS), {"B"})
        self.assertIn("P", ig.load_state())

    def test_an_errored_job_does_not_block_a_new_one(self):
        ig.JOBS["P"] = {**running_job("P"), "state": "error", "error": "ComfyUI error: x"}
        queue = lambda url, path, body=None, timeout=60: json.dumps({"prompt_id": "B"}).encode()
        with mock.patch.object(ig, "build", return_value=({}, {"seed": 8})), \
                mock.patch.object(ig, "comfy", queue):
            ig.submit({"source": "work/x", "id": "npc_alys", "kind": "portrait"}, {"comfy": "http://comfy"})
        self.assertEqual(set(ig.JOBS), {"B"})
        self.assertIn("P", ig.load_state())


class FakeQueue:
    """Stands in for ig.comfy around a ComfyUI queue: /queue lists it, {"delete": ...} drains it,
    /prompt re-posts an entry and answers with a fresh prompt id. An entry's tag carries the pid
    it was posted for, so tests can follow who was re-posted in what order."""

    def __init__(self, pending=(), running=(), fail=()):
        self.entries = {pid: [k, pid, {"wf": pid}, {"anywhere_rpg_gallery": {"id": pid}}]
                        for k, pid in enumerate(pending)}
        self.running = {pid: [0, pid, {}, {}, []] for pid in running}
        self.calls, self.fail = [], set(fail)

    def __call__(self, url, path, body=None, timeout=60):
        self.calls.append((path, body))
        if path == "/queue" and body is None:
            return json.dumps({"queue_running": list(self.running.values()),
                               "queue_pending": sorted(self.entries.values(), key=lambda e: e[0])}).encode()
        if path == "/queue":
            for pid in body["delete"]:
                self.entries.pop(pid, None)
            return b"{}"
        if path == "/prompt":
            pid = body["extra_data"]["anywhere_rpg_gallery"]["id"]
            if pid in self.fail:
                self.fail.discard(pid)
                raise urllib.error.URLError("comfy down")
            new = "new" + pid
            self.entries[new] = [100 + len(self.entries), new, body["prompt"], body["extra_data"]]
            return json.dumps({"prompt_id": new}).encode()
        raise AssertionError("unexpected ComfyUI call " + path)

    @property
    def posted(self):  # every /prompt attempt, in order
        return [c[1]["extra_data"]["anywhere_rpg_gallery"]["id"] for c in self.calls if c[0] == "/prompt"]

    @property
    def deletes(self):
        return [c[1]["delete"] for c in self.calls if c[0] == "/queue" and c[1] is not None]

    def order(self):  # the queue as ComfyUI would run it after all this
        return [e[1] for e in sorted(self.entries.values(), key=lambda e: e[0])]


class Priority(unittest.TestCase):
    def setUp(self):
        self.patches = [mock.patch.dict(ig.JOBS, clear=True)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()

    def test_a_waiting_job_moves_just_behind_the_running_one(self):
        ig.JOBS["A"] = pending_job("A", "otpl_bed")
        ig.JOBS["C"] = pending_job("C", "npc_alys")
        fake = FakeQueue(pending=["A", "B", "C", "D"], running=["R"])
        with mock.patch.object(ig, "comfy", fake):
            r = ig.prioritize("C")
        self.assertEqual(fake.posted, ["C", "A", "B", "D"])      # the chosen job first, the rest in order
        self.assertEqual(fake.deletes, [["A", "B", "C", "D"]])   # the whole pending queue was drained
        self.assertEqual(fake.order(), ["newC", "newA", "newB", "newD"])
        self.assertEqual(r["pid"], "newC")
        self.assertEqual(set(ig.JOBS), {"newA", "newC"})         # every tracked job remapped to its new pid
        self.assertEqual((ig.JOBS["newC"]["id"], ig.JOBS["newC"]["state"], ig.JOBS["newC"]["position"]),
                         ("npc_alys", "pending", 3))             # tracking kept, only the pid changed
        self.assertEqual(ig.JOBS["newA"]["id"], "otpl_bed")

    def test_running_finished_or_unknown_jobs_are_refused(self):
        ig.JOBS["R"] = running_job("R")
        with mock.patch.object(ig, "comfy", FakeQueue(pending=["A"], running=["R"])):
            with self.assertRaises(ValueError):
                ig.prioritize("R")
        ig.JOBS["P"] = {**running_job("P"), "state": "done"}
        with mock.patch.object(ig, "comfy", FakeQueue(pending=["A"])):
            with self.assertRaises(ValueError):
                ig.prioritize("P")
        with mock.patch.object(ig, "comfy", FakeQueue(pending=["A"])):
            with self.assertRaises(LookupError):
                ig.prioritize("ZZ")

    def test_a_failed_repost_still_puts_the_rest_back(self):
        ig.JOBS["C"] = pending_job("C")
        fake = FakeQueue(pending=["A", "B", "C", "D"], fail={"C"})
        with mock.patch.object(ig, "comfy", fake):
            with self.assertRaises(RuntimeError) as cm:
                ig.prioritize("C")
        self.assertEqual(fake.posted, ["C", "A", "B", "D"])      # the chosen job was tried first, failed...
        self.assertEqual(fake.order(), ["newA", "newB", "newD"])  # ...and the rest went back, in order
        self.assertEqual(set(ig.JOBS), {"C"})                    # the lost job stays tracked, to error out on later polls
        self.assertIn("3 of 4", str(cm.exception))               # ...and the failure is reported


class BatchSize(unittest.TestCase):
    def build(self, family, kind, **extra):
        req = {"kind": kind, "family": family, "desc": "An oak chest", "aspect": 1, **extra}
        files = {r: f"{r}.safetensors" for r in ig.sim.FAMILIES[family]["files"]}
        with mock.patch.object(ig, "object_info", return_value={}), \
                mock.patch.object(ig, "resolve_files", return_value=files), \
                mock.patch.object(ig.random, "randrange", return_value=42):
            return ig.build(req, {"remover": "rembg"}, "http://comfy")

    def test_batch_size_goes_on_the_empty_latent_only(self):
        for family, kind in (("sdxl", "portrait"), ("flux2-klein", "item")):
            wf, meta = self.build(family, kind, variations=4)
            sized = [n for n in wf.values() if "batch_size" in n["inputs"]]
            self.assertEqual([n["inputs"]["batch_size"] for n in sized], [4], family)
            self.assertIn("width=WIDTH", sized[0]["_meta"]["title"])
            self.assertEqual(meta["variations"], [{"seed": 42, "batch_index": k} for k in range(4)])
            self.assertEqual(meta["seed"], 42)
            if kind == "item":  # the background remover takes the whole batch
                self.assertEqual(wf["8"]["inputs"]["images"], ["6", 0])

    def test_one_variation_is_todays_workflow(self):
        for family, kind in (("sdxl", "portrait"), ("flux2-klein", "item")):
            wf, meta = self.build(family, kind)
            self.assertEqual(self.build(family, kind, variations=1), (wf, meta))
            self.assertEqual([n["inputs"]["batch_size"] for n in wf.values() if "batch_size" in n["inputs"]], [1])
            self.assertEqual(meta["variations"], [{"seed": 42, "batch_index": 0}])

    def test_variations_are_clamped(self):
        self.assertEqual([ig.variations(v) for v in (0, 3, 9, "x", None)], [1, 3, 8, 1, 1])


# ------------------------------------------------- media names: kept images survive a regen
class MediaNames(unittest.TestCase):
    """A keep also records the template's name (media-names.json beside scenario.json), and a
    reload matches kept media to the current templates through it: a regen re-issues the ids,
    the names survive."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "scenario.json").write_text(json.dumps(SCENARIO), "utf-8")
        self.src = {"id": "work/x", "dir": self.dir, "data": self.dir / "scenario.json"}

    def tearDown(self):
        self.tmp.cleanup()

    def keep(self, iid, kind="sprite"):
        (self.dir / "media" / iid).mkdir(parents=True)
        (self.dir / "media" / iid / f"{iid}-{kind}.webp").write_bytes(b"RIFF")
        ig.record_media_name(self.src, iid)

    def regen(self):
        """The workspace rebuilt: Bed's template comes back under a fresh id, name unchanged."""
        scenario = json.loads((self.dir / "scenario.json").read_text("utf-8"))
        scenario["objectTemplates"][0]["id"] = "otpl_bed2"
        (self.dir / "scenario.json").write_text(json.dumps(scenario), "utf-8")

    def items(self):
        return {i["id"]: i for i in ig.list_items(self.src)["items"]}

    def test_a_regen_rematches_kept_media_by_name_and_drops_the_orphan(self):
        self.keep("otpl_bed")
        self.regen()
        items = self.items()
        self.assertNotIn("otpl_bed", items)                  # merged, not listed twice
        bed = items["otpl_bed2"]
        self.assertEqual((bed["name"], bed["known"]), ("Bed", True))
        self.assertEqual(bed["file"], "otpl_bed-sprite.webp")
        self.assertEqual(bed["mtime"],
                         int((self.dir / "media" / "otpl_bed" / "otpl_bed-sprite.webp").stat().st_mtime))
        self.assertEqual(json.loads((self.dir / "media-names.json").read_text("utf-8")),
                         {"otpl_bed": "Bed"})

    def test_a_folder_no_snapshot_names_stays_an_orphan(self):
        (self.dir / "media" / "otpl_ghost").mkdir(parents=True)
        (self.dir / "media" / "otpl_ghost" / "otpl_ghost-sprite.webp").write_bytes(b"RIFF")
        ghost = self.items()["otpl_ghost"]
        self.assertEqual((ghost["name"], ghost["known"], ghost["kind"], ghost["file"]),
                         ("otpl_ghost", False, "sprite", "otpl_ghost-sprite.webp"))
        self.assertIsNone(ig.load_media_names(self.src).get("otpl_ghost"))  # nothing to record

    def test_sidecar_entries_survive_a_reload(self):
        # the sidecar is read back and added to, never rebuilt from the current scenario
        self.keep("otpl_bed")
        self.regen()
        (self.dir / "media" / "otpl_bike").mkdir(parents=True)
        (self.dir / "media" / "otpl_bike" / "otpl_bike-sprite.webp").write_bytes(b"RIFF")
        self.items()
        saved = json.loads((self.dir / "media-names.json").read_text("utf-8"))
        self.assertEqual(saved.get("otpl_bed"), "Bed")       # the keep-time entry, gone from the scenario, survives
        self.assertEqual(saved.get("otpl_bike"), "Bicycle")  # the reload added only what was missing
        self.assertEqual(set(saved), {"otpl_bed", "otpl_bike"})

    def test_a_save_never_gets_a_sidecar(self):
        # a save folder must stay clean: the gallery picks its scenario file by newest .json
        src = {"id": "saves/x", "dir": self.dir, "data": self.dir / "scenario.json"}
        (self.dir / "media" / "otpl_bed").mkdir(parents=True)
        (self.dir / "media" / "otpl_bed" / "otpl_bed-sprite.webp").write_bytes(b"RIFF")
        ig.record_media_name(src, "otpl_bed")
        self.assertFalse((self.dir / "media-names.json").exists())


class BackfillScript(unittest.TestCase):
    """backfill_media_names.py on a copy of the real Library-Art-Modern workspace (scenario.json,
    its snapshots and a few of its media folders): the media the regens orphaned get their
    current template's name back from the snapshots on disk."""

    FIXTURE = Path(__file__).resolve().parent / "fixtures" / "Library-Art-Modern"

    def setUp(self):
        if not self.FIXTURE.is_dir():
            self.skipTest("no Library-Art-Modern fixture")
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self.tmp.name) / "Library-Art-Modern"
        shutil.copytree(self.FIXTURE, self.ws)               # the fixture itself is only ever read
        self.src = {"id": "work/x", "dir": self.ws, "data": self.ws / "scenario.json"}

    def tearDown(self):
        self.tmp.cleanup()

    def test_resolves_what_any_snapshot_names(self):
        media = {p.name for p in (self.ws / "media").iterdir() if p.is_dir()}
        snaps = sorted(self.ws.glob("scenario.json.bak*"), key=lambda p: (p.stat().st_mtime, p.name))
        snap_ids = set()
        for p in (*snaps, self.ws / "scenario.json"):
            snap_ids |= set(ig.snapshot_names(p))
        expected = len(media & snap_ids)
        out = subprocess.run([sys.executable, str(BACKFILL), "--work", str(self.tmp.name)],
                             capture_output=True, text=True, check=True).stdout
        self.assertIn(f"Library-Art-Modern: {expected} media folder(s) resolved", out)
        names = ig.load_media_names(self.src)
        self.assertEqual(set(names), media & snap_ids)
        # the pre-regen media resolve to names the current templates still carry, and the load
        # merges them: the current card gets the file, no orphan card is listed for the old id
        current = set(ig.snapshot_names(self.ws / "scenario.json").values())
        self.assertEqual({names[i] for i in ("otpl_mw7gbvhc_10_m1d2", "otpl_mw7gbvhc_11_53da",
                                             "player_mw7gbvhc_dw_sqyc", "otpl_rl14_pen_panel_mod")},
                         {n for n in names.values() if n in current})
        items = {i["id"]: i for i in ig.list_items(self.src)["items"]}
        bed = next(i for i in items.values()
                   if i["name"] == "Stainless steel intensive-care bed [hospital_bed.intensive]")
        self.assertEqual(bed["file"], "otpl_mw7gbvhc_10_m1d2-sprite.webp")
        self.assertNotIn("otpl_mw7gbvhc_10_m1d2", items)
        for gone in ("otpl_rl14_dairy_parlour_stalls_mod", "otpl_mw7gbvhc_4a_j5gd"):  # removed by the regen
            self.assertEqual((items[gone]["known"], items[gone]["name"]), (False, gone))
        self.assertFalse((self.FIXTURE / "media-names.json").exists())


if __name__ == "__main__":
    unittest.main()
