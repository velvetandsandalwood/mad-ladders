"""Play Mad Ladders at the console.

    python -m madladders.play --players human,heuristic,heuristic
    python -m madladders.play --players heuristic,heuristic --watch   (watch AIs play)
"""
import argparse

from .agents import HeuristicAgent, HumanAgent, RandomAgent
from .game import Game, play_game
from .render import render_board


def main(argv=None):
    ap = argparse.ArgumentParser(description="Play Mad Ladders in the terminal.")
    ap.add_argument("--players", "-p", default="human,heuristic,heuristic",
                    help="comma-separated: human, heuristic, random")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--watch", action="store_true", help="print the full game log")
    args = ap.parse_args(argv)

    kinds = args.players.split(",")
    makers = {"human": HumanAgent, "heuristic": HeuristicAgent, "random": RandomAgent}
    agents = [makers[k]() for k in kinds]
    names = [f"{k.title()}{i + 1}" for i, k in enumerate(kinds)]
    game = Game(len(agents), seed=args.seed, names=names,
                on_log=print if args.watch else None)
    print("Turn order: " + ", ".join(game.name(i) for i in game.turn_order))
    res = play_game(game, agents)
    print()
    print(render_board(game))
    print("\nFinal scores: " + ", ".join(f"{game.name(i)} {s}" for i, s in enumerate(res["scores"])))
    print("Winner(s): " + ", ".join(game.name(w) for w in res["winners"]))


if __name__ == "__main__":
    main()
