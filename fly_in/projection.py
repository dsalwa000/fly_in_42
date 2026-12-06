"""Instruction how to draw a map."""

from collections.abc import Iterable

from fly_in.model import Zone


class MapProjection:
    """Convert map coordinates into pixel positions in a window.

    Attributes:
        _left_x: the far-left x point of the grid.
        _top_y: the top y point of the grid.
        _scale: Pixels per side of one grid square (width and height).
            0.0 if all zones share one point.
        _offset_x: real x starting point for our grid.
        _offset_y: real y starting point for our grid.
    """

    _left_x: int
    _top_y: int
    _scale: float | int
    _offset_x: float | int
    _offset_y: float | int

    def __init__(
        self,
        zones: Iterable[Zone],
        size: tuple[int, int],
        margin: int = 50,
    ) -> None:
        """Compute the scale and offsets for the given zones.

        scale - is width and height of a single box on the map.

        Args:
            zones: Zones to render.
            size: Window size in pixels as (width, height).
            margin: Free space in pixels kept on every side.

        Raises:
            ValueError: If there are no zones or the window is too small
                for the margin.
        """
        points: list[tuple[int, int]] = [(zone.x, zone.y) for zone in zones]
        if not points:
            raise ValueError("cannot create a map without zones")
        width, height = size
        if margin < 0 or width <= 2 * margin or height <= 2 * margin:
            raise ValueError(f"window {width}x{height} is too small "
                             f"for margin {margin}")

        x_points: list[int] = [x for x, _ in points]
        y_points: list[int] = [y for _, y in points]
        self._left_x = min(x_points)
        self._top_y = max(y_points)
        span_x: int = max(x_points) - min(x_points)
        span_y: int = max(y_points) - min(y_points)
        avail_w: int = width - 2 * margin
        avail_h: int = height - 2 * margin

        scale_candidates: list[float | int] = []
        if span_x > 0:
            scale_candidates.append(avail_w / span_x)
        if span_y > 0:
            scale_candidates.append(avail_h / span_y)
        self._scale = min(scale_candidates) if scale_candidates else 0.0

        self._offset_x = margin + (avail_w - span_x * self._scale) / 2
        self._offset_y = margin + (avail_h - span_y * self._scale) / 2

    @property
    def scale(self) -> float | int:
        """Pixels per side of one grid square."""
        return self._scale

    def zone_center_position(self, x: int, y: int) -> tuple[int, int]:
        """Convert a map position to a pixel position.

        Args:
            x: Map x coordinate.
            y: Map y coordinate.

        Returns:
            Pixel position (x, y) in window coordinates.
            (0, 0) is the window's top-left corner and y grows downwards.
        """
        screen_x: float | int = (
            self._offset_x + (x - self._left_x) * self._scale
        )
        screen_y: float | int = (
            self._offset_y + (self._top_y - y) * self._scale
        )
        return round(screen_x), round(screen_y)
