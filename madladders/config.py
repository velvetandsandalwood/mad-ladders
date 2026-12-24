"""Every tunable game constant lives here.

Make variants for experiments with dataclasses.replace, e.g.
    replace(GameConfig(), target_score=15, cost_play=4)
"""
from dataclasses import dataclass, field
from typing import Dict, Tuple

from .scoring import PLAYER_AID_SCORING_TABLE, ScoringPlay


@dataclass
class GameConfig:
    # Game end
    target_score: int = 20
    max_rounds: int = 100  # safety stop for simulations; such games are flagged as timed out

    # Card draw / play limits (the Draw/Play board)
    base_draw_limit: int = 5
    max_draw_limit: int = 9
    base_play_limit: int = 3
    max_play_limit: int = 7

    # Starting resources
    starting_coins: int = 0
    starting_deck: Dict[str, int] = field(
        default_factory=lambda: {"Y": 6, "YY": 2, "R": 2})

    # Supply stacks, multiplied by the number of players.
    # Single Yellow ("Y") is a guess: ladders reward "+1 Yellow Card", but no count was given.
    supply_per_player: Dict[str, int] = field(
        default_factory=lambda: {"Y": 4, "YY": 3, "R": 5, "B": 4, "P": 3})

    # Coin purchases
    cost_draw: int = 3
    cost_play: int = 5
    cost_force_descend: int = 10
    cost_return_card: int = 15
    cost_blue_card: int = 20

    # Cards can't be returned to the Supply if the player would own fewer than this many.
    min_deck_size: int = 1

    # Scoring
    scoring_table: Tuple[ScoringPlay, ...] = PLAYER_AID_SCORING_TABLE
    scoring_respects_play_limit: bool = False  # if True, a scoring play may use at most play_limit cards

    def supply_counts(self, num_players: int) -> Dict[str, int]:
        return {card: k * num_players for card, k in self.supply_per_player.items()}
