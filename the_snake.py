import json
import logging
import sys
from collections.abc import Callable, Iterable, Mapping
from functools import lru_cache
from itertools import pairwise
from logging.handlers import RotatingFileHandler
from math import hypot, sin
from pathlib import Path
from random import Random, choice
from typing import Literal

import pygame as pg

Point = tuple[int, int]
Direction = Point
Color = tuple[int, int, int]
Palette = tuple[Color | str, ...]
Scores = dict[str, int]
Bindings = dict[str, int]
GameState = Literal['menu', 'name', 'play', 'pause', 'over', 'win']
Scene = Callable[[int], int | None]
Ripple = tuple[float, float, float]

# Размеры игрового поля и сетки.
SCREEN_WIDTH: int = 640
SCREEN_HEIGHT: int = 480
GRID_SIZE: int = 20
GRID_WIDTH: int = SCREEN_WIDTH // GRID_SIZE
GRID_HEIGHT: int = SCREEN_HEIGHT // GRID_SIZE
BOARD_WIDTH: int = GRID_WIDTH * GRID_SIZE
BOARD_HEIGHT: int = GRID_HEIGHT * GRID_SIZE

# Разрешение исходного рисунка до масштабирования под клетку.
SPRITE_SIZE: int = 20

# Направления движения.
UP: Direction = (0, -1)
DOWN: Direction = (0, 1)
LEFT: Direction = (-1, 0)
RIGHT: Direction = (1, 0)

# Фон игрового поля и прозрачность слоя спрайтов.
BOARD_BACKGROUND_COLOR: Color = (0, 0, 0)
TRANSPARENT: tuple[int, int, int, int] = (0, 0, 0, 0)

# Цвет границы ячейки.
BORDER_COLOR: Color = (93, 216, 228)

# Палитра яблока.
APPLE_COLOR: Color = (255, 48, 56)
APPLE_PALETTE: Palette = (
    '#670F28',
    '#A5122F',
    '#D61F35',
    APPLE_COLOR,
    '#FF7770',
    '#FFF1D6',
    '#A66937',
    '#5C3521',
    '#37AE32',
    '#ACF64E',
)

# Палитра змейки.
SNAKE_COLOR: Color = (66, 214, 50)
EYE_DARK: Color = (16, 24, 32)
EYE_WHITE: Color = (255, 255, 255)
SCALES: Palette = (
    '#084522',
    '#13762D',
    '#24A832',
    SNAKE_COLOR,
    '#82F542',
    '#C6FF83',
)
ANGLES: dict[Direction, int] = {RIGHT: 0, UP: 90, LEFT: 180, DOWN: 270}

# Частота кадров и скорость движения в клетках за секунду.
MS_PER_SECOND: int = 1000
SPEED: int = 60
START_SPEED: int = 2
MAX_SPEED: int = 8
SPEED_FACTOR: int = 20
CELLS: set[Point] = {
    (column * GRID_SIZE, row * GRID_SIZE)
    for column in range(GRID_WIDTH)
    for row in range(GRID_HEIGHT)
}

# Действия в игре и исходная раскладка.
DIRECTIONS: dict[str, Direction] = {
    'up': UP, 'down': DOWN, 'left': LEFT, 'right': RIGHT,
}
DEFAULT_BINDINGS: Bindings = {
    'up': pg.K_UP, 'down': pg.K_DOWN,
    'left': pg.K_LEFT, 'right': pg.K_RIGHT,
    'pause': pg.K_PAUSE, 'scene': pg.K_F2, 'menu': pg.K_HOME,
}
ACTION_LABELS: dict[str, str] = {
    'up': 'Вверх', 'down': 'Вниз', 'left': 'Влево', 'right': 'Вправо',
    'pause': 'Пауза', 'scene': 'Сменить фон', 'menu': 'Меню',
}
RESERVED_KEYS: set[int] = {
    pg.K_RETURN, pg.K_KP_ENTER, pg.K_ESCAPE, pg.K_F1,
    pg.K_LCTRL, pg.K_RCTRL, pg.K_LALT, pg.K_RALT,
    pg.K_LGUI, pg.K_RGUI, pg.K_NUMLOCK, pg.K_CAPSLOCK, pg.K_SCROLLLOCK,
}

SCORES_FILE: Path = Path.home() / '.the_snake' / 'scores.json'
# Символ @ недопустим в имени игрока даже в старом формате рекордов.
BINDINGS_FIELD: str = '@controls'
PLAYER_FILE: Path = SCORES_FILE.with_name('player.txt')
LOG_FILE: Path = SCORES_FILE.with_name('game.log')
LOG_MAX_BYTES: int = 1024 * 1024
LOG_BACKUP_COUNT: int = 2
logger: logging.Logger = logging.getLogger(__name__)

BUTTON: pg.Rect = pg.Rect(200, 151, 240, 46)
GEAR_BUTTON: pg.Rect = pg.Rect(SCREEN_WIDTH - 68, 16, 52, 52)
CONTROL_BUTTONS: dict[str, pg.Rect] = {
    action: pg.Rect(126, 87 + index * 38, 388, 34)
    for index, action in enumerate(DEFAULT_BINDINGS)
}
CONTROL_BUTTONS['reset'] = pg.Rect(126, 388, 196, 39)
CONTROL_BUTTONS['done'] = pg.Rect(336, 388, 178, 39)
CONTROL_ITEMS: tuple[str, ...] = tuple(CONTROL_BUTTONS)
GOLD: Color = (255, 210, 72)
MINT: Color = (99, 255, 143)
WHITE: Color = (229, 241, 255)
PINK: Color = (255, 94, 138)
TITLE_SHADOW: Color = (16, 75, 87)
KEY_BACKGROUND: Color = (9, 33, 43)
GEAR_PALETTE: Palette = (TITLE_SHADOW, BORDER_COLOR, MINT, WHITE)
GEAR_HOVER_PALETTE: Palette = (TITLE_SHADOW, GOLD, GOLD, WHITE)
MENU_BLINK_INTERVAL_MS: int = 450
RESTART_DELAY_MS: int = 1000
GAME_OVER_FADE_MS: int = 300
MAX_NAME_LENGTH: int = 12

# Анимации яблока и змейки.
APPLE_SHINE_PERIOD_MS: int = 2000
APPLE_SHINE_FRAME_MS: int = 90
APPLE_SHINE_X: tuple[int, ...] = (4, 5, 6, 5)
BLINK_PERIOD_MS: int = 4100
BLINK_DURATION_MS: int = 120
TONGUE_PERIOD_MS: int = 2700
TONGUE_FRAME_MS: int = 65
TONGUE_LENGTHS: tuple[int, ...] = (1, 3, 3, 1, 0)

