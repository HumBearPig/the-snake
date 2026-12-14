import json
import logging
from functools import lru_cache
from itertools import pairwise
from logging.handlers import RotatingFileHandler
from math import hypot, sin
from pathlib import Path
from random import Random, choice

import pygame

# Размеры игрового поля и сетки.
SCREEN_WIDTH, SCREEN_HEIGHT = 640, 480
GRID_SIZE = 20
GRID_WIDTH = SCREEN_WIDTH // GRID_SIZE
GRID_HEIGHT = SCREEN_HEIGHT // GRID_SIZE

# Направления движения.
UP = (0, -1)
DOWN = (0, 1)
LEFT = (-1, 0)
RIGHT = (1, 0)

# Чёрный цвет фона.
BOARD_BACKGROUND_COLOR = (0, 0, 0)

# Цвет границы ячейки.
BORDER_COLOR = (93, 216, 228)

# Цвет яблока.
APPLE_COLOR = (255, 48, 56)

# Цвет змейки.
SNAKE_COLOR = (66, 214, 50)
SCALES = (
    '#084522',
    '#13762D',
    '#24A832',
    SNAKE_COLOR,
    '#82F542',
    '#C6FF83',
)
ANGLES = {RIGHT: 0, UP: 90, LEFT: 180, DOWN: 270}

# Частота кадров и скорость движения в клетках за секунду.
SPEED = 60
START_SPEED = 2
MAX_SPEED = 8
SPEED_FACTOR = 20
CELLS = {
    (column * GRID_SIZE, row * GRID_SIZE)
    for column in range(GRID_WIDTH)
    for row in range(GRID_HEIGHT)
}
ARROWS = {
    pygame.K_UP: UP,
    pygame.K_DOWN: DOWN,
    pygame.K_LEFT: LEFT,
    pygame.K_RIGHT: RIGHT,
}
SCORES_FILE = Path.home() / '.the_snake' / 'scores.json'
LOG_FILE = SCORES_FILE.with_name('game.log')
logger = logging.getLogger(__name__)
BUTTON = pygame.Rect(200, 151, 240, 46)
GOLD = (255, 210, 72)
MINT = (99, 255, 143)
WHITE = (229, 241, 255)
PINK = (255, 94, 138)
RESTART_DELAY = 1000

ASSETS = Path(__file__).resolve().parent / 'assets'
# Центр русла (x, y) и расстояние до берега на каждом изгибе.
STREAM = (
    (334, 273, 3), (354, 277, 5), (368, 281, 7), (353, 285, 8),
    (325, 289, 11), (306, 295, 12), (317, 300, 16), (355, 305, 22),
    (392, 312, 18), (403, 317, 16), (390, 324, 17), (369, 333, 21),
    (369, 338, 23), (396, 347, 32), (430, 357, 40), (460, 366, 40),
    (484, 378, 41), (488, 390, 42), (461, 403, 49), (423, 417, 64),
    (385, 436, 86), (355, 457, 99), (378, 484, 92),
)
# Время с начала разряда в мс и яркость двух вспышек (0–255).
FLASH = (
    (0, 0), (30, 153), (90, 38), (150, 255),
    (250, 115), (450, 38), (800, 0),
)

# Настройка игрового окна.
pygame.display.set_icon(pygame.image.load(ASSETS / 'snake.png'))
screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT), 0, 32)

# Заголовок игрового окна.
pygame.display.set_caption('Змейка')

# Настройка игровых часов.
clock = pygame.time.Clock()


def setup_logging():
    """Ограничивает журнал текущим файлом и двумя архивными копиями."""
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            LOG_FILE, maxBytes=1024 * 1024, backupCount=2, encoding='utf-8'
        )
    except OSError:
        logger.warning('Не удалось открыть журнал', exc_info=True)
        return
    handler.setFormatter(logging.Formatter(
        '%(asctime)s %(levelname)s %(message)s'
    ))
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)


