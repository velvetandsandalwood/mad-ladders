"""ASCII rendering of the game state."""
from typing import List

from .cards import COLOR_NAMES, describe_cards
from .effects import NOTHING


def render_ladder(game, li: int) -> List[str]:
    lad = game.ladders[li]
    kind = "any number of climbers per player" if lad.multi else "one climber per player"
    lines = [f"{lad.name.upper()}  [{COLOR_NAMES[lad.color]}]  ({kind})"]
    if lad.defn.ascend_rule.text:
        lines.append(f"  Rule: {lad.defn.ascend_rule.text}")
    effect_prev = None
    for r in range(lad.height, 0, -1):
        rung = lad.rung(r)
        occ = "".join(sorted(game.players[c.owner].mark for c in lad.climbers if c.rung == r))
        line = f"  {r:>2} |{occ:<5}| {rung.reward}"
        if rung.active_effect is not NOTHING and rung.active_effect is not effect_prev:
            line = f"{line:<52}  Active: {rung.active_effect}"
        effect_prev = rung.active_effect
        lines.append(line)
    if lad.multi:
        base = "(endless supply)"
    else:
        base = "".join(sorted(game.players[c.owner].mark for c in lad.climbers if c.rung == 0))
    lines.append(f"  base|{base:<5}|")
    return lines


def render_players(game) -> List[str]:
    lines = []
    for idx in game.turn_order:
        p = game.players[idx]
        star = "*" if game.turn is not None and idx == game.active_idx else " "
        lines.append(f"{star}{p.mark} {p.name:<10} score {p.score:>2}  coins {p.coins:>3}  "
                     f"draw {p.draw_limit} play {p.play_limit}  cards {p.num_cards():>2}: "
                     f"{describe_cards(p.all_cards())}")
    return lines


def render_board(game) -> str:
    out = [f"=== Round {game.round}  (target {game.config.target_score} points) ==="]
    out += render_players(game)
    out.append("Supply: " + ", ".join(f"{c} {k}" for c, k in game.supply.items()))
    for li in range(len(game.ladders)):
        out.append("")
        out += render_ladder(game, li)
    return "\n".join(out)


def render_hand(game, player: int) -> str:
    p = game.players[player]
    text = f"Hand: {describe_cards(p.hand)}"
    if p.revealed:
        text += f" | Played: {describe_cards(p.revealed)}"
    if game.turn is not None and game.turn.symbols and player == game.active_idx:
        text += " | Symbols left: " + "".join(game.turn.symbols)
    return text + f" | Coins: {p.coins}"
