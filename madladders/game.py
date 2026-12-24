"""The Mad Ladders rules engine.

Usage:
    game = Game(3, seed=1)
    decision = game.start()
    while decision is not None:
        option = agents[decision.player].choose(game, decision)
        decision = game.choose(option)
    print(game.result())

The rules are written as generator functions that `yield` a Decision whenever
a player must choose and receive the chosen Option back.  Nested effects
(chained descents and so on) are just nested `yield from` calls.
"""
import itertools
import random
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from .boards import standard_ladders
from .cards import COLOR_NAMES, card_name, symbols
from .config import GameConfig
from .decisions import Decision, Option
from .effects import NOTHING, Context
from .ladders import Climber, LadderDef, LadderState

MAX_CHAIN_DEPTH = 500


class PlayerState:
    def __init__(self, idx: int, name: str, config: GameConfig):
        self.idx = idx
        self.name = name
        self.mark = chr(ord("A") + idx)  # one-letter marker for ASCII boards
        self.deck: List[str] = []      # draw pile; the end of the list is the top
        self.hand: List[str] = []
        self.revealed: List[str] = []  # played this turn
        self.gained: List[str] = []    # gained this turn; joins the deck at end of turn
        self.coins = config.starting_coins
        self.score = 0
        self.draw_limit = config.base_draw_limit
        self.play_limit = config.base_play_limit

    def all_cards(self) -> List[str]:
        return self.deck + self.hand + self.revealed + self.gained

    def num_cards(self) -> int:
        return len(self.deck) + len(self.hand) + len(self.revealed) + len(self.gained)

    def gather(self) -> None:
        self.deck += self.hand + self.revealed + self.gained
        self.hand, self.revealed, self.gained = [], [], []

    def draw(self, n: int) -> int:
        k = min(n, len(self.deck))
        for _ in range(k):
            self.hand.append(self.deck.pop())
        return k


@dataclass
class TurnState:
    player: int
    phase: str = "draw"  # draw, decide, select, resolve
    symbols: List[str] = field(default_factory=list)  # revealed symbols not yet resolved
    plays_bought: int = 0


