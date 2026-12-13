import json
import logging
from functools import lru_cache
from logging.handlers import RotatingFileHandler
from pathlib import Path
from random import choice

import pygame

# Константы для размеров поля и сетки:
SCREEN_WIDTH, SCREEN_HEIGHT = 640, 480
GRID_SIZE = 20
GRID_WIDTH = SCREEN_WIDTH // GRID_SIZE
GRID_HEIGHT = SCREEN_HEIGHT // GRID_SIZE

# Направления движения:
UP = (0, -1)
DOWN = (0, 1)
LEFT = (-1, 0)
RIGHT = (1, 0)

# Цвет фона - черный:
BOARD_BACKGROUND_COLOR = (0, 0, 0)

# Цвет границы ячейки
BORDER_COLOR = (93, 216, 228)

# Цвет яблока
APPLE_COLOR = (255, 0, 0)

# Цвет змейки
SNAKE_COLOR = (0, 255, 0)

# Частота кадров и скорость движения в клетках за секунду:
SPEED = 60
START_SPEED = 2
MAX_SPEED = 8
SPEED_FACTOR = 20
CELLS = {(x * GRID_SIZE, y * GRID_SIZE)
         for x in range(GRID_WIDTH) for y in range(GRID_HEIGHT)}
ARROWS = {pygame.K_UP: UP, pygame.K_DOWN: DOWN,
          pygame.K_LEFT: LEFT, pygame.K_RIGHT: RIGHT}
SCORES_FILE = Path.home() / '.the_snake' / 'scores.json'
LOG_FILE = SCORES_FILE.with_name('game.log')
logger = logging.getLogger(__name__)
BUTTON = pygame.Rect(200, 151, 240, 46)
GOLD = (255, 210, 72)
MINT = (99, 255, 143)
WHITE = (229, 241, 255)
PINK = (255, 94, 138)
RESTART_DELAY = 1000

# Настройка игрового окна:
screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT), 0, 32)

# Заголовок окна игрового поля:
pygame.display.set_caption('Змейка')

# Настройка времени:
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


class GameObject:
    """Базовый класс для игровых объектов."""

    def __init__(
            self,
            body_color: tuple[int, int, int] = BOARD_BACKGROUND_COLOR
    ):
        self.position: tuple[int, int] = (
            SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2
        )
        self.body_color = body_color

    def draw(self):
        """Отрисовывает объект на экране."""
        pass


class Apple(GameObject):
    """Класс яблока."""

    def __init__(self, occupied=()):
        super().__init__(APPLE_COLOR)
        self.randomize_position(occupied)

    def randomize_position(self, occupied=()):
        """Выбирает свободную клетку, если поле ещё не заполнено."""
        free = CELLS.difference(occupied)
        if free:
            self.position = choice(tuple(free))
            logger.debug('APPLE position=%s free=%d', self.position, len(free))

    def draw(self):
        """Отрисовывает яблоко на экране."""
        rect = pygame.Rect(self.position, (GRID_SIZE, GRID_SIZE))
        pygame.draw.rect(screen, self.body_color, rect)
        pygame.draw.rect(screen, BORDER_COLOR, rect, 1)


class Snake(GameObject):
    """Класс змейки."""

    def __init__(self):
        super().__init__(SNAKE_COLOR)
        self.length = 1
        self.positions: list[tuple[int, int]] = [self.position]
        self.direction: tuple[int, int] = RIGHT
        self.next_direction: tuple[int, int] | None = None
        self.queued_direction: tuple[int, int] | None = None
        self.last: tuple[int, int] | None = None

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
        """Проверяет столкновение и записывает положение тела до сброса."""
        head = self.get_head_position()
        if head not in self.positions[1:]:
            return False
        logger.info('COLLISION head=%s body_index=%d length=%d positions=%s',
                    head, self.positions.index(head, 1), self.length,
                    self.positions)
        return True

    def draw(self):
        """Отрисовывает змейку и затирает её след."""
        if self.last:
            last_rect = pygame.Rect(self.last, (GRID_SIZE, GRID_SIZE))
            pygame.draw.rect(screen, BOARD_BACKGROUND_COLOR, last_rect)
        for position in self.positions:
            rect = pygame.Rect(position, (GRID_SIZE, GRID_SIZE))
            pygame.draw.rect(screen, self.body_color, rect)
            pygame.draw.rect(screen, BORDER_COLOR, rect, 1)

    def reset(self):
        """Сбрасывает змейку в начальное состояние."""
        self.length = 1
        self.positions = [self.position]
        self.direction = choice([UP, DOWN, LEFT, RIGHT])
        self.next_direction = None
        self.queued_direction = None
        self.last = None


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
    return {name: score for name, score in scores.items()
            if 1 <= len(name) <= 12 and type(score) is int
            and 0 < score < len(CELLS)}


