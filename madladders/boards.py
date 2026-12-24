"""The standard ladders, transcribed from "Ladders Gameboards.docx".

Rungs are listed bottom (rung 1) to top.
"""
from typing import List

from .effects import (ChooseOne, Coins, DescendAllOnColor, DescendOthersHere, DrawLimitUp,
                      GainCard, MayAct, PlayLimitUp, ReturnCards, ToOthers)
from .ladders import AdjacencyRule, LadderDef, Rung


def all_or_nothing() -> LadderDef:
    rungs = [Rung(Coins(n)) for n in range(1, 9)]
    rungs.append(Rung(ChooseOne(GainCard("R"), GainCard("YY"), ReturnCards(1)),
                      DescendOthersHere()))
    return LadderDef("All or Nothing", "Y", rungs)


def ups_and_downs() -> LadderDef:
    low_effect = GainCard("Y")
    high_effect = ToOthers(MayAct(("ascend",), ("Y", "R")))
    rungs = [Rung(Coins(n), low_effect) for n in (2, 4, 6, 8, 10)]
    rungs += [Rung(r, high_effect) for r in
              (Coins(5), Coins(10), GainCard("YY"), GainCard("R"), ReturnCards(2))]
    return LadderDef("Ups and Downs", "Y", rungs)


def group_effort() -> LadderDef:
    top_effect = DescendAllOnColor("Y")
    rungs = [Rung(Coins(6)) for _ in range(3)]
    rungs += [Rung(GainCard("R"), top_effect), Rung(GainCard("B"), top_effect),
              Rung(GainCard("R", 2), top_effect)]
    return LadderDef("Group Effort", "R", rungs, multi_climber=True, ascend_rule=AdjacencyRule())


def refit() -> LadderDef:
    low_effect = ToOthers(Coins(6))
    high_effect = GainCard("Y")
    return LadderDef("Refit", "R", [
        Rung(Coins(2), low_effect),
        Rung(GainCard("R"), low_effect),
        Rung(ReturnCards(1), low_effect),
        Rung(DrawLimitUp(), high_effect),
        Rung(PlayLimitUp(), high_effect),
    ])


def home_stretch() -> LadderDef:
    effect = ToOthers(ReturnCards(1, optional=True))
    return LadderDef("Home Stretch", "B", [
        Rung(Coins(2), effect),
        Rung(GainCard("R"), effect),
        Rung(ReturnCards(2), effect),
        Rung(GainCard("B"), effect),
        Rung(GainCard("P"), effect),
    ])


def eggplant() -> LadderDef:
    return LadderDef("Eggplant", "P", [
        Rung(GainCard("P"), ToOthers(MayAct(("ascend", "descend")))),
    ])


def standard_ladders() -> List[LadderDef]:
    return [all_or_nothing(), ups_and_downs(), group_effort(), refit(), home_stretch(), eggplant()]
