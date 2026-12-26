"""``night.md``, the page ``show-setup`` writes for the desk."""

import contextlib
import os
import re
import shlex
import unittest

from tests.night_bands import BLUE_LEAVES, PLAN, RED_LEAVES, base, blue, write_plan
from tests.setup_case import SetupCase
from x32scene._parsers import _build_parser
from x32scene.services.transforms import rename_strip, set_fader

SHEET = """\
# Night

`x32scene show-setup {plan} -o {out}` wrote this page, and writes it anew on every build.

## Sources

- base: `base.scn`
- blue: `blue.scn`
- red: `red.scn`

## Rows

| Row | Name | Cut from | Carries | On | Lines |
|---|---|---|---|---|---|
| 1 | House | base | the whole desk |  |  |
| 2 | Blue sends | blue | sends into Guitar, Drums, Guitar 2 and Bass | ch 5-7 | 24 |
| 3 | Blue strip | blue | preamp, eq, fader, pan | ch 9 | 9 |
| 4 | Red strips | red | eq, mute | ch 2, ch 9-10 | 18 |

## Bands

- blue: 3 Blue strip, then 2 Blue sends
- red: 4 Red strips

## Left behind

The plan accepts these. They stay as that band's rows set them until row 1 is fired.

blue leaves 4 lines in red:

```
ch 05 Rack 1    in Drums L -20.0   in Drums R -21.5 (base -9.8 each)
ch 09 Floor 1   fader       -3.0 (base  -1.0)   head amp   +30.0 (base +27.0)
```

red leaves 2 lines in blue:

```
ch 02 Kick Sub   mute on (base off)
ch 10 Floor 2    eq 3 gain +2.00 (base +3.25)
```

## Not carried

Where a band's scene differs from what its rows leave on the desk; the desk's value is in brackets.

blue, 1 line:

```
ch 06 Rack 2   in Mix 6 R -9.0 (desk  -oo)
a row that carries it: "filter": ["Send 9-12"], "strips": ["ch6"]
    cut from blue: 4 lines
```

## On the night

Fire row 1 first, for the first band of the night and for one that comes up wrong:

```
x32scene show-go {plan} blue --reset
x32scene show-go {plan} red --reset
```

Change over to a band:

```
x32scene show-go {plan} blue
x32scene show-go {plan} red
```

Keep what the desk now holds, as a band's:

```
x32scene show-save {plan} blue
x32scene show-save {plan} red
```

Keep it as the base's, after row 1 and with no band's rows fired since:

```
x32scene show-save {plan} base
```

Put a band on the desk without the show in its memory:

```
x32scene load {out}/blue.state.scn
x32scene load {out}/red.state.scn
```

Row 1 puts the whole desk back as last saved, and `load` as of when this page was made,
the engineer's own strips included.
"""