ASSETS: Path = Path(__file__).resolve().parent / 'assets'
SCENE_INTERVAL_MS: int = 85
SUN_ANGLE_MS_PER_RADIAN: int = 5300
SUN_BRIGHTNESS_MS_PER_RADIAN: int = 2100
RIPPLE_SPEED_RANGE: tuple[float, float] = (1.2, 2.0)
FIRST_FLASH_DELAY_MS: int = 1500
FLASH_PERIOD_MS: int = 8000
FLASH_FRAME_MS: int = 1

# Центр русла (x, y) и расстояние до берега на каждом изгибе.
STREAM: tuple[tuple[int, int, int], ...] = (
    (334, 273, 3), (354, 277, 5), (368, 281, 7), (353, 285, 8),
    (325, 289, 11), (306, 295, 12), (317, 300, 16), (355, 305, 22),
    (392, 312, 18), (403, 317, 16), (390, 324, 17), (369, 333, 21),
    (369, 338, 23), (396, 347, 32), (430, 357, 40), (460, 366, 40),
    (484, 378, 41), (488, 390, 42), (461, 403, 49), (423, 417, 64),
    (385, 436, 86), (355, 457, 99), (378, 484, 92),
)
# Время с начала разряда в мс и яркость двух вспышек (0–255).
FLASH: tuple[tuple[int, int], ...] = (
    (0, 0), (30, 153), (90, 38), (150, 255),
    (250, 115), (450, 38), (800, 0),
)

# Настройка игрового окна.
screen: pg.Surface = pg.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT), 0, 32)

# Заголовок игрового окна.
pg.display.set_caption('Змейка')

# Настройка игровых часов.
clock: pg.time.Clock = pg.time.Clock()


def setup_logging(debug: bool = False) -> None:
    """Настраивает ротацию журнала и уровень детализации записей."""
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            LOG_FILE, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUP_COUNT,
            encoding='utf-8'
        )
    except OSError:
        logger.warning('Не удалось открыть журнал', exc_info=True)
        return
    handler.setFormatter(logging.Formatter(
        '%(asctime)s %(levelname)s %(message)s'
    ))
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG if debug else logging.INFO)


def sprite_palette(palette: Palette, color: Color) -> Palette:
    """Подставляет цвет объекта для пикселей с кодом 3."""
    if color == palette[3]:
        return palette
    return (*palette[:3], color, *palette[4:])


def pixel_art(rows: tuple[str, ...], palette: Palette) -> pg.Surface:
    """Собирает прозрачный спрайт из рядов пикселей."""
    image = pg.Surface((SPRITE_SIZE, SPRITE_SIZE), pg.SRCALPHA)
    for pixel_y, row in enumerate(rows):
        for pixel_x, pixel in enumerate(row):
            if pixel != '.':
                image.set_at((pixel_x, pixel_y), palette[int(pixel)])
    return image


@lru_cache
def gear_sprite(hover: bool) -> pg.Surface:
    """Рисует шестерёнку с восемью зубцами и бликом на верхней кромке."""
    palette = GEAR_HOVER_PALETTE if hover else GEAR_PALETTE
    image = pixel_art((
        '........3333........',
        '........2221........',
        '...33...2221...33...',
        '..3223.322213.3221..',
        '..2222322222122221..',
        '...22222111111110...',
        '....221100001110....',
        '...32210....31110...',
        '3332220......2111111',
        '2222210......2111111',
        '2222210......2111111',
        '0001110......2110000',
        '...31110....22110...',
        '....211133332110....',
        '...21111111111110...',
        '..3211111111111111..',
        '..2110.011110.0110..',
        '...00...1111...00...',
        '........1111........',
        '........0000........',
    ), palette)
    return pg.transform.scale_by(image, 2)


@lru_cache
def apple_sprite(frame: int, color: Color) -> pg.Surface:
    """Рисует яблоко с листом и движущимся бликом."""
    palette = sprite_palette(APPLE_PALETTE, color)
    image = pixel_art((
        '.......76....88888',
        '........76..89998',
        '........76.89988',
        '.........76888',
        '....0000.77.0000',
        '..0044440000443300',
        '.044433344333333320',
        '.043333333333333320',
        '04333333333333333220',
        '04333333333333333220',
        '03333333333333333210',
        '03333333333333332210',
        '02333333333333332210',
        '.023333333333332210',
        '.023333333333322110',
        '..0233333333222110',
        '..0122222222221110',
        '...01112222111110',
        '....011100001110',
        '.....000....000',
    ), palette)
    highlight_x = APPLE_SHINE_X[frame]
    image.fill(palette[5], (highlight_x, 7, 3, 2))
    image.fill(palette[5], (highlight_x - 1, 9, 2, 2))
    if frame == 2:
        image.fill(palette[5], (highlight_x + 1, 6, 1, 4))
    return pg.transform.scale(image, (GRID_SIZE, GRID_SIZE))


@lru_cache
def head_sprite(
        direction: Direction, is_single: bool, blink: bool, tongue: int,
        color: Color = SNAKE_COLOR
) -> pg.Surface:
    """Поворачивает голову с нужным кадром глаз и язычка."""
    palette = sprite_palette(SCALES, color)
    image = pixel_art((
        '.....0000000',
        '...00445555400',
        '..0445544444440',
        '.044444444444440',
        '.044433333333330',
        '04443333333333330',
        '04333333333333330',
        '04333333333333330',
        '03333333333333310',
        '03333333333333330',
        '03333333333333330',
        '03333333333333310',
        '02333333333333320',
        '02333333333333220',
        '02233333333332220',
        '.012222222222210',
        '.011222222222110',
        '..0111111111110',
        '...0011111100',
        '.....0000000',
    ), palette)
    if is_single:
        image.fill(TRANSPARENT, (0, 0, 1, SPRITE_SIZE))
    else:
        image.fill(color, (0, 5, 2, 10))
    for eye_y in (5, 14):
        image.fill(EYE_DARK, (8, eye_y, 6, 1))
        if not blink:
            pg.draw.rect(image, EYE_DARK, (8, eye_y - 3, 6, 6),
                         border_radius=2)
            image.fill(EYE_WHITE, (9, eye_y - 2, 4, 4))
            image.fill(EYE_DARK, (11, eye_y - 1, 2, 3))
    if tongue:
        image.fill(PINK, (16, 9, tongue, 2))
        image.set_at((16 + tongue, 8), PINK)
        image.set_at((16 + tongue, 11), PINK)
    image = pg.transform.rotate(image, ANGLES[direction])
    return pg.transform.scale(image, (GRID_SIZE, GRID_SIZE))


