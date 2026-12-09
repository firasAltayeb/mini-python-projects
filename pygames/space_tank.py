#!/usr/bin/env python
import os
import random
import pygame
import math

# 1. GAME SETTINGS & CONSTANTS
SCREENRECT = pygame.Rect(0, 0, 960, 720)
SCORE = 0
WEAPON_UPGRADE_THRESHOLD = 10
ENEMY_SKIN_THRESHOLD = 15
      
# Baseline enemy tuning at tier 0. Each weapon upgrade tier makes aliens
# faster, spawn sooner, bomb more often and take an extra hit to destroy.
ALIEN_BASE_SPEED = 9
ALIEN_BASE_SPAWN_DELAY = 12
ALIEN_BASE_BOMB_ODDS = 12
# Weapon upgrade ladder. Each entry is (name, muzzles) where a muzzle is a
# (player rect anchor, angle in degrees) pair. 0 = straight up, positive
# angles tilt right, 180 = straight down.
WEAPON_LEVELS = [
    ("Single", [("midtop", 0)]),
    ("Twin", [("topleft", 0), ("topright", 0)]),
    ("Spread", [("midtop", 0), ("topleft", -20), ("topright", 20)]),
    ("Quad", [("topleft", 0), ("topright", 0),
              ("topleft", -30), ("topright", 30)]),
    ("Burst", [("midtop", 0), ("topleft", -15), ("topright", 15),
               ("topleft", -40), ("topright", 40)]),
    ("Flak", [("midtop", 0), ("topleft", -15), ("topright", 15),
              ("topleft", -40), ("topright", 40),
              ("topleft", -65), ("topright", 65)]),
    ("Sentry", [("midtop", 0), ("topleft", -15), ("topright", 15),
                ("topleft", -40), ("topright", 40),
                ("topleft", -65), ("topright", 65),
                ("midbottom", 180)]),
    ("Omega", [("center", angle) for angle in range(0, 360, 30)
               if angle not in (90, 270)]),
]