def save_scores(scores):
    """Записывает рекорды и сообщает, удалось ли сохранить файл."""
    try:
        SCORES_FILE.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(scores, ensure_ascii=False, indent=2)
        temp = SCORES_FILE.with_suffix('.tmp')
        temp.write_text(data, encoding='utf-8')
        temp.replace(SCORES_FILE)
    except (OSError, UnicodeError):
        logger.exception('SCORES write failed')
        return False
    logger.info('SCORES saved')
    return True


class Arcade:
    """Хранит состояние экранов, имя игрока и таблицу рекордов."""

    def __init__(self):
        self.state = 'menu'
        self.resume: str | None = None
        self.player = ''
        self.name = ''
        self.scores = load_scores()
        self.saved = True
        self.elapsed = 0.0
        self.result = ''
        self.new_best = False

    def update_timer(self, delta):
        """Отсчитывает время движения или паузы перед новой партией."""
        if self.state in ('play', 'over'):
            self.elapsed += delta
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
        """Обрабатывает одно событие и сообщает о старте новой партии."""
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
            elif self.state == 'play':
                handle_keys(snake, event.key)
        return False


@lru_cache
def get_font(size):
    """Загружает встроенный шрифт один раз для каждого размера."""
    return pygame.font.Font(None, size)


def draw_text(text, y, color=WHITE, size=24, x=SCREEN_WIDTH // 2, scale=1):
    """Рисует надпись по центру с пиксельным масштабированием."""
    image = get_font(size).render(text, False, color)
    if scale > 1:
        image = pygame.transform.scale_by(image, scale)
    screen.blit(image, image.get_rect(center=(x, y)))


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
    leaders = sorted(game.scores, key=lambda n: (-game.scores[n], n))
    for i, name in enumerate(leaders[:5]):
        color = GOLD if i == 0 else WHITE
        y = 267 + i * 28
        draw_text(f'{i + 1:02}', y, color, 24, 163)
        draw_text(name, y, color)
        draw_text(f'{game.scores[name]:04}', y, color, 24, 477)
    if not leaders:
        draw_text('Поставьте первый рекорд!', 315)
    if game.result:
        draw_text('Последняя партия: ' + game.result, 412, MINT)
    hint = 'HOME  /  Вернуться к партии' if game.resume else 'ENTER  /  Играть'
    if not game.saved:
        hint = 'Не удалось сохранить рекорды на диск'
    draw_text(hint, 448, BORDER_COLOR if game.saved else PINK)


def draw_frame(game, snake, apple):
    """Обновляет заголовок и содержимое окна без перекрытия поля счётом."""
    screen.fill(BOARD_BACKGROUND_COLOR)
    if game.state in ('play', 'pause'):
        best = game.scores.get(game.player, 0)
        pygame.display.set_caption(
            f'Змейка | {game.player} | SCORE: {snake.score:04} '
            f'| BEST: {best:04}'
        )
        snake.draw()
        apple.draw()
        if game.state == 'pause':
            screen.fill(BOARD_BACKGROUND_COLOR, (0, 195, SCREEN_WIDTH, 90))
            draw_text('ПАУЗА', 240, GOLD, 30, scale=2)
    elif game.state == 'over':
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