def draw_corner(
        image: pg.Surface, front: Direction, back: Direction,
        gradient: list[Color | str]
) -> None:
    """Рисует четверть кольца с градиентом прямого сегмента."""
    center_x = SPRITE_SIZE if RIGHT in (front, back) else 0
    center_y = SPRITE_SIZE if DOWN in (front, back) else 0
    if not center_y:
        gradient = gradient[::-1]
    inner_radius = (SPRITE_SIZE - len(gradient)) // 2
    outer_radius = inner_radius + len(gradient)
    for pixel_y in range(SPRITE_SIZE):
        for pixel_x in range(SPRITE_SIZE):
            radius = hypot(pixel_x + 0.5 - center_x, pixel_y + 0.5 - center_y)
            if inner_radius <= radius < outer_radius:
                shade = gradient[outer_radius - 1 - int(radius)]
                image.set_at((pixel_x, pixel_y), shade)


@lru_cache
def body_sprite(
        front: Direction, back: Direction | None, color: Color
) -> pg.Surface:
    """Создаёт прямой сегмент, изгиб или заострённый кончик хвоста."""
    image = pg.Surface((SPRITE_SIZE, SPRITE_SIZE), pg.SRCALPHA)
    palette = sprite_palette(SCALES, color)
    gradient = [
        palette[int(color_index)] for color_index in '0454433333322210'
    ]
    if back is None:
        center = SPRITE_SIZE // 2
        half_width = len(gradient) // 2
        for pixel_x in range(SPRITE_SIZE):
            height = 1 + pixel_x * (half_width - 1) // (SPRITE_SIZE - 1)
            for pixel_y in range(center - height, center + height):
                index = (pixel_y + height - center) * half_width // height
                image.set_at((pixel_x, pixel_y), gradient[index])
        image = pg.transform.rotate(image, ANGLES[front])
    elif front == (-back[0], -back[1]):
        margin = (SPRITE_SIZE - len(gradient)) // 2
        for row, shade in enumerate(gradient, margin):
            inset = max(0, 5 - row, row - 14)
            image.fill(shade, (inset, row, SPRITE_SIZE - 2 * inset, 1))
        image.fill(palette[1], (0, 5, 1, 10))
        image.fill(palette[5], (4, 5, 5, 1))
        if front[1]:
            image = pg.transform.rotate(image, 90)
    else:
        draw_corner(image, front, back, gradient)
    return pg.transform.scale(image, (GRID_SIZE, GRID_SIZE))


def neighbor_direction(start: Point, end: Point) -> Direction:
    """Определяет направление к соседу с учётом перехода через край."""
    delta_x = (end[0] - start[0]) % BOARD_WIDTH
    delta_y = (end[1] - start[1]) % BOARD_HEIGHT
    if delta_x:
        return RIGHT if delta_x == GRID_SIZE else LEFT
    return DOWN if delta_y == GRID_SIZE else UP


def load_image(name: str, *, icon: bool = False) -> pg.Surface | None:
    """Загружает изображение или возвращает None при ошибке чтения."""
    try:
        image = pg.image.load(ASSETS / name)
    except (OSError, pg.error) as error:
        logger.warning('Не удалось загрузить %s: %s', name, error)
        return None
    if icon:
        return image
    image = image.convert()
    if image.get_size() != screen.get_size():
        image = pg.transform.smoothscale(image, screen.get_size())
    return image


def set_window_icon() -> None:
    """Сохраняет стандартный значок, если свой установить не удалось."""
    icon = load_image('snake.png', icon=True)
    if icon is not None:
        try:
            pg.display.set_icon(icon)
        except pg.error as error:
            logger.warning('Не удалось установить значок окна: %s', error)


