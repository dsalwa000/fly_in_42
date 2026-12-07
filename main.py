"""Entry point of Fly-in: parse a map file and report the result."""

import sys

from fly_in.model import DroneMap
from fly_in.parser import parse_args, MapParser, MapParserError
from fly_in.simulator import SimulationError, Simulator

DEMO_STEPS: list[dict[int, str]] = [
    {1: "junction", 2: "junction"},
    {1: "path_a", 2: "path_b", 3: "junction", 4: "junction"},
    {1: "goal", 2: "goal", 3: "path_a", 4: "path_b"},
    {3: "goal", 4: "goal"},
]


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


def check_demo(drone_map: DroneMap) -> list[dict[int, str]]:
    """Check DEMO_STEPS with the Simulator.

    Args:
        drone_map: The map the demo is played on.

    Returns:
        DEMO_STEPS if they are valid on this map, otherwise an empty list
        (and a warning is printed).
    """
    try:
        Simulator(drone_map).verify_steps(DEMO_STEPS)
    except SimulationError as err:
        print(
            f"Warning: demo is written for easy/02_simple_fork: {err}",
            file=sys.stderr
        )
        return []
    return DEMO_STEPS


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
    turns = check_demo(drone_map) if args.demo else []
    if args.visual or args.demo:
        show_preview(drone_map, turns)

    if not drone_map.is_reachable():
        print(f"Error: '{drone_map.end}' cannot be reached from "
              f"'{drone_map.start}'", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
