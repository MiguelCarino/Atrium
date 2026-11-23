"""theme-from-wallpaper.py's write_outputs(force=False): the slideshow's turn
every 10 minutes writes and reloads nothing when the accent comes out the
same -- each rewrite restyled both bars, reloaded mako and re-ran
lua/display.lua for the same colour. A theme switch (force) always writes.

Hermetic: the two generated files live in a temp folder, and theme.apply_apps
and subprocess.run are stubbed, so nothing reaches the bars or Hyprland."""
import os
import tempfile
import unittest
from unittest import mock

import helpers

tfw = helpers.import_script("theme-from-wallpaper.py", "theme_from_wallpaper")


class AccentUnchanged(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        bar = os.path.join(self.dir.name, "accent.css")
        mako = os.path.join(self.dir.name, "accent")
        self.runs = []
        for patch in (mock.patch.object(tfw, "WAYBAR_ACCENT", bar),
                      mock.patch.object(tfw, "MAKO_ACCENT", mako),
                      mock.patch.object(tfw, "custom", lambda: ""),
                      mock.patch.object(tfw, "ambient_tint", lambda a: a),
                      mock.patch.object(tfw.theme, "apply_apps", lambda a: self.runs.append(("apps", a))),
                      mock.patch.object(tfw.subprocess, "run",
                                        lambda argv, **_: self.runs.append(tuple(argv[:2])))):
            patch.start()
            self.addCleanup(patch.stop)

    def test_same_accent_does_nothing_on_the_periodic_pass(self):
        tfw.write_outputs("#3ad149", "a.png", force=False)       # first time: written
        self.assertTrue(self.runs)
        self.runs.clear()
        tfw.write_outputs("#3ad149", "b.png", force=False)       # new picture, same colour
        self.assertEqual(self.runs, [])

    def test_a_new_accent_writes(self):
        tfw.write_outputs("#3ad149", "a.png", force=False)
        self.runs.clear()
        tfw.write_outputs("#ff8800", "b.png", force=False)
        self.assertIn(("apps", "#ff8800"), self.runs)
        with open(tfw.WAYBAR_ACCENT) as handle:
            self.assertIn("#ff8800", handle.read())

    def test_force_always_writes(self):
        tfw.write_outputs("#3ad149", "a.png")
        self.runs.clear()
        tfw.write_outputs("#3ad149", "a.png")
        self.assertIn(("makoctl", "reload"), self.runs)


if __name__ == "__main__":
    unittest.main()
