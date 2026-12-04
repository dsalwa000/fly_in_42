"""Entry point of Fly-in: parse a map file and report the result."""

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


def main(argv: list[str]) -> int:
    """Run the program.

    Args:
        argv: Command line arguments without the program name.

    Returns:
        Process exit code: 0 on success, 1 on any error.
    """
    if len(argv) != 1:
        print("Usage: python3 main.py <map_file>", file=sys.stderr)
        return 1

    try:
        drone_map = MapParser().parse_file(argv[0])
    except MapParserError as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1

    print_summary(drone_map)

    if not drone_map.is_reachable():
        print(f"Error: '{drone_map.end}' cannot be reached from "
              f"'{drone_map.start}'", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
