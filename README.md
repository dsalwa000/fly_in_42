*This project has been created as part of the 42 curriculum by dsalwa.*

# Fly-in

## Description

Fly-in is a Python simulation that routes a fleet of drones through a network of
zones. A map file gives the number of drones `N`, a start hub, an end hub, the
zones between them (with coordinates, type and capacity) and the connections
between zones. All `N` drones start in the start hub. The goal is to move all of
them to the end hub in **as few turns as possible** without breaking any rule.

Zone types set the cost of **entering** a zone:

| Type | Cost to enter | Notes |
|---|---|---|
| `normal` | 1 turn | default |
| `priority` | 1 turn | preferred when routes tie |
| `restricted` | 2 turns | the drone spends one turn on the connection, then **must** land |
| `blocked` | never | no drone may enter it |

Capacities:

- `max_drones` (zone, default 1): how many drones may be in the zone at the end of a
  turn. The start and end hubs are unlimited. A zone emptied during a turn is
  already free in that same turn, so a single-file column moves forward one step per turn.
- `max_link_capacity` (connection, default 1): how many drones may **start**
  crossing the connection in the same turn. Both directions share this limit.

In each turn every drone may wait, move to a neighbouring zone, or keep flying
to a restricted zone. All moves in a turn happen at the same time. The
program prints one line per turn listing the moves made in that turn.

## Instructions

Requirements: Python **3.10 or newer** and `make`. The only runtime dependency is
`pygame-ce`, which is needed only for the optional window. `flake8`, `mypy` and `pytest` are
development tools.

```
make install                 # create ./venv with python3 (fails with a message if < 3.10) and install deps
make run                     # run the default map from Makefile
make run MAP=maps/hard/02_capacity_hell.txt
make visual                  # same with visual part
make visual MAP=...          # same with visual and an argument
make debug MAP=...           # run under pdb
make lint                    # flake8 + mypy with the subject's flags
make lint-strict             # flake8 + mypy --strict
make clean                   # remove __pycache__, .mypy_cache, .pytest_cache
make fclean                  # clean + remove the venv
```

Without `make`:

```
python3 main.py [-h] [--visual] [--verbose] map_file
```

| Option | Effect |
|---|---|
| `map_file` | path to the map file (required) |
| `--visual` | after printing the turns, open a pygame-ce window and play the planned flight |
| `--verbose` | also print the number of turns (`Turns:  N`) after the moves |
| `-h`, `--help` | show the help and exit |

Exit codes: `0` success, `1` invalid map / unreachable end hub / invalid plan,
`2` wrong command-line arguments (argparse), `130` interrupted with Ctrl+C.

Window controls (`--visual`): `L` toggles labels (zone names and link capacities),
hovering a zone with the mouse shows its details, `ESC` or closing the window quits.
The window can be resized.

## Algorithm

The program runs in this order: map file → `MapParser` → `DroneMap` → `Planner` → schedule → `Simulator`
(independent rule check) → terminal output / window.

### 1. Distances and reachability (Dijkstra)

`DistanceMap` runs Dijkstra **backwards from the end hub** over all non-blocked
zones. The cost of a move `u → v` is the entry cost of the destination `v`
(`ZoneType.cost`: 1, or 2 for restricted). Every zone gets a rank
`(turns to the end, −priority zones on the way)`.
This runs once and serves three purposes:

- if the start hub has no rank, the end is unreachable. The program then stops before
  planning with `Error: end hub '<end>' is unreachable from start hub '<start>'`.
  This case is not a parse error.
- zones that cannot reach the end hub are never explored.
- the rank is an exact single-drone distance, so it is an admissible A*
  heuristic for the search below.

### 2. Space-time planning, one drone at a time (Cooperative A*)

Drones are planned in order `D1, D2, …, DN`.
Each drone searches the **space-time graph**, whose states are `(zone, turn)`.
The graph is generated on the fly from `(zone, t)`:

- **wait**: `(zone, t+1)`, if the zone still has room at the end of turn `t+1`;
- **move** to a normal or priority neighbour `v`: `(v, t+1)`;
- **move** to a restricted neighbour `v`: `(v, t+2)`. The drone is on the
  connection during turn `t+1` and lands in `t+2`. The move is generated only if
  `v` has room at turn `t+2`, so the landing is guaranteed before take-off.

A `ReservationTable` checks every successor. It counts drones per `(zone, turn)`
and per `(connection, departure turn)`, and it does not track the start and end
hubs. Once a drone's path is found, it is reserved in the table and later drones
plan around it. The search itself only reads the table.

The search is A* ordered by `(turn + turns to end, priority zones so far + priority
zones to end)`. The first time the end hub is popped, the drone has its
**earliest possible arrival** given the reservations of the earlier drones.
Outdated heap entries are skipped (lazy deletion), because `heapq` cannot update
a priority.

