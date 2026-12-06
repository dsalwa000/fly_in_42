"""Entry point of Fly-in: parse a map file and report the result."""

import argparse
import sys

from fly_in.model import DroneMap
from fly_in.parser import MapParser, MapParserError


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


def show_preview(drone_map: DroneMap) -> None:
    """Open the pygame map preview; on failure only print a warning.

    Args:
        drone_map: The map to show.
    """
    try:
        from fly_in.visualizer import PygameVisualizer, VisualizerError
    except ImportError:
        print("Warning: pygame-ce is not installed, no window",
              file=sys.stderr)
        return
    try:
        PygameVisualizer(drone_map).run()
    except VisualizerError as err:
        print(f"Warning: {err}", file=sys.stderr)


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Read the command line arguments.

    On wrong arguments argparse prints a message itself and exits with code 2.

    Args:
        argv: Command line arguments without the program name.

    Returns:
        Parsed arguments: map_file (str) and visual (bool).
    """
    arg_parser = argparse.ArgumentParser(
        description="Route drones through a Fly-in map."
    )
    arg_parser.add_argument("map_file", help="path to the map file")
    arg_parser.add_argument("--visual", action="store_true",
                            help="show the map in a pygame window")
    return arg_parser.parse_args(argv)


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
        show_preview(drone_map)

    if not drone_map.is_reachable():
        print(f"Error: '{drone_map.end}' cannot be reached from "
              f"'{drone_map.start}'", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
