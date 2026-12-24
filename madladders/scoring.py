"""Scoring plays: the symbol combinations a player can reveal for points."""
from dataclasses import dataclass
from typing import Iterable, Optional, Tuple

from .cards import COLOR_NAMES, CARD_TYPES, symbol_counts

_NUMBER_WORDS = ["Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven",
                 "Eight", "Nine", "Ten", "Eleven", "Twelve"]


@dataclass(frozen=True)
class ScoringPlay:
    points: int
    needs: Tuple[Tuple[str, int], ...]  # ((color, count), ...)

    @property
    def name(self) -> str:
        def word(n: int) -> str:
            return _NUMBER_WORDS[n] if n < len(_NUMBER_WORDS) else str(n)
        return ", ".join(f"{word(k)} {COLOR_NAMES[c]}" for c, k in self.needs)

    def satisfied_by(self, cards: Iterable[str]) -> bool:
        counts = symbol_counts(cards)
        return all(counts[c] >= k for c, k in self.needs)

    def min_cards(self, cards: Iterable[str]) -> Optional[int]:
        """Fewest cards from `cards` that together show the required symbols.

        Greedy per color, which is exact while every card has a single color.
        Returns None if the play cannot be made.
        """
        pool = list(cards)
        used = 0
        for color, need in self.needs:
            candidates = sorted((c for c in pool if color in CARD_TYPES[c]),
                                key=lambda c: -CARD_TYPES[c].count(color))
            have = 0
            for card in candidates:
                if have >= need:
                    break
                have += CARD_TYPES[card].count(color)
                pool.remove(card)
                used += 1
            if have < need:
                return None
        return used


def play(points: int, **needs: int) -> ScoringPlay:
    """Convenience constructor: play(5, B=3, R=3, Y=2)."""
    return ScoringPlay(points, tuple(needs.items()))


# The scoring table from "Ladders player aid.docx".
PLAYER_AID_SCORING_TABLE: Tuple[ScoringPlay, ...] = (
    play(1, P=3),
    play(2, P=1, B=2, R=3),
    play(3, B=5),
    play(4, P=4),
    play(5, B=3, R=3, Y=2),
    play(6, R=7),
    play(7, Y=11),
)
