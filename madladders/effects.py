"""Building blocks for rung rewards and Active Player effects.

Every effect has  apply(game, player, ctx), a generator: effects that need a
choice yield Decisions through game.ask().  `player` is whoever receives the
effect (the climber's owner for a reward, the Active Player for an Active
Player effect).  New ladders are made by combining these pieces; add a new
Effect subclass when a ladder needs something genuinely new.
"""
from dataclasses import dataclass
from typing import Iterable, Optional, Sequence

from .cards import COLOR_NAMES, card_name
from .decisions import Option


@dataclass
class Context:
    ladder: int  # index of the ladder the descent happened on
    rung: int    # rung that was vacated (1 = lowest)


class Effect:
    text = "None"

    def apply(self, game, player: int, ctx: Context):
        yield from ()

    def possible(self, game, player: int) -> bool:
        """Whether applying the effect would do anything (used for "Choose one")."""
        return True

    def __str__(self) -> str:
        return self.text

    def __repr__(self) -> str:
        return f"<{type(self).__name__}: {self.text}>"


class Nothing(Effect):
    text = "None"


NOTHING = Nothing()


class _Instant(Effect):
    """An effect with no choices."""

    def apply(self, game, player, ctx):
        self.do(game, player, ctx)
        yield from ()

    def do(self, game, player, ctx):
        raise NotImplementedError


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


class Coins(_Instant):
    def __init__(self, n: int):
        self.n = n
        self.text = "+" + _plural(n, "Coin")

    def do(self, game, player, ctx):
        game.add_coins(player, self.n)


class GainCard(_Instant):
    """Take card(s) from the Supply into the player's deck (not playable this turn)."""

    def __init__(self, card: str, n: int = 1):
        self.card, self.n = card, n
        self.text = f"+{n} {card_name(card)} Card" + ("" if n == 1 else "s")

    def do(self, game, player, ctx):
        for _ in range(self.n):
            game.gain_card(player, self.card)

    def possible(self, game, player):
        return game.supply.get(self.card, 0) > 0


class DrawLimitUp(_Instant):
    text = "+1 Card Draw"

    def do(self, game, player, ctx):
        game.raise_limit(player, "draw")

    def possible(self, game, player):
        return game.players[player].draw_limit < game.config.max_draw_limit


class PlayLimitUp(_Instant):
    text = "+1 Card Play"

    def do(self, game, player, ctx):
        game.raise_limit(player, "play")

    def possible(self, game, player):
        return game.players[player].play_limit < game.config.max_play_limit


class ReturnCards(Effect):
    """Return card(s) of the player's choice to the Supply (deck thinning)."""

    def __init__(self, n: int = 1, optional: bool = False):
        self.n, self.optional = n, optional
        cards = _plural(n, "card")
        self.text = (f"May return {'up to ' if n > 1 else ''}{cards} to the Supply" if optional
                     else f"Return {cards} to the Supply")

    def apply(self, game, player, ctx):
        yield from game.return_cards(player, self.n, optional=self.optional)

    def possible(self, game, player):
        return game.can_return_card(player)


class ChooseOne(Effect):
    def __init__(self, *options: Effect):
        self.options = options
        self.text = "Choose one: " + " / ".join(str(o) for o in options)

    def apply(self, game, player, ctx):
        def build():
            return [Option("choose", (i,), str(o)) for i, o in enumerate(self.options)
                    if o.possible(game, player)]
        choice = yield from game.ask(player, "choose", "Choose one reward:", build)
        if choice is not None:
            yield from self.options[choice.args[0]].apply(game, player, ctx)


class AllOf(Effect):
    def __init__(self, *effects: Effect):
        self.effects = effects
        self.text = " AND ".join(str(e) for e in effects)

    def apply(self, game, player, ctx):
        for e in self.effects:
            yield from e.apply(game, player, ctx)


class ToOthers(Effect):
    """Each other player, in turn order starting after `player`, receives the effect."""

    def __init__(self, effect: Effect):
        self.effect = effect
        self.text = f"All other players: {effect}"

    def apply(self, game, player, ctx):
        for other in game.others_in_order(player):
            yield from self.effect.apply(game, other, ctx)


class DescendOthersHere(Effect):
    """All other players' climbers on this ladder immediately DESCEND."""
    text = "All other climbers on this ladder immediately DESCEND"

    def apply(self, game, player, ctx):
        ladder = game.ladders[ctx.ladder]
        targets = [(ctx.ladder, c) for c in ladder.climbers if c.owner != player and c.rung > 0]
        yield from game.mass_descend(targets)


class DescendAllOnColor(Effect):
    """Every climber (of every player) on ladders of this color immediately DESCENDs."""

    def __init__(self, color: str):
        self.color = color
        self.text = f"All climbers on {COLOR_NAMES[color]} ladders immediately DESCEND"

    def apply(self, game, player, ctx):
        targets = [(i, c) for i, lad in enumerate(game.ladders) if lad.color == self.color
                   for c in lad.climbers if c.rung > 0]
        yield from game.mass_descend(targets)


class MayAct(Effect):
    """The player may take one ladder action (optional)."""

    def __init__(self, actions: Sequence[str] = ("ascend", "descend"),
                 colors: Optional[Iterable[str]] = None):
        self.actions = tuple(actions)
        self.colors = tuple(colors) if colors is not None else None
        act = " or ".join(a.upper() for a in self.actions)
        where = ("any " + " or ".join(COLOR_NAMES[c] for c in self.colors) + " ladder"
                 if self.colors else "any ladder")
        self.text = f"May take one {act} action on {where}"

    def apply(self, game, player, ctx):
        yield from game.take_action(player, self.colors, self.actions, optional=True,
                                    prompt=self.text)
