import os
import random

import pgzrun
import pygame
from pgzero.builtins import Rect
from pgzero.screen import Screen

os.environ["SDL_VIDEO_CENTERED"] = "1"  # else resize keeps the placeholder's top-left

WIDTH, HEIGHT = 600, 400
screen = Screen(pygame.display.set_mode((WIDTH, HEIGHT)))

score = 0
basket = Rect(0, HEIGHT - 40, 100, 30)
basket.centerx = WIDTH // 2
apple = Rect(0, 0, 30, 30)

def drop_apple():
    apple.topleft = (random.randint(0, WIDTH - apple.width), 0)

def draw():
    screen.fill("skyblue")
    screen.draw.filled_rect(basket, "brown")
    screen.draw.filled_circle(apple.center, 15, "red")
    screen.draw.text(f"Score: {score}", (10, 10), fontsize=40, color="black")

def update():
    global score
    apple.y += 4 + score                        # apple speeds up as you score
    basket.centerx = pygame.mouse.get_pos()[0]  # basket follows the mouse
    caught = apple.colliderect(basket)
    if caught or apple.y > HEIGHT:
        score = score + 1 if caught else 0      # missed it, start again
        drop_apple()

drop_apple()
pgzrun.go()