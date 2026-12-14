"""Turn a checked plan into the output lines required by the subject."""

from collections.abc import Iterable

from fly_in.model import DroneMap, ZoneType


class TerminalRenderer:
    """Build one output line per turn, e.g. 'D1-hub D2-start-slow'.

    Attributes:
        _positions: Drone id -> zone where the drone stands now.
        _in_flight: Drone id -> restricted zone the drone lands in
            next turn.
    """

    _map: DroneMap
    _positions: dict[int, str]
    _in_flight: dict[int, str]

    def __init__(self, drone_map: DroneMap) -> None:
        """Put every drone in the start zone.

        Args:
            drone_map: The map the plan was made for.
        """
        self._map = drone_map
        self._positions = {
            drone: drone_map.start
            for drone in range(1, drone_map.nb_drones + 1)
        }
        self._in_flight = {}

    def lines(self, turns: Iterable[dict[int, str]]) -> list[str]:
        """Render a whole plan.

        Args:
            turns: One dict per turn: drone id -> zone the drone starts
                flying to (the format of Planner.plan).

        Returns:
            One line per turn, in turn order.
        """
        return [self.render_turn(moves) for moves in turns]

    def render_turn(self, moves: dict[int, str]) -> str:
        """Render one turn and move the drones.

        Args:
            moves: Drone id -> zone the drone starts flying to.

        Returns:
            The moves of this turn, sorted by drone id, space-separated.
        """
        tokens: dict[int, str] = {}

        for drone_id, zone in self._in_flight.items():
            tokens[drone_id] = zone
            self._positions[drone_id] = zone
        self._in_flight = {}

        for drone_id, target in moves.items():
            source = self._positions[drone_id]
            if self._map.zones[target].zone_type is ZoneType.RESTRICTED:
                connection = self._map.connection(source, target)
                tokens[drone_id] = connection.connection_names(source)
                self._in_flight[drone_id] = target
            else:
                tokens[drone_id] = target
                self._positions[drone_id] = target

        return " ".join(
            f"D{drone_id}-{tokens[drone_id]}" for drone_id in sorted(tokens)
        )
