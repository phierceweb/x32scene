"""The documented user-patch rule as a predicate over generated damage: one line FAIL per
side naming its first slot that is no number, a pinned bad slot failing its pin too, UIN-fed
channels and record / monitor.require_reachable that cannot be checked, every other finding
as the clean scene's; and what --regenerate leaves out. Truth is read from the scene's own
lines, never through the resolvers preflight uses."""

import copy
import os
import random
import unittest
from datetime import date

from x32scene.model import Scene
from x32scene.services.preflight import preflight
from x32scene.services.preflight_config import Finding
from x32scene.services.preflight_regen import regenerate

from tests.test_slot_tokens import NOT_NUMBERS, ROOT, changelog_says

CASES, REGEN_CASES = 300, 40
SLOTS = {"in": 32, "out": 48}
DOC_SAYS = (
    "A user-patch line that holds a slot that is no number is a `FAIL` under `userrout in` or "
    "`userrout out`, whatever the config declares, naming the first such slot: "
    "`/config/userrout/in slot 5 holds '²', not a number`. A slot the config pins under "
    "`routing.userrout` that holds no number fails its pin as well. While the user-in line "
    "holds one, a channel fed through a `UIN` block reports `cannot be checked:` and the same "
    "words in place of its `source`, `gain` and `phantom` checks; while the user-out line holds "
    "one, `record` and `monitor.require_reachable` do, whether or not a routing block reads it. "
    "Every other check runs.",
    "A user-in slot that is no number drops the `source`, `gain` and `phantom` of every channel "
    "fed through a `UIN` block, and a user-out slot that is no number drops `record`.")
CHANGELOG_SAYS = (
    "`preflight` reports a user-patch line holding a slot that is no number as a `FAIL` naming "
    "the first such slot, and runs every other check, where it reported `carries a non-numeric "
    "slot` or only the line's slot count, or stopped with the slot's message. A slot pinned under `routing.userrout` that holds "
    "no number fails its pin as well. While the user-in line holds one, a channel fed through a "
    "`UIN` block reports `cannot be checked:` with the same words in place of its `source`, "
    "`gain` and `phantom` checks; while the user-out line holds one, `record` and "
    "`monitor.require_reachable` do. `preflight --regenerate --console` writes "
    "`require_reachable` as `false`, and no `record`, for a scene whose user-out line holds one, "
    "where it stopped.")
_NO_UOUT = (("/config/routing/CARD UOUT1-8 UOUT9-16 UOUT17-24 UOUT33-40",
             "/config/routing/CARD OUT1-8 OUT9-16 P161-8 P169-16"),
            ("/config/routing/AES50B UOUT1-8 UOUT9-16 UOUT17-24 UOUT33-40 UOUT41-48 UOUT41-48",
             "/config/routing/AES50B OUT1-8 OUT9-16 P161-8 P169-16 AUX/CR AUX/TB"))


def _read(name: str) -> str:
    with open(os.path.join(ROOT, "tests", "fixtures", name), encoding="utf-8") as fh:
        return fh.read()


def _wirings() -> dict[str, str]:
    base = _read("example.scn")
    no_uout = base
    for old, new in _NO_UOUT:
        assert old in no_uout, old
        no_uout = no_uout.replace(old, new)
    assert "/config/routing REC\n" in base
    return {"example": base, "example-alt": _read("example-alt.scn"), "no-uout": no_uout,
            "play": base.replace("/config/routing REC\n", "/config/routing PLAY\n")}


def _with_args(text: str, path: str, args: list[str]) -> str:
    return "\n".join(f"{path} {' '.join(args)}" if ln.split(" ", 1)[0] == path else ln
                     for ln in text.split("\n"))


def _first_bad(args: list[str]) -> tuple[int, str] | None:
    return next(((i, t) for i, t in enumerate(args, 1) if not (t.isascii() and t.isdigit())),
                None)


