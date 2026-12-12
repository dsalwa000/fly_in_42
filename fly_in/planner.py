"""Route planning for Fly-in drones."""

import heapq
from collections import Counter

from fly_in import ZoneType
from fly_in.model import DroneMap


Rank = tuple[int, int]


class UnsolvableMapError(Exception):
    """Raised when no drone can ever reach the end hub."""


def cost(zone_type: ZoneType) -> int:
    """Compute the cost to enter the given zone.

    Args:
        zone_type: Type of the zone.

    Returns:
        2 if RESTRICTED or 1 otherwise.
    """
    if zone_type == ZoneType.RESTRICTED:
        return 2
    return 1


def entry_rank(zone_type: ZoneType) -> Rank:
    """Rank added by entering one zone of the given type.

    Args:
        zone_type: Type of the entered zone.

    Returns:
        (turns the move takes, -1 for a priority zone else 0).
    """
    priority = 1 if zone_type == ZoneType.PRIORITY else 0
    return cost(zone_type), -priority


class DistanceMap:
    """Fewest turns from every zone to the end hub.

    Among routes with the fewest turns, the one with the most priority
    zones wins, so each zone stores a Rank, not just a number of turns.

    Attributes:
        drone_map: The map the distances were computed for.
    """

    drone_map: DroneMap
    _distances: dict[str, Rank]

    def __init__(self, drone_map: DroneMap) -> None:
        """Compute the distance of every reachable zone to the end hub.

        Args:
            drone_map: A parsed map.
        """
        self.drone_map = drone_map
        self._distances = {}
        self._compute()

    def _compute(self) -> None:
        """Fill the distance map with a reverse Dijkstra from the end hub."""
        end = self.drone_map.end
        self._distances[end] = (0, 0)
        queue: list[tuple[Rank, str]] = [((0, 0), end)]

        while queue:
            rank, hub_name = heapq.heappop(queue)
            if rank > self._distances[hub_name]:
                continue
            hub = self.drone_map.zones[hub_name]
            step_turns, step_priority = entry_rank(hub.zone_type)
            new_rank: Rank = (rank[0] + step_turns, rank[1] + step_priority)
            neighbours = self.drone_map.enterable_neighbours(hub_name)
            for neighbour in neighbours:
                if (
                    neighbour not in self._distances or
                    new_rank < self._distances[neighbour]
                ):
                    self._distances[neighbour] = new_rank
                    heapq.heappush(queue, (new_rank, neighbour))

    def shortest_path(self) -> list[str]:
        """One shortest route for a single drone, ignoring other drones.

        Returns:
            Zone names along the path, start hub first, end hub last.

        Raises:
            UnsolvableMapError: If the end hub is unreachable from the start.
        """
        self._check_start_reachable()
        path: list[str] = []
        hub_name = self.drone_map.start
        while hub_name != self.drone_map.end:
            hub_name = min(
                self.drone_map.enterable_neighbours(hub_name),
                key=self._rank_through,
            )
            path.append(hub_name)
        return path

    def heuristic(self, zone: str) -> Rank:
        """Optimistic Rank from a zone to the end hub.

        Args:
            zone: Name of a reachable zone.

        Returns:
            (fewest turns to the end, minus priority zones to the end).
        """
        return self._distances[zone]

    def _rank_through(self, zone: str) -> Rank:
        """Rank of entering zone next and then flying the best route.

        Args:
            zone: Name of a reachable zone next to the current one.

        Returns:
            The entry rank of zone added to its rank to the end hub.
        """
        step_turns, step_priority = entry_rank(
            self.drone_map.zones[zone].zone_type
        )
        turns, minus_priority = self._distances[zone]
        return turns + step_turns, minus_priority + step_priority

    def is_reachable(self, zone: str) -> bool:
        """Whether a drone standing in zone can ever reach the end hub.

        Args:
            zone: Name of a zone on the map.

        Returns:
            True if a path to the end hub exists.
        """
        return zone in self._distances

    def _check_start_reachable(self) -> None:
        """Raise error if no drone can get from the start hub to the end hub.

        Raises:
            UnsolvableMapError: If the end hub is unreachable from the start.
        """
        if not self.is_reachable(self.drone_map.start):
            raise UnsolvableMapError(
                f"end hub '{self.drone_map.end}' is unreachable "
                f"from start hub '{self.drone_map.start}'"
            )


class ReservationTable:
    """How many drones use each zone and each connection in each turn."""

    _map: DroneMap
    _zones: Counter[tuple[str, int]]
    _links: Counter[tuple[frozenset[str], int]]
    _last_turn: int

    def __init__(self, drone_map: DroneMap) -> None:
        """Create an empty table, nothing is reserved yet.

        Args:
            drone_map: The drone map.
        """
        self._map = drone_map
        self._zones = Counter()
        self._links = Counter()
        self._last_turn = 0

    @property
    def last_turn(self) -> int:
        """The latest turn with any reservation, 0 if none."""
        return self._last_turn

    def zone_is_free(self, zone: str, turn: int) -> bool:
        """Whether one more drone fits in a zone at the end of a turn.

        Args:
            zone: Name of the zone.
            turn: The turn to check.

        Returns:
            True if the zone has room for one more drone. Always True for
            the start and end hubs.
        """
        capacity = self._map.capacity(zone)
        return capacity is None or self._zones[(zone, turn)] < capacity

    def link_is_free(self, a: str, b: str, turn: int) -> bool:
        """Whether one more drone can start to fly over a connection.

        Args:
            a: Name of one end of the connection.
            b: Name of the other end (order does not matter).
            turn: The turn in which the drone would start to fly.

        Returns:
            True if the connection has room for one more drone this turn.
        """
        connection = self._map.connection(a, b)
        used = self._links[(connection.key, turn)]
        return used < connection.max_link_capacity

    def reserve_zone(self, zone: str, turn: int) -> None:
        """Count one more drone in a zone at the end of a turn.

        Does nothing for the start and end hubs.

        Args:
            zone: Name of the zone.
            turn: The turn of the reservation.
        """
        if self._map.capacity(zone) is None:
            return
        self._zones[(zone, turn)] += 1
        self._last_turn = max(self._last_turn, turn)

    def reserve_link(self, a: str, b: str, turn: int) -> None:
        """Count one more drone starting to fly over a connection.

        Args:
            a: Name of one end of the connection.
            b: Name of the other end (order does not matter).
            turn: The turn in which the drone starts to fly.
        """
        connection = self._map.connection(a, b)
        self._links[(connection.key, turn)] += 1
        self._last_turn = max(self._last_turn, turn)
