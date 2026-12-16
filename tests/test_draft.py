"""``services.draft.Draft``: edits on copies of a scene's lines, put back together."""

import unittest

from x32scene import Scene
from x32scene.services.draft import Draft

TEXT = "/ch/01/mix ON   0.0 ON +0 OFF   -oo\n/ch/02/mix ON  -4.8 ON +0 OFF   -oo\n"


class DraftTest(unittest.TestCase):
    def setUp(self):
        self.sc = Scene.parse(TEXT)
        self.draft = Draft(self.sc)

    def test_the_scene_is_untouched_until_write(self):
        self.draft.get("/ch/01/mix").set_arg(0, "OFF")
        self.assertEqual(self.sc.dump(), TEXT)
        self.assertEqual(self.draft.write(), ["/ch/01/mix"])
        self.assertEqual(self.sc.get("/ch/01/mix").raw, "/ch/01/mix OFF 0.0 ON +0 OFF -oo")
        self.assertTrue(self.sc.get("/ch/01/mix").dirty)

    def test_a_later_get_reads_the_earlier_edit(self):
        self.draft.get("/ch/01/mix").set_arg(0, "OFF")
        self.assertEqual(self.draft.get("/ch/01/mix").args[0], "OFF")

    def test_a_line_only_read_stays_verbatim_and_is_not_reported(self):
        self.draft.get("/ch/02/mix")
        self.assertEqual(self.draft.write(), [])
        self.assertEqual(self.sc.dump(), TEXT)
        self.assertFalse(self.sc.get("/ch/02/mix").dirty)

    def test_an_absent_path_is_none(self):
        self.assertIsNone(self.draft.get("/ch/03/mix"))

    def test_a_draft_of_a_draft_writes_into_the_outer_one_only(self):
        inner = Draft(self.draft)
        inner.get("/ch/01/mix").set_arg(0, "OFF")
        inner.write()
        self.assertEqual(self.draft.get("/ch/01/mix").args[0], "OFF")
        self.assertEqual(self.sc.dump(), TEXT)
        self.draft.write()
        self.assertEqual(self.sc.get("/ch/01/mix").args[0], "OFF")


if __name__ == "__main__":
    unittest.main()
