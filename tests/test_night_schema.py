"""A show plan: what a whole one reads as, and each way a wrong one is refused before any
scene is opened."""

import copy
import unittest
from pathlib import Path

from x32scene.orchestrators._night_schema import parse_plan
from x32scene.services.snippet_filter import header_from_names

PLAN = {
    "show": "Two Bands",
    "base": {"scene": "house.scn", "name": "House"},
    "bands": {"red": {"scene": "red.scn", "recall": ["Red strips", "Red mixes"]},
              "blue-2": {"scene": "/shows/blue.scn", "recall": ["Blue strips"]}},
    "cues": [{"name": "Red mixes", "from": "red", "filter": ["Send 9-12"], "strips": ["ch1-6"]},
             {"name": "Red strips", "from": "red", "filter": ["strip"], "strips": ["ch3", "bus5"]},
             {"name": "Blue strips", "from": "blue-2", "filter": ["EQ", "FX 2"],
              "strips": ["ch7-9"]}],
    "protect": [{"filter": ["EQ", "Mute"], "strips": ["ch31"]}, {"filter": ["Monitor"]}],
    "accept": ["/ch/05/mix/0[1-4]"],
    "pulls": "pulls",
}


def changed(edit) -> dict:
    plan = {**copy.deepcopy(PLAN), "_dir": Path("/plans")}
    edit(plan)
    return plan


def put(plan: dict, where: tuple, value) -> None:
    for key in where[:-1]:
        plan = plan[key]
    plan[where[-1]] = value


class WholePlanTest(unittest.TestCase):
    def test_a_whole_plan_reads_as_typed(self):
        plan = parse_plan(changed(lambda p: None))
        self.assertEqual((plan.show, plan.base_name, plan.base), ("Two Bands", "House",
                                                                 Path("/plans/house.scn")))
        self.assertEqual({k: (b.scene, b.recall) for k, b in plan.bands.items()},
                         {"red": (Path("/plans/red.scn"), ["Red strips", "Red mixes"]),
                          "blue-2": (Path("/shows/blue.scn"), ["Blue strips"])})
        self.assertEqual([(c.source, c.header) for c in plan.cues],
                         [("red", header_from_names("Red mixes", ["Send 9-12"], ["ch1-6"])),
                          ("red", header_from_names("Red strips", ["strip"], ["ch3,bus5"])),
                          ("blue-2", header_from_names("Blue strips", ["EQ", "FX 2"], ["ch7-9"]))])
        self.assertEqual([(h.eventtyp, h.channels) for h in plan.protect],
                         [(1 << 2 | 1 << 7, 1 << 30), (1 << 21, 0)])
        self.assertEqual((plan.accept, plan.pulls, plan.folder),
                         (["/ch/05/mix/0[1-4]"], Path("/plans/pulls"), Path("/plans")))

    def test_what_may_be_left_out(self):
        def edit(p):
            for key in ("protect", "accept", "pulls"):
                del p[key]
            del p["base"]["name"]
        plan = parse_plan(changed(edit))
        self.assertEqual((plan.base_name, plan.protect, plan.accept, plan.pulls),
                         ("base", [], [], None))

    def test_one_band_is_a_show(self):
        def edit(p):
            del p["bands"]["blue-2"], p["cues"][2]
        self.assertEqual(list(parse_plan(changed(edit)).bands), ["red"])

    def test_a_key_that_starts_with_an_underscore_is_a_note(self):
        parse_plan(changed(lambda p: p.update(_why="the red band goes on first")))


