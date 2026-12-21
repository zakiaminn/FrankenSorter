"""python3 -m unittest. no model needed, this is the stuff that touches files."""
import os
import tempfile
import unittest
from unittest import mock

import sorter_core as core

COURSES = {"PROG30000": "", "MATH22500": ""}


class Codes(unittest.TestCase):
    def test_filenames(self):
        for name, want in {
            "MATH 22500 Final.pdf": "MATH22500",
            "math_22500final.pdf": "MATH22500",
            "PROG30000-Fall2026.pdf": "PROG30000",
            "CPSC_319_Syllabus.pdf": "CPSC319",
            "ENGG481 Course July 2026.pdf": "ENGG481",
            "Rent July 2026.pdf": None,
            "IMG_1234.HEIC": None,
            "scan0042.pdf": None,
            "Resume Fall 2026.pdf": None,
            "wall-100.png": None,
        }.items():
            self.assertEqual(core.course_from_filename(name, COURSES), want, name)

    def test_text(self):
        self.assertEqual(core.course_from_text("Course: Math 22500", COURSES), "MATH22500")
        self.assertEqual(core.course_from_text("PROG23672 STL", COURSES), "PROG23672")
        self.assertIsNone(core.course_from_text("PROG30000 A+ MATH22500 B", COURSES))

    def test_clean_name(self):
        self.assertEqual(core.clean_name("../../etc/passwd", "a.pdf"), "etcpasswd.pdf")
        self.assertEqual(core.clean_name("GnuPG 2.4.8", "x.zip"), "GnuPG 2.4.8.zip")
        self.assertEqual(core.clean_name("Bill.PDF", "x.pdf"), "Bill.pdf")
        self.assertEqual(core.clean_name("Beach", "IMG_1.HEIC"), "Beach.HEIC")
        self.assertEqual(core.clean_name("...", "x.pdf"), "x.pdf")


    def test_only_unclear_names_get_renamed(self):
        for name in ("483920174655.pdf", "IMG_1234.HEIC", "Doc1.docx", "scan 0042.pdf",
                     "Screenshot 2026-12-01 at 9.41.png", "940c1da5c99148a8.png"):
            self.assertTrue(core.is_unclear(name), name)
        for name in ("Lab 6.pdf", "1-Introduction.pdf", "maple-street-kitchen.png",
                     "Acme_Cover_Letter.pdf", "Assignment2Part2.xlsx", "Final Exam.pdf"):
            self.assertFalse(core.is_unclear(name), name)


class Moves(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src, self.dst = os.path.join(tmp.name, "src"), os.path.join(tmp.name, "dst")
        os.makedirs(os.path.join(self.src, "a folder"))
        for name in ("a.pdf", "b.pdf", "c.pdf", ".hidden", "~$lock.docx", "half.crdownload"):
            self.write(self.src, name, name)
        patches = [
            mock.patch.object(core, "HISTORY_PATH", os.path.join(tmp.name, "state", "history.json")),
            mock.patch.object(core, "Router", self.FakeRouter),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    class FakeRouter:
        """everything is called same.pdf, so every file is a name clash."""
        def __init__(self, config): pass
        def decide(self, path, filename):
            return {"folder": "Personal/Medical", "name": "same.pdf", "about": "", "decided_by": "model"}

    def write(self, folder, name, text):
        with open(os.path.join(folder, name), "w") as f:
            f.write(text)

    def snapshot(self):
        out = {}
        for root, _, files in os.walk(self.src):
            for f in files:
                path = os.path.join(root, f)
                with open(path) as fh:
                    out[path] = (fh.read(), os.stat(path).st_mtime)
        return out

    def plan(self):
        return core.build_plan(self.src, self.dst, {"model": "x"}, log=lambda m: None)

    def apply(self, plan):
        return core.apply_plan(plan, log=lambda m: None)

    def undo(self):
        return core.undo_last(log=lambda m: None)

    def test_preview_touches_nothing(self):
        before = self.snapshot()
        plan = self.plan()
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(os.path.exists(self.dst))
        self.assertEqual([os.path.basename(m["to"]) for m in plan["moves"]],
                         ["same.pdf", "same (2).pdf", "same (3).pdf"])

    def test_identical_files_stay_together(self):
        self.write(self.src, "a (1).pdf", "a.pdf")
        def decide(router, path, filename):
            return {"folder": f"Folder for {filename}", "name": filename, "about": "", "decided_by": "model"}
        with mock.patch.object(self.FakeRouter, "decide", decide):
            folders = {os.path.basename(m["from"]): m["folder"] for m in self.plan()["moves"]}
        self.assertEqual(folders["a.pdf"], folders["a (1).pdf"])
        self.assertNotEqual(folders["a.pdf"], folders["b.pdf"])  # same size, different file

    def test_new_names_dont_bump_existing_ones(self):
        def decide(router, path, filename):
            name = "c.pdf" if filename == "a.pdf" else filename
            return {"folder": "Work", "name": name, "about": "", "decided_by": "model"}
        with mock.patch.object(self.FakeRouter, "decide", decide):
            names = {os.path.basename(m["from"]): os.path.basename(m["to"]) for m in self.plan()["moves"]}
        self.assertEqual(names, {"a.pdf": "c (2).pdf", "b.pdf": "b.pdf", "c.pdf": "c.pdf"})

    def test_round_trip(self):
        before, plan = self.snapshot(), self.plan()
        self.assertEqual(self.apply(plan), (3, 0))
        self.assertTrue(all(os.path.exists(m["to"]) for m in plan["moves"]))
        self.assertEqual(self.undo(), (3, 0))
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(os.path.exists(self.dst))
        self.assertEqual(self.undo(), (0, 0))

    def test_never_overwrites(self):
        plan = self.plan()
        os.makedirs(os.path.join(self.dst, "Personal", "Medical"))
        self.write(os.path.join(self.dst, "Personal", "Medical"), "same.pdf", "was here first")
        self.apply(plan)
        with open(os.path.join(self.dst, "Personal", "Medical", "same.pdf")) as f:
            self.assertEqual(f.read(), "was here first")
        self.assertEqual(self.undo(), (3, 0))
        self.assertEqual(os.listdir(os.path.join(self.dst, "Personal", "Medical")), ["same.pdf"])

    def test_skips_files_changed_since_preview(self):
        plan = self.plan()
        self.write(self.src, "a.pdf", "something longer than before")
        os.remove(os.path.join(self.src, "b.pdf"))
        self.assertEqual(self.apply(plan), (1, 2))

    def test_undo_wont_clobber_and_can_retry(self):
        self.apply(self.plan())
        self.write(self.src, "b.pdf", "a new b")
        self.assertEqual(self.undo(), (2, 1))
        os.remove(os.path.join(self.src, "b.pdf"))
        self.assertEqual(self.undo(), (1, 0))

    def test_undo_goes_back_one_sort_at_a_time(self):
        self.apply(self.plan())
        self.write(self.src, "later.pdf", "later")
        self.apply(self.plan())
        self.assertEqual(self.undo(), (1, 0))
        self.assertEqual(self.undo(), (3, 0))

    def test_rejects_a_plan_that_points_elsewhere(self):
        plan = self.plan()
        plan["moves"][0]["to"] = os.path.join(self.dst, "..", "escaped.pdf")
        with self.assertRaises(core.SorterError):
            self.apply(plan)
        self.assertEqual(len(core.list_files(self.src)), 3)


if __name__ == "__main__":
    unittest.main()