class Jungle:
    """Рисует доступные сцены или однотонное игровое поле."""

    def __init__(self) -> None:
        """Готовит эффекты только для успешно загруженных фонов."""
        self.scenes: list[Scene] = []
        self.amber: pg.Surface | None = load_image('amber.png')
        if self.amber is not None:
            self.scenes.append(self.sun)
            self.sunlight: pg.Surface | None = load_image('sunlight.png')
            if self.sunlight is not None:
                # На тёмных силуэтах лучи почти не видны.
                self.canopy: pg.Surface = self.amber.copy()
                self.canopy.blit(
                    self.amber, (0, 0), special_flags=pg.BLEND_RGB_ADD
                )
        self.teal: pg.Surface | None = load_image('teal.png')
        if self.teal is not None:
            self.scenes.append(self.stream)
            self.ripples: list[Ripple] = self.make_ripples()
        self.indigo: pg.Surface | None = load_image('indigo.png')
        if self.indigo is not None:
            self.scenes.append(self.storm)
            self.flashes: list[pg.Surface] = self.load_flashes()

        self.frame: pg.Surface = pg.Surface(screen.get_size()).convert()
        self.index: int = 0
        self.start_ms: int = 0
        self.next_frame: int | None = 0

    def load_flashes(self) -> list[pg.Surface]:
        """Собирает кадры молний из доступных карт света."""
        assert self.indigo is not None
        flashes = []
        for number in range(1, 4):
            light = load_image(f'flash{number}.png')
            if light is None:
                continue
            lit_background = self.indigo.copy()
            lit_background.blit(
                light, (0, 0), special_flags=pg.BLEND_RGB_ADD
            )
            flashes.append(lit_background)
        return flashes

    @staticmethod
    def make_ripples() -> list[Ripple]:
        """Задаёт блики на воде, не влияя на случайные позиции яблок."""
        water = Random(42)
        return [
            (
                water.uniform(0, len(STREAM) - 1),
                water.uniform(-0.8, 0.8),
                water.uniform(*RIPPLE_SPEED_RANGE),
            )
            for _ in range(170)
        ]

    def switch(self, time_ms: int) -> None:
        """Переключает фон, начиная его анимацию с первого кадра."""
        if len(self.scenes) < 2:
            return
        self.index = (self.index + 1) % len(self.scenes)
        self.start_ms = time_ms
        self.next_frame = time_ms

    def draw(self, time_ms: int) -> None:
        """Обновляет кадр с задержкой, которую вернула текущая сцена."""
        if not self.scenes:
            screen.fill(BOARD_BACKGROUND_COLOR)
            return
        if self.next_frame is not None and time_ms >= self.next_frame:
            render = self.scenes[self.index]
            delay = render(time_ms - self.start_ms)
            self.next_frame = time_ms + delay if delay is not None else None
        screen.blit(self.frame, (0, 0))

    def sun(self, time_ms: int) -> int | None:
        """Меняет наклон лучей и положение пятен света под кронами."""
        assert self.amber is not None
        if self.sunlight is None:
            self.frame.blit(self.amber, (0, 0))
            return None
        angle = sin(time_ms / SUN_ANGLE_MS_PER_RADIAN)
        width = round(SCREEN_WIDTH * (1 + 0.22 * angle))
        rays = pg.transform.smoothscale(
            self.sunlight, (width, SCREEN_HEIGHT)
        )
        # Просвет в кроне остаётся на месте, тени на земле смещаются.
        offset = round(0.86 * (SCREEN_WIDTH - width))
        brightness = sin(time_ms / SUN_BRIGHTNESS_MS_PER_RADIAN)
        rays.set_alpha(round(205 + 50 * brightness))
        self.frame.fill(BOARD_BACKGROUND_COLOR)
        self.frame.blit(rays, (offset, 0))
        self.frame.blit(self.canopy, (0, 0),
                        special_flags=pg.BLEND_RGB_MULT)
        self.frame.blit(self.amber, (0, 0), special_flags=pg.BLEND_RGB_ADD)
        return SCENE_INTERVAL_MS

    def stream(self, time_ms: int) -> int:
        """Ведёт блики от истока к переднему плану между берегами."""
        assert self.teal is not None
        self.frame.fill(BOARD_BACKGROUND_COLOR)
        seconds = time_ms / MS_PER_SECOND
        for start, side, speed in self.ripples:
            distance = (start + seconds * speed) % (len(STREAM) - 1)
            segment_index = int(distance)
            segment_start = STREAM[segment_index]
            segment_end = STREAM[segment_index + 1]
            progress = distance - segment_index
            ripple_x, ripple_y, radius = (
                pg.math.lerp(start_value, end_value, progress)
                for start_value, end_value in zip(segment_start, segment_end)
            )
            ripple_x += side * radius
            shine = (1 + sin(distance * 2 + side * 19)) / 2
            width = round(2 + radius * (0.12 + 0.19 * shine))
            light = round(5 + 13 * shine)
            ripple = pg.Rect(0, 0, width, 1 + round(radius / 32))
            ripple.center = ripple_x, ripple_y
            pg.draw.ellipse(self.frame, (3, light, light), ripple)
            if shine > 0.7:
                color = (light, light * 2, light * 2)
                self.frame.fill(
                    color, (ripple_x - width / 4, ripple_y, width / 2, 1)
                )
        self.frame.blit(self.teal, (0, 0), special_flags=pg.BLEND_RGB_ADD)
        return SCENE_INTERVAL_MS

    def storm(self, time_ms: int) -> int | None:
        """Чередует вспышки молний с неподвижным ночным фоном."""
        assert self.indigo is not None
        self.frame.blit(self.indigo, (0, 0))
        if not self.flashes:
            return None
        number, phase = divmod(time_ms - FIRST_FLASH_DELAY_MS, FLASH_PERIOD_MS)
        for (start, low), (end, high) in pairwise(FLASH):
            if start <= phase < end:
                ratio = (phase - start) / (end - start)
                flash = self.flashes[number % len(self.flashes)]
                flash.set_alpha(round(pg.math.lerp(low, high, ratio)))
                self.frame.blit(flash, (0, 0))
                return FLASH_FRAME_MS
        return FLASH_PERIOD_MS - phase


class GameObject:
    """Базовый класс для игровых объектов."""

    def __init__(self, body_color: Color = BOARD_BACKGROUND_COLOR) -> None:
        """Задаёт цвет и помещает объект в центр поля."""
        self.position: Point = (
            GRID_WIDTH // 2 * GRID_SIZE, GRID_HEIGHT // 2 * GRID_SIZE
        )
        self.body_color: Color = body_color

    def draw(self, time_ms: int = 0) -> None:
        """Задаёт общий интерфейс отрисовки для игровых объектов."""
        raise NotImplementedError(
            f'В классе {type(self).__name__} не реализован метод draw().'
        )


class Apple(GameObject):
    """Яблоко, которое появляется в свободной клетке поля."""

    def __init__(
            self, occupied_cells: Iterable[Point] = (),
            body_color: Color = APPLE_COLOR
    ) -> None:
        """Задаёт цвет и начальное положение яблока."""
        super().__init__(body_color=body_color)
        self.randomize_position(occupied_cells)

    def randomize_position(self, occupied_cells: Iterable[Point] = ()) -> None:
        """Выбирает свободную клетку, если поле ещё не заполнено."""
        free_cells = CELLS.difference(occupied_cells)
        if free_cells:
            self.position = choice(tuple(free_cells))
            logger.debug(
                'APPLE position=%s free=%d', self.position, len(free_cells)
            )

    def draw(self, time_ms: int = 0) -> None:
        """Периодически проводит блик по яблоку."""
        frame = time_ms % APPLE_SHINE_PERIOD_MS // APPLE_SHINE_FRAME_MS
        if frame >= len(APPLE_SHINE_X):
            frame = 0
        image = apple_sprite(frame, self.body_color)
        screen.blit(image, self.position)


