"""Replay a plan turn by turn and enforce every simulation rule."""

from collections import Counter
from collections.abc import Iterable

from fly_in.model import DroneMap, ZoneType


class SimulationError(Exception):
    """A plan breaks a simulation rule."""

    turn: int

    def __init__(self, turn_id: int, message: str) -> None:
        """Build the error.

        Args:
            turn_id: Number of the turn that failed, counted from 1.
            message: Description of the broken rule.
        """
        self.turn = turn_id
        super().__init__(f"Turn {turn_id}: {message}")


class Simulator:
    """Checks a plan against the rules of the subject.

    Attributes:
        _positions: Drone id -> current zone.
        _in_flight: Drone id -> restricted zone, the drone in a half way.
    """

    _map: DroneMap
    _turn: int
    _positions: dict[int, str]
    _in_flight: dict[int, str]

    def __init__(self, drone_map: DroneMap) -> None:
        """Put every drone in the start zone.

        Args:
            drone_map: The map the plan is checked against.
        """
        self._map = drone_map
        self._turn = 0
        self._positions = {
            drone: drone_map.start
            for drone in range(1, drone_map.nb_drones + 1)
        }
        self._in_flight = {}

    @property
    def turn(self) -> int:
        """Number of turns played so far."""
        return self._turn

    @property
    def all_delivered(self) -> bool:
        """Whether every drone is in the end zone."""
        return not self._in_flight and all(
            zone == self._map.end for zone in self._positions.values()
        )

    def verify_steps(self, turns: Iterable[dict[int, str]]) -> None:
        """Check a whole plan, including that it delivers every drone.

        Args:
            turns: One dict per turn: drone id -> target zone.

        Raises:
            SimulationError: On the first broken rule, or if drones are
                still on the way when the plan ends.
        """
        for moves in turns:
            self.step(moves)
        if not self.all_delivered:
            on_the_way = len(self._in_flight) + sum(
                zone != self._map.end for zone in self._positions.values()
            )
            raise SimulationError(
                self._turn,
                f"the plan ends but {on_the_way} drone(s) are not delivered",
            )

    def step(self, moves: dict[int, str]) -> None:
        """Check one turn and apply it. If a rule is broken, nothing changes.

        Args:
            moves: Drone id -> zone the drone starts flying to.

        Raises:
            SimulationError: On the first failed check, in this order:
                1. a drone in the air gets an order (it must land),
                2. a drone does not exist,
                3. a drone is already delivered,
                4. the target is not an enterable neighbor,
                5. nothing happens in this turn,
                6. too many drones on one connection (max_link_capacity),
                7. too many drones in a zone after the turn (max_drones).
        """
        turn_number = self._turn + 1

        # Data filled after the whole turn
        positions = dict(self._positions)
        in_flight: dict[int, str] = {}
        arrivals: set[str] = set()

        # In-flight drones arrives
        for drone_id, target_hub in self._in_flight.items():
            positions[drone_id] = target_hub
            arrivals.add(target_hub)

        links: Counter[frozenset[str]] = Counter()
        for drone_id, target_hub in moves.items():
            source_hub = self._check_move(drone_id, target_hub, turn_number)
            links[frozenset((source_hub, target_hub))] += 1
            del positions[drone_id]
            if self._map.zones[target_hub].zone_type is ZoneType.RESTRICTED:
                in_flight[drone_id] = target_hub
            else:
                positions[drone_id] = target_hub
                arrivals.add(target_hub)

        if not moves and not self._in_flight:
            raise SimulationError(turn_number, "no drone moves in this turn")
        self._check_links(links, turn_number)
        self._check_zones(positions, arrivals, turn_number)

        self._turn = turn_number
        self._positions = positions
        self._in_flight = in_flight

    def _check_move(
        self,
        drone_id: int,
        target_hub: str,
        turn_number: int
    ) -> str:
        """Check one drone's order on its own.

        Returns:
            The zone the drone leaves.

        Raises:
            SimulationError: If this drone cannot fly to target now.
        """
        if drone_id in self._in_flight:
            raise SimulationError(
                turn_number,
                f"drone {drone_id} is in the air and must land this turn"
            )
        if drone_id not in self._positions:
            raise SimulationError(turn_number, f"there is no drone {drone_id}")
        source_hub = self._positions[drone_id]
        if source_hub == self._map.end:
            raise SimulationError(
                turn_number,
                f"drone {drone_id} is already delivered"
            )
        if target_hub not in self._map.enterable_neighbours(source_hub):
            raise SimulationError(
                turn_number,
                f"drone {drone_id} cannot fly from '{source_hub}' "
                f"to '{target_hub}'"
            )
        return source_hub

    def _check_links(
        self,
        links: Counter[frozenset[str]],
        turn_number: int
    ) -> None:
        """Check max_link_capacity of every connection used this turn.

        Raises:
            SimulationError: If a connection is over its capacity.
        """
        for link, drone_count in links.items():
            connection = self._map.connections[link]
            if drone_count > connection.max_link_capacity:
                raise SimulationError(
                    turn_number,
                    f"too many drones on {connection.a}-{connection.b}: "
                    f"{drone_count} want to fly this turn, but only "
                    f"{connection.max_link_capacity} can fly at once",
                )

    def _check_zones(
        self,
        positions: dict[int, str],
        arrivals: set[str],
        turn_number: int,
    ) -> None:
        """Check max_drones of every zone a drone arrives in this turn.

        Raises:
            SimulationError: If a zone holds too many drones.
        """
        occupancy = Counter(positions.values())
        for zone in arrivals:
            capacity = self._map.capacity(zone)
            if capacity is not None and occupancy[zone] > capacity:
                raise SimulationError(
                    turn_number,
                    f"zone '{zone}' would be overloaded: "
                    f"{occupancy[zone]} drones after this turn, "
                    f"but it holds only {capacity}",
                )
