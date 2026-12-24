"""The interface between the engine and whoever makes choices (AI or human).

The engine pauses at every choice and exposes a Decision: which player must
choose, what kind of choice it is, and the full list of legal Options.  An
agent answers by returning one of those Options.
"""
from dataclasses import dataclass, field
from typing import List, Tuple

# Decision kinds:
#   play_type  - regular play or one of the available scoring plays
#   reveal     - pick the next card to reveal for a regular play, or "done"
#   symbol     - pick which revealed symbol (color) to resolve next
#   end        - nothing left to resolve; end the turn (purchases still possible)
#   move       - pick an ASCEND/DESCEND action (option "pass" if the action is optional)
#   choose     - pick one reward from a "Choose one" list
#   return     - pick a card to return to the Supply ("pass" if optional)
#   target     - pick a climber to force down (coin purchase), or "cancel"
#   extra_play - pick the card to play with a purchased extra play, or "cancel"
# Any decision of the active player may also include "buy" options.


@dataclass(frozen=True)
class Option:
    kind: str
    args: Tuple = ()
    label: str = field(default="", compare=False)

    def __str__(self) -> str:
        return self.label or f"{self.kind} {self.args}"


@dataclass
class Decision:
    player: int
    kind: str
    prompt: str
    options: List[Option]

    def __str__(self) -> str:
        lines = [self.prompt] + [f"  {i}: {o}" for i, o in enumerate(self.options)]
        return "\n".join(lines)