def pixel_art(rows, palette):
    """Собирает прозрачный спрайт из рядов пикселей."""
    image = pygame.Surface((20, 20), pygame.SRCALPHA)
    for pixel_y, row in enumerate(rows):
        for pixel_x, pixel in enumerate(row):
            if pixel != '.':
                image.set_at((pixel_x, pixel_y), palette[int(pixel)])
    return image


@lru_cache
def apple_sprite(frame, color):
    """Рисует яблоко с листом и движущимся бликом."""
    palette = (
        '#670F28', '#A5122F', '#D61F35', color, '#FF7770',
        '#FFF1D6', '#A66937', '#5C3521', '#37AE32', '#ACF64E',
    )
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
    highlight_x = (4, 5, 6, 5)[frame]
    image.fill(palette[5], (highlight_x, 7, 3, 2))
    image.fill(palette[5], (highlight_x - 1, 9, 2, 2))
    if frame == 2:
        image.fill(palette[5], (highlight_x + 1, 6, 1, 4))
    return pygame.transform.scale(image, (GRID_SIZE, GRID_SIZE))


@lru_cache
def head_sprite(direction, is_single, blink, tongue):
    """Поворачивает голову с нужным кадром глаз и язычка."""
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
    ), SCALES)
    if is_single:
        image.fill((0, 0, 0, 0), (0, 0, 1, 20))
    else:
        image.fill(SCALES[3], (0, 5, 2, 10))
    for eye_y in (5, 14):
        image.fill('#101820', (8, eye_y, 6, 1))
        if not blink:
            pygame.draw.rect(image, '#101820', (8, eye_y - 3, 6, 6),
                             border_radius=2)
            image.fill('#FFFFFF', (9, eye_y - 2, 4, 4))
            image.fill('#101820', (11, eye_y - 1, 2, 3))
    if tongue:
        image.fill(PINK, (16, 9, tongue, 2))
        image.set_at((16 + tongue, 8), PINK)
        image.set_at((16 + tongue, 11), PINK)
    image = pygame.transform.rotate(image, ANGLES[direction])
    return pygame.transform.scale(image, (GRID_SIZE, GRID_SIZE))


def draw_corner(image, front, back, gradient):
    """Рисует четверть кольца с градиентом прямого сегмента."""
    center_x = 20 if RIGHT in (front, back) else 0
    center_y = 20 if DOWN in (front, back) else 0
    if not center_y:
        gradient = gradient[::-1]
    for pixel_y in range(20):
        for pixel_x in range(20):
            radius = hypot(pixel_x + 0.5 - center_x, pixel_y + 0.5 - center_y)
            if 2 <= radius < 18:
                image.set_at((pixel_x, pixel_y), gradient[17 - int(radius)])


@lru_cache
def body_sprite(front, back, color):
    """Создаёт прямой сегмент, изгиб или заострённый кончик хвоста."""
    image = pygame.Surface((20, 20), pygame.SRCALPHA)
    palette = (*SCALES[:3], color, *SCALES[4:])
    gradient = [
        palette[int(color_index)] for color_index in '0454433333322210'
    ]
    if back is None:
        for pixel_x in range(20):
            height = 1 + pixel_x * 7 // 19
            for pixel_y in range(10 - height, 10 + height):
                shade = (pixel_y + height - 10) * 8 // height
                image.set_at((pixel_x, pixel_y), gradient[shade])
        image = pygame.transform.rotate(image, ANGLES[front])
    elif front == (-back[0], -back[1]):
        for row, shade in enumerate(gradient, 2):
            inset = max(0, 5 - row, row - 14)
            image.fill(shade, (inset, row, 20 - 2 * inset, 1))
        image.fill(palette[1], (0, 5, 1, 10))
        image.fill(palette[5], (4, 5, 5, 1))
        if front[1]:
            image = pygame.transform.rotate(image, 90)
    else:
        draw_corner(image, front, back, gradient)
    return pygame.transform.scale(image, (GRID_SIZE, GRID_SIZE))