class Game:
    def __init__(self, num_players: int, config: Optional[GameConfig] = None,
                 ladders: Optional[Sequence[LadderDef]] = None, seed: Optional[int] = None,
                 names: Optional[Sequence[str]] = None, auto_single: bool = True,
                 on_log: Optional[Callable[[str], None]] = None):
        self.config = config or GameConfig()
        self.rng = random.Random(seed)
        self.n = num_players
        names = list(names) if names else [chr(ord("A") + i) for i in range(num_players)]
        self.players = [PlayerState(i, names[i], self.config) for i in range(num_players)]
        self._ids = itertools.count()
        defs = list(ladders) if ladders is not None else standard_ladders()
        self.ladders = [LadderState(d, num_players, self._ids) for d in defs]
        self.supply: Dict[str, int] = self.config.supply_counts(num_players)
        for p in self.players:
            for card, k in self.config.starting_deck.items():
                p.deck += [card] * k

        self.turn_order = list(range(num_players))
        self.rng.shuffle(self.turn_order)
        self.pos = 0          # index into turn_order of the active player
        self.round = 1
        self.turn_number = 0
        self.turn: Optional[TurnState] = None
        self.end_trigger: Optional[int] = None  # player whose score first reached the target
        self.end_trigger_turn: Optional[int] = None
        self.timed_out = False
        self.over = False

        self.auto_single = auto_single  # answer one-option decisions automatically
        self.on_log = on_log
        self.log_lines: List[str] = []
        self.stats: Counter = Counter()
        self.pending: Optional[Decision] = None
        self._gen = None
        self._depth = 0

    # ------------------------------------------------------------------ driver
    def start(self) -> Optional[Decision]:
        self._gen = self._main()
        return self._send(None)

    def choose(self, choice) -> Optional[Decision]:
        if self.pending is None:
            raise RuntimeError("no decision is pending")
        if isinstance(choice, int):
            choice = self.pending.options[choice]
        if choice not in self.pending.options:
            raise ValueError(f"illegal choice {choice!r}")
        return self._send(choice)

    def _send(self, value) -> Optional[Decision]:
        try:
            self.pending = self._gen.send(value)
        except StopIteration:
            self.pending = None
        return self.pending

    def ask(self, player: int, kind: str, prompt: str,
            build: Callable[[], List[Option]], purchases: bool = True):
        """Generator: ask `player` to pick one of build()'s options.

        The Active Player is also offered coin purchases; after a purchase the
        options are rebuilt and the question asked again.  Returns None if
        build() offers nothing.
        """
        while True:
            opts = build()
            if not opts:
                return None
            if purchases and self.turn is not None and player == self.active_idx:
                opts = opts + self._purchase_options()
            if len(opts) == 1 and self.auto_single:
                choice = opts[0]
            else:
                choice = yield Decision(player, kind, prompt, opts)
            if choice.kind == "buy":
                yield from self._purchase(player, choice.args[0])
                continue
            return choice

    # ----------------------------------------------------------------- helpers
    @property
    def active_idx(self) -> int:
        return self.turn_order[self.pos]

    @property
    def active(self) -> PlayerState:
        return self.players[self.active_idx]

    def others_in_order(self, player: int) -> List[int]:
        i = self.turn_order.index(player)
        return [self.turn_order[(i + k) % self.n] for k in range(1, self.n)]

    def log(self, msg: str) -> None:
        self.log_lines.append(msg)
        if self.on_log:
            self.on_log(msg)

    def name(self, player: int) -> str:
        return self.players[player].name

    def add_coins(self, player: int, n: int) -> None:
        self.players[player].coins += n
        self.log(f"  {self.name(player)} gains {n} coin(s) (now {self.players[player].coins})")

    def gain_card(self, player: int, card: str) -> bool:
        if self.supply.get(card, 0) <= 0:
            self.log(f"  Supply has no {card_name(card)} cards left; {self.name(player)} gets nothing")
            self.stats["supply_empty:" + card] += 1
            return False
        self.supply[card] -= 1
        self.players[player].gained.append(card)
        self.stats["gain:" + card] += 1
        self.log(f"  {self.name(player)} gains a {card_name(card)} card")
        return True

    def raise_limit(self, player: int, which: str) -> None:
        p = self.players[player]
        if which == "draw":
            p.draw_limit = min(p.draw_limit + 1, self.config.max_draw_limit)
            self.log(f"  {p.name}'s card draw limit is now {p.draw_limit}")
        else:
            p.play_limit = min(p.play_limit + 1, self.config.max_play_limit)
            self.log(f"  {p.name}'s card play limit is now {p.play_limit}")

    # ---------------------------------------------------------- card returns
    def can_return_card(self, player: int) -> bool:
        p = self.players[player]
        return p.num_cards() > self.config.min_deck_size and bool(p.deck or p.hand or p.gained)

    def _return_options(self, player: int) -> List[Option]:
        if not self.can_return_card(player):
            return []
        p = self.players[player]
        opts = []
        for zone, cards in (("hand", p.hand), ("deck", p.deck), ("gained", p.gained)):
            for card in sorted(set(cards)):
                opts.append(Option("return", (zone, card), f"Return {card_name(card)} from {zone}"))
        return opts

    def _do_return(self, player: int, zone: str, card: str) -> None:
        getattr(self.players[player], zone).remove(card)
        self.supply[card] = self.supply.get(card, 0) + 1
        self.stats["return:" + card] += 1
        self.log(f"  {self.name(player)} returns a {card_name(card)} card ({zone}) to the Supply")

    def return_cards(self, player: int, n: int, optional: bool = False):
        for i in range(n):
            def build():
                opts = self._return_options(player)
                return opts + [Option("pass", (), "Return no more cards")] if (opts and optional) else opts
            choice = yield from self.ask(player, "return",
                                         f"Choose a card to return to the Supply ({i + 1} of {n}):", build)
            if choice is None or choice.kind == "pass":
                return
            self._do_return(player, *choice.args)

    # -------------------------------------------------------- ladder actions
    def move_options(self, player: int, colors: Optional[Sequence[str]],
                     actions: Sequence[str]) -> List[Option]:
        opts = []
        for li, lad in enumerate(self.ladders):
            if colors is not None and lad.color not in colors:
                continue
            if "ascend" in actions:
                for r in lad.ascend_from(player):
                    opts.append(Option("move", (li, r, "ascend"),
                                       f"ASCEND {lad.name}: rung {r} -> {r + 1}"))
            if "descend" in actions:
                for r in lad.descend_from(player):
                    rung = lad.rung(r)
                    label = f"DESCEND {lad.name} from rung {r}: {rung.reward}"
                    if rung.active_effect is not NOTHING and player == self.active_idx:
                        label += f"  [Active: {rung.active_effect}]"
                    opts.append(Option("move", (li, r, "descend"), label))
        return opts

    def take_action(self, player: int, colors: Optional[Sequence[str]],
                    actions: Sequence[str] = ("ascend", "descend"), optional: bool = False,
                    prompt: str = ""):
        """Generator: one ASCEND or DESCEND action. Mandatory unless optional=True."""
        def build():
            opts = self.move_options(player, colors, actions)
            return opts + [Option("pass", (), "Take no action")] if (opts and optional) else opts
        choice = yield from self.ask(player, "move", prompt or "Choose a ladder action:", build)
        if choice is None:
            self.log(f"  {self.name(player)} has no legal action")
            return
        if choice.kind == "pass":
            self.log(f"  {self.name(player)} declines to act")
            return
        li, r, act = choice.args
        lad = self.ladders[li]
        if act == "ascend":
            lad.ascend(player, r)
            self.stats[f"ascend:{lad.name}"] += 1
            self.log(f"  {self.name(player)} ASCENDS {lad.name} to rung {r + 1}")
        else:
            yield from self.descend(li, lad.at(player, r))

    def descend(self, li: int, climber: Climber, cause: str = ""):
        """Generator: move a climber to the base; its owner collects the reward,
        and the Active Player effect if the owner is the Active Player."""
        lad = self.ladders[li]
        r = climber.rung
        if r == 0:
            return
        owner = climber.owner
        lad.move_to_base(climber)
        rung = lad.rung(r)
        self.stats[f"descend:{lad.name}:{r}"] += 1
        self.log(f"  {self.name(owner)} DESCENDS {lad.name} from rung {r}{cause}")
        self._depth += 1
        if self._depth > MAX_CHAIN_DEPTH:
            raise RuntimeError("runaway chain of descents")
        try:
            ctx = Context(li, r)
            yield from rung.reward.apply(self, owner, ctx)
            if self.turn is not None and owner == self.active_idx and rung.active_effect is not NOTHING:
                self.stats["active_effect:" + lad.name] += 1
                self.log(f"  Active Player effect: {rung.active_effect}")
                yield from rung.active_effect.apply(self, owner, ctx)
        finally:
            self._depth -= 1

    def mass_descend(self, targets: List[Tuple[int, Climber]]):
        """Generator: descend several climbers.  Order: players in turn order
        starting after the Active Player (Active Player last), then ladder order,
        highest rung first.  A climber that has moved in the meantime is skipped."""
        order = self.others_in_order(self.active_idx) + [self.active_idx]
        snapshot = sorted(((li, c, c.rung) for li, c in targets),
                          key=lambda t: (order.index(t[1].owner), t[0], -t[2]))
        for li, c, r in snapshot:
            if c.rung == r and r > 0 and (not self.ladders[li].multi or c in self.ladders[li].climbers):
                yield from self.descend(li, c, cause=" (forced)")

    # -------------------------------------------------------------- purchases
    def _purchase_options(self) -> List[Option]:
        p, t, cfg = self.active, self.turn, self.config
        opts = []
        if p.coins >= cfg.cost_draw and p.deck:
            opts.append(Option("buy", ("draw",), f"BUY extra card draw ({cfg.cost_draw} coins)"))
        if p.coins >= cfg.cost_play and p.hand and t.phase in ("select", "resolve"):
            opts.append(Option("buy", ("play",), f"BUY extra card play ({cfg.cost_play} coins)"))
        if p.coins >= cfg.cost_force_descend and any(c.rung > 0 for lad in self.ladders for c in lad.climbers):
            opts.append(Option("buy", ("force",), f"BUY force a climber to DESCEND ({cfg.cost_force_descend} coins)"))
        if p.coins >= cfg.cost_return_card and self.can_return_card(p.idx):
            opts.append(Option("buy", ("return",), f"BUY return a card to the Supply ({cfg.cost_return_card} coins)"))
        if p.coins >= cfg.cost_blue_card and self.supply.get("B", 0) > 0:
            opts.append(Option("buy", ("blue",), f"BUY +1 Blue card ({cfg.cost_blue_card} coins)"))
        return opts

    def _spend(self, player: int, cost: int, what: str) -> None:
        self.players[player].coins -= cost
        self.stats["buy:" + what] += 1
        self.log(f"  {self.name(player)} spends {cost} coins: {what}")

    def _purchase(self, player: int, what: str):
        p, cfg, t = self.players[player], self.config, self.turn
        if what == "draw":
            self._spend(player, cfg.cost_draw, what)
            p.draw(1)
        elif what == "play":
            def build():
                return [Option("extra_play", (c,), f"Play {card_name(c)}") for c in sorted(set(p.hand))] + \
                       [Option("cancel", (), "Cancel purchase")]
            choice = yield from self.ask(player, "extra_play", "Choose the extra card to play:", build,
                                         purchases=False)
            if choice.kind == "cancel":
                return
            self._spend(player, cfg.cost_play, what)
            t.plays_bought += 1
            self._reveal(p, choice.args[0])
        elif what == "force":
            def build():
                seen, opts = set(), []
                for li, lad in enumerate(self.ladders):
                    for c in sorted(lad.climbers, key=lambda c: (c.owner, -c.rung)):
                        if c.rung > 0 and (li, c.owner, c.rung) not in seen:
                            seen.add((li, c.owner, c.rung))
                            opts.append(Option("target", (li, c.owner, c.rung),
                                               f"Force {self.name(c.owner)}'s climber on {lad.name} rung {c.rung}"))
                return opts + [Option("cancel", (), "Cancel purchase")]
            choice = yield from self.ask(player, "target", "Choose a climber to force down:", build,
                                         purchases=False)
            if choice.kind == "cancel":
                return
            self._spend(player, cfg.cost_force_descend, what)
            li, owner, r = choice.args
            yield from self.descend(li, self.ladders[li].at(owner, r), cause=" (forced by purchase)")
        elif what == "return":
            def build():
                return self._return_options(player) + [Option("cancel", (), "Cancel purchase")]
            choice = yield from self.ask(player, "return", "Choose a card to return to the Supply:", build,
                                         purchases=False)
            if choice.kind == "cancel":
                return
            self._spend(player, cfg.cost_return_card, what)
            self._do_return(player, *choice.args)
        elif what == "blue":
            self._spend(player, cfg.cost_blue_card, what)
            self.gain_card(player, "B")

    # ------------------------------------------------------------- the turn
    def _reveal(self, p: PlayerState, card: str) -> None:
        p.hand.remove(card)
        p.revealed.append(card)
        if self.turn.phase == "resolve":
            self.turn.symbols += symbols(card)
        self.log(f"  {p.name} plays a {card_name(card)} card")

    def available_scoring_plays(self, player: int):
        p = self.players[player]
        plays = []
        for sp in self.config.scoring_table:
            n = sp.min_cards(p.hand)
            if n is not None and (not self.config.scoring_respects_play_limit or n <= p.play_limit):
                plays.append(sp)
        return plays

    def _main(self):
        while True:
            yield from self._turn()
            self.turn_number += 1
            self.pos = (self.pos + 1) % self.n
            if self.pos == 0:
                self.round += 1
            if self.end_trigger is not None and self.active_idx == self.end_trigger:
                break
            if self.round > self.config.max_rounds:
                self.timed_out = True
                self.log("Game stopped: round limit reached")
                break
        self.over = True
        res = self.result()
        self.log("Game over. Winner(s): " + ", ".join(self.name(w) for w in res["winners"]))

    def _turn(self):
        p = self.active
        t = self.turn = TurnState(p.idx)
        final = " (final turn)" if self.end_trigger is not None else ""
        self.log(f"--- Round {self.round}: {p.name}'s turn{final} ---")
        p.gather()
        self.rng.shuffle(p.deck)
        p.draw(p.draw_limit)
        self.log(f"  {p.name} draws {len(p.hand)} cards")

        t.phase = "decide"

        def build():
            opts = [Option("regular", (), "Regular play")]
            for sp in self.available_scoring_plays(p.idx):
                opts.append(Option("score", (sp,), f"SCORING PLAY: {sp.name} ({sp.points} pts)"))
            return opts
        choice = yield from self.ask(p.idx, "play_type", "Regular play or scoring play?", build)

        if choice.kind == "score":
            self._score(p, choice.args[0])
        else:
            yield from self._regular(p)
        p.gather()
        self.turn = None

    def _score(self, p: PlayerState, sp) -> None:
        p.score += sp.points
        self.stats["score:" + sp.name] += 1
        self.log(f"  {p.name} makes a SCORING PLAY: {sp.name} for {sp.points} (score {p.score})")
        if self.end_trigger is None and p.score >= self.config.target_score:
            self.end_trigger = p.idx
            self.end_trigger_turn = self.turn_number
            self.log(f"  {p.name} reached {self.config.target_score}: every other player gets one final turn")

    def _regular(self, p: PlayerState):
        t = self.turn
        t.phase = "select"
        while True:
            cap = p.play_limit + t.plays_bought

            def build():
                opts = []
                if len(p.revealed) < p.play_limit + t.plays_bought:
                    opts = [Option("reveal", (c,), f"Play {card_name(c)}") for c in sorted(set(p.hand))]
                return opts + [Option("done", (), "Done choosing cards")]
            choice = yield from self.ask(
                p.idx, "reveal", f"Choose cards to play ({len(p.revealed)} of up to {cap} chosen):", build)
            if choice.kind == "done":
                break
            self._reveal(p, choice.args[0])

        t.phase = "resolve"
        t.symbols = [s for card in p.revealed for s in symbols(card)]
        while True:
            if t.symbols:
                def build():
                    return [Option("symbol", (c,), f"Resolve a {COLOR_NAMES[c]} symbol")
                            for c in sorted(set(t.symbols), key="YRBP".index)]
                choice = yield from self.ask(p.idx, "symbol", "Choose the next symbol to resolve:", build)
                color = choice.args[0]
                t.symbols.remove(color)
                self.log(f"  {p.name} resolves a {COLOR_NAMES[color]} symbol")
                yield from self.take_action(p.idx, (color,), prompt=f"{COLOR_NAMES[color]} symbol: choose an action")
            else:
                choice = yield from self.ask(p.idx, "end", "All symbols resolved.",
                                             lambda: [Option("end_turn", (), "End turn")])
                if choice.kind == "end_turn":
                    break

    # --------------------------------------------------------------- results
    def result(self) -> dict:
        best = max((p.score, p.coins) for p in self.players)
        return {
            "winners": [p.idx for p in self.players if (p.score, p.coins) == best],
            "scores": [p.score for p in self.players],
            "coins": [p.coins for p in self.players],
            "turn_order": list(self.turn_order),
            "rounds": self.turn_number / self.n,
            "turns": self.turn_number,
            "timed_out": self.timed_out,
        }


def play_game(game: Game, agents) -> dict:
    decision = game.start()
    while decision is not None:
        decision = game.choose(agents[decision.player].choose(game, decision))
    return game.result()