class RefusedPlanTest(unittest.TestCase):
    def refused(self, edit, said: str) -> None:
        with self.assertRaisesRegex(ValueError, said):
            parse_plan(changed(edit))

    def each(self, *cases: tuple) -> None:
        for where, value, said in cases:
            with self.subTest(where=where, value=value):
                self.refused(lambda p, w=where, v=value: put(p, w, copy.deepcopy(v)), said)

    def test_a_plan_that_is_not_an_object(self):
        for doc in ([], "show", 3, None):
            with self.subTest(doc=doc), self.assertRaisesRegex(ValueError, "must be an object"):
                parse_plan(doc)

    def test_an_unknown_key_at_each_level(self):
        self.each((("band",), {}, r"unknown.* key\(s\): band$"),
                  (("base", "file"), "x", r"base: unknown key\(s\): file"),
                  (("bands", "red", "cues"), [], r"band red: unknown key\(s\): cues"),
                  (("cues", 0, "filters"), [], r"cue 'Red mixes': unknown key\(s\): filters"),
                  (("protect", 0, "strip"), "ch1", r"protect 1: unknown key\(s\): strip"))

    def test_a_cue_whose_name_is_misspelled_is_told_the_key_it_has(self):
        def edit(p):
            p["cues"][1]["nmae"] = p["cues"][1].pop("name")
        self.refused(edit, r"^cue 2: unknown key\(s\): nmae$")

    def test_a_band_plan_is_sent_to_band_setup(self):
        with self.assertRaisesRegex(ValueError, "a band plan: band-setup takes this"):
            parse_plan({"title": "x", "channels": {}, "_dir": Path(".")})

    def test_a_missing_part(self):
        for where in (("show",), ("base",), ("bands",), ("cues",), ("base", "scene"),
                      ("bands", "red", "scene"), ("bands", "red", "recall"), ("cues", 1, "name"),
                      ("cues", 1, "from"), ("cues", 1, "filter"), ("protect", 0, "filter")):
            def edit(p, where=where):
                for key in where[:-1]:
                    p = p[key]
                del p[where[-1]]
            with self.subTest(where=where):
                self.refused(edit, f"needs .*{where[-1]}")

    def test_a_part_of_the_wrong_type(self):
        band, cue = ("bands", "red"), ("cues", 0)
        self.each((("show",), 7, "show must be a string"),
                  (("base",), "a.scn", "base: must be an object"),
                  (("base", "scene"), 1, "base: scene must be a string"),
                  (("base", "scene"), "", "base: scene is empty"),
                  (("base", "name"), None, "base: name must be a string"),
                  (("bands",), [], "bands: must be an object"),
                  (band, "red.scn", "band red: must be an object"),
                  ((*band, "scene"), ["a"], "band red: scene must be a string"),
                  ((*band, "scene"), "", "band red: scene is empty"),
                  ((*band, "recall"), "Red mixes", "band red: recall must be a list"),
                  ((*band, "recall"), [1], "band red: recall must be a list of strings"),
                  (("cues",), {}, "cues must be a list"),
                  (cue, "Red mixes", "cue 1: must be an object"),
                  ((*cue, "name"), 3, "cue 1: name must be a string"),
                  ((*cue, "from"), 3, "cue 'Red mixes': from must be a string"),
                  ((*cue, "filter"), "EQ", "cue 'Red mixes': filter must be a list"),
                  ((*cue, "strips"), "ch1", "cue 'Red mixes': strips must be a list"),
                  (("protect",), {}, "protect must be a list"),
                  (("protect", 1), "EQ", "protect 2: must be an object"),
                  (("protect", 0, "strips"), [31], "protect 1: strips must be a list of strings"),
                  (("accept",), "/ch/*", "accept must be a list of strings"),
                  (("accept",), [""], "accept.* is empty"),
                  (("pulls",), 4, "pulls must be a string"),
                  (("pulls",), "", "pulls is empty"))

    def test_a_band_key_that_cannot_name_a_file(self):
        band = PLAN["bands"]["red"]
        for key in ("", "-red", "_red", "the band", "red.1", "réd", "red\n", "a/b"):
            with self.subTest(key=key):
                self.refused(lambda p, k=key: p["bands"].update({k: band}), "band key")

    def test_a_band_key_taken_by_the_base_or_another_band(self):
        band = PLAN["bands"]["red"]
        for key, said in {"base": "base", "Base": "base", "RED": "red"}.items():
            with self.subTest(key=key):
                self.refused(lambda p, k=key: p["bands"].update({k: band}), said)

    def test_a_name_the_desk_cannot_hold(self):
        for where, what in {("show",): "show", ("base", "name"): "base: name",
                            ("cues", 0, "name"): "cue 1: name"}.items():
            for bad, said in {"": "is empty", "  ": "is empty", "a" * 17: "17 characters.* 16",
                              'the "one"': "quote", "a\nb": "line", "a\rb": "line"}.items():
                with self.subTest(where=where, name=bad):
                    self.refused(lambda p, w=where, b=bad: put(p, w, b), f"{what}.*{said}")
            with self.subTest(where=where, name="16 characters"):
                self.assertNotIn("16", self.said(where, "abcdefghijklmnop"))

    def said(self, where, name) -> str:
        try:
            parse_plan(changed(lambda p: put(p, where, name)))
        except ValueError as e:
            return str(e)
        return ""

    def test_a_show_name_with_a_path_separator(self):
        for name in ("a/b", "a\\b"):
            with self.subTest(name=name):
                self.refused(lambda p, n=name: put(p, ("show",), n), "show.*path separator")

    def test_two_cues_of_one_name(self):
        self.refused(lambda p: put(p, ("cues", 2, "name"), "Red mixes"), "two cues .*'Red mixes'")

    def test_a_from_or_recall_that_names_nothing(self):
        self.each((("cues", 0, "from"), "green", "cue 'Red mixes': no band 'green'.*red, blue-2"),
                  (("cues", 0, "from"), "Red", "cue 'Red mixes': no band 'Red'"),
                  (("bands", "red", "recall"), ["Red strips", "Red mix"],
                   "band red: no cue 'Red mix'; the cues are Red mixes, Red strips, Blue strips"))

    def test_a_recall_that_is_empty_or_names_a_cue_twice(self):
        self.each((("bands", "red", "recall"), [], "band red: recall names no cue"),
                  (("bands", "red", "recall"), ["Red mixes", "Red strips", "Red mixes"],
                   "band red: recall names 'Red mixes' twice"))

    def test_a_cue_no_band_recalls(self):
        self.refused(lambda p: put(p, ("bands", "red", "recall"), ["Red strips"]),
                     "'Red mixes' is in no band's recall")

    def test_no_band_at_all(self):
        self.refused(lambda p: put(p, ("bands",), {}), "bands names no band")

    def test_more_cues_than_the_desk_has_rows(self):
        def cues(n):
            def edit(p):
                p["cues"] = [{**PLAN["cues"][0], "name": f"cue {i}"} for i in range(n)]
                p["bands"] = {"red": {"scene": "a.scn", "recall": [c["name"] for c in p["cues"]]}}
            return edit
        self.assertEqual(len(parse_plan(changed(cues(99))).cues), 99)
        self.refused(cues(100), "100 cues.* 99")

    def test_a_filter_that_spells_nothing_the_desk_has(self):
        cue, protect = ("cues", 0), ("protect", 0)
        self.each(((*cue, "filter"), ["Sends"], "cue 'Red mixes': no snippet category 'Sends'"),
                  ((*cue, "strips"), ["ch33"], "cue 'Red mixes': ch33: ch runs 1-32"),
                  ((*cue, "filter"), [], "cue 'Red mixes': filter names no category"),
                  ((*cue, "strips"), [], "cue 'Red mixes': Send 9-12 is recalled per strip"),
                  ((*protect, "filter"), ["Eq?"], "protect 1: no snippet category 'Eq\\?'"),
                  ((*protect, "strips"), [], "protect 1: EQ is recalled per strip"))


if __name__ == "__main__":
    unittest.main()