class Snake(GameObject):
    """Змейка, которая растёт после каждого съеденного яблока."""

    def __init__(self, body_color: Color = SNAKE_COLOR) -> None:
        """Создаёт змейку из одной клетки и слой для её отрисовки."""
        super().__init__(body_color=body_color)
        self.layer: pg.Surface = pg.Surface(screen.get_size(), pg.SRCALPHA)
        self.drawn_color: Color = body_color
        self.drawn_head: pg.Surface | None = None
        self.reset(RIGHT)

    def reset(self, direction: Direction | None = None) -> None:
        """Возвращает змейку в центр, по умолчанию выбирая случайный курс."""
        self.positions: list[Point] = [self.position]
        self.direction: Direction = direction or choice(
            (UP, DOWN, LEFT, RIGHT)
        )
        self.next_direction: Direction | None = None
        self.queued_direction: Direction | None = None
        self.last: Point | None = None
        self.needs_full_redraw: bool = True
        self.body_changed: bool = True

    @property
    def length(self) -> int:
        """Возвращает количество сегментов змейки вместе с головой."""
        return len(self.positions)

    @property
    def score(self) -> int:
        """Возвращает количество съеденных яблок."""
        return self.length - 1

    def get_speed(self) -> float:
        """Ускоряет змейку всё меньше с каждым следующим яблоком."""
        progress = self.score / (self.score + SPEED_FACTOR)
        return START_SPEED + (MAX_SPEED - START_SPEED) * progress

    def get_head_position(self) -> Point:
        """Возвращает координаты головы змейки."""
        return self.positions[0]

    def update_direction(self) -> None:
        """Обновляет направление движения змейки."""
        if self.next_direction:
            self.direction = self.next_direction
            self.next_direction = self.queued_direction
            self.queued_direction = None

    def move(self) -> None:
        """Перемещает змейку на клетку и запоминает прежний хвост."""
        head_x, head_y = self.get_head_position()
        dx, dy = self.direction
        new_x = (head_x + dx * GRID_SIZE) % BOARD_WIDTH
        new_y = (head_y + dy * GRID_SIZE) % BOARD_HEIGHT
        new_head = (new_x, new_y)
        self.positions.insert(0, new_head)
        # За несколько шагов без отрисовки могут измениться и другие клетки.
        if self.body_changed:
            self.needs_full_redraw = True
        self.last = self.positions.pop()
        self.body_changed = True
        if logger.isEnabledFor(logging.DEBUG):
            wrapped = (
                abs(head_x - new_x) > GRID_SIZE
                or abs(head_y - new_y) > GRID_SIZE
            )
            logger.debug(
                '%s %s -> %s direction=%s score=%d tail_removed=%s',
                'WRAP' if wrapped else 'MOVE', (head_x, head_y), new_head,
                self.direction, self.score, self.last
            )

    def grow(self) -> None:
        """Возвращает в тело последний сегмент после шага."""
        if self.last is not None:
            self.positions.append(self.last)
            self.last = None

    def hit_body(self) -> bool:
        """Проверяет столкновение змейки с собой."""
        head = self.get_head_position()
        if self.positions.count(head) == 1:
            return False
        logger.info('COLLISION head=%s body_index=%d length=%d',
                    head, self.positions.index(head, 1), self.length)
        logger.debug('BODY positions=%s', self.positions)
        return True

    def draw_segment(self, image: pg.Surface, position: Point) -> None:
        """Заменяет сегмент целиком, включая прозрачные углы спрайта."""
        self.layer.fill(TRANSPARENT, image.get_rect(topleft=position))
        self.layer.blit(image, position)

    def draw_body_segment(self, index: int) -> None:
        """Выбирает форму сегмента по его соседям и рисует его."""
        position = self.positions[index]
        front = neighbor_direction(position, self.positions[index - 1])
        back = None
        if index < self.length - 1:
            back = neighbor_direction(position, self.positions[index + 1])
        image = body_sprite(front, back, self.body_color)
        self.draw_segment(image, position)

    def draw_body(self) -> None:
        """После шага перерисовывает только изменившиеся сегменты тела."""
        length = self.length
        if self.needs_full_redraw:
            self.layer.fill(TRANSPARENT)
            for index in range(1, length):
                self.draw_body_segment(index)
            self.drawn_color = self.body_color
            self.needs_full_redraw = False
        else:
            if self.last is not None:
                last_rect = pg.Rect(self.last, (GRID_SIZE, GRID_SIZE))
                self.layer.fill(TRANSPARENT, last_rect)
            if length > 1:
                self.draw_body_segment(1)
            if length > 2 and self.last is not None:
                self.draw_body_segment(length - 1)
        self.body_changed = False

    def draw(self, time_ms: int = 0) -> None:
        """Анимирует голову независимо от частоты движения змейки."""
        if self.drawn_color != self.body_color:
            self.needs_full_redraw = True
        if self.body_changed or self.needs_full_redraw:
            self.draw_body()
            self.drawn_head = None
        blink_phase = time_ms % BLINK_PERIOD_MS
        blink = blink_phase >= BLINK_PERIOD_MS - BLINK_DURATION_MS
        frame = time_ms % TONGUE_PERIOD_MS // TONGUE_FRAME_MS
        tongue = TONGUE_LENGTHS[min(frame, len(TONGUE_LENGTHS) - 1)]
        head = head_sprite(
            self.direction, self.length == 1, blink, tongue, self.body_color
        )
        if head is not self.drawn_head:
            self.draw_segment(head, self.get_head_position())
            self.drawn_head = head
        screen.blit(self.layer, (0, 0))


def handle_keys(
        snake: Snake, key: int, bindings: Mapping[str, int] = DEFAULT_BINDINGS
) -> None:
    """Запоминает до двух поворотов, по одному на каждый шаг."""
    direction = next(
        (turn for name, turn in DIRECTIONS.items() if bindings[name] == key),
        None
    )
    current = snake.next_direction or snake.direction
    if direction:
        logger.debug('INPUT turn=%s current=%s next=%s queued=%s', direction,
                     snake.direction, snake.next_direction,
                     snake.queued_direction)
    if not direction or snake.queued_direction:
        return
    if direction == current or direction == (-current[0], -current[1]):
        return
    if snake.next_direction:
        snake.queued_direction = direction
    else:
        snake.next_direction = direction


def is_name_character(char: str) -> bool:
    """Разрешает в имени буквы, цифры и знак подчёркивания."""
    return char.isalnum() or char == '_'


def is_valid_name(name: str) -> bool:
    """Проверяет длину и символы сохранённого имени."""
    return (
        1 <= len(name) <= MAX_NAME_LENGTH
        and all(is_name_character(char) for char in name)
    )


def load_player_name() -> str:
    """Возвращает последнее подтверждённое имя или пустую строку."""
    try:
        name = PLAYER_FILE.read_text(encoding='utf-8')
    except FileNotFoundError:
        return ''
    except (OSError, UnicodeError):
        logger.warning('Не удалось прочитать имя игрока')
        return ''
    return name if is_valid_name(name) else ''


def save_player_name(name: str) -> None:
    """Запоминает имя игрока независимо от набранных очков."""
    try:
        PLAYER_FILE.parent.mkdir(parents=True, exist_ok=True)
        PLAYER_FILE.write_text(name, encoding='utf-8')
    except (OSError, UnicodeError):
        logger.warning('Не удалось сохранить имя игрока')


def is_bindable(key: object) -> bool:
    """Принимает игровые клавиши, в том числе буквы других раскладок."""
    if type(key) is not int or not 0 < key < 2 ** 31 or key in RESERVED_KEYS:
        return False
    if 128 <= key <= 0xffff:
        return chr(key).isalpha()
    return bool(pg.key.name(key))


def valid_bindings(bindings: object) -> bool:
    """Проверяет полноту раскладки и уникальность клавиш."""
    return (
        isinstance(bindings, dict)
        and bindings.keys() == DEFAULT_BINDINGS.keys()
        and all(is_bindable(key) for key in bindings.values())
        and len(set(bindings.values())) == len(bindings)
    )


def unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Не даёт повторному полю JSON незаметно заменить первое значение."""
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError('Повторяющееся поле в файле рекордов')
    return fields


def load_progress() -> tuple[Scores, Bindings, bool]:
    """Загружает рекорды и клавиши, запрещая запись при неполном чтении."""
    defaults = DEFAULT_BINDINGS.copy()
    try:
        data = SCORES_FILE.read_text(encoding='utf-8')
        scores = json.loads(data, object_pairs_hook=unique_fields)
    except FileNotFoundError:
        logger.info('SCORES first launch')
        return {}, defaults, True
    except (OSError, ValueError, RecursionError):
        logger.exception('SCORES read failed')
        return {}, defaults, False
    if not isinstance(scores, dict):
        logger.warning('SCORES invalid format')
        return {}, defaults, False
    bindings = scores.pop(BINDINGS_FIELD, defaults)
    loaded = valid_bindings(bindings)
    if not loaded:
        logger.warning('SCORES invalid bindings')
        bindings = defaults
    valid_scores = {
        name: score
        for name, score in scores.items()
        if is_valid_name(name)
        and type(score) is int
        and 0 < score < len(CELLS)
    }
    if len(valid_scores) != len(scores):
        logger.warning('SCORES invalid entries')
        loaded = False
    return valid_scores, bindings, loaded


def save_progress(scores: Scores, bindings: Bindings) -> bool:
    """Заменяет файл только после записи всей таблицы вместе с раскладкой."""
    progress: dict[str, int | Bindings] = dict(scores)
    if bindings != DEFAULT_BINDINGS:
        progress[BINDINGS_FIELD] = bindings
    try:
        SCORES_FILE.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(progress, ensure_ascii=False, indent=2)
        temp_file = SCORES_FILE.with_suffix('.tmp')
        temp_file.write_text(data, encoding='utf-8')
        temp_file.replace(SCORES_FILE)
    except (OSError, UnicodeError):
        logger.exception('SCORES write failed')
        return False
    logger.info('SCORES saved')
    return True


class ControlsMenu:
    """Редактирует копию раскладки до подтверждения изменений."""

    def __init__(self, bindings: Bindings) -> None:
        """Выбирает первое действие и запоминает текущую раскладку."""
        self.bindings: Bindings = bindings.copy()
        self.selected: str = CONTROL_ITEMS[0]
        self.waiting: bool = False
        self.notice: str = ''

    def assign(self, key: int) -> None:
        """Меняет клавиши местами, если новая уже используется."""
        if key == pg.K_ESCAPE:
            self.waiting = False
            self.notice = ''
            return
        if not is_bindable(key):
            self.notice = 'Клавиша недоступна. Выбери другую'
            return
        self.notice = ''
        for action, bound in self.bindings.items():
            if key == bound and action != self.selected:
                self.bindings[action] = self.bindings[self.selected]
                other = ACTION_LABELS[action]
                current = ACTION_LABELS[self.selected]
                self.notice = f'«{current}» и «{other}» обменялись клавишами'
                break
        self.bindings[self.selected] = key
        self.waiting = False

    def activate(self) -> Literal['save'] | None:
        """Активирует выбранную строку и сообщает о нажатии «Готово»."""
        self.notice = ''
        self.waiting = self.selected in self.bindings
        if self.selected == 'reset':
            self.bindings = DEFAULT_BINDINGS.copy()
            self.notice = 'Выбраны стандартные клавиши'
        return 'save' if self.selected == 'done' else None

    def handle_event(
            self, event: pg.event.Event
    ) -> Literal['save', 'cancel'] | None:
        """Перемещает выбор и различает подтверждение и отмену."""
        if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            for item, area in CONTROL_BUTTONS.items():
                if area.collidepoint(event.pos):
                    self.selected = item
                    return self.activate()
        if event.type != pg.KEYDOWN:
            return None
        if self.waiting:
            self.assign(event.key)
        elif event.key == pg.K_ESCAPE:
            return 'cancel'
        elif event.key in (pg.K_RETURN, pg.K_KP_ENTER):
            return self.activate()
        elif event.key in (pg.K_UP, pg.K_DOWN):
            index = CONTROL_ITEMS.index(self.selected)
            step = 1 if event.key == pg.K_DOWN else -1
            self.selected = CONTROL_ITEMS[(index + step) % len(CONTROL_ITEMS)]
            self.notice = ''
        return None


class Arcade:
    """Хранит состояние экранов, имя игрока и таблицу рекордов."""

    def __init__(self) -> None:
        """Готовит главное меню и загружает рекорды игроков."""
        self.state: GameState = 'menu'
        self.resume: GameState | None = None
        self.player: str = load_player_name()
        self.name: str = ''
        scores, bindings, loaded = load_progress()
        self.scores: Scores = scores
        self.bindings: Bindings = bindings
        self.controls: ControlsMenu | None = None
        self.pending_keys: Bindings = {}
        self.saved: bool = loaded
        self.elapsed: float = 0.0
        self.animation_ms: int = 0
        self.jungle: Jungle = Jungle()
        self.result: str = ''
        self.new_best: bool = False
        self.caption: str = ''
        self.restart_state: GameState = 'play'

    def set_caption(self, caption: str) -> None:
        """Обновляет заголовок окна при изменении текста."""
        if caption != self.caption:
            pg.display.set_caption(caption)
            self.caption = caption

    def update_timer(self, delta: int) -> None:
        """Отсчитывает время движения или паузы перед новой партией."""
        if self.state in ('play', 'over'):
            self.elapsed += delta
        if self.state == 'play':
            self.animation_ms += delta
        if self.state == 'over' and self.elapsed >= RESTART_DELAY_MS:
            self.state = self.restart_state
            self.elapsed = 0.0
            logger.info('RESTART')

    def update_progress(self, score: int = 0) -> bool:
        """Сверяет обе части файла с диском и сообщает о новом рекорде."""
        best_score = self.scores.get(self.player, 0)
        if self.saved and not self.pending_keys and score <= best_score:
            return False

        stored, keys, loaded = load_progress()
        for name, best in stored.items():
            self.scores[name] = max(best, self.scores.get(name, 0))

        new_best = score > self.scores.get(self.player, 0)
        if new_best:
            self.scores[self.player] = score
        # Не затираем назначения, изменённые в другой копии игры.
        bindings = keys | self.pending_keys
        self.saved = loaded and valid_bindings(bindings)
        if self.saved and (self.scores != stored or bindings != keys):
            self.saved = save_progress(self.scores, bindings)
        if self.saved:
            self.pending_keys.clear()
        return new_best

    def finish(self, score: int, won: bool) -> None:
        """Фиксирует результат до сброса змейки."""
        self.new_best = self.update_progress(score)
        self.result = f'{self.player}  /  {score:04}'
        self.state = 'win' if won else 'over'
        self.restart_state = 'play'
        logger.info('END state=%s score=%d record=%s', self.state, score,
                    self.new_best)
        self.elapsed = 0.0

    def open_menu(self) -> None:
        """Открывает меню или возвращает игрока к прерванной партии."""
        if self.state == 'menu' and self.resume:
            self.state = self.resume
            self.resume = None
        elif self.state in ('play', 'pause', 'over', 'win'):
            if self.state in ('play', 'pause'):
                self.resume = self.state
            self.state = 'menu'

    def lose_focus(self) -> None:
        """Ставит на паузу текущую партию или следующую после поражения."""
        if self.state == 'play':
            self.state = 'pause'
        elif self.state == 'over':
            self.restart_state = 'pause'

    def menu_event(self, event: pg.event.Event) -> bool:
        """Редактирует имя и сообщает о нажатии кнопки меню."""
        if event.type == pg.KEYDOWN:
            if self.state == 'menu' and event.key == pg.K_F1:
                self.controls = ControlsMenu(self.bindings)
            elif event.key == pg.K_ESCAPE:
                self.state = 'menu'
            elif self.state == 'name' and event.key == pg.K_BACKSPACE:
                self.name = self.name[:-1]
            return event.key in (pg.K_RETURN, pg.K_KP_ENTER)
        if self.state == 'name' and event.type == pg.TEXTINPUT:
            for char in event.text:
                if is_name_character(char):
                    self.name = (self.name + char)[:MAX_NAME_LENGTH]
        if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            if self.state == 'menu' and GEAR_BUTTON.collidepoint(event.pos):
                self.controls = ControlsMenu(self.bindings)
            return BUTTON.collidepoint(event.pos)
        return False

    def start_game(self) -> bool:
        """Открывает ввод имени или начинает партию после подтверждения."""
        if self.state != 'name':
            self.name = self.player
            self.state = 'name'
            return False
        if not self.name:
            return False
        if self.player != self.name:
            self.player = self.name
            save_player_name(self.player)
        self.resume = None
        self.state = 'play'
        self.elapsed = 0.0
        return True

    def controls_event(self, event: pg.event.Event) -> None:
        """Применяет настройки только после подтверждения игроком."""
        assert self.controls is not None
        result = self.controls.handle_event(event)
        if result == 'save':
            for action, key in self.controls.bindings.items():
                if key != self.bindings[action]:
                    self.pending_keys[action] = key
            self.bindings = self.controls.bindings
            self.update_progress()
        if result:
            self.controls = None

    def play_key(self, key: int, snake: Snake) -> None:
        """Выполняет игровое действие с учётом текущей раскладки."""
        if key == self.bindings['pause']:
            self.state = 'pause' if self.state == 'play' else 'play'
        elif self.state == 'play' and key == self.bindings['scene']:
            self.jungle.switch(self.animation_ms)
        elif self.state == 'play':
            handle_keys(snake, key, self.bindings)

    def handle_event(self, event: pg.event.Event, snake: Snake) -> bool:
        """Обрабатывает событие и сообщает о начале партии."""
        if self.controls is not None:
            self.controls_event(event)
        elif event.type in (pg.WINDOWFOCUSLOST, pg.WINDOWMINIMIZED):
            self.lose_focus()
        elif (self.state != 'name' and event.type == pg.KEYDOWN
              and event.key == self.bindings['menu']):
            self.open_menu()
        elif self.state in ('menu', 'name', 'win'):
            if self.menu_event(event):
                return self.start_game()
        elif event.type == pg.KEYDOWN and self.state in ('play', 'pause'):
            self.play_key(event.key, snake)
        return False


@lru_cache
def get_font(size: int) -> pg.font.Font:
    """Загружает встроенный шрифт один раз для каждого размера."""
    return pg.font.Font(None, size)


def draw_text(
        text: str, center_y: int, color: Color | pg.Color = WHITE,
        size: int = 24, center_x: int = SCREEN_WIDTH // 2, scale: int = 1
) -> None:
    """Рисует надпись по центру с пиксельным масштабированием."""
    image = get_font(size).render(text, False, color)
    if scale > 1:
        image = pg.transform.scale_by(image, scale)
    screen.blit(image, image.get_rect(center=(center_x, center_y)))


def key_label(key: int) -> str:
    """Возвращает название клавиши для подсказок и экрана управления."""
    return pg.key.name(key, use_compat=False).upper()


def draw_control(menu: ControlsMenu, action: str, mouse: Point) -> None:
    """Выделяет выбранную строку и клавишу, ожидающую переназначения."""
    area = CONTROL_BUTTONS[action]
    selected = menu.selected == action
    hover = area.collidepoint(mouse)
    color = MINT if action == 'done' else BORDER_COLOR
    if selected:
        color = GOLD
        draw_text('>', area.centery, color, 30, area.left - 17)
    elif hover:
        color = WHITE

    if action not in menu.bindings:
        pg.draw.rect(screen, color, area, 3)
        label = 'ПО УМОЛЧАНИЮ' if action == 'reset' else 'ГОТОВО'
        draw_text(label, area.centery, color, 24, area.centerx)
        return

    if selected or hover:
        screen.fill(KEY_BACKGROUND, area)
    waiting = selected and menu.waiting
    label = '...' if waiting else key_label(menu.bindings[action])
    cap = pg.Rect(area.right - 164, area.top + 2, 164, 30)
    pg.draw.rect(screen, color, cap, 2)
    draw_text(label, cap.centery, color, 22, cap.centerx)
    draw_text(ACTION_LABELS[action], area.centery,
              GOLD if selected else WHITE, 26, area.left + 107)


def draw_controls(menu: ControlsMenu) -> None:
    """Рисует настройки управления и подсказки для текущего выбора."""
    draw_text('УПРАВЛЕНИЕ', 48, TITLE_SHADOW, 34, scale=2)
    draw_text('УПРАВЛЕНИЕ', 43, MINT, 34, scale=2)
    mouse = pg.mouse.get_pos()
    for action in CONTROL_ITEMS:
        draw_control(menu, action, mouse)
    if menu.notice:
        draw_text(menu.notice, 368, PINK if menu.waiting else MINT)
    elif menu.waiting:
        draw_text('Нажми новую клавишу', 368, GOLD)
    hint = 'ESC  /  Отмена' if menu.waiting else (
        'Вверх, вниз  /  Выбор      ENTER  /  ОК      ESC  /  Отмена'
    )
    draw_text(hint, 453, BORDER_COLOR, 21)


def draw_gear() -> None:
    """Подсвечивает вход в настройки при наведении мыши."""
    hover = GEAR_BUTTON.collidepoint(pg.mouse.get_pos())
    gear = gear_sprite(hover)
    screen.blit(gear, gear.get_rect(center=GEAR_BUTTON.center))
    draw_text('F1', GEAR_BUTTON.bottom + 5, GOLD if hover else BORDER_COLOR,
              20, GEAR_BUTTON.centerx)
    if hover:
        draw_text('Клавиши', GEAR_BUTTON.centery, GOLD, 22,
                  GEAR_BUTTON.left - 48)


def draw_menu(game: Arcade) -> None:
    """Рисует аркадное меню, ввод имени или экран победы."""
    if game.controls is not None:
        draw_controls(game.controls)
        return
    if game.state == 'menu':
        draw_gear()
    blink = pg.time.get_ticks() // MENU_BLINK_INTERVAL_MS % 2
    entering = game.state == 'name'
    title = 'ПОБЕДА!' if game.state == 'win' else 'SNAKE'
    draw_text(title, 63, TITLE_SHADOW, 27, scale=4)
    draw_text(title, 55, GOLD if game.state == 'win' else MINT, 27, scale=4)
    if entering:
        draw_text(game.name + ('_' if blink else ''), 121, GOLD, 34)
    elif game.state == 'win':
        draw_text(game.result + '  /  100%', 119, MINT, 30)
    else:
        draw_text('И З Г И Б   П И Т О Н А', 115, BORDER_COLOR)
    hover = BUTTON.collidepoint(pg.mouse.get_pos())
    color = WHITE if hover else GOLD
    pg.draw.rect(screen, color, BUTTON, 3)
    draw_text('НАЧАТЬ' if entering else 'ИГРАТЬ', BUTTON.centery, color, 32)
    if blink:
        draw_text('>', BUTTON.centery, MINT, 34, BUTTON.left - 20)
        draw_text('<', BUTTON.centery, MINT, 34, BUTTON.right + 20)
    if entering:
        draw_text('ВВЕДИТЕ ИМЯ', 255, BORDER_COLOR, 30)
        draw_text(f'1–{MAX_NAME_LENGTH} символов: буквы, цифры и _', 292)
        draw_text('ENTER  /  Старт      ESC  /  Назад', 440, MINT)
        return
    draw_leaders(game)


def draw_leaders(game: Arcade) -> None:
    """Показывает лучшие результаты и подсказку для возврата к игре."""
    draw_text('ЛУЧШИЕ ИГРОКИ', 235, BORDER_COLOR, 26)
    leaders = sorted(
        game.scores,
        key=lambda player_name: (-game.scores[player_name], player_name)
    )
    for index, name in enumerate(leaders[:5]):
        color = GOLD if index == 0 else WHITE
        row_y = 267 + index * 28
        draw_text(f'{index + 1:02}', row_y, color, 24, 163)
        draw_text(name, row_y, color)
        draw_text(f'{game.scores[name]:04}', row_y, color, 24, 477)
    if not leaders and game.saved:
        draw_text('Поставьте первый рекорд!', 315)
    if game.result:
        draw_text('Последняя партия: ' + game.result, 412, MINT)
    hint = 'ENTER  /  Играть'
    if game.resume:
        hint = key_label(game.bindings['menu']) + '  /  Вернуться к партии'
    draw_text(hint, 442, BORDER_COLOR)
    if not game.saved:
        draw_text('Изменения пока не сохранены на диске', 465, PINK, 21)


def draw_frame(game: Arcade, snake: Snake, apple: Apple) -> None:
    """Обновляет кадр и выводит счёт в заголовке окна."""
    if game.state in ('play', 'pause'):
        game.jungle.draw(game.animation_ms)
        best = game.scores.get(game.player, 0)
        game.set_caption(
            f'Змейка | {game.player} | SCORE: {snake.score:04} '
            f'| BEST: {best:04}'
        )
        snake.draw(game.animation_ms)
        apple.draw(game.animation_ms)
        if game.state == 'pause':
            screen.fill(BOARD_BACKGROUND_COLOR, (0, 195, SCREEN_WIDTH, 90))
            draw_text('ПАУЗА', 225, GOLD, 30, scale=2)
            pause = key_label(game.bindings['pause'])
            draw_text(f'{pause}  /  Продолжить', 264, MINT)
        return
    screen.fill(BOARD_BACKGROUND_COLOR)
    if game.state == 'over':
        progress = min(1.0, game.elapsed / GAME_OVER_FADE_MS)
        color = pg.Color(BOARD_BACKGROUND_COLOR).lerp(PINK, progress)
        draw_text('GAME OVER', 185, color, 29, scale=3)
        draw_text(game.result, 250, WHITE, 32)
        if game.new_best:
            title = 'ЛИЧНЫЙ РЕКОРД!' if game.saved else 'РЕКОРД СЕАНСА!'
            draw_text(title, 295, GOLD)
    else:
        game.set_caption('Змейка | Изгиб Питона')
        draw_menu(game)


def main() -> None:
    """Запускает основной игровой цикл."""
    pg.init()
    set_window_icon()
    pg.key.start_text_input()

    snake = Snake()
    apple = Apple(snake.positions)
    game = Arcade()

    while True:
        delta = clock.tick(SPEED)
        frame_state = game.state
        for event in pg.event.get():
            if event.type == pg.QUIT:
                logger.info('QUIT state=%s score=%d', game.state, snake.score)
                get_font.cache_clear()
                pg.quit()
                return
            previous = game.state
            if game.handle_event(event, snake):
                snake = Snake()
                apple.randomize_position(snake.positions)
            if previous != game.state:
                logger.info('STATE %s -> %s', previous, game.state)
        # При сворачивании окна и возврате пропускаем задержку кадра.
        game.update_timer(delta if game.state == frame_state else 0)
        interval = MS_PER_SECOND / snake.get_speed()
        if game.state == 'play' and game.elapsed >= interval:
            game.elapsed %= interval
            snake.update_direction()
            snake.move()
            ate_apple = snake.get_head_position() == apple.position
            if ate_apple:
                snake.grow()
                logger.info('EAT score=%d speed=%.2f', snake.score,
                            snake.get_speed())

            won = snake.length == len(CELLS)
            finished = won or snake.hit_body()
            if finished:
                game.finish(snake.score, won)
                snake.reset()
            if ate_apple or finished:
                apple.randomize_position(snake.positions)

        draw_frame(game, snake, apple)
        pg.display.update()


if __name__ == '__main__':
    setup_logging(debug='--debug' in sys.argv[1:])
    logger.info('START grid=%dx%d pygame=%s', GRID_WIDTH, GRID_HEIGHT,
                pg.version.ver)
    try:
        main()
    except Exception:
        logger.exception('CRASH')
        raise
