"""Players that make decisions: random, a simple heuristic, and a human at the console.

An agent is any object with  choose(game, decision) -> Option.
Note: agents are currently handed the whole Game, including hidden information
(deck order, other hands).  A fair "observation" view is future work for AI.
"""
import random
from typing import Optional

from .cards import CARD_TYPES
from .decisions import Decision, Option


class Agent:
    name = "agent"

    def choose(self, game, decision: Decision) -> Option:
        raise NotImplementedError


class RandomAgent(Agent):
    """Uniformly random legal choices; purchases are taken only with probability buy_rate."""
    name = "random"

    def __init__(self, seed: Optional[int] = None, buy_rate: float = 0.2):
        self.rng = random.Random(seed)
        self.buy_rate = buy_rate

    def choose(self, game, decision):
        buys = [o for o in decision.options if o.kind == "buy"]
        rest = [o for o in decision.options if o.kind != "buy"]
        if buys and (not rest or self.rng.random() < self.buy_rate):
            return self.rng.choice(buys)
        return self.rng.choice(rest)


# Rough preference for keeping cards (higher = more valuable) when thinning the deck.
_CARD_KEEP = {"Y": 0, "YY": 1, "R": 2, "RR": 3, "B": 4, "P": 5}


class HeuristicAgent(Agent):
    """A simple baseline strategy:
    - make the highest scoring play available if it is worth at least min_points
      (any scoring play on a final turn);
    - otherwise play as many cards as allowed, climb every climber as high as it
      can go, and descend only from the top rung or when no ascent is possible;
    - buy a Blue card whenever affordable, and extra plays if buy_plays is set;
    - thin Yellow cards out of the deck when offered.
    """
    name = "heuristic"

    def __init__(self, min_points: int = 1, buy_plays: bool = False, buy_draws: bool = True):
        self.min_points = min_points
        self.buy_plays = buy_plays
        self.buy_draws = buy_draws

    def choose(self, game, d):
        opts = d.options
        by_kind = {}
        for o in opts:
            by_kind.setdefault(o.kind, []).append(o)
        me = game.players[d.player]

        buys = {o.args[0]: o for o in by_kind.get("buy", [])}
        if "blue" in buys:
            return buys["blue"]
        if self.buy_plays and "play" in buys and me.coins >= game.config.cost_play:
            return buys["play"]

        if d.kind == "play_type":
            scores = by_kind.get("score", [])
            if scores:
                best = max(scores, key=lambda o: o.args[0].points)
                final = game.end_trigger is not None
                if final or best.args[0].points >= self.min_points:
                    return best
            # Fish for a scoring play with extra draws.
            if self.buy_draws and "draw" in buys:
                return buys["draw"]
            return by_kind["regular"][0]

        if d.kind in ("reveal", "extra_play"):
            cards = by_kind.get("reveal") or by_kind.get("extra_play")
            if cards:
                return max(cards, key=lambda o: (len(CARD_TYPES[o.args[0]]), _CARD_KEEP[o.args[0]]))
            return opts[0] if d.kind == "reveal" else by_kind["cancel"][0]

        if d.kind == "move":
            return self._move(game, d, by_kind)

        if d.kind == "return":
            cards = by_kind.get("return", [])
            optional = "pass" in by_kind or "cancel" in by_kind
            # Prefer returning from the deck/gained piles so this turn's hand is untouched.
            best = min(cards, key=lambda o: (_CARD_KEEP[o.args[1]], o.args[0] == "hand"))
            if optional and (_CARD_KEEP[best.args[1]] > 0 or me.num_cards() <= 8):
                return (by_kind.get("pass") or by_kind["cancel"])[0]
            return best

        if d.kind == "choose":
            return opts[0]

        if d.kind == "target":
            return by_kind["cancel"][0]

        non_buy = [o for o in opts if o.kind != "buy"]
        return non_buy[0]

    def _move(self, game, d, by_kind):
        moves = by_kind.get("move", [])
        if not moves:
            return by_kind["pass"][0]
        ascends = [o for o in moves if o.args[2] == "ascend"]
        descends = [o for o in moves if o.args[2] == "descend"]
        top = [o for o in descends if o.args[1] == game.ladders[o.args[0]].height]
        if top:
            return top[0]
        if ascends:
            me = game.players[d.player]
            cfg = game.config
            wants_limits = me.draw_limit < cfg.max_draw_limit or me.play_limit < cfg.max_play_limit

            def key(o):
                lad = game.ladders[o.args[0]]
                limit_ladder = any(type(r.reward).__name__ in ("DrawLimitUp", "PlayLimitUp")
                                   for r in lad.defn.rungs)
                # Prefer ladders that raise draw/play limits, then the climber closest to its top.
                return (limit_ladder and wants_limits, o.args[1] / lad.height)
            return max(ascends, key=key)
        if "pass" in by_kind:
            return by_kind["pass"][0]
        return max(descends, key=lambda o: o.args[1])


class HumanAgent(Agent):
    """Console play: shows new log lines and the board, then asks for an option number."""
    name = "human"

    def __init__(self):
        self._seen = 0

    def choose(self, game, d):
        from .render import render_board, render_hand
        for line in game.log_lines[self._seen:]:
            print(line)
        self._seen = len(game.log_lines)
        if d.kind == "play_type":
            print()
            print(render_board(game))
        print()
        print(f"[{game.name(d.player)}] " + render_hand(game, d.player))
        print(d)
        while True:
            raw = input("Choice (number, b=board, q=quit): ").strip().lower()
            if raw == "q":
                raise SystemExit
            if raw == "b":
                print(render_board(game))
                continue
            if raw.isdigit() and int(raw) < len(d.options):
                return d.options[int(raw)]
            print("Please enter one of the option numbers.")
