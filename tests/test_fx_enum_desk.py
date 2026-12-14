"""Every FX enum set against what an X32 Rack on firmware 4.06 gave back: each index written
to the parameter over OSC, the token read from the slot's ``par`` line. A set in
``tables_fx.FX_ENUM_VALUES`` that differs from this needs a desk read-back, not an edit here."""

import unittest

from x32scene.tables_fx import FX_ENUM_VALUES, FX_PARAMS

# tokens in index order -> the parameters that gave them, as CODE:par,par
DESK = {
    "1/4 3/8 1/2 2/3 1 4/3 3/2 2 3": "3TAP:7,10 4TAP:7,9,11 DLY:4,5",
    "OFF ON":
        "3TAP:13,14,15 4TAP:13,14,15 AMP:9 AMP2:9,18 CMB:1,6,8 CMB2:1,6,8,30,35,37 "
        "DIMC:1,3,4,5,6,7 EDI:1 ENH:9 ENH2:8,16 EXC:7 EXC2:7,14 FAC:1 FAC1M:1 FAC2:1,8 "
        "FILT:14 LEC:1 LEC2:1,6 LIM:7,8 P1A:1,11 P1A2:1,11,12,22 PQ5:1,9 PQ5S:1,9,10,18 "
        "SON:1,5 SUB:1,6 ULC:1 ULC2:1,7 VREV:4 VRM:13",
    "OFF Bd1 Bd2 Bd3 Bd4 Bd5": "CMB:2 CMB2:2,31",
    "12 48": "CMB:10 CMB2:10,39",
    "1.1 1.2 1.3 1.5 1.7 2 2.5 3 3.5 4 5 7 10 LIM": "CMB:11 CMB2:11,40",
    "0 1": "CMB:16,19,22,25,28 CMB2:16,19,22,25,28,45,48,51,54,57",
    "GR PEAK SBC": "CMB:29 CMB2:29,58",
    "1/4 1/3 3/8 1/2 2/3 3/4 1 1/4X 1/3X 3/8X 1/2X 2/3X 3/4X 1X":
        "D/CR:2 D/FL:2 D/RV:2",
    "FEM MALE": "DES:5 DES2:5,6",
    "ST MS": "DES:6",
    "M ST": "DIMC:2",
    "ST X M": "DLY:3",
    "ST M/S": "EDI:2,3",
    "LP HP BP NO": "FILT:5",
    "TRI SIN SAW SAW- RMP SQU RND": "FILT:7",
    "2POL 4POL": "FILT:13",
    "COMP LIM": "LEC:4 LEC2:4,9",
    "1 1/2 2/3 3/2": "MODD:2",
    "PAR SER": "MODD:8",
    "AMB CLUB HALL": "MODD:9",
    "20 30 60 100": "P1A:4 P1A2:4,15",
    "3k 4k 5k 8k 10k 12k 16k": "P1A:8 P1A2:8,19",
    "5k 10k 20k": "P1A:10 P1A2:10,21",
    "200 300 500 700 1000": "PQ5:3 PQ5S:3,12",
    "200 300 500 700 1k 1k5 2k 3k 4k 5k 7k": "PQ5:5 PQ5S:5,14",
    "1k5 2k 3k 4k 5k": "PQ5:7 PQ5S:7,16",
    "RUN STOP": "ROTA:7",
    "SLOW FAST": "ROTA:8",
    "LO MID HI": "SUB:2,7",
    "4 8 12 20 ALL": "ULC:6 ULC2:6,12",
    "FRONT REAR": "VREV:5",
}


def _desk() -> dict[tuple[str, int], tuple[str, ...]]:
    out = {}
    for tokens, members in DESK.items():
        for member in members.split():
            code, _, pars = member.rpartition(":")
            for par in pars.split(","):
                out[code, int(par)] = tuple(tokens.split())
    return out


class DeskReadBackTest(unittest.TestCase):
    def test_every_set_is_the_desks(self):
        table = {(code, FX_PARAMS[code].index(name) + 1): tokens
                 for code, sets in FX_ENUM_VALUES.items() for name, tokens in sets.items()}
        self.assertEqual(table, _desk())


if __name__ == "__main__":
    unittest.main()
