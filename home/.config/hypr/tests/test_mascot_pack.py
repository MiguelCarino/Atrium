"""A theme that brings its own mascot (mascots.py, "A theme can bring its own
mascot"): themes/<name>/mascot.py is registered under the folder's name, and
its sprite reaches mascot_icons. A built-in theme's name is never taken over,
and a pack that does not load is skipped."""
import importlib
import os
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))

import mascot_icons as mi  # noqa: E402
import mascots  # noqa: E402

PACK = '''
PANEL = "#010203"
TITLE = "Demo chat"
UI = {"send": "Go"}
TOPIC_LINES = {}


class Mascot:
    def __init__(self, cols, rows):
        self.cols, self.rows = cols, rows


def icon_sprite(rows):
    return {"k": "#000000"}, rows(*["k" * 16] * 16)
'''


class Pack(unittest.TestCase):
    def setUp(self):
        self.root = mascots._themes_dir()
        self.made = []
        for name, body in (("demo-pack", PACK), ("moe", PACK), ("broken-pack", "raise RuntimeError('no')\n")):
            folder = os.path.join(self.root, name)
            fresh = not os.path.isdir(folder)
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, "mascot.py")
            if os.path.exists(path):
                continue
            with open(path, "w", encoding="utf-8") as f:
                f.write(body)
            self.made.append((folder if fresh else None, path))
        self.err, sys.stderr = sys.stderr, open(os.devnull, "w")
        importlib.reload(mascots)

    def tearDown(self):
        sys.stderr.close()
        sys.stderr = self.err
        for folder, path in self.made:
            if folder:
                shutil.rmtree(folder, ignore_errors=True)
            else:
                os.remove(path)
        for name in ("demo-pack", "broken-pack"):
            mi.SPRITES.pop(name, None)
        importlib.reload(mascots)

    def test_registered_under_the_folder_name(self):
        self.assertIn("demo-pack", mascots.MODULES)
        self.assertIn("demo-pack", mascots.THEMES)
        self.assertEqual(mascots.panel("demo-pack"), "#010203")
        self.assertEqual(mascots.Mascot(8, 4, "demo-pack").cols, 8)
        self.assertEqual(mascots.pack("demo-pack").TITLE, "Demo chat")

    def test_a_built_in_name_is_not_taken_over(self):
        self.assertEqual(mascots.MODULES["moe"], "moe_mascot")
        self.assertIsNone(mascots.pack("moe"))

    def test_a_pack_that_fails_is_skipped(self):
        self.assertNotIn("broken-pack", mascots.MODULES)
        self.assertIsNone(mascots.pack("broken-pack"))

    def test_its_sprite_reaches_the_icons(self):
        mi._pack_sprites()
        palette, rows = mi.SPRITES["demo-pack"]()
        self.assertEqual((len(rows), len(rows[0])), (16, 16))
        self.assertEqual(palette, {"k": "#000000"})


if __name__ == "__main__":
    unittest.main()