def _fed_through_uin(sc: Scene, ch: int) -> bool:
    """The channel's source slot sits in a ``UIN<a>-<b>`` token of the bank /config/routing
    selects: /config/routing/PLAY under ``PLAY``, /config/routing/IN otherwise."""
    src = sc.get(f"/ch/{ch:02d}/config").args[-1]
    if not (src.isascii() and src.isdigit()) or not 1 <= int(src) <= 32:
        return False
    bank = "PLAY" if sc.get("/config/routing").args == ["PLAY"] else "IN"
    tok = sc.get(f"/config/routing/{bank}").args[(int(src) - 1) // 8]
    return tok.startswith("UIN") and "-" in tok


def _damage(rng: random.Random, clean: Scene) -> tuple[dict, bool]:
    """Per side: the args after 0-2 bad slots, sometimes a wrong length; and whether every
    line kept its console count."""
    sides, whole = {}, True
    for which, n in SLOTS.items():
        args = list(clean.get(f"/config/userrout/{which}").args)
        for _ in range(rng.choice((0, 0, 1, 2))):
            args[rng.randrange(n)] = rng.choice(NOT_NUMBERS)
        if rng.random() < 0.1:
            whole = False
            args = args[:rng.randrange(1, n)] if rng.random() < 0.5 else args + ["1", "x"][:rng.randint(1, 2)]
        sides[which] = args
    return sides, whole


def _config(rng: random.Random, full: dict) -> dict:
    cfg: dict = {"channels": {}}
    for ch in rng.sample(sorted(full["channels"], key=int), rng.randint(0, 8)):
        entry = full["channels"][ch]
        keys = rng.sample(sorted(entry), rng.randint(1, len(entry)))
        cfg["channels"][ch] = {k: copy.deepcopy(entry[k]) for k in keys}
        if "name" in keys and rng.random() < 0.3:
            cfg["channels"][ch]["name"] = "Not This"
    for section in ("record", "monitor", "outputs"):
        if section in full and rng.random() < 0.4:
            cfg[section] = copy.deepcopy(full[section])
    if rng.random() < 0.5:
        pins = full["routing"]["userrout"]
        cfg["routing"] = {"userrout": {w: {k: pins[w][k] for k in
                                           rng.sample(sorted(pins[w]), rng.randint(0, 6))}
                                       for w in rng.sample(sorted(pins), rng.randint(1, 2))}}
    return cfg


class RuleTest(unittest.TestCase):
    def test_the_rule_is_stated_word_for_word(self):
        with open(os.path.join(ROOT, "docs", "preflight-config.md"), encoding="utf-8") as fh:
            doc = " ".join(fh.read().split())
        for said in DOC_SAYS:
            self.assertIn(said, doc)
        self.assertTrue(changelog_says(CHANGELOG_SAYS), CHANGELOG_SAYS)

    def check(self, rng: random.Random, name: str, text: str, full: dict) -> None:
        clean = Scene.parse(text)
        sides, whole = _damage(rng, clean)
        bad_text = text
        for which, args in sides.items():
            bad_text = _with_args(bad_text, f"/config/userrout/{which}", args)
        sc, cfg = Scene.parse(bad_text), _config(rng, full)
        found = preflight(sc, cfg)
        line, said = {}, set()
        for which, args in sides.items():
            path, area = f"/config/userrout/{which}", f"userrout {which}"
            first = _first_bad(args)
            line[which] = first and f"{path} slot {first[0]} holds {first[1]!r}, not a number"
            got = [f for f in found if f.area == area and f.message.startswith(path)]
            self.assertEqual(got, [Finding("FAIL", area, line[which], path)] if first else [])
            pins = cfg.get("routing", {}).get("userrout", {}).get(which, {})
            want = [Finding("FAIL", area, f"slot {k} holds {args[int(k) - 1]!r}, not a number",
                            path) for k in pins
                    if int(k) <= len(args) and _first_bad([args[int(k) - 1]])]
            got = [f for f in found if f.area == area and f.message.endswith("not a number")
                   and not f.message.startswith(path)]
            self.assertCountEqual(got, want)
            said |= {(f.area, f.message) for f in got + want}
        blocked = {f"ch {int(ch):02d}" for ch, entry in cfg["channels"].items()
                   if line["in"] and {"source", "gain", "phantom"} & set(entry)
                   and _fed_through_uin(sc, int(ch))}
        if line["out"]:
            blocked |= {"record"} & set(cfg)
            if cfg.get("monitor", {}).get("require_reachable") is True:
                blocked.add("monitor")
        cannot = [f for f in found if f.message.startswith("cannot be checked")]
        self.assertCountEqual(cannot, [
            Finding("FAIL", a, f"cannot be checked: {line['out' if a in ('record', 'monitor') else 'in']}",
                    f"/config/userrout/{'out' if a in ('record', 'monitor') else 'in'}")
            for a in blocked])
        if whole:
            rest = [f for f in found if f not in cannot and (f.area, f.message) not in said
                    and not f.message.startswith("/config/userrout/")]
            self.assertCountEqual(rest, preflight(clean, cfg))

    def test_generated_damage_follows_the_rule(self):
        rng = random.Random(20261205)
        wirings = _wirings()
        full = {k: regenerate(Scene.parse(t), f"{k}.scn", date(2026, 12, 5), console="X32RACK")
                for k, t in wirings.items()}
        for i in range(CASES):
            name = rng.choice(sorted(wirings))
            with self.subTest(case=i, wiring=name):
                self.check(rng, name, wirings[name], full[name])

    def test_regenerate_leaves_out_what_reads_a_bad_slot(self):
        rng = random.Random(20261206)
        for i in range(REGEN_CASES):
            name, text = rng.choice(sorted(_wirings().items()))
            clean = regenerate(Scene.parse(text), "c.scn", date(2026, 12, 5), console="X32RACK")
            sides = {}
            for which, n in SLOTS.items():
                args = list(Scene.parse(text).get(f"/config/userrout/{which}").args)
                if rng.random() < 0.6:
                    args[rng.randrange(n)] = rng.choice(NOT_NUMBERS)
                sides[which] = args
                text = _with_args(text, f"/config/userrout/{which}", args)
            sc = Scene.parse(text)
            doc = regenerate(sc, "c.scn", date(2026, 12, 5), console="X32RACK")
            with self.subTest(case=i, wiring=name):
                if _first_bad(sides["out"]):
                    self.assertNotIn("record", doc)
                    self.assertIs(doc["monitor"]["require_reachable"], False)
                else:
                    self.assertEqual(doc.get("record"), clean.get("record"))
                for ch, entry in clean["channels"].items():
                    if _first_bad(sides["in"]) and _fed_through_uin(sc, int(ch)):
                        self.assertFalse({"source", "gain", "phantom"} & set(doc["channels"][ch]),
                                         ch)
                    else:
                        self.assertEqual(doc["channels"][ch], entry, ch)


if __name__ == "__main__":
    unittest.main()
