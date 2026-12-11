"""Route planning for Fly-in drones."""

import heapq

from fly_in import ZoneType
from fly_in.model import DroneMap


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


class DistanceMap:
    """Fewest turns from every zone to the end hub.

    Attributes:
        drone_map: The map the distances were computed for.
    """

    drone_map: DroneMap
    _distances: dict[str, int]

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
        self._distances[end] = 0
        queue: list[tuple[int, str]] = [(0, end)]

        while queue:
            distance, hub_name = heapq.heappop(queue)
            if distance > self._distances[hub_name]:
                continue
            hub = self.drone_map.zones[hub_name]
            new_distance = distance + cost(hub.zone_type)
            neighbours = self.drone_map.enterable_neighbours(hub_name)
            for neighbour in neighbours:
                if (
                    neighbour not in self._distances or
                    new_distance < self._distances[neighbour]
                ):
                    self._distances[neighbour] = new_distance
                    heapq.heappush(queue, (new_distance, neighbour))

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
            neighbours = self.drone_map.enterable_neighbours(hub_name)
            queue: list[tuple[int, str]] = []
            for neighbour in neighbours:
                zone = self.drone_map.zones[neighbour]
                distance = self._distances[neighbour] + cost(zone.zone_type)
                heapq.heappush(queue, (distance, neighbour))
            _, hub_name = heapq.heappop(queue)
            path.append(hub_name)
        return path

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
