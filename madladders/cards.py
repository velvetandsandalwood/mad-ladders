"""Colors, card types and symbol counting.

A card is represented by its type code (a short string such as "Y" or "YY").
Cards of the same type are interchangeable, so a deck is just a list of codes.
"""
from collections import Counter
from typing import Dict, Iterable, Tuple

COLORS: Tuple[str, ...] = ("Y", "R", "B", "P")
COLOR_NAMES: Dict[str, str] = {"Y": "Yellow", "R": "Red", "B": "Blue", "P": "Purple"}

# Card type code -> the color symbols printed on it.
CARD_TYPES: Dict[str, Tuple[str, ...]] = {
    "Y": ("Y",),
    "YY": ("Y", "Y"),
    "R": ("R",),
    "RR": ("R", "R"),
    "B": ("B",),
    "P": ("P",),
}

_MULTIPLIER_WORDS = {2: "Double", 3: "Triple"}


def symbols(card: str) -> Tuple[str, ...]:
    return CARD_TYPES[card]


def card_name(card: str) -> str:
    syms = CARD_TYPES[card]
    if len(set(syms)) == 1:
        color = COLOR_NAMES[syms[0]]
        if len(syms) == 1:
            return color
        return f"{_MULTIPLIER_WORDS.get(len(syms), str(len(syms)) + 'x')} {color}"
    return "+".join(COLOR_NAMES[s] for s in syms)


def symbol_counts(cards: Iterable[str]) -> Counter:
    counts: Counter = Counter()
    for card in cards:
        counts.update(CARD_TYPES[card])
    return counts


def describe_cards(cards: Iterable[str]) -> str:
    """Compact summary such as 'Y x6, YY x2, R x2'."""
    counts = Counter(cards)
    order = list(CARD_TYPES)
    parts = [f"{c} x{counts[c]}" for c in sorted(counts, key=order.index)]
    return ", ".join(parts) if parts else "(none)"
