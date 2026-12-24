# Mad Ladders: game engine

Pure Python 3.9+, no dependencies.

## Run

```
python -m unittest discover -s tests                     # tests
python -m madladders.sim -g 300 -a heuristic,heuristic,random   # batch self-play statistics
python -m madladders.play -p human,heuristic,heuristic   # play in the terminal
python -m madladders.play -p heuristic,random --watch    # watch AIs play, full log
```

## Layout

| File | Contents |
|---|---|
| `madladders/config.py` | `GameConfig`: **every tunable constant** (target score, limits, costs, supply, scoring table) |
| `madladders/scoring.py` | Scoring plays and the player-aid scoring table |
| `madladders/cards.py` | Colors and card types (`Y`, `YY`, `R`, `RR`, `B`, `P`) |
| `madladders/effects.py` | Building blocks for rung rewards and Active Player effects |
| `madladders/ladders.py` | Ladder definitions, ascend rules, climber positions |
| `madladders/boards.py` | The six standard ladders (from *Ladders Gameboards.docx*) |
| `madladders/game.py` | The rules engine |
| `madladders/agents.py` | Random, heuristic and human (console) players |
| `madladders/render.py` | ASCII board |
| `madladders/sim.py` | Simulation runner and statistics report |

## How the engine works

The engine pauses at every choice and exposes a `Decision` (player, kind, list of legal `Option`s).
Any agent (AI, console, future GUI) answers by returning one of the options:

```python
game = Game(3, seed=1)
d = game.start()
while d is not None:
    d = game.choose(agents[d.player].choose(game, d))
```

The Active Player is offered coin purchases at each of their decisions.

## Adding a ladder

Combine effects in `boards.py`, e.g.

```python
LadderDef("My Ladder", "B", [
    Rung(Coins(3)),
    Rung(GainCard("P"), ToOthers(MayAct(("ascend",), ("B",)))),
], multi_climber=False, ascend_rule=AscendRule())
```

then pass `ladders=[...]` to `Game`. Write a new `Effect` or `AscendRule` subclass for genuinely new mechanics.

## Interpretations not stated in the rules (all adjustable)

- Single Yellow cards in the Supply: 4 per player (ladders reward "+1 Yellow Card", but no count was given).
- A Supply stack that runs out gives nothing.
- Card returns may come from hand, deck, or cards gained this turn; a player keeps at least `min_deck_size` (1) card.
- Scoring plays aren't limited by the card play limit (`scoring_respects_play_limit`).
- When several climbers are forced down at once: other players in turn order first (Active Player last), then ladder order, highest rung first.
- A purchased extra card draw or play takes effect immediately and isn't capped at 9 or 7.
