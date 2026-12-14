"""Route planning for Fly-in drones."""

import heapq
from collections import Counter
from collections.abc import Iterator
from itertools import pairwise
from typing import TypeAlias

from fly_in.model import DroneMap, ZoneType


Rank: TypeAlias = tuple[int, int]
"""(turns_to_the_end, -priorities_along_the_way); smaller is better."""

Cost: TypeAlias = tuple[int, int]
"""(turns_passed, -priorities_visited); smaller is better."""

State: TypeAlias = tuple[str, int]
"""(hub_name, turn): the drone is in this hub at the end of this turn."""


class UnsolvableMapError(Exception):
    """Raised when no drone can ever reach the end hub."""


def entry_rank(zone_type: ZoneType) -> Rank:
    """Rank added by entering one zone of the given type.

    Args:
        zone_type: Type of the entered zone.

    Returns:
        (turns the move takes, -1 for a priority zone else 0).

    Raises:
        ValueError: If the zone type can never be entered (blocked).
    """
    turns = zone_type.cost
    if turns is None:
        raise ValueError(f"a '{zone_type.value}' zone cannot be entered")
    priority = 1 if zone_type == ZoneType.PRIORITY else 0
    return turns, -priority


class DistanceMap:
    """Fewest turns from every zone to the end hub.

    Attributes:
        drone_map: The map the distances were computed for.
    """

    drone_map: DroneMap
    _distances: dict[str, Rank]

    def __init__(self, drone_map: DroneMap) -> None:
        """Compute the distance of every reachable zone to the end hub.

        Args:
            drone_map: A parsed map.

        Raises:
            UnsolvableMapError: If the end hub is unreachable from the start.
        """
        self.drone_map = drone_map
        self._distances = {}
        self._compute()
        self._check_start_reachable()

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

    def rank_to_end(self, zone: str) -> Rank:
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

    def __init__(self, drone_map: DroneMap) -> None:
        """Create an empty table, nothing is reserved yet.

        Args:
            drone_map: The drone map.
        """
        self._map = drone_map
        self._zones = Counter()
        self._links = Counter()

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

    def reserve_link(self, a: str, b: str, turn: int) -> None:
        """Count one more drone starting to fly over a connection.

        Args:
            a: Name of one end of the connection.
            b: Name of the other end (order does not matter).
            turn: The turn in which the drone starts to fly.
        """
        connection = self._map.connection(a, b)
        self._links[(connection.key, turn)] += 1


class Planner:
    """Drones here are planned one by one."""

    _map: DroneMap
    _distances: DistanceMap
    _table: ReservationTable

    def __init__(self, drone_map: DroneMap) -> None:
        """Prepare distances and an empty reservation table.

        Args:
            drone_map: A parsed map.

        Raises:
            UnsolvableMapError: If the end hub is unreachable from the start.
        """
        self._map = drone_map
        self._distances = DistanceMap(drone_map)
        self._table = ReservationTable(drone_map)

    def plan(self) -> list[dict[int, str]]:
        """Plan every drone.

        Returns:
            One dict per turn (turn 1 first): drone id -> zone the drone
            starts flying to. The format of Simulator.verify_steps.

        Raises:
            UnsolvableMapError: If the end hub is unreachable from the start.
        """
        turns: dict[int, dict[int, str]] = {}
        last_turn = 0
        for drone_id in range(1, self._map.nb_drones + 1):
            path = self._search()
            self._reserve(path)
            for departure_turn, zone in self._moves(path):
                turns.setdefault(departure_turn, {})[drone_id] = zone
            # Arrival, not the last departure: a restricted move lands later.
            last_turn = max(last_turn, path[-1][1])

        # A turn where every drone is waiting or in the air gives {}.
        return [turns.get(turn, {}) for turn in range(1, last_turn + 1)]

    def _search(self) -> list[State]:
        """Space-time from (start, 0) to the end hub.

        Only reads the reservation table, never writes to it.

        Returns:
            The states of the best path, (start, 0) first, (end, t) last.
        """
        start = self._map.start

        queue: list[tuple[Rank, Cost, str, int]] = [
            (self._distances.rank_to_end(start), (0, 0), start, 0)
        ]
        best: dict[State, Cost] = {(start, 0): (0, 0)}
        # child -> parent: the state we came from to reach the key state
        parent: dict[State, State] = {}

        while queue:
            _, current_cost, hub_name, turn = heapq.heappop(queue)
            state: State = (hub_name, turn)
            if current_cost > best[state]:
                continue
            if hub_name == self._map.end:
                return self._rebuild_path(parent, state)

            for next_state, is_priority in self._successors(state):
                next_zone, next_turn = next_state
                turns_to_end, priority_to_end = (
                    self._distances.rank_to_end(next_zone)
                )
                next_cost: Cost = (next_turn, current_cost[1] + is_priority)
                if next_state in best and next_cost >= best[next_state]:
                    continue
                best[next_state] = next_cost
                parent[next_state] = state
                new_rank: Rank = (
                    next_turn + turns_to_end, next_cost[1] + priority_to_end
                )
                heapq.heappush(
                    queue, (new_rank, next_cost, next_zone, next_turn)
                )

        raise UnsolvableMapError(
            f"no route to '{self._map.end}' found"
        )

    @staticmethod
    def _rebuild_path(
        parent: dict[State, State],
        last: State
    ) -> list[State]:
        """Walk back from the last state to (start, 0) through parent.

        Args:
            parent: For every reached state, the state it was reached from.
            last: The final state of the path, (end, t).

        Returns:
            The correct path for a drone.
        """
        path = [last]
        while path[-1] in parent:
            path.append(parent[path[-1]])
        path.reverse()
        return path

    def _successors(self, state: State) -> Iterator[tuple[State, int]]:
        """States reachable in one step that the table allows.

        Args:
            state: The current (zone, turn).

        Yields:
            (next state, -1 if it enters a priority zone else 0), the
            same sign as the second number of a Rank.
        """
        zone, turn = state
        if self._table.zone_is_free(zone, turn + 1):
            yield (zone, turn + 1), 0

        for neighbour in self._map.enterable_neighbours(zone):
            if not self._distances.is_reachable(neighbour):
                continue
            step_turns, step_priority = entry_rank(
                self._map.zones[neighbour].zone_type
            )
            landing = turn + step_turns
            if (
                self._table.link_is_free(zone, neighbour, turn + 1)
                and self._table.zone_is_free(neighbour, landing)
            ):
                yield (neighbour, landing), step_priority

    def _reserve(self, path: list[State]) -> None:
        """Book a path in the reservation table.

        Args:
            path: States from _search.
        """
        for (zone, turn), (next_zone, next_turn) in pairwise(path):
            if next_zone != zone:
                self._table.reserve_link(zone, next_zone, turn + 1)
            self._table.reserve_zone(next_zone, next_turn)

    @staticmethod
    def _moves(path: list[State]) -> list[tuple[int, str]]:
        """The moves of a path, waits are not moves.

        Args:
            path: States from _search.

        Returns:
            (departure turn, target zone) for every pair of neighboring
            states with different zones.
        """
        return [
            (turn + 1, next_zone)
            for (zone, turn), (next_zone, _) in pairwise(path)
            if next_zone != zone
        ]
