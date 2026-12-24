"""Batch self-play for playtesting and tuning.

    python -m madladders.sim --games 500 --agents heuristic,heuristic,random
"""
import argparse
import statistics
from collections import Counter
from typing import List, Optional

from .agents import HeuristicAgent, RandomAgent
from .config import GameConfig
from .game import Game, play_game

AGENT_TYPES = {
    "random": lambda seed: RandomAgent(seed),
    "heuristic": lambda seed: HeuristicAgent(),
    "heuristic_buy": lambda seed: HeuristicAgent(buy_plays=True),
}


def simulate(agent_names: List[str], games: int, config: Optional[GameConfig] = None,
             seed: int = 0) -> dict:
    n = len(agent_names)
    wins = [0.0] * n
    seat_wins = [0.0] * n  # by position in turn order
    scores = [[] for _ in range(n)]
    turns, timeouts = [], 0
    stats: Counter = Counter()
    errors = []
    for g in range(games):
        game = Game(n, config=config, seed=seed + g, names=agent_names)
        agents = [AGENT_TYPES[a](seed * 7919 + g * n + i) for i, a in enumerate(agent_names)]
        try:
            res = play_game(game, agents)
        except Exception as exc:  # keep going; report at the end
            errors.append((seed + g, repr(exc)))
            continue
        share = 1.0 / len(res["winners"])
        for w in res["winners"]:
            wins[w] += share
            seat_wins[res["turn_order"].index(w)] += share
        for i in range(n):
            scores[i].append(res["scores"][i])
        turns.append(res["rounds"])
        timeouts += res["timed_out"]
        stats.update(game.stats)
    played = games - len(errors)
    return {"agents": agent_names, "games": played, "wins": wins, "seat_wins": seat_wins,
            "scores": scores, "rounds": turns, "timeouts": timeouts, "stats": stats,
            "errors": errors}


def report(r: dict) -> str:
    g = max(r["games"], 1)
    out = [f"Games played: {r['games']}   timed out: {r['timeouts']} ({100 * r['timeouts'] / g:.1f}%)"]
    if r["rounds"]:
        out.append(f"Rounds per game: mean {statistics.mean(r['rounds']):.1f}, "
                   f"median {statistics.median(r['rounds']):.1f}, "
                   f"min {min(r['rounds']):.1f}, max {max(r['rounds']):.1f}")
    out.append("\nWin rate by player:")
    for i, a in enumerate(r["agents"]):
        out.append(f"  {i}: {a:<14} wins {100 * r['wins'][i] / g:5.1f}%   "
                   f"mean final score {statistics.mean(r['scores'][i]) if r['scores'][i] else 0:5.1f}")
    out.append("Win rate by turn position: " +
               "  ".join(f"#{i + 1}: {100 * w / g:.1f}%" for i, w in enumerate(r["seat_wins"])))

    def section(prefix, title):
        items = sorted(((k[len(prefix):], v) for k, v in r["stats"].items() if k.startswith(prefix)),
                       key=lambda kv: -kv[1])
        if items:
            out.append(f"\n{title} (per game):")
            out.extend(f"  {k:<36} {v / g:7.2f}" for k, v in items)

    section("score:", "Scoring plays")
    section("buy:", "Purchases")
    section("gain:", "Cards gained")
    section("return:", "Cards returned")
    section("supply_empty:", "Gains lost to an empty Supply")
    section("active_effect:", "Active Player effects triggered")
    section("ascend:", "Ascends by ladder")
    if r["errors"]:
        out.append(f"\nERRORS in {len(r['errors'])} games, first: {r['errors'][0]}")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Simulate Mad Ladders games.")
    ap.add_argument("--games", "-g", type=int, default=200)
    ap.add_argument("--agents", "-a", default="heuristic,heuristic,heuristic",
                    help="comma-separated: " + ", ".join(AGENT_TYPES))
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--target", type=int, help="override target score")
    args = ap.parse_args(argv)
    config = GameConfig()
    if args.target:
        config.target_score = args.target
    print(report(simulate(args.agents.split(","), args.games, config, args.seed)))


if __name__ == "__main__":
    main()
