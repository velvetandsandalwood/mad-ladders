"""Mad Ladders game engine."""
from .config import GameConfig
from .game import Game, play_game

__all__ = ["Game", "GameConfig", "play_game"]
