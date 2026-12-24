"""Ladder definitions (static data) and ladder state (climber positions).

Rung numbering: 0 is the base, 1 is the lowest rung, `height` is the top rung.
"""
import itertools
from dataclasses import dataclass, field
from typing import List, Optional

from .effects import NOTHING, Effect


@dataclass
class Rung:
    reward: Effect                  # collected by the climber's owner on any DESCEND from this rung
    active_effect: Effect = NOTHING  # also resolved if the owner is the Active Player


class AscendRule:
    """Extra restriction on ASCEND. The default allows any move to the next rung."""
    text = ""

    def allows(self, ladder: "LadderState", mover: Optional["Climber"], to_rung: int) -> bool:
        return True


class AdjacencyRule(AscendRule):
    text = ("A climber may ASCEND only onto a rung that is occupied by, or directly next to, "
            "another climber (of any player). The base always counts as occupied.")

    def allows(self, ladder, mover, to_rung):
        for r in (to_rung - 1, to_rung, to_rung + 1):
            if r == 0:
                return True
            if r <= ladder.height and ladder.occupied_by_others(r, mover):
                return True
        return False


@dataclass
class LadderDef:
    name: str
    color: str
    rungs: List[Rung]               # rungs[0] is rung 1 (the lowest)
    multi_climber: bool = False      # True: any number of climbers per player, endless supply at base
    ascend_rule: AscendRule = field(default_factory=AscendRule)

    @property
    def height(self) -> int:
        return len(self.rungs)


class Climber:
    __slots__ = ("id", "owner", "rung")

    def __init__(self, cid: int, owner: int, rung: int = 0):
        self.id, self.owner, self.rung = cid, owner, rung

    def __repr__(self):
        return f"Climber(id={self.id}, owner={self.owner}, rung={self.rung})"


class LadderState:
    """Climbers on one ladder.

    One-climber ladders keep exactly one Climber per player at all times (rung 0
    at the base).  Multi-climber ladders store only climbers above the base; the
    base holds an endless supply for every player.
    """

    def __init__(self, defn: LadderDef, num_players: int, ids: "itertools.count"):
        self.defn = defn
        self._ids = ids
        self.climbers: List[Climber] = []
        if not defn.multi_climber:
            self.climbers = [Climber(next(ids), p, 0) for p in range(num_players)]

    name = property(lambda self: self.defn.name)
    color = property(lambda self: self.defn.color)
    height = property(lambda self: self.defn.height)
    multi = property(lambda self: self.defn.multi_climber)

    def rung(self, r: int) -> Rung:
        return self.defn.rungs[r - 1]

    def occupied_by_others(self, r: int, mover: Optional[Climber]) -> bool:
        return any(c.rung == r and c is not mover for c in self.climbers)

    def at(self, owner: int, r: int) -> Optional[Climber]:
        for c in self.climbers:
            if c.owner == owner and c.rung == r:
                return c
        return None

    def ascend_from(self, owner: int) -> List[int]:
        """Rungs from which `owner` can legally ASCEND (one entry per distinct rung)."""
        rungs = sorted({c.rung for c in self.climbers if c.owner == owner} | ({0} if self.multi else set()))
        legal = []
        for r in rungs:
            if r >= self.height:
                continue
            mover = self.at(owner, r)  # None for a multi-ladder base climber
            if self.defn.ascend_rule.allows(self, mover, r + 1):
                legal.append(r)
        return legal

    def descend_from(self, owner: int) -> List[int]:
        return sorted({c.rung for c in self.climbers if c.owner == owner and c.rung > 0})

    def ascend(self, owner: int, r: int) -> Climber:
        c = self.at(owner, r)
        if c is None:
            if not (self.multi and r == 0):
                raise ValueError(f"player {owner} has no climber on rung {r} of {self.name}")
            c = Climber(next(self._ids), owner, 0)
            self.climbers.append(c)
        c.rung += 1
        return c

    def move_to_base(self, c: Climber) -> None:
        if self.multi:
            self.climbers.remove(c)
        else:
            c.rung = 0

    def place(self, owner: int, r: int) -> Climber:
        """Put a climber of `owner` on rung r directly (for setups and tests)."""
        if self.multi:
            c = Climber(next(self._ids), owner, r)
            self.climbers.append(c)
            return c
        c = next(c for c in self.climbers if c.owner == owner)
        c.rung = r
        return c
