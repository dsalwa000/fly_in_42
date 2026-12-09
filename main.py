"""Entry point of Fly-in: parse a map file and report the result."""

import sys
from pathlib import Path

from fly_in.model import DroneMap
from fly_in.parser import parse_args, MapParser, MapParserError
from fly_in.simulator import SimulationError, Simulator

DEMOS: dict[str, list[dict[int, str]]] = {
    "02_circular_loop": [
        {1: "loop_a"},
        {1: "loop_b", 2: "loop_a"},
        {1: "exit_point", 2: "loop_b", 3: "loop_a"},
        {2: "exit_point", 3: "loop_b", 4: "loop_a"},
        {1: "goal", 3: "exit_point", 4: "loop_b", 5: "loop_a"},
        {2: "goal", 4: "exit_point", 5: "loop_b", 6: "loop_a"},
        {3: "goal", 5: "exit_point", 6: "loop_b"},
        {4: "goal", 6: "exit_point"},
        {5: "goal"},
        {6: "goal"},
    ],
}


def print_summary(drone_map: DroneMap) -> None:
    """Print a short description of a parsed map.

    Args:
        drone_map: The map returned by the parser.
    """
    print(f"Drones: {drone_map.nb_drones}")
    print(f"Start:  {drone_map.start}")
    print(f"End:    {drone_map.end}")
    reachable = "yes" if drone_map.is_reachable() else "no"
    print(f"Reachable: {reachable}")
    print(f"Zones:  {len(drone_map.zones)}")
    for zone in drone_map.zones.values():
        neighbours = ", ".join(drone_map.enterable_neighbours(zone.name))
        print(f"  {zone.name} ({zone.x}, {zone.y}) "
              f"type={zone.zone_type.value} max_drones={zone.max_drones} "
              f"-> [{neighbours}]")


def check_demo(drone_map: DroneMap, map_file: str) -> list[dict[int, str]]:
    """Find the demo for this map and check it with the Simulator.

    Args:
        drone_map: The map the demo is played on.
        map_file: Path of the map file; its name selects the demo.

    Returns:
        The demo turns if they are valid on this map, otherwise an empty
        list (and a warning is printed).
    """
    name = Path(map_file).stem
    steps = DEMOS.get(name)
    if steps is None:
        print(
            f"Info: no demo for '{name}', showing the map only "
            f"(demos: {', '.join(DEMOS)})",
            file=sys.stderr
        )
        return []
    try:
        Simulator(drone_map).verify_steps(steps)
    except SimulationError as err:
        print(f"Warning: demo '{name}' is invalid: {err}", file=sys.stderr)
        return []
    return steps


def show_preview(drone_map: DroneMap, turns: list[dict[int, str]]) -> None:
    """Open the pygame map preview; on failure only print a warning.

    Args:
        drone_map: The map to show.
        turns: Turns already checked by the Simulator, animated in order.
    """
    try:
        from fly_in.visualizer import PygameVisualizer, VisualizerError
    except ImportError:
        print("Warning: pygame-ce is not installed, no window",
              file=sys.stderr)
        return
    visualizer = PygameVisualizer(drone_map)
    for turn in turns:
        visualizer.queue_turn(turn)
    try:
        visualizer.run()
    except VisualizerError as err:
        print(f"Warning: {err}", file=sys.stderr)


def main(argv: list[str]) -> int:
    """Run the program.

    Args:
        argv: Command line arguments without the program name.

    Returns:
        Process exit code: 0 on success, 1 on any error
        (2 for wrong arguments, set by argparse).
    """
    args = parse_args(argv)

    try:
        drone_map = MapParser().parse_file(args.map_file)
    except MapParserError as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1

    print_summary(drone_map)
    if args.visual:
        show_preview(drone_map, check_demo(drone_map, args.map_file))

    if not drone_map.is_reachable():
        print(f"Error: '{drone_map.end}' cannot be reached from "
              f"'{drone_map.start}'", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