**Priority zones.** Both Dijkstra and the space-time search compare
`(turns, −priority zones)`. Turns always win. Among routes
with the same number of turns, the one through more priority zones is preferred.

## Results

Each subject map was run with `python3 main.py <map>`, counting the output lines.
Optimum values are from the subject.

| Map | Drones | Optimum (subject) | Fly-in | Ratio |
|---|---|---|---|---|
| easy/01_linear_path | 2 | 4 | 4 | 1.00 |
| easy/02_simple_fork | 4 | 4 | 4 | 1.00 |
| easy/03_basic_capacity | 4 | 4 | 4 | 1.00 |
| medium/01_dead_end_trap | 5 | 8 | 8 | 1.00 |
| medium/02_circular_loop | 6 | 10 | 10 | 1.00 |
| medium/03_priority_puzzle | 5 | 6 | 6 | 1.00 |
| hard/01_maze_nightmare | 8 | 13 | 13 | 1.00 |
| hard/02_capacity_hell | 12 | 16 | 16 | 1.00 |
| hard/03_ultimate_challenge | 15 | 26 | 26 | 1.00 |
| challenger/01_the_impossible_dream (bonus) | 25 | 43 | 43 | 1.00 |

The subject requires at most 1.25 × the optimum.

## Visual representation

The terminal output is plain text in the format the subject requires. The
visual representation is a **pygame-ce window** (`--visual`). It opens after
the turns are printed and replays the plan the `Simulator` has already checked,
at 0.8 s per turn.

What the window shows:

- **Zones** as circles, filled with the map's `color`. Unknown color names (for
  example `color=rainbow`) fall back to grey instead of crashing. The start and end hubs are
  drawn larger.
- **Zone types** by outline: normal has a thin ring, priority a thick ring,
  restricted a double ring, and blocked a cross over the circle. Connections that
  lead to a blocked zone are dimmed.
- **Capacities**: `max_link_capacity` above 1 is written on the connection.
  Hovering a zone shows its name, type, `max_drones` (or "unlimited"), color and
  the number of drones currently in it.
- **Drones**: waiting drones are dots inside their zone. Above 9 drones, a numbered
  badge replaces the dots. Flying drones are badges moving along the connection,
  one badge per direction with the number of drones in it.
- **Restricted transit**: a drone heading to a restricted zone covers the first
  half of the connection in the first turn, stays visibly in the air, and covers the
  second half in the next turn.
- **Status**: the top left shows the number of drones and `start -> end`. The top
  right shows `Turn k / T`, `Delivered d / N` and a progress bar.

Without `pygame-ce` installed, the program prints
`Warning: pygame-ce is not installed, no window`. Without a display, it prints
`Warning: cannot open a window: ...`. In both cases the terminal output has
already been printed, and the exit code stays 0.

## Example

Input `maps/medium/02_circular_loop.txt`:

```
# Medium Level 2: Circular loop with restricted zones
nb_drones: 6

start_hub: start 0 0 [color=green]
hub: loop_a 1 0 [color=orange max_drones=2]
hub: loop_b 2 0 [color=orange max_drones=2]
hub: loop_c 2 1 [color=orange max_drones=2]
hub: loop_d 1 1 [color=orange max_drones=2]
hub: exit_point 3 0 [zone=restricted color=blue]
end_hub: goal 4 0 [color=red]

connection: start-loop_a [max_link_capacity=2]
connection: loop_a-loop_b [max_link_capacity=2]
connection: loop_b-loop_c [max_link_capacity=2]
connection: loop_c-loop_d [max_link_capacity=2]
connection: loop_d-loop_a [max_link_capacity=2]
connection: loop_b-exit_point
connection: exit_point-goal
```

Output of `python3 main.py maps/medium/02_circular_loop.txt` (10 turns):

```
D1-loop_a D2-loop_a
D1-loop_b D2-loop_b D3-loop_a D4-loop_a
D1-loop_b-exit_point D3-loop_b D5-loop_a
D1-exit_point D2-loop_b-exit_point D4-loop_b D6-loop_a
D1-goal D2-exit_point D3-loop_b-exit_point D5-loop_b
D2-goal D3-exit_point D4-loop_b-exit_point D6-loop_b
D3-goal D4-exit_point D5-loop_b-exit_point
D4-goal D5-exit_point D6-loop_b-exit_point
D5-goal D6-exit_point
D6-goal
```

`D1-loop_b-exit_point` means D1 is on the connection `loop_b → exit_point` in
that turn. `D1-exit_point` in the next turn is its landing. The restricted
zone (capacity 1) lets one drone through per turn, which gives 10 turns.

Parse error example. This map defines the same connection twice (line 7):

