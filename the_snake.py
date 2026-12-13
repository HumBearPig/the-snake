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

# Настройка игрового окна:
screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT), 0, 32)

# Заголовок окна игрового поля:
pygame.display.set_caption('Змейка')

# Настройка времени:
clock = pygame.time.Clock()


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
        if len(self.positions) > self.length:
            self.last = self.positions.pop()
        else:
            self.last = None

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
    if not direction or snake.queued_direction:
        return
    if direction == current or direction == (-current[0], -current[1]):
        return
    if snake.next_direction:
        snake.queued_direction = direction
    else:
        snake.next_direction = direction


def main():
    """Запускает основной игровой цикл."""
    pygame.init()

    snake = Snake()
    apple = Apple(snake.positions)
    elapsed = 0.0

    while True:
        elapsed += clock.tick(SPEED)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                return
            if event.type == pygame.KEYDOWN:
                handle_keys(snake, event.key)
        interval = 1000 / snake.get_speed()
        if elapsed >= interval:
            elapsed -= interval
            snake.update_direction()
            snake.move(apple.position)
            head = snake.get_head_position()
            if head in snake.positions[1:] or snake.length == len(CELLS):
                snake.reset()
                screen.fill(BOARD_BACKGROUND_COLOR)
                apple.randomize_position(snake.positions)
            elif head == apple.position:
                apple.randomize_position(snake.positions)

        snake.draw()
        apple.draw()
        pygame.display.update()


if __name__ == '__main__':
    main()
