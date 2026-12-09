"""Static preview of a Fly-in map in a pygame-ce window."""

import math
import os
from collections import Counter, deque

from fly_in.model import Connection, DroneMap, Zone, ZoneType
from fly_in.projection import MapProjection

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

# Colors
TEXT_COLOR = pygame.Color(230, 230, 230)
BACKGROUND_COLOR = pygame.Color(24, 26, 33)
CONNECTION_COLOR = pygame.Color(120, 125, 140)
BLOCKED_CONNECTION_COLOR = pygame.Color(60, 62, 70)
OUTLINE_COLOR = pygame.Color(235, 235, 235)
DEFAULT_ZONE_COLOR = pygame.Color(170, 170, 170)
TOOLTIP_BACKGROUND = pygame.Color(45, 48, 60)

# PyGame settings
FPS = 30
FONT_SIZE = 20
MIN_WINDOW = (400, 300)
SCREEN_FILL = 0.85

# FlyIn settings
MIN_RADIUS = 6
MAX_RADIUS = 28
SCALE_START_END_ZONE = 1.4
LABEL_GAP = 6
LABEL_SPACING = 12
TOOLTIP_PADDING = 6
DRONE_COLOR = pygame.Color(245, 245, 245)
DRONE_OUTLINE_COLOR = pygame.Color(0, 0, 0)
DRONE_RADIUS = 5
DRONE_SPACING = 3
MAX_DRONE_DOTS = 9
BADGE_PADDING = 4
TURN_DURATION = 0.8  # seconds; every turn takes the same time


