"""DCA and mute-group setters on a stereo-linked pair: the partner follows under the fdrmute
link preference, ``linked=False`` keeps one side, and a refusal writes neither side.

Fixture facts: channels 1/2 are unlinked; channels 11/12 and FX returns 1/2 are linked;
``/config/linkcfg`` is ``ON ON ON ON`` (field 4 is fdrmute).
"""

import os
import unittest

from x32scene import Scene
from x32scene.orchestrators.band_swap import apply_plan
from x32scene.services.groups import dca_members, set_dca, set_mute_group

EXAMPLE = os.path.join(os.path.dirname(__file__), "fixtures", "example.scn")


class GroupLinkTest(unittest.TestCase):
    def setUp(self):
        self.sc = Scene.load(EXAMPLE)

    def _args(self, path):
        return self.sc.get(path).args

    def test_unlinked_channel_edits_one_strip(self):
        self.assertEqual(set_dca(self.sc, 1, 3), ["/ch/01"])
        self.assertEqual(self._args("/ch/01/grp"), ["%00000101", "%000001"])
        self.assertEqual(self._args("/ch/02/grp"), ["%00000001", "%000001"])

    def test_linked_pair_mirrors(self):
        self.assertEqual(set_dca(self.sc, 11, 3), ["/ch/11", "/ch/12"])
        self.assertEqual(self._args("/ch/11/grp")[0], "%00000101")
        self.assertEqual(self._args("/ch/12/grp")[0], "%00000101")

    def test_linked_false_keeps_one_side(self):
        self.assertEqual(set_dca(self.sc, 11, 3, linked=False), ["/ch/11"])
        self.assertEqual(self._args("/ch/12/grp"), ["%00000001", "%000001"])

    def test_fdrmute_off_keeps_one_side(self):
        self.sc.get("/config/linkcfg").set_arg(3, "OFF")
        self.assertEqual(set_mute_group(self.sc, 11, 2), ["/ch/11"])
        self.assertEqual(self._args("/ch/12/grp"), ["%00000001", "%000001"])

    def test_fx_return_pair_mute_group_off(self):
        self.assertEqual(set_mute_group(self.sc, "/fxrtn/01", 6, False),
                         ["/fxrtn/01", "/fxrtn/02"])
        self.assertEqual(self._args("/fxrtn/01/grp")[1], "%000000")
        self.assertEqual(self._args("/fxrtn/02/grp")[1], "%000000")

    def test_damaged_partner_writes_neither_side(self):
        self.sc.get("/ch/12/grp").set_arg(0, "x")
        with self.assertRaisesRegex(ValueError, "/ch/12/grp"):
            set_dca(self.sc, 11, 3)
        self.assertEqual(self._args("/ch/11/grp"), ["%00000001", "%000001"])

    def test_out_of_range_group_names_the_value(self):
        with self.assertRaisesRegex(ValueError, "got 9"):
            set_dca(self.sc, 1, 9)
        with self.assertRaisesRegex(ValueError, "got 7"):
            set_mute_group(self.sc, 1, 7)

    def test_plan_dca_stays_one_sided(self):
        apply_plan(self.sc, {"dca": {"3": [11]}})
        self.assertEqual(dca_members(self.sc)[3], ["/ch/11"])


if __name__ == "__main__":
    unittest.main()
