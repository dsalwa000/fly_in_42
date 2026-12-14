"""Parser turning a Fly-in map file into a DroneMap."""

import re
import argparse
from collections.abc import Iterable

from fly_in.model import Connection, DroneMap, Zone, ZoneType


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Read the command line arguments.

    On wrong arguments argparse prints a message itself and exits with code 2.

    Args:
        argv: Command line arguments without the program name.

    Returns:
        Parsed arguments: map_file (str), visual (bool) and
            verbose (bool).
    """
    arg_parser = argparse.ArgumentParser(
        description="Route drones through a Fly-in map."
    )
    arg_parser.add_argument("map_file", help="path to the map file")
    arg_parser.add_argument("--visual", action="store_true",
                            help="show the map in a pygame window and play "
                                 "the planned flight")
    arg_parser.add_argument("--verbose", action="store_true",
                            help="also print the number of turns")
    return arg_parser.parse_args(argv)


class MapParserError(Exception):
    """Invalid parsing."""

    def __init__(self, line_no: int | None, message: str) -> None:
        """Build the error.

        Args:
            line_no: Line number of the error, or None if the problem
                concerns the whole file.
            message: description of the error.
        """
        prefix = f"Line {line_no}: " if line_no is not None else ""
        super().__init__(prefix + message)


class MapParser:
    """Reads a Fly-in map and builds a DroneMap.

    The parser stops at the first error and raises MapParserError.
    One instance can parse several maps, every parse starts from a clean
    state.
    """

    _nb_drones: int | None
    _start: str | None
    _end: str | None
    _zones: dict[str, Zone]
    _connections: list[Connection]
    _connection_keys: set[frozenset[str]]

    def __init__(self) -> None:
        """Create a parser with an empty state."""
        self._reset()

    def _reset(self) -> None:
        """Reset the parser."""
        self._nb_drones = None
        self._start = None
        self._end = None
        self._zones = {}
        self._connections = []
        self._connection_keys = set()

    def parse_file(self, path: str) -> DroneMap:
        """Parse the map stored in a text file.

        Args:
            path: Path to the map file.

        Returns:
            The parsed map.

        Raises:
            MapParserError: If the file cannot be opened or read (OSError),
                is not valid UTF-8 (UnicodeDecodeError), or its content
                is not a valid map.
        """
        try:
            with open(path, encoding="utf-8") as file:
                return self.parse_lines(file)
        except (OSError, UnicodeDecodeError) as err:
            raise MapParserError(
                None,
                f"Cannot parse map file from '{path}': {err}"
            )

    def parse_lines(self, lines: Iterable[str]) -> DroneMap:
        """Parse a map given as lines of text.

        Args:
            lines: Lines of the map, e.g. an open file or str.splitlines().

        Returns:
            The parsed map.

        Raises:
            MapParserError: If the map is invalid.
        """
        self._reset()
        for line_no, raw_line in enumerate(lines, start=1):
            line = raw_line.split("#", 1)[0].strip()
            if line:
                self._parse_line(line_no, line)
        return self._build()

    def _parse_line(self, line_no: int, line: str) -> None:
        """Dispatch one non-empty line to the handler for its key."""
        key, colon, rest = line.partition(":")
        key = key.strip()
        if not colon:
            raise MapParserError(
                line_no, f"Expected '<key>: <value>': {line}"
            )
        if self._nb_drones is None and key != "nb_drones":
            raise MapParserError(
                line_no, "The first line must be 'nb_drones: <count>'"
            )
        match key:
            case "nb_drones":
                self._parse_nb_drones(line_no, rest.strip())
            case "start_hub" | "end_hub" | "hub":
                self._parse_zone(line_no, key, rest)
            case "connection":
                self._parse_connection(line_no, rest)
            case _:
                raise MapParserError(line_no, f"Unknown line type '{key}'")

    def _parse_nb_drones(self, line_no: int, text: str) -> None:
        """Handle the first line."""
        if self._nb_drones is not None:
            raise MapParserError(line_no, "'nb_drones' is defined twice")
        self._nb_drones = self._parse_positive_int(line_no, text, "nb_drones")

    def _parse_zone(self, line_no: int, kind: str, rest: str) -> None:
        """Handle 'start_hub:', 'end_hub:' and 'hub:' lines.

        Args:
            line_no: Current line number.
            kind: 'start_hub', 'end_hub' or 'hub'.
            rest: Text after the colon: '<name> <x> <y> [metadata]'.
        """
        zone_keys = ("zone", "color", "max_drones",)
        arguments, metadata = MapParser._split_metadata(
            line_no, rest, zone_keys
        )
        fields = arguments.split()
        if len(fields) != 3:
            raise MapParserError(
                line_no,
                f"expected '{kind}: <name> <x> <y> [metadata]' "
                "(metadata is optional)",
            )
        name, x_text, y_text = fields
        if "-" in name:
            raise MapParserError(
                line_no, f"zone name '{name}' must not contain '-'"
            )
        if name in self._zones:
            raise MapParserError(line_no, f"zone '{name}' defined twice")

        zone_type = self._parse_zone_type(
            line_no, metadata.get("zone", "normal")
        )
        if kind != "hub" and not zone_type.is_enterable:
            raise MapParserError(
                line_no, f"'{kind}' cannot be a blocked zone"
            )

        max_drones = 1
        if kind == "hub" and "max_drones" in metadata:
            max_drones = self._parse_positive_int(
                line_no, metadata["max_drones"], "max_drones"
            )
        zone = Zone(
            name=name,
            x=self._parse_int(line_no, x_text, "x coordinate"),
            y=self._parse_int(line_no, y_text, "y coordinate"),
            zone_type=zone_type,
            color=metadata.get("color"),
            max_drones=max_drones,
        )

        if kind == "start_hub":
            if self._start is not None:
                raise MapParserError(line_no, "'start_hub' defined twice")
            self._start = name
        elif kind == "end_hub":
            if self._end is not None:
                raise MapParserError(line_no, "'end_hub' defined twice")
            self._end = name
        self._zones[name] = zone

    def _parse_connection(self, line_no: int, rest: str) -> None:
        """Handle 'connection: <a>-<b> [metadata]'."""
        connection_keys = ("max_link_capacity",)

        arguments, metadata = MapParser._split_metadata(
            line_no,
            rest,
            connection_keys
        )
        fields = arguments.split()
        names = fields[0].split("-") if len(fields) == 1 else []
        if len(names) != 2 or not all(names):
            raise MapParserError(
                line_no, "expected 'connection: <zone>-<zone> [metadata]'")
        a, b = names
        for name in (a, b):
            if name not in self._zones:
                raise MapParserError(
                    line_no,
                    f"unknown zone '{name}' "
                    "(zone must be defined before connection)."
                )
        if a == b:
            raise MapParserError(
                line_no, f"zone '{a}' cannot be connected to itself")

        capacity = 1
        if "max_link_capacity" in metadata:
            capacity = self._parse_positive_int(
                line_no, metadata["max_link_capacity"], "max_link_capacity"
            )
        connection = Connection(a, b, capacity)

        if connection.key in self._connection_keys:
            raise MapParserError(
                line_no,
                f"duplicate connection '{a}-{b}' / '{b}-{a}'"
            )
        self._connection_keys.add(connection.key)
        self._connections.append(connection)

    def _build(self) -> DroneMap:
        """Creating a DroneMap object."""
        if self._nb_drones is None:
            raise MapParserError(None, "missing 'nb_drones' line")
        if self._start is None:
            raise MapParserError(None, "missing 'start_hub' line")
        if self._end is None:
            raise MapParserError(None, "missing 'end_hub' line")
        return DroneMap(
            self._nb_drones,
            self._start,
            self._end,
            self._zones,
            self._connections
        )

    @staticmethod
    def _parse_int(line_no: int, text: str, error_arg: str) -> int:
        """Convert text to an int, raising an error if it is not one."""
        int_pattern = re.compile(r"-?[0-9]+")
        if not int_pattern.fullmatch(text):
            raise MapParserError(
                line_no, f"{error_arg} must be an integer, got '{text}'"
            )
        return int(text)

    @staticmethod
    def _parse_positive_int(line_no: int, text: str, error_arg: str) -> int:
        """Convert text to an int, raising an error unless it is > 0."""
        value = MapParser._parse_int(line_no, text, error_arg)
        if value <= 0:
            raise MapParserError(
                line_no,
                f"{error_arg} must be a positive integer, got '{text}'",
            )
        return value

    @staticmethod
    def _split_metadata(
            line_no: int,
            rest: str,
            allowed_keys: tuple[str, ...]
    ) -> tuple[str, dict[str, str]]:
        """Separate the optional '[key=value ...]' block from a line.

        Args:
            line_no: Current line number.
            rest: Text after the colon.
            allowed_keys: The list of metadata allowed keys.

        Returns:
            The text before '[' and the metadata as a dict.
        """
        arguments, bracket, inside = rest.partition("[")
        if not bracket:
            if "]" in rest:
                raise MapParserError(line_no, "']' without matching '['")
            return rest, {}
        if not inside.endswith("]"):
            raise MapParserError(
                line_no, "metadata must end with ']' at the end of the line"
            )
        inside = inside[:-1]
        if "[" in inside or "]" in inside:
            raise MapParserError(line_no, "only one [...] block is allowed")

        metadata: dict[str, str] = {}
        for item in inside.split():
            key, equals, value = item.partition("=")
            if not equals or not key or not value:
                raise MapParserError(
                    line_no, f"invalid metadata '{item}', expected key=value"
                )
            if key not in allowed_keys:
                raise MapParserError(
                    line_no, f"unknown metadata '{key}'."
                )
            if key in metadata:
                raise MapParserError(
                    line_no, f"metadata '{key}' given twice"
                )
            metadata[key] = value
        return arguments, metadata

    @staticmethod
    def _parse_zone_type(line_no: int, text: str) -> ZoneType:
        """Convert the 'zone=' metadata value to a ZoneType."""
        try:
            return ZoneType(text)
        except ValueError:
            allowed = ", ".join(zone_type.value for zone_type in ZoneType)
            raise MapParserError(
                line_no, f"unknown zone type '{text}' (allowed: {allowed})"
            ) from None
