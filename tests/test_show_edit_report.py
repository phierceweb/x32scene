"""The report of ``show-edit``, whole: what each scene was given and what brings it to the desk."""

import unittest
from contextlib import chdir

from tests.night_bands import PLAN, red
from tests.show_edit_case import ShowEditCase

NEXT = """
nothing is on the desk yet
  x32scene show-push plan.json               PA and monitors off: the whole night into the desk's memory
  x32scene show-go plan.json BAND --reset    then, for each band: row 1 and its rows
with no push, show-go brings a band what its own rows carry of it, and saves those rows
the files show-setup wrote before this are out of date
to take it back: move the files written above out of pulls
"""
SHARED = {**PLAN["bands"], "red": {"scene": "red.scn", "recall": ["Red strips", "Blue sends"]}}


class ReportCase(ShowEditCase):
    def said(self, _plan: str, *argv: str, rc: int = 0) -> str:
        """What it says run in the plan's folder, so that its paths are short."""
        with chdir(self.dir):
            got, out, _ = self.edit("plan.json", *argv)
        self.assertEqual(got, rc, out)
        return out


class LandsTest(ReportCase):
    def test_every_band_and_the_base(self):
        self.assertEqual(self.said(self.plan(), "--edit", "set-eq 9 2 --gain 1", "--edit", "set-fader 6 -9"), """\
base   made on  base.scn, the plan's own; from now on base is built from the file below
                set 9 EQ band 2
                edited 6
       wrote    pulls/base <now> edit.scn   2 lines
  row 1 "House" brings 2, with the whole desk
    ch 06 Rack 2    fader      -9.0 (was  -4.6)
    ch 09 Floor 1   eq 2 gain +1.00 (was -2.75)

blue   made on  blue.scn, the plan's own; from now on blue is built from the file below
                set 9 EQ band 2
                edited 6
       wrote    pulls/blue <now> edit.scn   2 lines
  row 3 "Blue strip" brings 1
    ch 09 Floor 1   eq 2 gain +1.00 (was +4.00)
  row 1 "House" brings 1, with the whole desk
    ch 06 Rack 2   fader -9.0 (was -4.6)

red    made on  red.scn, the plan's own; from now on red is built from the file below
                set 9 EQ band 2
                edited 6
       wrote    pulls/red <now> edit.scn   2 lines
  row 4 "Red strips" brings 1
    ch 09 Floor 1   eq 2 gain +1.00 (was -6.00)
  row 1 "House" brings 1, with the whole desk
    ch 06 Rack 2   fader -9.0 (was -4.6)
""" + NEXT)

    def test_each_case_of_a_band_alone(self):
        plan = self.plan(accept=["*"], bands=SHARED, protect=[{"filter": ["EQ"], "strips": ["ch1"]}])
        self.assertEqual(self.said(plan, "--edit", "set-eq 1 1 --gain 2", "--edit", "set-fader 6 -9",
                                   "--edit", "set-eq 9 2 --gain 1", "--edit", "set-send-tap 6 1 POST", "--to", "red"), """\
red   made on  red.scn, the plan's own; from now on red is built from the file below
               set 1 EQ band 1
               edited 6
               set 9 EQ band 2
               bus 1's tap sets buses 1 and 2
                 /ch/06/mix/01 tap PRE -> POST
      wrote    pulls/red <now> edit.scn   4 lines
  row 4 "Red strips" brings 1
    ch 09 Floor 1   eq 2 gain +1.00 (was -6.00)
  row 2 "Blue sends" is cut from blue's scene and brings its value: 1 line
    ch 06 Rack 2   in Guitar tap POST (was PRE)
  the engineer's own, in no row by design: 1 line; the desk gets the base's, which --to base changes
    ch 01 Kick   eq 1 gain +2.00 (was +4.75)
  in the file only: 1 line no row of red carries
    ch 06 Rack 2   fader -9.0 (was -4.6)
    a row that carries it: "filter": ["Fader, Pan"], "strips": ["ch6"]
        cut from red: 2 lines, none protected
""" + NEXT)

    def test_a_line_no_row_can_carry(self):
        self.assertEqual(self.said(self.plan(), "--from", "red", "--path", "/config/buslink", "--path", "/ch/02/*",
                                   "--to", "blue"), """\
blue   made on  blue.scn, the plan's own; from now on blue is built from the file below
                carried 1 line(s) from red's scene
       wrote    pulls/blue <now> edit.scn   1 line
  in the file only: 1 line no row of blue carries
    ch 02 Kick Sub   mute on (was off)
    a row that carries it: "filter": ["Mute"], "strips": ["ch2"]
        cut from blue: 1 line
""" + NEXT)

    def test_unsettled(self):
        self.assertEqual(self.said(self.plan(settled=False), "--edit", "set-fader 6 -9", "--to", "blue", "--to", "base"), """\
base   made on  base.scn, the plan's own; from now on base is built from the file below
                edited 6
       wrote    pulls/base <now> edit.scn   1 line
  row 1 "House" brings 1, with the whole desk
    ch 06 Rack 2   fader -9.0 (was -4.6)

blue   made on  blue.scn, the plan's own; from now on blue is built from the file below
                edited 6
       wrote    pulls/blue <now> edit.scn   1 line
  row 1 "House" brings 1, with the whole desk
    ch 06 Rack 2   fader -9.0 (was -4.6)

unsettled before this change, and still: blue leaves lines in 1 band that nobody has accepted
                                         red leaves lines in 1 band that nobody has accepted

nothing is on the desk yet
  show-push stops until the above is settled; show-setup names each line
with no push, show-go brings a band what its own rows carry of it, and saves those rows
the files show-setup wrote before this are out of date
to take it back: move the files written above out of pulls
""")

    def test_two_settings_of_one_strip_are_two_lines(self):
        said = self.said(self.plan(), "--edit", "set-fader 6 -9", "--edit", "set-mute 6 on", "--to", "red")
        self.assertIn("  wrote    pulls/red <now> edit.scn   2 lines\n  in the file only: 2 lines no row of red carries\n", said)

    def test_a_table_only_when_it_changes(self):
        self.assertEqual(self.said(self.plan(accept=["*"]), "--edit", "set-mute 9 on", "--to", "red"), """\
red   made on  red.scn, the plan's own; from now on red is built from the file below
               edited 9
      wrote    pulls/red <now> edit.scn   1 line
  row 4 "Red strips" brings 1
    ch 09 Floor 1   mute on (was off)

leaves    in blue      in red
blue      -            4 accepted
red       3 accepted   -
""" + NEXT)

    def test_refused(self):
        plan = self.plan(settled=False, accept=["/ch/0[59]/*"])
        self.assertEqual(self.said(plan, "--edit", "set-mute 10 on", "--to", "red", rc=1), """\
the change adds what stops show-setup:

leaves    in blue   in red
blue      -         nothing
red       1 line    -

red leaves 1 line in blue, until row 1 is fired:
written by row 4 "Red strips"; none of blue's rows carries it
  ch 10 Floor 2   mute on (base off)
  a row that carries it: "filter": ["Mute"], "strips": ["ch10"]
      cut from blue: 1 line
  or add to "accept": "/ch/10/mix/on"

unsettled before the change: blue leaves lines in 1 band that nobody has accepted
                             red leaves lines in 1 band that nobody has accepted

not written: red leaves lines in 1 band that nobody has accepted
""")

    def test_refused_for_a_pair_a_row_splits(self):
        source = red()
        source.get("/config/chlink").set_arg(4, "ON")
        self.assertEqual(self.said(self.plan({"red": source}), "--from", "red", "--path", "/config/chlink", rc=1), """\
the change adds what stops show-setup:

pairs     row 3 "Blue strip" names ch 09 and not ch 10, which the base links: the desk may move
          ch 10 with it. Name both ("strips": ["ch9-10"]) or unlink the pair.

not written: row 3 "Blue strip" splits a pair the base links
""")

    def test_refused_for_a_protected_line_a_row_carries(self):
        plan = self.plan(protect=[{"filter": ["Preamp HA"], "strips": ["ch12"]}])
        self.assertEqual(self.said(plan, "--edit", "set-user-in 9 'local 12'", "--to", "blue", rc=1), """\
the change adds what stops show-setup:

protect   row 3 "Blue strip" carries 1 protected line:
            ch 09 Floor 1   head amp
          take them out of the row's "filter" or "strips", or narrow "protect"

not written: row 3 "Blue strip" carries 1 protected line
""")


if __name__ == "__main__":
    unittest.main()
