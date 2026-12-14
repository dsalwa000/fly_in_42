"""Entry point of Fly-in: parse a map, plan the flight, check it."""

import sys

from fly_in.model import DroneMap
from fly_in.parser import parse_args, MapParser, MapParserError
from fly_in.planner import Planner, UnsolvableMapError
from fly_in.simulator import SimulationError, Simulator
from fly_in.terminal import TerminalRenderer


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

    try:
        turns = Planner(drone_map).plan()
    except UnsolvableMapError as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1

    try:
        Simulator(drone_map).verify_steps(turns)
    except SimulationError as err:
        print(f"Error: the planned flight is invalid: {err}", file=sys.stderr)
        return 1

    for line in TerminalRenderer(drone_map).lines(turns):
        print(line)
    if args.verbose:
        print(f"Turns:  {len(turns)}")

    if args.visual:
        show_preview(drone_map, turns)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        sys.exit(130)