class SheetTest(SetupCase):
    def test_the_sheet(self):
        self.setup_night(accept=BLUE_LEAVES + RED_LEAVES)
        self.assertEqual((self.out / "night.md").read_text(encoding="utf-8"),
                         SHEET.format(plan=self.dir / "plan.json", out=self.out))

    def test_the_sheet_says_where_paths_typed_short_are_run_from(self):
        os.rename(write_plan(self.dir, accept=BLUE_LEAVES + RED_LEAVES), self.dir / "the plan.json")
        self.enterContext(contextlib.chdir(self.dir))
        for plan, out in (("the plan.json", "the show"), (str(self.dir / "the plan.json"), "show 2"),
                          ("the plan.json", str(self.dir / "show 3"))):
            with self.subTest(plan=plan, out=out):
                self.assertEqual(self.run_cli("show-setup", plan, "-o", out)[0], 0)
                sheet = (self.dir / out / "night.md").read_text(encoding="utf-8")
                self.assertIn(f"\n`x32scene show-setup '{plan}' -o '{out}'` wrote this page", sheet)
                self.assertIn(f"\n## On the night\n\nRun these from `{self.dir}`.\n", sheet)
                self.assertIn(f"\nx32scene show-go '{plan}' blue\n", sheet)
                self.assertIn(f"\nx32scene load '{out}/blue.state.scn'\n", sheet)

    def test_the_folder_the_sources_are_in_when_it_is_not_the_plans(self):
        os.mkdir(self.dir / "plans")
        write_plan(self.dir)
        plan = write_plan(
            self.dir / "plans", accept=["*"], base=PLAN["base"] | {"scene": str(self.dir / "base.scn")},
            bands={key: band | {"scene": str(self.dir / f"{key}.scn")} for key, band in PLAN["bands"].items()})
        self.assertEqual(self.run_cli("show-setup", plan, "-o", str(self.out))[0], 0)
        self.assertIn(f"\n## Sources\n\nFrom `{self.dir}`:\n\n- base: `base.scn`\n- blue: `blue.scn`\n",
                      (self.out / "night.md").read_text(encoding="utf-8"))

    def test_what_it_says_to_type_the_program_takes(self):
        plan, out = str(self.dir / "the plan.json"), str(self.dir / "the show")
        os.rename(write_plan(self.dir, accept=BLUE_LEAVES + RED_LEAVES), plan)
        self.assertEqual(self.run_cli("show-setup", plan, "-o", out)[0], 0)
        lines = re.findall(r"x32scene [^`\n]+", (self.dir / "the show" / "night.md").read_text(encoding="utf-8"))
        typed = [_build_parser(None).parse_args(shlex.split(line)[1:]) for line in lines]
        bands = ["blue", "red"]
        self.assertEqual(
            [(a.cmd, a.file if a.cmd == "load" else a.plan, getattr(a, "band", None), getattr(a, "reset", None))
             for a in typed],
            [("show-setup", plan, None, None), *(("show-go", plan, band, True) for band in bands),
             *(("show-go", plan, band, False) for band in bands),
             *(("show-save", plan, key, None) for key in [*bands, "base"]),
             *(("load", f"{out}/{band}.state.scn", None, None) for band in bands)])

    def test_the_sheet_of_a_night_that_leaves_and_misses_nothing(self):
        plain = base()
        self.setup_night(scenes={"blue": plain, "red": plain},
                         base={"scene": "base.scn", "name": "A | B"})
        sheet = (self.out / "night.md").read_text(encoding="utf-8")
        self.assertIn("\n| 1 | A \\| B | base | the whole desk |  |  |\n", sheet)
        self.assertIn("\n## Left behind\n\nNothing.\n\n## Not carried\n\nNothing: each band's rows "
                      "leave the desk as its scene has it.\n\n## On the night\n", sheet)

    def test_what_a_row_carries_in_words(self):
        cues = [PLAN["cues"][0] | {"filter": ["strip", "Routing", "FX 2"], "strips": ["ch", "auxin1"]},
                PLAN["cues"][1] | {"filter": ["Config", "Send 9-12", "Send 13-16", "Send M/C, LR"],
                                   "strips": ["fxrtn", "main/st", "ch1-2", "bus13"]},
                PLAN["cues"][2] | {"strips": ["bus", "mtx", "dca", "main/m"]},
                {"name": "The rest", "from": "red", "strips": ["auxin", "bus"],
                 "filter": ["Gate & Comp", "Insert", "Groups", "Send Matrix"]}]
        renamed = blue()
        rename_strip(renamed, "/bus/13", "Hall")
        bands = PLAN["bands"] | {"red": {"scene": "red.scn", "recall": ["Red strips", "The rest"]}}
        self.setup_night(scenes={"blue": renamed}, cues=cues, accept=["*"], bands=bands)
        rows = [ln.split(" | ")[3:5] for ln in (self.out / "night.md").read_text(
            encoding="utf-8").split("\n") if ln.startswith("| ")]
        self.assertEqual(rows[2:6], [
            ["everything, FX 2, Routing", "all channels, auxin 1"],
            ["name, colour, source, main LR and M/C; sends into Vox, Mix 6, Plate, Room, "
             "Slapback and Chamber", "ch 1-2, all FX returns, bus 13, main LR"],
            ["eq, mute", "all buses, all matrices, main M/C, all DCAs"],
            ["gate, comp, insert, DCA and mute groups, matrix sends", "all aux ins, all buses"]])

    def test_what_a_bands_rows_do_not_carry(self):
        """By the desk's names, which its rows leave as the base has them."""
        linked = blue()
        linked.get("/config/chlink").set_arg(3, "ON")
        linked.get("/config/auxlink").set_arg(1, "ON")
        for amp, gain in (("050", "+11.0"), ("051", "+12.0"), ("100", "+13.0")):
            linked.get(f"/headamp/{amp}").set_arg(0, gain)
        rename_strip(linked, 6, "Conga")
        set_fader(linked, 13, -6.0)
        self.setup_night(scenes={"blue": linked}, accept=BLUE_LEAVES + RED_LEAVES)
        sheet = (self.out / "night.md").read_text(encoding="utf-8")
        self.assertIn("""
blue, 8 lines:

```
ch 06 Rack 2   name "Conga" (desk "Rack 2")   in Mix 6 R  -9.0 (desk   -oo)
ch 13 Hat      fader     -6.0 (desk  -2.0)
headamp        050 gain +11.0   051 gain   +12.0   100 gain +13.0 (desk +0.0 each)
config         ch link pair 7/8 on (desk off)   aux link pair 3/4 on (desk off)
a row that carries them: "filter": ["Config", "Fader, Pan", "Send 9-12"],
                         "strips": ["ch6", "ch13"]
    cut from blue: 16 lines
no channel of blue's reads, so no row can carry: /headamp/05[01], /headamp/100
no snippet can carry: /config/chlink, /config/auxlink
```
""", sheet)


if __name__ == "__main__":
    unittest.main()