def cluster_positions(
    count: int,
    center: tuple[int, int],
) -> list[tuple[int, int]]:
    """Place drones that share a zone in a small grid around its center.

    Args:
        count: How many drones are in the zone.
        center: Pixel position of the zone's center.

    Returns:
        One pixel position per drone, row by row.
    """
    if count <= 0:
        return []
    columns = math.ceil(math.sqrt(count))
    rows = math.ceil(count / columns)
    step = 2 * DRONE_RADIUS + DRONE_SPACING
    left = center[0] - (columns - 1) * step / 2
    top = center[1] - (rows - 1) * step / 2
    return [(round(left + (i % columns) * step),
             round(top + (i // columns) * step))
            for i in range(count)]


def progress_position(
    start: tuple[int, int],
    end: tuple[int, int],
    progress: float | int,
) -> tuple[int, int]:
    """Point on the straight line between two pixel positions.

    Args:
        start: Position at progress 0.
        end: Position at progress 1.
        progress: How far along the line, from 0.0 to 1.0.

    Returns:
        The pixel position, rounded to integers.
    """
    return (
        round(start[0] + (end[0] - start[0]) * progress),
        round(start[1] + (end[1] - start[1]) * progress)
    )


def _draw_drone(surface: pygame.Surface, pos: tuple[int, int]) -> None:
    """Draw a single drone as a small outlined dot."""
    pygame.draw.circle(surface, DRONE_COLOR, pos, DRONE_RADIUS)
    pygame.draw.circle(surface, DRONE_OUTLINE_COLOR, pos, DRONE_RADIUS, 1)


class VisualizerError(Exception):
    """Raised when the window cannot be opened (e.g. no display)."""


def resolve_color(name: str | None) -> pygame.Color:
    """Turn a color name from the map into a pygame color.

    Args:
        name: Color name from the map metadata, or None if not given.

    Returns:
        The named color, or DEFAULT_ZONE_COLOR when the name is missing
        or unknown to pygame (e.g. 'rainbow').
    """
    if name is None:
        return pygame.Color(DEFAULT_ZONE_COLOR)
    try:
        return pygame.Color(name)
    except ValueError:
        return pygame.Color(DEFAULT_ZONE_COLOR)


def _draw_drone_badge(
    surface: pygame.Surface,
    font: pygame.font.Font,
    center: tuple[int, int],
    count: int,
) -> None:
    """Draw a drone-colored circle with the number of drones inside.

    The circle grows with the text, so 100+ drones still fit.
    """
    text = font.render(str(count), True, DRONE_OUTLINE_COLOR)
    radius = max(text.get_width(), text.get_height()) // 2 + BADGE_PADDING
    pygame.draw.circle(surface, DRONE_COLOR, center, radius)
    pygame.draw.circle(surface, DRONE_OUTLINE_COLOR, center, radius, 1)
    surface.blit(text, text.get_rect(center=center))


class PygameVisualizer:
    """Window that draws a map: connections, zones and their labels."""

    _map: DroneMap
    _size: tuple[int, int]
    _projection: MapProjection
    _radius: int
    show_labels: bool
    hovered: Zone | None
    drone_positions: dict[int, str]
    _queue: deque[dict[int, str]]
    _flight: dict[int, tuple[str, str]]
    _elapsed: float

    def __init__(
        self,
        drone_map: DroneMap,
        size: tuple[int, int] = (1200, 700),
    ) -> None:
        """Prepare the drawing; no window is opened yet.

        Args:
            drone_map: The map to show.
            size: Drawing size in pixels as (width, height). run() replaces
                it with a size that fits the screen.
        """
        self._map = drone_map
        self.show_labels = True
        self.hovered = None
        self.drone_positions = {
            i: drone_map.start for i in range(1, drone_map.nb_drones + 1)
        }
        self._queue = deque()
        self._flight = {}
        self._elapsed = 0.0
        self._resize(size)

    def run(self) -> None:
        """Open the window and drawing until the user closes it.

        Raises:
            VisualizerError: If pygame cannot open a window.
        """
        try:
            pygame.init()
            info = pygame.display.Info()
            self._resize((int(info.current_w * SCREEN_FILL),
                          int(info.current_h * SCREEN_FILL)))
            screen: pygame.Surface = pygame.display.set_mode(
                self._size, pygame.RESIZABLE
            )
        except pygame.error as err:
            pygame.quit()
            raise VisualizerError(f"cannot open a window: {err}") from err
        try:
            pygame.display.set_caption("Fly-in")
            font = pygame.font.Font(None, FONT_SIZE)
            self._loop(screen, font)
        finally:
            pygame.quit()

    def _loop(
        self,
        screen: pygame.Surface,
        font: pygame.font.Font
    ) -> None:
        """Handle events and redraw the frame until the user quits."""
        clock = pygame.time.Clock()
        running = True
        while running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.VIDEORESIZE:
                    self._resize((event.w, event.h))
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                    elif event.key == pygame.K_l:
                        self.show_labels = not self.show_labels
            self.hovered = self.zone_at(pygame.mouse.get_pos())
            self.draw(screen, font)
            pygame.display.flip()
            self.update(clock.tick(FPS) / 1000)

    def zone_at(self, pos: tuple[int, int]) -> Zone | None:
        """Find the zone whose circle contains a pixel.

        Args:
            pos: Pixel position, e.g. of the mouse.

        Returns:
            The zone under that pixel, or None.
        """
        for zone in self._map.zones.values():
            x, y = self._zone_center_position(zone.name)
            radius = self._zone_radius(zone)
            if (pos[0] - x) ** 2 + (pos[1] - y) ** 2 <= radius ** 2:
                return zone
        return None

    def draw(self, surface: pygame.Surface, font: pygame.font.Font) -> None:
        """Draw the whole map on a surface.

        Args:
            surface: Where to draw.
            font: Font used for labels and help text.
        """
        surface.fill(BACKGROUND_COLOR)
        for connection in self._map.connections.values():
            self._draw_connection(surface, font, connection)
        for zone in self._map.zones.values():
            self._draw_zone(surface, zone)
        self._draw_drones(surface, font)
        self._draw_flying_drones(surface, font)
        if self.show_labels:
            self._draw_zone_labels(surface, font)
        self._draw_help(surface, font)
        if self.hovered is not None:
            self._draw_tooltip(surface, font, self.hovered)

    def _draw_connection(
        self,
        surface: pygame.Surface,
        font: pygame.font.Font,
        connection: Connection,
    ) -> None:
        """Draw one connection; dimmed if it leads to a blocked zone."""
        start = self._zone_center_position(connection.a)
        end = self._zone_center_position(connection.b)
        blocked = not (
            self._map.zones[connection.a].zone_type.is_enterable
            and self._map.zones[connection.b].zone_type.is_enterable
        )
        color = BLOCKED_CONNECTION_COLOR if blocked else CONNECTION_COLOR
        pygame.draw.line(surface, color, start, end, 2)
        if self.show_labels and connection.max_link_capacity > 1:
            middle = ((start[0] + end[0]) // 2, (start[1] + end[1]) // 2)
            text = font.render(
                str(connection.max_link_capacity),
                True,
                TEXT_COLOR,
                BACKGROUND_COLOR
            )
            surface.blit(text, text.get_rect(center=middle))

    def _draw_zone(self, surface: pygame.Surface, zone: Zone) -> None:
        """Draw a zone.

        normal: thin ring, priority: thick ring, restricted: double ring,
        blocked: cross over the circle.
        """
        center = self._zone_center_position(zone.name)
        radius = self._zone_radius(zone)
        pygame.draw.circle(surface, resolve_color(zone.color), center, radius)
        match zone.zone_type:
            case ZoneType.NORMAL:
                pygame.draw.circle(surface, OUTLINE_COLOR, center, radius, 1)
            case ZoneType.PRIORITY:
                pygame.draw.circle(surface, OUTLINE_COLOR, center, radius, 4)
            case ZoneType.RESTRICTED:
                pygame.draw.circle(surface, OUTLINE_COLOR, center, radius, 1)
                pygame.draw.circle(
                    surface,
                    OUTLINE_COLOR,
                    center,
                    radius + 4, 1
                )
            case ZoneType.BLOCKED:
                pygame.draw.circle(surface, OUTLINE_COLOR, center, radius, 1)
                d = int(radius * 0.7)
                x, y = center
                pygame.draw.line(
                    surface,
                    OUTLINE_COLOR,
                    (x - d, y - d),
                    (x + d, y + d),
                    2
                )
                pygame.draw.line(
                    surface,
                    OUTLINE_COLOR,
                    (x - d, y + d),
                    (x + d, y - d),
                    2
                )

    def _draw_drones(
        self,
        surface: pygame.Surface,
        font: pygame.font.Font,
    ) -> None:
        """Draw the drones of every zone: dots, if too many a number."""
        resting = self._resting_positions().values()
        for zone_name, count in Counter(resting).items():
            center = self._zone_center_position(zone_name)
            if count > MAX_DRONE_DOTS:
                _draw_drone_badge(surface, font, center, count)
                continue
            for pos in cluster_positions(count, center):
                _draw_drone(surface, pos)

    def _draw_zone_labels(
        self,
        surface: pygame.Surface,
        font: pygame.font.Font,
    ) -> None:
        """Write zone names under circles, skipping ones that would overlap."""
        occupied: list[pygame.Rect] = [
            self._circle_rect(zone) for zone in self._map.zones.values()
        ]
        hubs = (self._map.start, self._map.end)
        ordered = sorted(
            self._map.zones.values(),
            key=lambda zone: zone.name not in hubs
        )
        for zone in ordered:
            text = font.render(zone.name, True, TEXT_COLOR)
            x, y = self._zone_center_position(zone.name)
            top = y + self._zone_radius(zone) + LABEL_GAP
            rect = text.get_rect(midtop=(x, top))
            rect.clamp_ip(surface.get_rect())
            padded = rect.inflate(LABEL_SPACING, 0)
            if padded.collidelist(occupied) == -1:
                surface.blit(text, rect)
                occupied.append(rect)

    def _draw_help(
        self,
        surface: pygame.Surface,
        font: pygame.font.Font,
    ) -> None:
        """Write map info and key bindings in the corners."""
        info = (
            f"{self._map.nb_drones} drones   "
            f"{self._map.start} -> {self._map.end}"
        )
        surface.blit(font.render(info, True, TEXT_COLOR), (10, 10))
        keys = font.render(
            "L: labels   mouse: zone details   ESC: quit",
            True, TEXT_COLOR
        )
        bottom = surface.get_height() - 10
        surface.blit(keys, keys.get_rect(bottomleft=(10, bottom)))

    def _draw_tooltip(
        self,
        surface: pygame.Surface,
        font: pygame.font.Font,
        zone: Zone,
    ) -> None:
        """Draw a box with the details of one zone next to its circle."""
        capacity = self._map.capacity(zone.name)
        drones_here = list(
            self._resting_positions().values()).count(zone.name)
        lines = [
            zone.name,
            f"type: {zone.zone_type.value}",
            f"max drones: {'unlimited' if capacity is None else capacity}",
            f"color: {zone.color or '-'}",
            f"drones here: {drones_here}",
        ]
        texts = [font.render(line, True, TEXT_COLOR) for line in lines]
        width = max(text.get_width() for text in texts)
        height = sum(text.get_height() for text in texts)
        box = pygame.Rect(0, 0, width + 2 * TOOLTIP_PADDING,
                          height + 2 * TOOLTIP_PADDING)
        x, y = self._zone_center_position(zone.name)
        radius = self._zone_radius(zone)
        box.bottomleft = (x + radius, y - radius)
        box.clamp_ip(surface.get_rect())
        pygame.draw.rect(surface, TOOLTIP_BACKGROUND, box)
        pygame.draw.rect(surface, OUTLINE_COLOR, box, 1)
        top = box.top + TOOLTIP_PADDING
        for text in texts:
            surface.blit(text, (box.left + TOOLTIP_PADDING, top))
            top += text.get_height()

    # Animation
    def update(self, dt: float) -> None:
        """It starts to animate next queued step when idle.

        Args:
            dt: Seconds since the previous frame.
        """
        if not self._flight and self._queue:
            step = self._queue.popleft()
            self._flight = {
                drone_id: (self.drone_positions[drone_id], target)
                for drone_id, target in step.items()
            }
            self._elapsed = 0.0

        # Problem jest taki, ze
        # jedna tura trwa 0.8 sekundy
        # wlot do restricted trwa 1.6 sekundy (2 tury)
        # przelot to restricted nalezy rozdzilic to ladnie na 2 tury.

        if not self._flight:
            return
        self._elapsed += dt
        if self._elapsed >= TURN_DURATION:
            for drone, (_, target) in self._flight.items():
                self.drone_positions[drone] = target
            self._flight = {}

    def _draw_flying_drones(
        self,
        surface: pygame.Surface,
        font: pygame.font.Font,
    ) -> None:
        """Draw drones in the air, each labelled with its id.

        Drones on the same connection share one point on the line and are
        spread around it like drones in a zone.
        """
        groups: dict[tuple[str, str], list[int]] = {}
        for drone, link in sorted(self._flight.items()):
            groups.setdefault(link, []).append(drone)
        progress = min(1.0, self._elapsed / TURN_DURATION)
        for (source, target), drones in groups.items():
            point = progress_position(
                self._zone_center_position(source),
                self._zone_center_position(target),
                progress
            )
            for drone, pos in zip(drones,
                                  cluster_positions(len(drones), point)):
                _draw_drone(surface, pos)
                label = font.render(f"D{drone}", True, TEXT_COLOR)
                surface.blit(label, label.get_rect(
                    midbottom=(pos[0], pos[1] - DRONE_RADIUS)))

    def queue_turn(self, moves: dict[int, str]) -> None:
        """Add a turn, already checked by the Simulator, to the animation.

        Args:
            moves: Drone ID -> name of a zone to fly to.
        """
        self._queue.append(dict(moves))

    # Helper
    def _zone_radius(self, zone: Zone) -> int:
        """Circle radius: start and end are bigger than other zones."""
        if zone.name in (self._map.start, self._map.end):
            return int(self._radius * SCALE_START_END_ZONE)
        return self._radius

    def _resize(self, size: tuple[int, int]) -> None:
        """Resize the map and change circles radius."""
        self._size = (
            max(size[0], MIN_WINDOW[0]),
            max(size[1], MIN_WINDOW[1])
        )
        self._projection = MapProjection(
            self._map.zones.values(),
            self._size
        )
        radius: int = int(self._projection.scale * 0.25)
        self._radius = max(MIN_RADIUS, min(MAX_RADIUS, radius))

    def _resting_positions(self) -> dict[int, str]:
        """Zone of every drone that is not in the air right now."""
        return {
            drone: zone for drone, zone in self.drone_positions.items()
            if drone not in self._flight
        }

    def _circle_rect(self, zone: Zone) -> pygame.Rect:
        """Square around a zone's circle, used for overlap tests."""
        x, y = self._zone_center_position(zone.name)
        radius = self._zone_radius(zone)
        return pygame.Rect(x - radius, y - radius, 2 * radius, 2 * radius)

    def _zone_center_position(self, zone_name: str) -> tuple[int, int]:
        """Pixel position of a zone's center."""
        zone = self._map.zones[zone_name]
        return self._projection.zone_center_position(zone.x, zone.y)
