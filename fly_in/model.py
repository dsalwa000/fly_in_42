"""Data model for Fly-in project."""

from collections import deque
from dataclasses import dataclass
from enum import Enum


class ZoneType(Enum):
    """Type of zone and movement cost."""

    NORMAL = "normal"
    BLOCKED = "blocked"
    RESTRICTED = "restricted"
    PRIORITY = "priority"

    @property
    def cost(self) -> int | None:
        """Turns needed to enter a zone, None if it cannot be entered."""
        match self:
            case ZoneType.RESTRICTED:
                return 2
            case ZoneType.BLOCKED:
                return None
            case _:
                return 1

    @property
    def is_enterable(self) -> bool:
        """Whether a drone may ever enter a zone of this type."""
        return self is not ZoneType.BLOCKED


@dataclass(frozen=True)
class Zone:
    """One zone of the map.

    Attributes:
        name: Unique zone name.
        x: Horizontal coordinate.
        y: Vertical coordinate.
        zone_type: Movement rule.
        color: Optional display color - only single word.
        max_drones: How many drones can enter a zone.
    """

    name: str
    x: int
    y: int
    zone_type: ZoneType
    color: str | None = None
    max_drones: int = 1


@dataclass(frozen=True)
class Connection:
    """Two-way connections between two zones."""

    a: str
    b: str
    max_link_capacity: int = 1

    @property
    def key(self) -> frozenset[str]:
        """It allows both 'a-b' or 'b-a' combination."""
        return frozenset((self.a, self.b))

    def connection_names(self, source: str) -> str:
        """Name of the connection seen as e.g. 'a-b'.

        Args:
            source: The zone the drone is leaving; must be 'a' or 'b'.

        Returns:
            '<source>-<other end>'.
        """
        if source == self.a:
            return f"{self.a}-{self.b}"
        if source == self.b:
            return f"{self.b}-{self.a}"
        raise ValueError(f"'{source}' is not an end of {self.a}-{self.b}")


class DroneMap:
    """Parsed Fly-in map."""

    nb_drones: int
    start: str
    end: str
    zones: dict[str, Zone]
    _connections: dict[frozenset[str], Connection]
    _neighbours: dict[str, list[str]]

    def __init__(
        self,
        nb_drones: int,
        start: str,
        end: str,
        zones: dict[str, Zone],
        connections: list[Connection]
    ) -> None:
        """Store the map and index connections.

        Args:
            nb_drones: Number of drones waiting in the start zone.
            start: Name of the start zone.
            end: Name of the end zone.
            zones: All zones by name and type.
            connections: Every connection we have.
        """
        self.nb_drones = nb_drones
        self.start = start
        self.end = end
        self.zones = dict(zones)
        self._connections = {c.key: c for c in connections}
        self._neighbours = {name: [] for name in zones}
        for c in connections:
            self._neighbours[c.a].append(c.b)
            self._neighbours[c.b].append(c.a)

    def capacity(self, name: str) -> int | None:
        """Maximum number of drones in a zone, None when unlimited."""
        if name in (self.start, self.end):
            return None
        return self.zones[name].max_drones

    def enterable_neighbours(self, name: str) -> list[str]:
        """List of names of zones which can be enterable."""
        return [other for other in self._neighbours[name]
                if self.zones[other].zone_type.is_enterable]

    def connection(self, a: str, b: str) -> Connection:
        """The connection between two zones, in either order.

        Returns:
            A connection between two zones.

        Raises:
            KeyError: If the two zones are not connected.
        """
        return self._connections[frozenset((a, b))]

    @property
    def connections(self) -> dict[frozenset[str], Connection]:
        return self._connections

    # dev functions
    def is_reachable(self) -> bool:
        """Whether a drone can get from start to end (debug helper)."""
        seen = {self.start}
        queue = deque([self.start])
        while queue:
            current = queue.popleft()
            if current == self.end:
                return True
            for other in self.enterable_neighbours(current):
                if other not in seen:
                    seen.add(other)
                    queue.append(other)
        return False