```
nb_drones: 2
start_hub: start 0 0
end_hub: goal 2 0
hub: mid 1 0
connection: start-mid
connection: mid-goal
connection: goal-mid
```

```
$ python3 main.py duplicate.txt
Error: Line 7: duplicate connection 'goal-mid' / 'mid-goal'
```

The message goes to stderr and the exit code is 1. Every parse error stops the
program with the line number and the cause.

## Design decisions

Choices where the subject is not explicit:

- **Connection name in the output**: `<from>-<to>`, in the direction of flight
  (`D1-loop_b-exit_point`), whatever order the map file uses.
- **Unknown metadata key**: parse error, e.g. `Error: Line 2: unknown metadata 'speed'.`
  Zones accept `zone`, `color` and `max_drones`. Connections accept only
  `max_link_capacity`.
- **Self-loop `a-a`**: parse error, `zone 'a' cannot be connected to itself`.
- **Blocked start or end hub**: parse error, `'start_hub' cannot be a blocked zone`.
- **`max_drones` on the start or end hub**: ignored (both are unlimited). It is not an error.
- An unreachable end hub is reported before planning and is not a parse error.
- Extra spaces are allowed, and `#` starts a comment anywhere on a line.

**Schedule contract.** The planner returns `list[dict[int, str]]`, one dict per
turn (turn 1 first), mapping drone id to the zone the drone starts flying to in
that turn. Waiting drones are absent. The `Simulator`, the terminal renderer and
the window all consume this structure, and none of them talks to the planner directly.

**Modules**

- `main.py`: entry point. Runs the pipeline and turns exceptions into messages and exit codes.
- `fly_in/model.py`: `ZoneType` (holds the entry costs), `Zone`, `Connection`, `DroneMap`.
- `fly_in/parser.py`: command-line arguments, `MapParser` and `MapParserError` (line number + cause).
- `fly_in/planner.py`: `DistanceMap` (Dijkstra), `ReservationTable`, `Planner` (space-time A*).
- `fly_in/simulator.py`: `Simulator`, which replays a schedule and enforces every rule.
- `fly_in/terminal.py`: `TerminalRenderer`, which builds the output lines.
- `fly_in/projection.py`: `MapProjection`, which maps coordinates to window pixels (scaled, y axis flipped).
- `fly_in/visualizer.py`: `PygameVisualizer`, the animated window.

No graph library is used. All graph code (Dijkstra, space-time A*) is written by hand,
with only `heapq` and `collections` from the standard library.

## Resources

- David Silver, "Cooperative Pathfinding", AIIDE 2005:
  https://cdn.aaai.org/ojs/18726/18726-52-22369-1-10-20210928.pdf
- R. Stern et al., "Multi-Agent Pathfinding: Definitions, Variants, and Benchmarks", 2019:
  https://arxiv.org/pdf/1906.08291
- Red Blob Games, "Introduction to the A* Algorithm":
  https://www.redblobgames.com/pathfinding/a-star/introduction.html
- Martin Skutella, "An Introduction to Network Flows Over Time":
  https://www3.math.tu-berlin.de/Vorlesungen/SS08/NetOpt/flows_over_time.pdf
- pygame-ce documentation: https://pyga.me/docs/
- mypy documentation: https://mypy.readthedocs.io/
- flake8 documentation: https://flake8.pycqa.org/

### Use of AI

I used an AI assistant (Claude, through Claude Code) as a reviewer and helper,
in the following areas:

- **Parser**: a map file can be malformed in many ways, so I asked the AI for a
  list of edge cases. Having a complete list from the start meant I did not
  have to discover each case by trial and error.
- **Visual representation**: this was my first project with pygame-ce. The AI
  helped me build a first version of the static map and then guided me through
  adding the animation, based on my own ideas.
- **Algorithm**: my first attempt was a greedy, DFS-based search. The AI helped
  me see why it was not efficient and explained two ideas I then used: a
  Dijkstra distance map from the end hub, and a space-time A* search that
  plans one drone at a time around the others' reservations. With those
  explanations I understood the methods and wrote my own implementation.
- **Review and testing**: the AI pointed out missing parts of the project. It
  also wrote all the tests (local only, not part of the submission); I did not
  write any of them myself, but I checked that each test really verifies what
  it is meant to verify. They were run after every change, which protected
  the project from regressions and showed that the program behaves as
  expected.
- **Small, targeted tasks** that I specified and reviewed, such as a first
  version of the `Makefile`, handling Ctrl+C in `main.py` and fixing flake8
  issues.
- **Documentation**: a first draft of this README, which I checked against the
  code and the program's real output. It also helped me rewrite comments and
  docstrings across the project.

Throughout the project, I used the AI mostly to challenge my ideas and to
discuss possible solutions. I reviewed all AI suggestions before using them,
and I can explain every part of the code.
