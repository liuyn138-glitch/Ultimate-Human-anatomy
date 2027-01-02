"""The snapshot must notice every change below a directory and nothing else."""

import os
import tempfile
import unittest
from pathlib import Path

from snapshot import SnapshotError, snapshot


class Snapshot(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.root = self.base / "examples"
        for name, text in (("renal.csv", "1"), ("r3/study.json", "2"), ("r5a/study.json", "3"), ("r5a/deep/er/x.bin", "4")):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        self.before = snapshot(self.root)

    def link(self, name: str, target: str) -> None:
        try:
            os.symlink(target, self.root / name)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"links cannot be created here: {error}")

    def test_nested_directories_are_read(self):
        """The case that stopped the fault-injection campaign: examples/ gained subdirectories."""
        self.assertEqual([k for k in self.before if not k.endswith("/")], ["r3/study.json", "r5a/deep/er/x.bin", "r5a/study.json", "renal.csv"])

    def test_same_content_gives_the_same_snapshot_in_the_same_order(self):
        again = snapshot(self.root)
        self.assertEqual(list(again.items()), list(self.before.items()))
        self.assertEqual(list(again), sorted(again))

    def test_equal_names_in_different_directories_stay_apart(self):
        self.assertNotEqual(self.before["r3/study.json"], self.before["r5a/study.json"])
        a, b = self.root / "r3/study.json", self.root / "r5a/study.json"
        first, second = a.read_bytes(), b.read_bytes()
        a.write_bytes(second)
        b.write_bytes(first)
        self.assertNotEqual(snapshot(self.root), self.before)

    def test_every_kind_of_change_is_noticed(self):
        def modify(): (self.root / "r5a/deep/er/x.bin").write_text("5", encoding="utf-8")
        def add(): (self.root / "r3/new").write_text("", encoding="utf-8")
        def remove(): (self.root / "r3/new").unlink()
        def rename(): (self.root / "r3/study.json").rename(self.root / "r3/other.json")
        def empty_directory(): (self.root / "r3/empty").mkdir()
        def remove_directory(): (self.root / "r3/empty").rmdir()
        seen = [self.before]
        for change in (modify, add, remove, rename, empty_directory, remove_directory):
            with self.subTest(change=change.__name__):
                change()
                seen.append(snapshot(self.root))
                self.assertNotEqual(seen[-1], seen[-2])
        self.assertEqual(seen[3], seen[1])  # adding and removing a file leaves no trace
        self.assertEqual(seen[6], seen[4])

    def test_link_is_recorded_and_not_followed(self):
        self.link("r3/shortcut", "../r5a")
        now = snapshot(self.root)
        self.assertEqual(now["r3/shortcut"], "link ../r5a")
        self.assertFalse([k for k in now if k.startswith("r3/shortcut/")])
        (self.root / "r3/shortcut").unlink()
        self.link("r3/shortcut", "../renal.csv")
        self.assertNotEqual(snapshot(self.root)["r3/shortcut"], now["r3/shortcut"])

    def test_link_to_itself_does_not_loop(self):
        self.link("r3/loop", "../r3")
        self.assertEqual(snapshot(self.root)["r3/loop"], "link ../r3")

    def test_links_that_leave_the_directory_are_refused(self):
        (self.base / "outside").mkdir()
        (self.base / "outside/secret").write_text("x", encoding="utf-8")
        for target in ("../../outside", "../../outside/secret", str(self.base / "outside"), "../../missing"):
            with self.subTest(target=target):
                self.link("r3/out", target)
                with self.assertRaisesRegex(SnapshotError, "leaves"):
                    snapshot(self.root)
                (self.root / "r3/out").unlink()

    def test_root_must_be_a_real_directory(self):
        self.link("../alias", str(self.root))
        for path in (self.base / "alias", self.base / "missing", self.root / "renal.csv"):
            with self.subTest(path=path.name), self.assertRaises(SnapshotError):
                snapshot(path)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "no named pipes on this system")
    def test_special_files_are_refused_without_being_opened(self):
        os.mkfifo(self.root / "r3/pipe")
        with self.assertRaisesRegex(SnapshotError, "neither"):
            snapshot(self.root)


if __name__ == "__main__":
    unittest.main()