def neighbor_direction(start, end):
    """Определяет направление к соседу с учётом перехода через край."""
    delta_x = (end[0] - start[0]) % SCREEN_WIDTH
    delta_y = (end[1] - start[1]) % SCREEN_HEIGHT
    if delta_x:
        return RIGHT if delta_x == GRID_SIZE else LEFT
    return DOWN if delta_y == GRID_SIZE else UP


def load_image(name):
    """Загружает фон или карту света в формате игрового окна."""
    return pygame.image.load(ASSETS / name).convert()


class Jungle:
    """Рисует три фоновые сцены по игровому времени."""

    def __init__(self):
        """Загружает фоны и готовит кадры молний и блики на воде."""
        self.amber = load_image('amber.png')
        self.sunlight = load_image('sunlight.png')
        # На тёмных силуэтах переднего плана лучи почти не видны.
        self.canopy = self.amber.copy()
        self.canopy.blit(self.amber, (0, 0),
                         special_flags=pygame.BLEND_RGB_ADD)
        self.teal = load_image('teal.png')
        self.indigo = load_image('indigo.png')
        self.flashes = []
        for number in range(1, 4):
            lit_background = self.indigo.copy()
            lit_background.blit(
                load_image(f'flash{number}.png'), (0, 0),
                special_flags=pygame.BLEND_RGB_ADD
            )
            self.flashes.append(lit_background)

        # Отдельный генератор не влияет на появление яблок.
        water = Random(42)
        self.ripples = [
            (
                water.uniform(0, len(STREAM) - 1),
                water.uniform(-0.8, 0.8),
                water.uniform(1.2, 2.0),
            )
            for _ in range(170)
        ]
        self.frame = pygame.Surface(screen.get_size()).convert()
        self.scenes = ((self.sun, 85), (self.stream, 85), (self.storm, 1))
        self.index = 0
        self.start_ms = 0
        self.next_frame = 0

    def switch(self, time_ms):
        """Переключает фон, начиная его анимацию с первого кадра."""
        self.index = (self.index + 1) % len(self.scenes)
        self.start_ms = time_ms
        self.next_frame = time_ms

    def draw(self, time_ms):
        """Обновляет медленные сцены реже, чем короткие вспышки."""
        if time_ms >= self.next_frame:
            render, interval = self.scenes[self.index]
            render(time_ms - self.start_ms)
            self.next_frame = time_ms + interval
        screen.blit(self.frame, (0, 0))

    def sun(self, time_ms):
        """Меняет наклон лучей и положение пятен света под кронами."""
        angle = sin(time_ms / 5300)
        width = round(SCREEN_WIDTH * (1 + 0.22 * angle))
        rays = pygame.transform.smoothscale(
            self.sunlight, (width, SCREEN_HEIGHT)
        )
        # Просвет в кроне остаётся на месте, тени на земле смещаются.
        offset = round(0.86 * (SCREEN_WIDTH - width))
        rays.set_alpha(round(205 + 50 * sin(time_ms / 2100)))
        self.frame.fill(BOARD_BACKGROUND_COLOR)
        self.frame.blit(rays, (offset, 0))
        self.frame.blit(self.canopy, (0, 0),
                        special_flags=pygame.BLEND_RGB_MULT)
        self.frame.blit(self.amber, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

    def stream(self, time_ms):
        """Ведёт блики от истока к переднему плану между берегами."""
        self.frame.fill(BOARD_BACKGROUND_COLOR)
        seconds = time_ms / 1000
        for start, side, speed in self.ripples:
            distance = (start + seconds * speed) % (len(STREAM) - 1)
            segment_index = int(distance)
            segment_start = STREAM[segment_index]
            segment_end = STREAM[segment_index + 1]
            progress = distance - segment_index
            ripple_x, ripple_y, radius = (
                pygame.math.lerp(start_value, end_value, progress)
                for start_value, end_value in zip(segment_start, segment_end)
            )
            ripple_x += side * radius
            shine = (1 + sin(distance * 2 + side * 19)) / 2
            width = round(2 + radius * (0.12 + 0.19 * shine))
            light = round(5 + 13 * shine)
            ripple = pygame.Rect(0, 0, width, 1 + round(radius / 32))
            ripple.center = ripple_x, ripple_y
            pygame.draw.ellipse(self.frame, (3, light, light), ripple)
            if shine > 0.7:
                color = (light, light * 2, light * 2)
                self.frame.fill(
                    color, (ripple_x - width / 4, ripple_y, width / 2, 1)
                )
        self.frame.blit(self.teal, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

    def storm(self, time_ms):
        """Показывает молнию через 1,5 с, затем каждые 8 с."""
        self.frame.blit(self.indigo, (0, 0))
        number, phase = divmod(time_ms - 1500, 8000)
        for (start, low), (end, high) in pairwise(FLASH):
            if start <= phase < end:
                ratio = (phase - start) / (end - start)
                flash = self.flashes[number % len(self.flashes)]
                flash.set_alpha(round(pygame.math.lerp(low, high, ratio)))
                self.frame.blit(flash, (0, 0))
                break


class GameObject:
    """Базовый класс для игровых объектов."""

    def __init__(
            self,
            body_color: tuple[int, int, int] = BOARD_BACKGROUND_COLOR
    ):
        """Задаёт цвет и помещает объект в центр поля."""
        self.position: tuple[int, int] = (
            SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2
        )
        self.body_color = body_color

    def draw(self):
        """Отрисовывает объект на экране."""
        pass


class Apple(GameObject):
    """Яблоко, которое появляется в свободной клетке поля."""

    def __init__(self, occupied_cells=()):
        """Задаёт цвет и начальное положение яблока."""
        super().__init__(APPLE_COLOR)
        self.randomize_position(occupied_cells)

    def randomize_position(self, occupied_cells=()):
        """Выбирает свободную клетку, если поле ещё не заполнено."""
        free_cells = CELLS.difference(occupied_cells)
        if free_cells:
            self.position = choice(tuple(free_cells))
            logger.debug(
                'APPLE position=%s free=%d', self.position, len(free_cells)
            )

    def draw(self, time_ms=0):
        """Проводит блик по яблоку раз в две секунды."""
        frame = time_ms % 2000 // 90
        image = apple_sprite(frame if frame < 4 else 0, self.body_color)
        screen.blit(image, self.position)


class Snake(GameObject):
    """Змейка, которая растёт после каждого съеденного яблока."""

    def __init__(self):
        """Создаёт змейку из одной клетки и слой для её отрисовки."""
        super().__init__(SNAKE_COLOR)
        self.length = 1
        self.positions: list[tuple[int, int]] = [self.position]
        self.direction: tuple[int, int] = RIGHT
        self.next_direction: tuple[int, int] | None = None
        self.queued_direction: tuple[int, int] | None = None
        self.last: tuple[int, int] | None = None
        self.layer = pygame.Surface(screen.get_size(), pygame.SRCALPHA)

    @property
    def score(self):
        """Возвращает количество съеденных яблок."""
        return self.length - 1

    def get_speed(self):
        """Ускоряет змейку всё меньше с каждым следующим яблоком."""
        progress = self.score / (self.score + SPEED_FACTOR)
        return START_SPEED + (MAX_SPEED - START_SPEED) * progress

    def get_head_position(self):
        """Возвращает координаты головы змейки."""
        return self.positions[0]

    def update_direction(self):
        """Обновляет направление движения змейки."""
        if self.next_direction:
            self.direction = self.next_direction
            self.next_direction = self.queued_direction
            self.queued_direction = None

    def move(self, apple_position=None):
        """Перемещает змейку, сохраняя хвост при съедании яблока."""
        head = self.get_head_position()
        new_head = (
            (head[0] + self.direction[0] * GRID_SIZE) % SCREEN_WIDTH,
            (head[1] + self.direction[1] * GRID_SIZE) % SCREEN_HEIGHT
        )
        self.positions.insert(0, new_head)
        if new_head == apple_position:
            self.length += 1
            logger.info('EAT score=%d speed=%.2f', self.score,
                        self.get_speed())
        if len(self.positions) > self.length:
            self.last = self.positions.pop()
        else:
            self.last = None
        wrapped = (abs(head[0] - new_head[0]) > GRID_SIZE
                   or abs(head[1] - new_head[1]) > GRID_SIZE)
        logger.debug('%s %s -> %s direction=%s score=%d tail_removed=%s',
                     'WRAP' if wrapped else 'MOVE', head, new_head,
                     self.direction, self.score, self.last)

    def hit_body(self):
        """Проверяет столкновение змейки с собой."""
        head = self.get_head_position()
        if head not in self.positions[1:]:
            return False
        logger.info('COLLISION head=%s body_index=%d length=%d positions=%s',
                    head, self.positions.index(head, 1), self.length,
                    self.positions)
        return True

    def draw_segment(self, image, position):
        """Заменяет сегмент целиком, включая прозрачные углы спрайта."""
        self.layer.fill((0, 0, 0, 0), image.get_rect(topleft=position))
        self.layer.blit(image, position)

    def draw(self, time_ms=0):
        """Стирает след хвоста и рисует змейку на прозрачном слое."""
        if self.last:
            last_rect = pygame.Rect(self.last, (GRID_SIZE, GRID_SIZE))
            self.layer.fill((0, 0, 0, 0), last_rect)
        blink = time_ms % 4100 >= 3980
        tongue = (1, 3, 3, 1, 0)[min(4, time_ms % 2700 // 65)]
        head = head_sprite(self.direction, self.length == 1, blink, tongue)
        self.draw_segment(head, self.get_head_position())
        for index, position in enumerate(self.positions[1:], 1):
            front = neighbor_direction(position, self.positions[index - 1])
            back = None
            if index < len(self.positions) - 1:
                back = neighbor_direction(position, self.positions[index + 1])
            image = body_sprite(front, back, self.body_color)
            self.draw_segment(image, position)
        screen.blit(self.layer, (0, 0))

    def reset(self):
        """Сбрасывает змейку в начальное состояние."""
        self.length = 1
        self.positions = [self.position]
        self.direction = choice([UP, DOWN, LEFT, RIGHT])
        self.next_direction = None
        self.queued_direction = None
        self.last = None
        self.layer.fill((0, 0, 0, 0))


def handle_keys(snake, key):
    """Запоминает до двух поворотов, по одному на каждый шаг."""
    direction = ARROWS.get(key)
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


def load_scores():
    """Читает личные рекорды из локального файла."""
    try:
        scores = json.loads(SCORES_FILE.read_text(encoding='utf-8'))
    except FileNotFoundError:
        logger.info('SCORES first launch')
        return {}
    except (OSError, ValueError):
        logger.exception('SCORES read failed')
        return {}
    if not isinstance(scores, dict):
        logger.warning('SCORES invalid format')
        return {}
    return {
        name: score
        for name, score in scores.items()
        if 1 <= len(name) <= 12
        and type(score) is int
        and 0 < score < len(CELLS)
    }


def save_scores(scores):
    """Записывает рекорды и сообщает, удалось ли сохранить файл."""
    try:
        SCORES_FILE.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(scores, ensure_ascii=False, indent=2)
        temp_file = SCORES_FILE.with_suffix('.tmp')
        temp_file.write_text(data, encoding='utf-8')
        temp_file.replace(SCORES_FILE)
    except (OSError, UnicodeError):
        logger.exception('SCORES write failed')
        return False
    logger.info('SCORES saved')
    return True


class Arcade:
    """Хранит состояние экранов, имя игрока и таблицу рекордов."""

    def __init__(self):
        """Готовит главное меню и загружает рекорды игроков."""
        self.state = 'menu'
        self.resume: str | None = None
        self.player = ''
        self.name = ''
        self.scores = load_scores()
        self.saved = True
        self.elapsed = 0.0
        self.animation_ms = 0
        self.jungle = Jungle()
        self.result = ''
        self.new_best = False

    def update_timer(self, delta):
        """Отсчитывает время движения или паузы перед новой партией."""
        if self.state in ('play', 'over'):
            self.elapsed += delta
        if self.state == 'play':
            self.animation_ms += delta
        if self.state == 'over' and self.elapsed >= RESTART_DELAY:
            self.state = 'play'
            self.elapsed = 0.0
            logger.info('RESTART')

    def finish(self, score, won):
        """Фиксирует результат до сброса змейки."""
        self.new_best = score > self.scores.get(self.player, 0)
        if self.new_best:
            self.scores[self.player] = score
            self.saved = save_scores(self.scores)
        self.result = f'{self.player}  /  {score:04}'
        self.state = 'win' if won else 'over'
        logger.info('END state=%s score=%d record=%s', self.state, score,
                    self.new_best)
        self.elapsed = 0.0

    def open_menu(self):
        """Открывает меню или возвращает игрока к прерванной партии."""
        if self.state == 'menu' and self.resume:
            self.state = self.resume
            self.resume = None
        elif self.state in ('play', 'pause', 'over', 'win'):
            if self.state in ('play', 'pause'):
                self.resume = self.state
            self.state = 'menu'

    def menu_event(self, event):
        """Редактирует имя и сообщает о нажатии кнопки меню."""
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.state = 'menu'
            elif self.state == 'name' and event.key == pygame.K_BACKSPACE:
                self.name = self.name[:-1]
            return event.key in (pygame.K_RETURN, pygame.K_KP_ENTER)
        if self.state == 'name' and event.type == pygame.TEXTINPUT:
            for char in event.text:
                if char.isalnum() or char == '_':
                    self.name = (self.name + char)[:12]
        if event.type == pygame.MOUSEBUTTONDOWN:
            return event.button == 1 and BUTTON.collidepoint(event.pos)
        return False

    def handle_event(self, event, snake):
        """Обрабатывает событие и сообщает о начале партии."""
        if event.type == pygame.KEYDOWN and event.key == pygame.K_HOME:
            self.open_menu()
        elif self.state in ('menu', 'name', 'win'):
            if self.menu_event(event):
                if self.state != 'name':
                    self.name = self.player
                    self.state = 'name'
                elif self.name:
                    self.player = self.name
                    self.resume = None
                    self.state = 'play'
                    self.elapsed = 0.0
                    return True
        elif event.type == pygame.KEYDOWN and self.state != 'over':
            if event.key == pygame.K_PAUSE:
                self.state = 'pause' if self.state == 'play' else 'play'
            elif event.key == pygame.K_F2 and self.state == 'play':
                self.jungle.switch(self.animation_ms)
            elif self.state == 'play':
                handle_keys(snake, event.key)
        return False


@lru_cache
def get_font(size):
    """Загружает встроенный шрифт один раз для каждого размера."""
    return pygame.font.Font(None, size)


def draw_text(
        text, center_y, color=WHITE, size=24, center_x=SCREEN_WIDTH // 2,
        scale=1
):
    """Рисует надпись по центру с пиксельным масштабированием."""
    image = get_font(size).render(text, False, color)
    if scale > 1:
        image = pygame.transform.scale_by(image, scale)
    screen.blit(image, image.get_rect(center=(center_x, center_y)))


def draw_menu(game):
    """Рисует аркадное меню, ввод имени или экран победы."""
    blink = pygame.time.get_ticks() // 450 % 2
    entering = game.state == 'name'
    title = 'ПОБЕДА!' if game.state == 'win' else 'SNAKE'
    draw_text(title, 63, (16, 75, 87), 27, scale=4)
    draw_text(title, 55, GOLD if game.state == 'win' else MINT, 27, scale=4)
    if entering:
        draw_text(game.name + ('_' if blink else ''), 121, GOLD, 34)
    elif game.state == 'win':
        draw_text(game.result + '  /  100%', 119, MINT, 30)
    else:
        draw_text('И З Г И Б   П И Т О Н А', 115, BORDER_COLOR)
    hover = BUTTON.collidepoint(pygame.mouse.get_pos())
    color = WHITE if hover else GOLD
    pygame.draw.rect(screen, color, BUTTON, 3)
    draw_text('НАЧАТЬ' if entering else 'ИГРАТЬ', BUTTON.centery, color, 32)
    if blink:
        draw_text('>', BUTTON.centery, MINT, 34, BUTTON.left - 20)
        draw_text('<', BUTTON.centery, MINT, 34, BUTTON.right + 20)
    if entering:
        draw_text('ВВЕДИТЕ ИМЯ', 255, BORDER_COLOR, 30)
        draw_text('1–12 символов: буквы, цифры и _', 292)
        draw_text('ENTER  /  Старт      ESC  /  Назад', 440, MINT)
        return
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
    if not leaders:
        draw_text('Поставьте первый рекорд!', 315)
    if game.result:
        draw_text('Последняя партия: ' + game.result, 412, MINT)
    hint = 'HOME  /  Вернуться к партии' if game.resume else 'ENTER  /  Играть'
    if not game.saved:
        hint = 'Не удалось сохранить рекорды на диск'
    draw_text(hint, 448, BORDER_COLOR if game.saved else PINK)


def draw_frame(game, snake, apple):
    """Обновляет кадр и выводит счёт в заголовке окна."""
    if game.state in ('play', 'pause'):
        game.jungle.draw(game.animation_ms)
        best = game.scores.get(game.player, 0)
        pygame.display.set_caption(
            f'Змейка | {game.player} | SCORE: {snake.score:04} '
            f'| BEST: {best:04}'
        )
        snake.draw(game.animation_ms)
        apple.draw(game.animation_ms)
        if game.state == 'pause':
            screen.fill(BOARD_BACKGROUND_COLOR, (0, 195, SCREEN_WIDTH, 90))
            draw_text('ПАУЗА', 240, GOLD, 30, scale=2)
        return
    screen.fill(BOARD_BACKGROUND_COLOR)
    if game.state == 'over':
        draw_text('GAME OVER', 185, PINK, 29, scale=3)
        draw_text(game.result, 250, WHITE, 32)
        if game.new_best:
            draw_text('ЛИЧНЫЙ РЕКОРД!', 295, GOLD)
    else:
        pygame.display.set_caption('Змейка | Изгиб Питона')
        draw_menu(game)


def main():
    """Запускает основной игровой цикл."""
    pygame.init()
    pygame.key.start_text_input()

    snake = Snake()
    apple = Apple(snake.positions)
    game = Arcade()

    while True:
        delta = clock.tick(SPEED)
        game.update_timer(delta)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                logger.info('QUIT state=%s score=%d', game.state, snake.score)
                get_font.cache_clear()
                pygame.quit()
                return
            previous = game.state
            if game.handle_event(event, snake):
                snake = Snake()
                apple.randomize_position(snake.positions)
            if previous != game.state:
                logger.info('STATE %s -> %s', previous, game.state)
        interval = 1000 / snake.get_speed()
        if game.state == 'play' and game.elapsed >= interval:
            game.elapsed %= interval
            snake.update_direction()
            snake.move(apple.position)
            head = snake.get_head_position()
            won = snake.length == len(CELLS)
            if won or snake.hit_body():
                game.finish(snake.score, won)
                snake.reset()
                screen.fill(BOARD_BACKGROUND_COLOR)
                apple.randomize_position(snake.positions)
            elif head == apple.position:
                apple.randomize_position(snake.positions)

        draw_frame(game, snake, apple)
        pygame.display.update()


if __name__ == '__main__':
    setup_logging()
    logger.info('START grid=%dx%d pygame=%s', GRID_WIDTH, GRID_HEIGHT,
                pygame.version.ver)
    try:
        main()
    except Exception:
        logger.exception('CRASH')
        raise