def weapon_for_score(score):
    """Returns (level number, name, muzzles) for the current score."""
    index = min(score // WEAPON_UPGRADE_THRESHOLD, len(WEAPON_LEVELS) - 1)
    name, muzzles = WEAPON_LEVELS[index]
    return index + 1, name, muzzles


def difficulty_for_score(score):
    """Returns (alien speed, spawn delay, bomb odds, alien health).

    Difficulty steps up in lockstep with the weapon upgrade tiers, so every
    time the player gets a stronger gun the aliens get harder to kill. It
    stops climbing once the weapon ladder tops out.
    """
    tier = min(score // WEAPON_UPGRADE_THRESHOLD, len(WEAPON_LEVELS) - 1)
    speed = ALIEN_BASE_SPEED + tier
    spawn_delay = max(6, ALIEN_BASE_SPAWN_DELAY - tier // 2)
    bomb_odds = max(4, ALIEN_BASE_BOMB_ODDS - tier)
    health = 1 + tier // 2
    return speed, spawn_delay, bomb_odds, health

# 2. HELPER FUNCTIONS FOR ASSETS
def load_image(file_name, width=32, height=32, color=(255, 0, 0)):
    """Loads an image or creates a colorful placeholder if not found."""
    try:
        import pygame.examples
        main_dir = os.path.dirname(pygame.examples.__file__)
        file_path = os.path.join(main_dir, "data", file_name)
        return pygame.image.load(file_path).convert_alpha()
    except Exception:
        surface = pygame.Surface((width, height), pygame.SRCALPHA)
        pygame.draw.rect(surface, color, (0, 0, width, height))
        return surface

def load_sound(file_name):
    """Loads a sound file safely without scoping crashes."""
    try:
        if not pygame.mixer or not pygame.mixer.get_init():
            return None
        import pygame.examples
        main_dir = os.path.dirname(pygame.examples.__file__)
        file_path = os.path.join(main_dir, "data", file_name)
        return pygame.mixer.Sound(file_path)
    except Exception:
        return None

# Ship assets ordered from least to most threatening.
ENEMY_SKIN_ASSETS = [
    "Scout.png",
    "Fighter.png",
    "Frigate.png",
    "Bomber.png",
    "Support.png",
    "Torpedo.png",
    "Battlecruiser.png",
    "Dreadnought.png",
]
# Per-ship stats: (hp, speed_multiplier, spawn_delay_multiplier).
# Higher spawn_delay_multiplier = rarer spawns. Lower speed_multiplier = slower.
ENEMY_SKIN_STATS = {
    0: (1,  1.0, 1.0),   # Scout         — fast, frequent
    1: (1,  1.0, 1.0),   # Fighter       — fast, frequent
    2: (3,  0.8, 1.5),   # Frigate       — slightly slower, less frequent
    3: (3,  0.8, 1.5),   # Bomber        — slightly slower, less frequent
    4: (3,  0.8, 1.5),   # Support       — slightly slower, less frequent
    5: (3,  0.8, 1.5),   # Torpedo       — slightly slower, less frequent
    6: (5,  0.6, 2.0),   # Battlecruiser — slow, rare
    7: (10, 0.4, 3.0),   # Dreadnought   — very slow, very rare
}
ALIEN_SPRITE_SIZE = 160
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def load_alien_skins():
    """Load ship images from assets/ and return [frame1, frame2] pairs.

    Frame 2 is a horizontal flip of frame 1 for a subtle wobble animation.
    """
    assets_dir = os.path.join(SCRIPT_DIR, "assets")
    print(f"Looking for skins in: {assets_dir}")
    print(f"Directory exists: {os.path.isdir(assets_dir)}")
    if os.path.isdir(assets_dir):
        print(f"Files found: {os.listdir(assets_dir)}")
    skins = []
    for filename in ENEMY_SKIN_ASSETS:
        path = os.path.join(assets_dir, filename)
        try:
            img = pygame.image.load(path).convert_alpha()
            img = pygame.transform.scale(img, (ALIEN_SPRITE_SIZE, ALIEN_SPRITE_SIZE))
            # Crop transparent padding so the hitbox matches the visible art.
            bounds = img.get_bounding_rect()
            img = img.subsurface(bounds).copy()
        except Exception as e:
            print(f"Failed to load skin: {path!r} — {e}")
            img = pygame.Surface((ALIEN_SPRITE_SIZE, ALIEN_SPRITE_SIZE), pygame.SRCALPHA)
            pygame.draw.rect(img, (255, 0, 0), img.get_rect())
        frame2 = pygame.transform.flip(img, True, False)
        skins.append([img, frame2])
    return skins


# -------------------------------------------------------------------
# 3. GAME OBJECTS (SPRITES)
# -------------------------------------------------------------------

class Player(pygame.sprite.Sprite):
    speed = 10
    bounce = 24
    images = []

    def __init__(self):
        super().__init__(self.containers)
        self.image = self.images[0]
        self.rect = self.image.get_rect(midbottom=SCREENRECT.midbottom)
        self.rect.inflate_ip(-self.rect.width // 2, -self.rect.height // 2)
        self.reloading = 0
        self.origtop = self.rect.top
        self.facing = -1

    def move(self, dx, dy):
        if dx:
            self.facing = dx
        self.rect.move_ip(dx * self.speed, dy * self.speed)
        self.rect = self.rect.clamp(SCREENRECT)
        if dx < 0:
            self.image = self.images[0]
        elif dx > 0:
            self.image = self.images[1]


class Alien(pygame.sprite.Sprite):
    animcycle = 12
    images = []
    skin_sets = []  # filled in main() via generate_alien_skins()

    def __init__(self):
        super().__init__(self.containers)
        speed, _, _, health = difficulty_for_score(SCORE)
        self.health = health
        self.skin_idx = -1
        # Pick a skin based on the current score tier.
        if self.skin_sets:
            idx = (SCORE // ENEMY_SKIN_THRESHOLD) % len(self.skin_sets)
            self.skin_idx = idx
            self.base_images = self.skin_sets[idx]
            if idx in ENEMY_SKIN_STATS:
                hp, speed_mult, _ = ENEMY_SKIN_STATS[idx]
                self.health = hp
                speed = int(speed * speed_mult)
        else:
            self.base_images = Alien.images
        self._refresh_images()
        self.image = self.images[0]
        self.rect = self.image.get_rect()
        self.facing = random.choice((-1, 1)) * speed
        self.frame = 0
        self.bottom_spawned = False
        self._place()

    def _place(self):
        """Picks a spawn area; tougher aliens get more dangerous entries."""
        max_left = SCREENRECT.right - self.rect.width

        # After score 100, some aliens enter from the sides in the bottom half.
        if SCORE >= 100 and random.random() < 0.4:
            if self.facing < 0:
                self.rect.right = SCREENRECT.right
            else:
                self.rect.left = SCREENRECT.left
            self.rect.top = random.randint(SCREENRECT.height // 2, SCREENRECT.height - self.rect.height)
            self.bottom_spawned = True
            return

        # Always enter from the edge they are travelling away from.
        if self.facing < 0:
            self.rect.right = SCREENRECT.right
        else:
            self.rect.left = SCREENRECT.left

        if self.health >= 4:
            # Veterans drop straight into the upper battlefield, no warning.
            self.rect.left = random.randint(SCREENRECT.left, max_left)
            self.rect.top = random.randint(SCREENRECT.top, SCREENRECT.height // 2)
        elif self.health == 3:
            # Side entry already a third of the way down.
            self.rect.top = random.randint(SCREENRECT.top, SCREENRECT.height // 3)
        elif self.health == 2:
            # Anywhere along the top edge instead of just the corners.
            self.rect.left = random.randint(SCREENRECT.left, max_left)

    def _refresh_images(self):
        """Armoured aliens get a blue tint that fades as they take damage."""
        armour = self.health - 1
        if armour <= 0:
            self.images = self.base_images
            return
        tint = (0, min(40 * armour, 120), min(80 * armour, 200))
        self.images = []
        for base in self.base_images:
            shaded = base.copy()
            shaded.fill(tint, special_flags=pygame.BLEND_RGB_ADD)
            self.images.append(shaded)

    def hit(self, damage):
        """Applies damage and returns True when the alien is destroyed."""
        self.health -= damage
        if self.health > 0:
            self._refresh_images()
            return False
        return True

    def update(self):
        self.rect.move_ip(self.facing, 0)
        if not SCREENRECT.contains(self.rect):
            self.facing = -self.facing
            self.rect.top = self.rect.bottom + 1
            self.rect = self.rect.clamp(SCREENRECT)
        self.frame += 1
        self.image = self.images[self.frame // self.animcycle % 2]
        # Keep hitbox matched to the current frame's image size.
        center = self.rect.center
        self.rect = self.image.get_rect(center=center)


class Explosion(pygame.sprite.Sprite):
    defaultlife = 12
    animcycle = 3
    blastframes = 6  # How long the fireball can still hurt the player.
    images = []
    blast_containers = ()

    def __init__(self, actor, deadly=False):
        super().__init__(self.containers)
        self.image = self.images[0]
        self.rect = self.image.get_rect(center=actor.rect.center)
        self.life = self.defaultlife
        self.deadly = deadly
        if deadly:
            self.add(self.blast_containers)

    def update(self):
        self.life -= 1
        self.image = self.images[self.life // self.animcycle % 2]
        # After the initial flash the fireball is just harmless smoke.
        if self.deadly and self.life <= self.defaultlife - self.blastframes:
            self.deadly = False
            self.remove(self.blast_containers)
        if self.life <= 0:
            self.kill()


class Shot(pygame.sprite.Sprite):
    speed = -11
    images = []

    def __init__(self, pos, angle=0):
        super().__init__(self.containers)
        self.base_image = self.images[0]
        self.angle = angle
        
        # Rotate laser image based on firing angle spread
        if angle != 0:
            self.image = pygame.transform.rotate(self.base_image, -angle)
        else:
            self.image = self.base_image
            
        self.rect = self.image.get_rect(midbottom=pos)
        
        # Split vertical and horizontal speeds based on degrees
        rad = math.radians(angle)
        self.dx = -self.speed * math.sin(rad)
        self.dy = self.speed * math.cos(rad)

    def update(self):
        self.rect.move_ip(self.dx, self.dy)
        if not SCREENRECT.colliderect(self.rect):
            self.kill()


class Bomb(pygame.sprite.Sprite):
    speed = 5
    images = []

    def __init__(self, alien):
        super().__init__(self.containers)
        self.image = self.images[0]
        if alien.bottom_spawned:
            self.direction = -1  # shoot upward
            self.rect = self.image.get_rect(midtop=alien.rect.midtop)
        else:
            self.direction = 1   # shoot downward
            self.rect = self.image.get_rect(midbottom=alien.rect.midbottom)

    def update(self):
        self.rect.move_ip(0, self.speed * self.direction)
        if self.rect.bottom >= SCREENRECT.bottom or self.rect.top <= SCREENRECT.top:
            Explosion(self, deadly=True)
            self.kill()


class Score(pygame.sprite.Sprite):
    def __init__(self):
        super().__init__()
        self.font = pygame.font.Font(None, 36)
        self.color = (255, 255, 255)
        self.lastscore = -1
        self.update()
        self.rect = self.image.get_rect().move(10, 10)

    def update(self):
        global SCORE
        if SCORE != self.lastscore:
            self.lastscore = SCORE
            level, name, _ = weapon_for_score(SCORE)
            skin_idx = (SCORE // ENEMY_SKIN_THRESHOLD) % len(ENEMY_SKIN_ASSETS) if ENEMY_SKIN_ASSETS else 0
            enemy_hp, _, _ = ENEMY_SKIN_STATS.get(skin_idx, (1, 1.0, 1.0))
            msg = f"Score: {SCORE}  |  Lv {level}: {name}  |  Hits to Kill: {enemy_hp}"
            self.image = self.font.render(msg, True, self.color)


# -------------------------------------------------------------------
# 4. MAIN GAME LOOP SYSTEM
# -------------------------------------------------------------------

def main():
    global SCORE
    
    # Initialize core Pygame systems with safe audio fallback
    pygame.init()
    try:
        if pygame.mixer and not pygame.mixer.get_init():
            pygame.mixer.init()
    except pygame.error:
        print("Warning: Audio device unavailable. Running in silent mode.")
        pygame.mixer = None

    # Configure Screen Display
    screen = pygame.display.set_mode(SCREENRECT.size)
    pygame.display.set_caption("Pygame Space Tank - Weapon Upgrades")
    
    # Load graphics (with fallback colors if missing)
    player_img = pygame.image.load(os.path.join("assets", "Blue-Star-Ship.png")).convert_alpha()
    player_img = pygame.transform.scale(player_img, (128, 128))
    Player.images = [player_img, pygame.transform.flip(player_img, True, False)]
    
    alien_img1 = load_image("alien1.png", 32, 32, (255, 0, 0))
    alien_img2 = load_image("alien2.png", 32, 32, (200, 0, 50))
    Alien.images = [alien_img1, alien_img2]
    Alien.skin_sets = load_alien_skins()
    
    exp_img = load_image("explosion1.png", 40, 40, (255, 165, 0))
    Explosion.images = [exp_img, pygame.transform.flip(exp_img, True, True)]
    
    shot_img = pygame.image.load(os.path.join("assets", "Energy-Shot.png")).convert_alpha()
    shot_img = pygame.transform.scale(shot_img, (64, 64))
    Shot.images = [shot_img]
    Bomb.images = [load_image("bomb.png", 12, 12, (255, 0, 255))]

    # Load audio clips safely
    boom_sound = load_sound("boom.wav")
    shoot_sound = load_sound("car_door.wav")

    # Set up Sprite tracking containers
    aliens = pygame.sprite.Group()
    shots = pygame.sprite.Group()
    bombs = pygame.sprite.Group()
    blasts = pygame.sprite.Group()
    all_sprites = pygame.sprite.RenderUpdates()
    last_alien = pygame.sprite.GroupSingle()

    # Assign internal containers to Classes
    Player.containers = all_sprites
    Alien.containers = aliens, all_sprites, last_alien
    Shot.containers = shots, all_sprites
    Bomb.containers = bombs, all_sprites
    Explosion.containers = all_sprites
    Explosion.blast_containers = (blasts,)

    # Create background color
    background = pygame.Surface(SCREENRECT.size)
    background.fill((20, 20, 40))  
    screen.blit(background, (0, 0))
    pygame.display.flip()

    # Initialize Entities
    clock = pygame.time.Clock()
    alien_reload = ALIEN_BASE_SPAWN_DELAY
    player = Player()
    Alien()  
    
    if pygame.font:
        score_board = Score()
        all_sprites.add(score_board)

    # Core Execution Loop
    while player.alive():
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                return

        all_sprites.clear(screen, background)
        all_sprites.update()

        keystate = pygame.key.get_pressed()
        dx = (keystate[pygame.K_RIGHT] or keystate[pygame.K_d]) - (keystate[pygame.K_LEFT] or keystate[pygame.K_a])
        dy = (keystate[pygame.K_DOWN] or keystate[pygame.K_s]) - (keystate[pygame.K_UP] or keystate[pygame.K_w])
        player.move(dx, dy)

        _, spawn_delay, bomb_odds, _ = difficulty_for_score(SCORE)

        # Dynamic weapon upgrades: the pattern grows every few points scored
        firing = keystate[pygame.K_SPACE] or pygame.mouse.get_pressed()[0]
        if firing and not player.reloading:
            _, _, muzzles = weapon_for_score(SCORE)
            img_center = (player.rect.left + player.image.get_width() // 2,
                          player.rect.top + player.image.get_height() // 3)
            for _, angle in muzzles:
                Shot(img_center, angle=angle)

            if shoot_sound:
                shoot_sound.play()
        player.reloading = firing

        if alien_reload:
            alien_reload -= 1
        elif not random.randrange(spawn_delay):
            # Apply per-ship spawn delay multiplier for the current skin tier.
            skin_idx = (SCORE // ENEMY_SKIN_THRESHOLD) % len(Alien.skin_sets) if Alien.skin_sets else -1
            _, _, spawn_mult = ENEMY_SKIN_STATS.get(skin_idx, (1, 1.0, 1.0))
            Alien()
            alien_reload = int(spawn_delay * spawn_mult)

        if last_alien and not random.randrange(bomb_odds):
            Bomb(last_alien.sprite)

        for alien, hits in pygame.sprite.groupcollide(aliens, shots, False, True).items():
            if not alien.hit(1):
                continue
            if boom_sound:
                boom_sound.play()
            Explosion(alien)
            alien.kill()
            SCORE += 1
            if pygame.font:
                score_board.update()

        for bomb in pygame.sprite.spritecollide(player, bombs, True):
            if boom_sound:
                boom_sound.play()
            Explosion(player)
            Explosion(bomb, deadly=True)
            player.kill()

        # Colliding with an alien is fatal.
        if player.alive() and pygame.sprite.spritecollideany(player, aliens):
            if boom_sound:
                boom_sound.play()
            Explosion(player)
            player.kill()

        # Standing in the fireball of a bomb that already landed is fatal too.
        if player.alive() and pygame.sprite.spritecollideany(player, blasts):
            if boom_sound:
                boom_sound.play()
            Explosion(player)
            player.kill()

        dirty_rects = all_sprites.draw(screen)
        pygame.display.update(dirty_rects)
        clock.tick(30)

    pygame.time.wait(1000)
    pygame.quit()

if __name__ == "__main__":
    main()



