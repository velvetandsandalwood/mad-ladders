import os
import sys
import unittest
from dataclasses import replace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from madladders import Game, GameConfig, play_game  # noqa: E402
from madladders.agents import HeuristicAgent, RandomAgent  # noqa: E402
from madladders.game import TurnState  # noqa: E402
from madladders.scoring import play  # noqa: E402

AON, UPS, GROUP, REFIT, HOME, EGG = range(6)


def run(gen, chooser=lambda d: d.options[0]):
    """Drive a rules generator to completion, answering with `chooser`."""
    try:
        d = next(gen)
        while True:
            d = gen.send(chooser(d))
    except StopIteration:
        pass


def game_with_active(n=3, active=0, **cfg):
    g = Game(n, config=replace(GameConfig(), **cfg), seed=1)
    g.turn_order = list(range(n))
    g.pos = g.turn_order.index(active)
    g.turn = TurnState(active, phase="resolve")
    return g


class SetupTests(unittest.TestCase):
    def test_initial_state(self):
        g = Game(3, seed=0)
        self.assertEqual(len(g.ladders), 6)
        for p in g.players:
            self.assertEqual(sorted(p.deck), sorted(["Y"] * 6 + ["YY"] * 2 + ["R"] * 2))
            self.assertEqual((p.draw_limit, p.play_limit), (5, 3))
        self.assertEqual(g.supply, {"Y": 12, "YY": 9, "R": 15, "B": 12, "P": 9})
        self.assertEqual(len(g.ladders[AON].climbers), 3)
        self.assertEqual(len(g.ladders[GROUP].climbers), 0)  # multi-climber ladder: base is implicit


class LadderRuleTests(unittest.TestCase):
    def test_group_effort_adjacency(self):
        g = game_with_active()
        lad = g.ladders[GROUP]
        self.assertEqual(lad.ascend_from(0), [0])         # base always counts as occupied
        lad.place(0, 1)
        self.assertEqual(lad.ascend_from(0), [0])         # alone on rung 1: can't go to 2
        lad.place(1, 3)
        self.assertEqual(lad.ascend_from(0), [0, 1])      # rung 3 occupied -> 1 -> 2 allowed
        lad.place(0, 1)                                    # second own climber on rung 1 counts
        self.assertEqual(lad.ascend_from(0), [0, 1])

    def test_one_climber_ladder_moves(self):
        g = game_with_active()
        lad = g.ladders[EGG]
        self.assertEqual(lad.ascend_from(0), [0])
        lad.place(0, 1)
        self.assertEqual(lad.ascend_from(0), [])          # top rung
        self.assertEqual(lad.descend_from(0), [1])


class DescendTests(unittest.TestCase):
    def test_active_descend_reward_and_effect(self):
        g = game_with_active()
        aon = g.ladders[AON]
        aon.place(0, 9)
        aon.place(1, 5)
        run(g.descend(AON, aon.at(0, 9)))  # Choose one -> first option (+1 Red)
        self.assertEqual(g.players[0].gained, ["R"])
        self.assertEqual(aon.at(1, 0).owner, 1)  # forced down by the Active Player effect
        self.assertEqual(g.players[1].coins, 5)  # and collected its reward

    def test_non_active_descend_gets_reward_only(self):
        g = game_with_active(active=1)
        aon = g.ladders[AON]
        aon.place(0, 9)
        aon.place(2, 5)
        run(g.descend(AON, aon.at(0, 9)))
        self.assertEqual(g.players[0].gained, ["R"])
        self.assertIsNotNone(aon.at(2, 5))       # effect did not trigger

    def test_chained_active_effects(self):
        g = game_with_active()
        g.ladders[GROUP].place(0, 6)
        g.ladders[AON].place(0, 9)
        g.ladders[AON].place(1, 4)
        g.ladders[UPS].place(1, 3)
        run(g.descend(GROUP, g.ladders[GROUP].at(0, 6)))
        # Group Effort top: +2 Red, then all Yellow-ladder climbers descend.
        self.assertEqual(g.players[1].coins, 4 + 6)
        # Player 0's All or Nothing climber descended too, earning its Choose One (+1 Red).
        self.assertEqual(g.players[0].gained, ["R", "R", "R"])
        self.assertTrue(all(c.rung == 0 for i in (AON, UPS) for c in g.ladders[i].climbers))

    def test_optional_effect_can_be_declined(self):
        g = game_with_active()
        g.ladders[EGG].place(0, 1)
        g.ladders[EGG].place(1, 1)
        pick_pass = lambda d: next((o for o in d.options if o.kind == "pass"), d.options[0])
        run(g.descend(EGG, g.ladders[EGG].at(0, 1)), pick_pass)
        self.assertIsNotNone(g.ladders[EGG].at(1, 1))  # player 1 declined to act


class ScoringTests(unittest.TestCase):
    def test_min_cards(self):
        self.assertEqual(play(7, Y=11).min_cards(["YY"] * 4 + ["Y"] * 3), 7)
        self.assertIsNone(play(6, R=7).min_cards(["R"] * 6))
        self.assertEqual(play(5, B=3, R=3, Y=2).min_cards(["B"] * 3 + ["R"] * 3 + ["YY"]), 7)


class FullGameTests(unittest.TestCase):
    def test_random_games_complete(self):
        for n in (2, 3, 4):
            for seed in range(25):
                g = Game(n, seed=seed)
                play_game(g, [RandomAgent(seed * 10 + i) for i in range(n)])
                self.assertTrue(g.over)

    def test_heuristic_games_complete(self):
        for seed in range(20):
            g = Game(3, seed=seed)
            play_game(g, [HeuristicAgent() for _ in range(3)])
            self.assertTrue(g.over)

    def test_everyone_else_gets_one_final_turn(self):
        cfg = replace(GameConfig(), target_score=3)
        for seed in range(10):
            g = Game(3, config=cfg, seed=seed)
            play_game(g, [HeuristicAgent(min_points=1) for _ in range(3)])
            if not g.timed_out:
                self.assertEqual(g.turn_number, g.end_trigger_turn + 3)


if __name__ == "__main__":
    unittest.main()
