import pygame
import asyncio
import random
import enum
import time
from typing import List, Dict, Optional

pygame.init()

class Button:
    """Unified button class with consistent styling and behavior using button images"""
    def __init__(self, x: int, y: int, width: int, height: int, text: str, game,
                 text_color: tuple = (255, 255, 255), enabled: bool = True):
        self.rect = pygame.Rect(x, y, width, height)
        self.text = text
        self.game = game
        self.text_color = text_color
        self.enabled = enabled
        self.hovered = False

    def update_hover(self, mouse_pos: tuple) -> bool:
        """Update hover state and return if hovered"""
        self.hovered = self.rect.collidepoint(mouse_pos) and self.enabled
        return self.hovered

    def is_clicked(self, mouse_pos: tuple, mouse_clicked: bool) -> bool:
        """Check if button was clicked"""
        return (self.enabled and self.rect.collidepoint(mouse_pos) and mouse_clicked)

    def draw(self, screen, font):
        """Draw the button using button image with centered text"""
        if hasattr(self.game, 'button_image'):
            scaled_button = pygame.transform.scale(self.game.button_image, (self.rect.width, self.rect.height))

            if not self.enabled:
                disabled_surface = pygame.Surface((self.rect.width, self.rect.height))
                disabled_surface.fill((60, 60, 60))
                disabled_surface.set_alpha(128)
                scaled_button.blit(disabled_surface, (0, 0))
                text_color = (128, 128, 128)
            elif self.hovered:
                hover_surface = pygame.Surface((self.rect.width, self.rect.height))
                hover_surface.fill((255, 255, 120))
                hover_surface.set_alpha(64)
                scaled_button.blit(hover_surface, (0, 0), special_flags=pygame.BLEND_ADD)
                text_color = (255, 255, 0)
            else:
                text_color = self.text_color

            screen.blit(scaled_button, self.rect.topleft)
        else:
            if not self.enabled:
                bg_color = (40, 40, 40)
                border_color = (128, 128, 128)
                text_color = (128, 128, 128)
            elif self.hovered:
                bg_color = (120, 120, 120)
                border_color = (255, 255, 255)
                text_color = (255, 255, 0)
            else:
                bg_color = (80, 80, 80)
                border_color = (200, 200, 200)
                text_color = self.text_color

            pygame.draw.rect(screen, bg_color, self.rect, border_radius=5)
            pygame.draw.rect(screen, border_color, self.rect, 2, border_radius=5)

        text_surface = font.render(self.text, True, text_color)
        text_rect = text_surface.get_rect(center=self.rect.center)
        screen.blit(text_surface, text_rect)

class ActionValidator:
    """Centralized validation for player actions"""
    @staticmethod
    def can_draw_card(player, card_type: str = "free") -> tuple[bool, str]:
        """Check if player can draw a card of given type"""
        if hasattr(player, 'cards_drawn_this_turn') and player.cards_drawn_this_turn >= 1:
            return False, "Only 1 card can be drawn per turn"

        if len(player.cards_in_hand) >= player.max_hand_size:
            return False, "Hand is full"
        if not player.deck:
            return False, "Deck is empty"

        token_costs = {"free": 0, "extra": 1, "upgrade": 2, "ultimate": 3}
        required_tokens = token_costs.get(card_type, 0)

        if player.life_tokens < required_tokens:
            return False, f"Need {required_tokens} tokens, have {player.life_tokens}"

        return True, ""

    @staticmethod
    def can_play_card(player, card_index: int) -> tuple[bool, str]:
        """Check if player can play the specified card"""
        if card_index < 0 or card_index >= len(player.cards_in_hand):
            return False, "Invalid card index"
        return True, ""

    @staticmethod
    def can_end_turn(turn_count: int, battle_count: int = 0) -> tuple[bool, str]:
        """Check if turn can be ended - battles occur every 6 turns (3 turns per player)"""
        turns_in_current_round = ((turn_count - 1) % 6) + 1 if turn_count > 0 else 0

        if turns_in_current_round < 6:
            return False, f"Need {6 - turns_in_current_round} more turns until battle {battle_count + 1} (3 turns per player)"

        if battle_count >= 3:
            return True, "All battles completed - game over"

        return True, f"Ready for battle {battle_count + 1}"

class GameStateManager:
    """Manages game state transitions and validation"""
    def __init__(self, game):
        self.game = game

    def switch_player(self):
        """Switch the current player with validation"""
        self.game.current_player.cards_drawn_this_turn = 0

        self.game.current_player = (self.game.player2 if self.game.current_player == self.game.player1
                                   else self.game.player1)

        if hasattr(self.game, 'focused_card_index'):
            cards_count = len(self.game.current_player.cards_in_hand)
            if cards_count > 0:
                self.game.focused_card_index = cards_count // 2
                print(f"[Focus] Reset to middle card ({self.game.focused_card_index + 1}/{cards_count}) for {self.game.current_player.name}")

        print(f"[Turn] Switched to {self.game.current_player.name}'s turn")

    def advance_phase(self, force_advance: bool = False) -> bool:
        """Advance to next game phase with proper validation"""
        if self.game.phase == GamePhase.CARD:
            can_advance, reason = ActionValidator.can_end_turn(self.game.turn_count, self.game.battle_count)
            actions_available = self.game.card_phase_actions_available()

            if force_advance and can_advance:
                print(f"[Card Phase] Force advancing to battle {self.game.battle_count + 1} - START BATTLE clicked")
                self._start_shooter_prep_phase()
                return True
            elif can_advance and not actions_available:
                print(f"[Card Phase] Advancing to battle {self.game.battle_count + 1} - 3 turns reached and no actions available")
                self._start_shooter_prep_phase()
                return True
            elif not actions_available:
                print("[Card Phase] No further actions available. Advancing to shooter prep.")
                self._start_shooter_prep_phase()
                return True
            else:
                return False
        return False

    def _start_shooter_prep_phase(self):
        """Reset state and enter shooter preparation phase"""
        print(f"[Game] Starting shooter prep phase - Battle {self.game.battle_count + 1}/3")
        self.game.phase = GamePhase.SHOOTER_PREP
        self.game.current_player = self.game.player1
        self.game.buttons = {}

    def reset_card_phase(self):
        """Reset game state for a new card phase round"""
        print("[GameStateManager] Resetting for new card phase")
        print(f"[DEBUG] Before reset - Phase: {self.game.phase}, buttons: {list(self.game.buttons.keys())}")
        self.game.phase = GamePhase.CARD
        self.game.turn_count = 0
        self.game.current_player = self.game.player1
        self.game.buttons = {}

        if hasattr(self.game, 'prep_done_p1'):
            delattr(self.game, 'prep_done_p1')
        if hasattr(self.game, 'prep_done_p2'):
            delattr(self.game, 'prep_done_p2')

        self.game.player1.cards_drawn_this_turn = 0
        self.game.player2.cards_drawn_this_turn = 0

        print(f"[DEBUG] After reset - Phase: {self.game.phase}, buttons: {list(self.game.buttons.keys())}")

    def execute_action(self, action: str, **kwargs) -> bool:
        """Execute a validated action"""
        if action == "draw_card":
            return self._execute_draw_card(kwargs.get('card_type', 'free'))
        elif action == "end_turn":
            return self._execute_end_turn()
        return False

    def _execute_draw_card(self, card_type: str) -> bool:
        """Execute drawing a card with validation"""
        can_draw, reason = ActionValidator.can_draw_card(self.game.current_player, card_type)
        if not can_draw:
            print(f"Cannot draw card: {reason}")
            return False

        token_costs = {"free": 0, "extra": 1, "upgrade": 2, "ultimate": 3}
        cost = token_costs.get(card_type, 0)
        if cost > 0:
            self.game.current_player.spend_life_tokens(cost)

        draw_methods = {
            "free": lambda: self.game.current_player.draw_card(),
            "extra": lambda: self.game.current_player.draw_card(extra_quality=True),
            "upgrade": lambda: self.game.current_player.draw_card(upgrade_quality=True),
            "ultimate": lambda: self.game.current_player.draw_card(ultimate=True)
        }

        card = draw_methods.get(card_type, draw_methods["free"])()
        if card:
            self.game.current_player.cards_drawn_this_turn += 1
            print(f"[Draw] {self.game.current_player.name} drew {card.name} ({self.game.current_player.cards_drawn_this_turn}/1 this turn)")

            if hasattr(self.game, 'focused_card_index'):
                self.game.focused_card_index = len(self.game.current_player.cards_in_hand) - 1
                print(f"[Focus] Jumped to new card: {card.name} (position {self.game.focused_card_index + 1})")
            return True
        else:
            print(f"[Draw] {self.game.current_player.name} failed to draw card")
        return False

    def _execute_play_card(self, card_index: int) -> bool:
        """Execute playing a card with validation"""
        can_play, reason = ActionValidator.can_play_card(self.game.current_player, card_index)
        if not can_play:
            print(f"Cannot play card: {reason}")
            return False

        if self.game.current_player.play_card(card_index):
            print(f"[Play] {self.game.current_player.name} played a card")
            return True
        return False

    def _execute_end_turn(self) -> bool:
        """Execute ending turn/advancing phase"""
        self.game.turn_count += 1
        print(f"[Turn] Turn count incremented to {self.game.turn_count}")

        can_advance, reason = ActionValidator.can_end_turn(self.game.turn_count, self.game.battle_count)

        if can_advance:
            print(f"[Card Phase] Starting battle {self.game.battle_count + 1} - turns completed")
            self.advance_phase(force_advance=True)
            return True

        phase_advanced = self.advance_phase()

        if not phase_advanced:
            self.switch_player()

        return phase_advanced

    def use_card_in_shooter(self, player, card_index: int) -> bool:
        """Use a card during the shooter phase (PvP segment)"""
        if card_index < 0 or card_index >= len(player.active_cards):
            print(f"[CARD ERROR] Invalid card index {card_index} for player {player.name} (has {len(player.active_cards)} cards)")
            return False

        if player.active_cards[card_index] is None:
            print(f"[CARD ERROR] Card at index {card_index} has already been used by {player.name}")
            return False

        card_to_use = player.active_cards[card_index]
        print(f"[CARD DEBUG] Using card at index {card_index}: {card_to_use.name} for {player.name}")
        print(f"[CARD DEBUG] Active cards before: {[c.name if c else 'USED' for c in player.active_cards]}")

        opponent = self.game.player2 if player == self.game.player1 else self.game.player1
        player._apply_card_effect(card_to_use, opponent)

        player.active_cards[card_index] = None
        print(f"[CARD DEBUG] Active cards after use: {[c.name if c else 'USED' for c in player.active_cards]}")
        print(f"[CARD SUCCESS] Card {card_to_use.name} used successfully by {player.name}")

        return True

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720
FPS = 60

ACTIVE_PANEL_RATIO = 0.7
JUMP_VELOCITY = -12
GROUND_HEIGHT = 120
GRAVITY = 0.8

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
GRAY = (128, 128, 128)
LIGHT_GRAY = (192, 192, 192)
DARK_GRAY = (64, 64, 64)
RED = (255, 0, 0)
GREEN = (0, 255, 0)
BLUE = (0, 0, 255)
YELLOW = (255, 255, 0)

class GamePhase(enum.Enum):
    HOME = 0
    CARD = 1
    SHOOTER_PREP = 2
    SHOOTER = 3
    SHOOTER_BATTLE = 4
    GAME_OVER = 5

class CardType(enum.Enum):
    ATTACK = 1
    DEFENSE = 2
    BUFF = 3
    SPECIAL = 4

class Card:
    def __init__(self, name: str, card_type: CardType, cost: int, effects: dict, description: str = ""):
        self.name = name
        self.card_type = card_type
        self.cost = cost
        self.effects = effects
        self.description = description
        self.rarity = effects.get('rarity', 'common')

class Bullet:
    def __init__(self, x: float, y: float, direction: int, owner):
        self.x = x
        self.y = y
        self.direction = direction
        self.speed = 10
        self.owner = owner
        self.radius = 3

    def update(self):
        self.x += self.speed * self.direction

    def draw(self, screen):
        pygame.draw.circle(screen, YELLOW, (int(self.x), int(self.y)), self.radius)

class Player:
    def __init__(self, name: str, is_player1: bool):
        self.name = name
        self.is_player1 = is_player1
        self.life_tokens = 10
        self.health = 100
        self.max_health = 100
        self.cards_in_hand = []
        self.active_cards = []
        self.deck = self._create_starting_deck()
        self.max_hand_size = 7
        self.cards_drawn_this_turn = 0
        self.buffs = {
            'movement_speed': 1.0,
            'movement_speed_timer': 0,
            'reload_speed': 1.0,
            'damage': 1.0,
            'next_hit_damage_boost': 0,
            'shield': 0,
            'dodge_chance': 0.0,
            'dodge_active': False,
            'dodge_timer': 0,
            'dodge_shot_counter': 0,
            'reflect_active': False,
            'reflect_timer': 0,
            'lifesteal_active': False,
            'lifesteal_timer': 0,
            'disabled_cards': 0,
            'instant_reload_requested': False
        }

        pygame.mixer.init()

        try:
            self.card_music = pygame.mixer.Sound("assets/Is_Funny.mp3")
            self.card_music.set_volume(0.5)
            print("[Audio] Card phase music loaded successfully")
        except:
            print("[Audio] Could not load card phase music")
            self.card_music = None

        self.x = 100 if is_player1 else 700
        self.y = 100
        self.vel_x = 0
        self.vel_y = 0
        self.radius = 20
        self.on_ground = False
        self.bullets = []

    def _create_starting_deck(self) -> List[Card]:
        """Create a starting deck with multiple copies of each card for variety"""
        starting_cards = []

        for _ in range(3):
            starting_cards.extend([
                Card("Power Shot", CardType.ATTACK, 0, {'damage_boost': 5, 'rarity': 'common'}, "Next hit deals +5 damage"),
                Card("Heal", CardType.SPECIAL, 0, {'heal': 15, 'rarity': 'common'}, "Restore 15 HP"),
                Card("Ammo Pack", CardType.BUFF, 0, {'instant_reload': True, 'rarity': 'common'}, "Reload instantly"),
                Card("Swift Speed", CardType.BUFF, 0, {'movement_speed': 1.5, 'duration': 10, 'rarity': 'common'}, "Increased movement speed by 50% for 10s"),
            ])

        for _ in range(3):
            starting_cards.extend([
                Card("Dodge", CardType.DEFENSE, 0, {'dodge_active': True, 'duration': 25, 'rarity': 'rare'}, "Take no damage from every 8th enemy shot for 25s"),
                Card("Reflect", CardType.DEFENSE, 0, {'reflect': True, 'duration': 2, 'rarity': 'rare'}, "(active for 2s, takes 1 hit) deal 50% of the damage back to the opponent when they attack"),
                Card("Mustard", CardType.ATTACK, 0, {'slow_opponent': 0.2, 'duration': 5, 'rarity': 'rare'}, "Slow down opponent's movement speed by 80% for 5s"),
            ])

        for _ in range(3):
            starting_cards.extend([
                Card("Spring Board", CardType.ATTACK, 0, {'teleport_opponent': True, 'direct_damage': 5, 'rarity': 'epic'}, "Teleport opponent to a random location and deal 5 damage"),
                Card("Bilewater", CardType.SPECIAL, 0, {'remove_opponent_card': True, 'rarity': 'epic'}, "Remove one random card from opponent's hand"),
            ])

        for _ in range(3):
            starting_cards.append(Card("Rouxls Kaard", CardType.SPECIAL, 0, {'disable_attack': 15, 'rarity': 'legendary'}, "Changes the enemy's attack into an emote, preventing them from attacking for 15s"))

        return starting_cards

    def draw_card(self, extra_quality: bool = False, upgrade_quality: bool = False, ultimate: bool = False) -> Optional[Card]:
        """Draw a card from deck with quality options"""
        if not self.deck or len(self.cards_in_hand) >= self.max_hand_size:
            return None

        if ultimate:
            rare_cards = [card for card in self.deck if card.rarity in ['legendary', 'epic']]
            if rare_cards:
                card = random.choice(rare_cards)
            else:
                card = random.choice(self.deck)
        elif upgrade_quality:
            rare_cards = [card for card in self.deck if card.rarity in ['rare', 'epic', 'legendary']]
            if rare_cards and random.random() < 0.7:
                card = random.choice(rare_cards)
            else:
                card = random.choice(self.deck)
        elif extra_quality:
            rare_cards = [card for card in self.deck if card.rarity in ['rare', 'legendary']]
            if rare_cards and random.random() < 0.4:
                card = random.choice(rare_cards)
            else:
                card = random.choice(self.deck)
        else:
            card = random.choice(self.deck)

        self.deck.remove(card)
        self.cards_in_hand.append(card)
        return card

    def spend_life_tokens(self, amount: int) -> bool:
        """Spend life tokens if available"""
        if self.life_tokens >= amount:
            self.life_tokens -= amount
            return True
        return False

    def play_card(self, card_index: int) -> bool:
        """Play a card from hand"""
        if 0 <= card_index < len(self.cards_in_hand):
            card = self.cards_in_hand.pop(card_index)
            self._apply_card_effect(card)
            return True
        return False

    def _apply_card_effect(self, card: Card, opponent=None):
        """Apply the effect of a played card"""
        if card is None:
            return

        if card.card_type == CardType.ATTACK:
            if 'damage_boost' in card.effects:
                if 'next_hit_damage_boost' not in self.buffs:
                    self.buffs['next_hit_damage_boost'] = 0
                self.buffs['next_hit_damage_boost'] += card.effects['damage_boost']
                print(f"[CARD EFFECT] {self.name} gains +{card.effects['damage_boost']} damage for next hit")
            if 'slow_opponent' in card.effects and 'duration' in card.effects and opponent:
                import time
                opponent.buffs['movement_speed'] = card.effects['slow_opponent']
                opponent.buffs['movement_speed_timer'] = time.time() + card.effects['duration']
                slow_percent = int((1.0 - card.effects['slow_opponent']) * 100)
                print(f"[CARD EFFECT] {opponent.name} movement speed reduced by {slow_percent}% for {card.effects['duration']}s")
            if 'teleport_opponent' in card.effects and card.effects['teleport_opponent'] and opponent:
                game_instance = None
                import sys
                frame = sys._getframe()
                while frame:
                    if 'self' in frame.f_locals and hasattr(frame.f_locals['self'], '_find_valid_teleport_position'):
                        game_instance = frame.f_locals['self']
                        break
                    frame = frame.f_back

                if game_instance:
                    new_position = game_instance._find_valid_teleport_position()
                    if opponent == game_instance.player1:
                        game_instance.battle_p1_pos = new_position
                        print(f"[CARD EFFECT] {opponent.name} teleported to position {new_position}")
                    elif opponent == game_instance.player2:
                        game_instance.battle_p2_pos = new_position
                        print(f"[CARD EFFECT] {opponent.name} teleported to position {new_position}")
                else:
                    print(f"[CARD ERROR] Could not find game instance for teleportation")
            if 'direct_damage' in card.effects and opponent:
                damage_amount = card.effects['direct_damage']
                old_health = opponent.health
                opponent.health = max(0, opponent.health - damage_amount)
                actual_damage = old_health - opponent.health
                print(f"[CARD EFFECT] {opponent.name} takes {actual_damage} direct damage (was {old_health}, now {opponent.health}/100)")
        elif card.card_type == CardType.BUFF:
            if 'instant_reload' in card.effects and card.effects['instant_reload']:
                self.buffs['instant_reload_requested'] = True
                print(f"[CARD EFFECT] {self.name} requests instant reload")
            if 'movement_speed' in card.effects and 'duration' in card.effects:
                import time
                self.buffs['movement_speed'] = card.effects['movement_speed']
                self.buffs['movement_speed_timer'] = time.time() + card.effects['duration']
                speed_increase = int(round((card.effects['movement_speed'] - 1.0) * 100))
                print(f"[CARD EFFECT] {self.name} gains +{speed_increase}% movement speed for {card.effects['duration']}s")
            for buff, value in card.effects.items():
                if buff in self.buffs and buff not in ['duration', 'instant_reload', 'movement_speed']:
                    self.buffs[buff] *= value
        elif card.card_type == CardType.DEFENSE:
            if 'dodge_active' in card.effects and 'duration' in card.effects:
                import time
                self.buffs['dodge_active'] = True
                self.buffs['dodge_timer'] = time.time() + card.effects['duration']
                self.buffs['dodge_shot_counter'] = 0
                print(f"[CARD EFFECT] {self.name} gains dodge effect for {card.effects['duration']}s (blocks 1st shot and every 8th after)")
            if 'reflect' in card.effects and 'duration' in card.effects:
                import time
                self.buffs['reflect_active'] = True
                self.buffs['reflect_timer'] = time.time() + card.effects['duration']
                print(f"[CARD EFFECT] {self.name} gains reflect effect for {card.effects['duration']}s (reflects 50% damage back)")
            self.buffs['shield'] += card.effects.get('shield', 0)
        elif card.card_type == CardType.SPECIAL:
            if 'heal' in card.effects:
                old_health = self.health
                heal_amount = card.effects['heal']
                self.health = min(self.max_health, self.health + heal_amount)
                actual_heal = self.health - old_health
                print(f"[CARD EFFECT] {self.name} healed for {actual_heal} HP (was {old_health}, now {self.health}/100)")
            if 'extra_draw' in card.effects:
                for _ in range(card.effects['extra_draw']):
                    self.draw_card()
            if 'remove_opponent_card' in card.effects and card.effects['remove_opponent_card'] and opponent:
                if hasattr(opponent, 'active_cards') and opponent.active_cards:
                    available_cards = [(i, card) for i, card in enumerate(opponent.active_cards) if card is not None]
                    if available_cards:
                        import random
                        card_index, removed_card = random.choice(available_cards)
                        opponent.active_cards[card_index] = None
                        print(f"[CARD EFFECT] {removed_card.name} removed from {opponent.name}'s active cards (battle card destroyed)")
                    else:
                        print(f"[CARD EFFECT] {opponent.name} has no active cards to remove")
                elif opponent.cards_in_hand:
                    import random
                    removed_card = random.choice(opponent.cards_in_hand)
                    opponent.cards_in_hand.remove(removed_card)
                    print(f"[CARD EFFECT] {removed_card.name} removed from {opponent.name}'s hand (now has {len(opponent.cards_in_hand)} cards)")
                else:
                    print(f"[CARD EFFECT] {opponent.name} has no cards to remove")

    def shoot(self):
        """Create a bullet"""
        direction = 1 if self.is_player1 else -1
        bullet = Bullet(self.x + (self.radius * direction), self.y, direction, self)
        self.bullets.append(bullet)

class Game:
    def __init__(self):
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        pygame.display.set_caption("PvP Card & Shooter Game")
        self.clock = pygame.time.Clock()

        font_path = "assets/vergilia.otf"
        try:
            self.font = pygame.font.Font(font_path, 42)
            self.small_font = pygame.font.Font(font_path, 28)
            self.large_font = pygame.font.Font(font_path, 84)
            self.medium_font = pygame.font.Font(font_path, 32)
            self.tiny_font = pygame.font.Font(font_path, 20)
            self.mini_font = pygame.font.Font(font_path, 16)
            print("[Fonts] Custom font loaded successfully")
        except:
            print("[Fonts] Custom font not found, using default")
            self.font = pygame.font.Font(None, 42)
            self.small_font = pygame.font.Font(None, 28)
            self.large_font = pygame.font.Font(None, 84)
            self.medium_font = pygame.font.Font(None, 32)
            self.tiny_font = pygame.font.Font(None, 20)
            self.mini_font = pygame.font.Font(None, 16)

        print("[Background] Loading: assets/title.png")
        self.background_image = pygame.image.load("assets/title.png")
        self.background_image = pygame.transform.scale(self.background_image, (SCREEN_WIDTH, SCREEN_HEIGHT))
        self.background_path = "assets/title.png"
        print(f"[Background] Loaded: {self.background_path}")

        print("[Characters] Loading animated sprites...")
        try:
            self.p1_sprite_sheet = pygame.image.load("assets/Kup_big.png")
            self.p1_frames = []
            for i in range(4):
                frame = self.p1_sprite_sheet.subsurface((i * 128, 0, 128, 192))
                self.p1_frames.append(frame)
            print("[Characters] P1 (Kup) loaded successfully")

            self.p2_sprite_sheet = pygame.image.load("assets/Fes_big.png")
            self.p2_frames = []
            for i in range(4):
                frame = self.p2_sprite_sheet.subsurface((i * 128, 0, 128, 192))
                flipped_frame = pygame.transform.flip(frame, True, False)
                self.p2_frames.append(flipped_frame)
            print("[Characters] P2 (Fes) loaded successfully (flipped)")

        except pygame.error as e:
            print(f"[Characters] Could not load character sprites: {e}")
            placeholder_frame = pygame.Surface((128, 192))
            placeholder_frame.fill((100, 100, 150))
            pygame.draw.rect(placeholder_frame, WHITE, (10, 10, 108, 172), 2)
            font = self.small_font
            text1 = font.render("P1", True, WHITE)
            text2 = font.render("P2", True, WHITE)

            self.p1_frames = [placeholder_frame.copy() for _ in range(4)]
            self.p2_frames = [placeholder_frame.copy() for _ in range(4)]

            for frame in self.p1_frames:
                frame.blit(text1, (54, 86))
            for frame in self.p2_frames:
                frame.blit(text2, (54, 86))

        print("[Cards] Loading card images...")
        self.card_images = {}
        card_image_mapping = {
            "Power Shot": "CardPowershot",
            "Heal": "CardHeal",
            "Ammo Pack": "CardAmmoPack",
            "Swift Speed": "CardSwiftSpeed",
            "Dodge": "CardDodge",
            "Reflect": "CardReflect",
            "Mustard": "CardMustard",
            "Spring Board": "CardSpringBoard",
            "Bilewater": "CardBilewater",
            "Rouxls Kaard": "CardRouxls"
        }

        try:
            for card_name, image_name in card_image_mapping.items():
                image_path = f"assets/{image_name}.png"
                card_image = pygame.image.load(image_path)
                self.card_images[card_name] = card_image
                print(f"[Cards] Loaded {card_name} -> {image_name}.png")
            print("[Cards] All card images loaded successfully")
        except pygame.error as e:
            print(f"[Cards] Could not load card images: {e}")
            placeholder_card = pygame.Surface((100, 140))
            placeholder_card.fill((60, 60, 80))
            pygame.draw.rect(placeholder_card, WHITE, (5, 5, 90, 130), 2)
            for card_name in card_image_mapping.keys():
                if card_name not in self.card_images:
                    self.card_images[card_name] = placeholder_card.copy()

        print("[Backgrounds] Loading card phase background images...")
        try:
            self.bg_player1 = pygame.image.load("assets/backgroundplayer_1.png")
            self.bg_player2 = pygame.image.load("assets/backgroundplayer_2.png")
            print("[Backgrounds] Player background images loaded successfully")
        except pygame.error as e:
            print(f"[Backgrounds] Could not load background images: {e}")
            self.bg_player1 = pygame.Surface((640, 360))
            self.bg_player1.fill((20, 30, 40))
            self.bg_player2 = pygame.Surface((640, 360))
            self.bg_player2.fill((40, 20, 30))

        print("[UI] Loading button image...")
        try:
            self.button_image = pygame.image.load("assets/button.png")
            print("[UI] Button image loaded successfully")
        except pygame.error as e:
            print(f"[UI] Could not load button image: {e}")
            self.button_image = pygame.Surface((150, 50))
            self.button_image.fill((80, 80, 80))
            pygame.draw.rect(self.button_image, (120, 120, 120), (2, 2, 146, 46))
            pygame.draw.rect(self.button_image, (60, 60, 60), (0, 0, 150, 50), 2)

        print("[Battle] Loading top-down shooter assets...")
        try:
            self.battle_maps = {}
            self.battle_maps[1] = pygame.image.load("assets/walls1.png")
            self.battle_maps[1] = pygame.transform.scale(self.battle_maps[1], (SCREEN_WIDTH, SCREEN_HEIGHT))

            self.battle_maps[2] = pygame.image.load("assets/walls2.png")
            self.battle_maps[2] = pygame.transform.scale(self.battle_maps[2], (SCREEN_WIDTH, SCREEN_HEIGHT))

            self.battle_maps[3] = pygame.image.load("assets/walls3.png")
            self.battle_maps[3] = pygame.transform.scale(self.battle_maps[3], (SCREEN_WIDTH, SCREEN_HEIGHT))

            self.battle_map = self.battle_maps[1]
            print("[Battle] All battle maps loaded successfully")

            self.p1_small_sprite = pygame.image.load("assets/kup_small.png")
            self.p2_small_sprite = pygame.image.load("assets/fes_small.png")

            self.p1_small_frames = self._extract_small_sprite_frames(self.p1_small_sprite)
            self.p2_small_frames = self._extract_small_sprite_frames(self.p2_small_sprite)

            print("[Battle] Small character sprites loaded successfully")
        except pygame.error as e:
            print(f"[Battle] Could not load battle assets: {e}")
            self.battle_maps = {}
            for i in range(1, 4):
                placeholder_map = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
                placeholder_map.fill((50, 50, 50))
                if i == 1:
                    pygame.draw.rect(placeholder_map, (0, 0, 0), (100, 100, 200, 50))
                    pygame.draw.rect(placeholder_map, (0, 0, 0), (400, 200, 50, 200))
                elif i == 2:
                    pygame.draw.rect(placeholder_map, (0, 0, 0), (200, 150, 300, 50))
                    pygame.draw.rect(placeholder_map, (0, 0, 0), (350, 250, 50, 150))
                else:
                    pygame.draw.rect(placeholder_map, (0, 0, 0), (150, 200, 400, 50))
                    pygame.draw.rect(placeholder_map, (0, 0, 0), (300, 300, 50, 100))
                self.battle_maps[i] = placeholder_map

            self.battle_map = self.battle_maps[1]

            self.p1_small_frames = {'down': [], 'right': [], 'up': [], 'left': []}
            self.p2_small_frames = {'down': [], 'right': [], 'up': [], 'left': []}
            for direction in ['down', 'right', 'up', 'left']:
                for _ in range(4 if direction in ['down', 'up'] else 2):
                    frame = pygame.Surface((32, 32))
                    frame.fill((100, 50, 50) if direction == 'down' else (50, 100, 50))
                    self.p1_small_frames[direction].append(frame)
                    frame2 = frame.copy()
                    frame2.fill((50, 50, 100) if direction == 'down' else (100, 100, 50))
                    self.p2_small_frames[direction].append(frame2)

        self.animation_timer = 0
        self.current_frame = 0
        self.blink_delay = 120

        self.player1 = Player("Player 1", True)
        self.player2 = Player("Player 2", False)
        self.current_player = self.player1

        self.state_manager = GameStateManager(self)
        self.validator = ActionValidator()

        self.buttons = {}
        self.mouse_pos = (0, 0)
        self.mouse_clicked = False

        self.focused_card_index = 0
        self.max_scroll_offset = 0

        self.phase = GamePhase.HOME
        self.turn_count = 0
        self.battle_count = 0
        self.round_count = 1
        self.winner = None
        self.shooter_timer = 60.0
        self.shooter_rounds_completed = 0
        self.max_shooter_rounds = 2

        print("[Game] Dealing initial starting hands...")
        for i in range(3):
            common_cards_p1 = [card for card in self.player1.deck if card.rarity == 'common']
            common_cards_p2 = [card for card in self.player2.deck if card.rarity == 'common']

            card1 = None
            card2 = None

            if common_cards_p1:
                card1 = random.choice(common_cards_p1)
                self.player1.deck.remove(card1)
                self.player1.cards_in_hand.append(card1)

            if common_cards_p2:
                card2 = random.choice(common_cards_p2)
                self.player2.deck.remove(card2)
                self.player2.cards_in_hand.append(card2)

            if card1:
                print(f"[Init] P1 dealt {card1.name} (common)")
            if card2:
                print(f"[Init] P2 dealt {card2.name} (common)")

        self.player1.cards_drawn_this_turn = 0
        self.player2.cards_drawn_this_turn = 0

        self.selected_card = -1

        self.player1_x = 100
        self.player1_y = 400
        self.player2_x = 700
        self.player2_y = 400

        self.battle_p1_pos = [200, 330]
        self.battle_p2_pos = [1080, 330]
        self.battle_p1_direction = 'down'
        self.battle_p2_direction = 'down'
        self.battle_p1_moving = False
        self.battle_p2_moving = False
        self.battle_animation_frame = 0
        self.battle_animation_timer = 0

        self.p1_health = 100
        self.p2_health = 100
        self.p1_ammo = 6
        self.p2_ammo = 6
        self.p1_max_ammo = 6
        self.p2_max_ammo = 6
        self.p1_last_shot_time = 0
        self.p2_last_shot_time = 0
        self.shot_cooldown = 0.2
        self.p1_reload_start_time = 0
        self.p2_reload_start_time = 0
        self.reload_duration = 3.0
        self.p1_reloading = False
        self.p2_reloading = False
        self.bullets = []

        self.battle_start_time = 0
        self.battle_time_limit = 30.0
        self.battle_winner = None
        self.show_win_screen = False

        self.visual_effects = []

    class VisualEffect:
        def __init__(self, x, y, text, color=(255, 255, 255), duration=1.5, font_size=32):
            self.x = x
            self.y = y
            self.start_y = y
            self.text = text
            self.color = color
            self.duration = duration
            self.start_time = time.time()
            self.font_size = font_size
            self.active = True
            self.alpha = 255

        def update(self):
            current_time = time.time()
            elapsed = current_time - self.start_time

            if elapsed >= self.duration:
                self.active = False
                return

            progress = elapsed / self.duration
            self.y = self.start_y - (progress * 60)

            fade_progress = min(1.0, elapsed / (self.duration * 0.7))
            if fade_progress > 0.7:
                self.alpha = int(255 * (1.0 - (fade_progress - 0.7) / 0.3))
            else:
                self.alpha = 255

        def draw(self, screen, font):
            if not self.active:
                return

            text_surface = font.render(self.text, True, self.color)
            text_surface.set_alpha(self.alpha)

            text_rect = text_surface.get_rect(center=(int(self.x), int(self.y)))
            screen.blit(text_surface, text_rect)

    class Bullet:
        def __init__(self, x, y, direction, owner_id, damage=3):
            self.x = x
            self.y = y
            self.direction = direction
            self.owner = owner_id
            self.speed = 20
            self.damage = damage
            self.active = True

        def update(self):
            if self.direction == 'up':
                self.y -= self.speed
            elif self.direction == 'down':
                self.y += self.speed
            elif self.direction == 'left':
                self.x -= self.speed
            elif self.direction == 'right':
                self.x += self.speed

            if self.x < 0 or self.x > SCREEN_WIDTH or self.y < 0 or self.y > SCREEN_HEIGHT:
                self.active = False

    def _extract_small_sprite_frames(self, sprite_sheet):
        """Extract and scale 32x32 frames from sprite sheet to 64x64: 4 down, 2 right, 4 up, 2 left"""
        frames = {'down': [], 'right': [], 'up': [], 'left': []}
        frame_width, frame_height = 32, 32

        frame_positions = {
            'down': [0, 1, 2, 3],
            'right': [4, 5],
            'up': [6, 7, 8, 9],
            'left': [10, 11]
        }

        for direction, indices in frame_positions.items():
            for index in indices:
                x = index * frame_width
                frame_rect = pygame.Rect(x, 0, frame_width, frame_height)
                frame = sprite_sheet.subsurface(frame_rect).copy()
                scaled_frame = pygame.transform.scale(frame, (64, 64))
                frames[direction].append(scaled_frame)

        return frames

    def _reset_battle_positions(self):
        """Reset player positions for battle start"""
        self.battle_p1_pos = [200, 330]
        self.battle_p2_pos = [1080, 330]
        self.battle_p1_direction = 'down'
        self.battle_p2_direction = 'down'
        self.battle_p1_moving = False
        self.battle_p2_moving = False

    def _shoot_bullet(self, player, pos, direction):
        """Create a bullet from player position"""
        bullet_x = pos[0] + 32
        bullet_y = pos[1] + 32

        base_damage = 3
        player_obj = self.player1 if player == 1 else self.player2

        total_damage = int(base_damage * player_obj.buffs['damage'] + player_obj.buffs['next_hit_damage_boost'])

        bullet = self.Bullet(bullet_x, bullet_y, direction, player, total_damage)
        self.bullets.append(bullet)

        if player_obj.buffs['next_hit_damage_boost'] > 0:
            print(f"[COMBAT] {player_obj.name} shot enhanced bullet with +{player_obj.buffs['next_hit_damage_boost']} bonus damage (total: {total_damage})")
            player_obj.buffs['next_hit_damage_boost'] = 0


    def _start_reload(self, player):
        """Start reload process for player"""
        current_time = time.time()
        if player == 1:
            self.p1_reloading = True
            self.p1_reload_start_time = current_time
            print(f"[COMBAT] P1 started reloading...")
        else:
            self.p2_reloading = True
            self.p2_reload_start_time = current_time
            print(f"[COMBAT] P2 started reloading...")

    def _sync_battle_health(self):
        """Synchronize player health with battle health variables"""
        if self.p1_health != self.player1.health:
            self.p1_health = max(0, min(100, self.player1.health))
            self.player1.health = self.p1_health

        if self.p2_health != self.player2.health:
            self.p2_health = max(0, min(100, self.player2.health))
            self.player2.health = self.p2_health

    def _add_visual_effect(self, x, y, text, color=(255, 255, 255), duration=1.5):
        """Add a visual effect to be displayed"""
        effect = self.VisualEffect(x, y, text, color, duration)
        self.visual_effects.append(effect)

    def _update_visual_effects(self):
        """Update all active visual effects"""
        for effect in self.visual_effects[:]:
            effect.update()
            if not effect.active:
                self.visual_effects.remove(effect)

    def _check_instant_reload(self):
        """Check for instant reload requests from Ammo Pack cards and apply them"""
        if self.player1.buffs.get('instant_reload_requested', False):
            old_ammo = self.p1_ammo
            self.p1_ammo = self.p1_max_ammo
            self.p1_reloading = False
            self.player1.buffs['instant_reload_requested'] = False
            print(f"[CARD EFFECT] P1 instant reload! Ammo: {old_ammo}/{self.p1_max_ammo} -> {self.p1_ammo}/{self.p1_max_ammo}")

        if self.player2.buffs.get('instant_reload_requested', False):
            old_ammo = self.p2_ammo
            self.p2_ammo = self.p2_max_ammo
            self.p2_reloading = False
            self.player2.buffs['instant_reload_requested'] = False
            print(f"[CARD EFFECT] P2 instant reload! Ammo: {old_ammo}/{self.p2_max_ammo} -> {self.p2_ammo}/{self.p2_max_ammo}")

    def _update_buff_timers(self):
        """Update and expire timed buffs like movement speed"""
        import time
        current_time = time.time()

        if self.player1.buffs['movement_speed_timer'] > 0 and current_time >= self.player1.buffs['movement_speed_timer']:
            if self.player1.buffs['movement_speed'] != 1.0:
                print(f"[BUFF EXPIRED] P1 movement speed buff expired")
                self.player1.buffs['movement_speed'] = 1.0
                self.player1.buffs['movement_speed_timer'] = 0

        if self.player2.buffs['movement_speed_timer'] > 0 and current_time >= self.player2.buffs['movement_speed_timer']:
            if self.player2.buffs['movement_speed'] != 1.0:
                print(f"[BUFF EXPIRED] P2 movement speed buff expired")
                self.player2.buffs['movement_speed'] = 1.0
                self.player2.buffs['movement_speed_timer'] = 0

        if self.player1.buffs['dodge_timer'] > 0 and current_time >= self.player1.buffs['dodge_timer']:
            if self.player1.buffs['dodge_active']:
                print(f"[BUFF EXPIRED] P1 dodge effect expired")
                self.player1.buffs['dodge_active'] = False
                self.player1.buffs['dodge_timer'] = 0
                self.player1.buffs['dodge_shot_counter'] = 0

        if self.player2.buffs['dodge_timer'] > 0 and current_time >= self.player2.buffs['dodge_timer']:
            if self.player2.buffs['dodge_active']:
                print(f"[BUFF EXPIRED] P2 dodge effect expired")
                self.player2.buffs['dodge_active'] = False
                self.player2.buffs['dodge_timer'] = 0
                self.player2.buffs['dodge_shot_counter'] = 0

        if self.player1.buffs['reflect_timer'] > 0 and current_time >= self.player1.buffs['reflect_timer']:
            if self.player1.buffs['reflect_active']:
                print(f"[BUFF EXPIRED] P1 reflect effect expired")
                self.player1.buffs['reflect_active'] = False
                self.player1.buffs['reflect_timer'] = 0

        if self.player2.buffs['reflect_timer'] > 0 and current_time >= self.player2.buffs['reflect_timer']:
            if self.player2.buffs['reflect_active']:
                print(f"[BUFF EXPIRED] P2 reflect effect expired")
                self.player2.buffs['reflect_active'] = False
                self.player2.buffs['reflect_timer'] = 0

    def _update_bullets(self):
        """Update all bullets and handle collisions"""
        for bullet in self.bullets[:]:
            if not bullet.active:
                self.bullets.remove(bullet)
                continue

            bullet.update()

            if self._check_collision(bullet.x - 2, bullet.y - 2, 4, 4):
                bullet.active = False
                continue

            p1_rect = pygame.Rect(self.battle_p1_pos[0], self.battle_p1_pos[1], 50, 50)
            p2_rect = pygame.Rect(self.battle_p2_pos[0], self.battle_p2_pos[1], 50, 50)
            bullet_rect = pygame.Rect(bullet.x - 2, bullet.y - 2, 4, 4)

            if bullet.owner == 2 and bullet_rect.colliderect(p1_rect):
                bullet.active = False

                if self.player1.buffs['dodge_active']:
                    self.player1.buffs['dodge_shot_counter'] += 1
                    if self.player1.buffs['dodge_shot_counter'] == 1 or (self.player1.buffs['dodge_shot_counter'] - 1) % 8 == 0:
                        dodge_x = self.battle_p1_pos[0] + 32
                        dodge_y = self.battle_p1_pos[1] + 16
                        self._add_visual_effect(dodge_x, dodge_y, "DODGE!", (255, 255, 0), 2.0)
                        print(f"[COMBAT] P1 dodged shot #{self.player1.buffs['dodge_shot_counter']}! No damage taken")
                        continue

                damage_taken = bullet.damage
                self.p1_health -= damage_taken
                self.player1.health = self.p1_health
                print(f"[COMBAT] P1 hit! Health: {self.p1_health}/100")

                if self.player1.buffs['reflect_active']:
                    reflect_damage = int(damage_taken * 0.5)
                    self.p2_health -= reflect_damage
                    self.player2.health = self.p2_health
                    reflect_x = self.battle_p2_pos[0] + 32
                    reflect_y = self.battle_p2_pos[1] + 16
                    self._add_visual_effect(reflect_x, reflect_y, f"-{reflect_damage}!", (255, 0, 255), 1.5)
                    print(f"[REFLECT] P1 reflected {reflect_damage} damage back to P2! P2 Health: {self.p2_health}/100")
                    if self.p2_health <= 0:
                        self.p2_health = 0
                        self.player2.health = 0
                        print(f"[GAME OVER] P2 defeated by reflect damage! P1 wins the game!")
                        self._end_game_immediately(winner=1)
                if self.p1_health <= 0:
                    self.p1_health = 0
                    self.player1.health = 0
                    print(f"[GAME OVER] P1 defeated! P2 wins the game!")
                    self._end_game_immediately(winner=2)

            elif bullet.owner == 1 and bullet_rect.colliderect(p2_rect):
                bullet.active = False

                if self.player2.buffs['dodge_active']:
                    self.player2.buffs['dodge_shot_counter'] += 1
                    if self.player2.buffs['dodge_shot_counter'] == 1 or (self.player2.buffs['dodge_shot_counter'] - 1) % 8 == 0:
                        dodge_x = self.battle_p2_pos[0] + 32
                        dodge_y = self.battle_p2_pos[1] + 16
                        self._add_visual_effect(dodge_x, dodge_y, "DODGE!", (255, 255, 0), 2.0)
                        print(f"[COMBAT] P2 dodged shot #{self.player2.buffs['dodge_shot_counter']}! No damage taken")
                        continue

                damage_taken = bullet.damage
                self.p2_health -= damage_taken
                self.player2.health = self.p2_health
                print(f"[COMBAT] P2 hit! Health: {self.p2_health}/100")

                if self.player2.buffs['reflect_active']:
                    reflect_damage = int(damage_taken * 0.5)
                    self.p1_health -= reflect_damage
                    self.player1.health = self.p1_health
                    reflect_x = self.battle_p1_pos[0] + 32
                    reflect_y = self.battle_p1_pos[1] + 16
                    self._add_visual_effect(reflect_x, reflect_y, f"-{reflect_damage}!", (255, 0, 255), 1.5)
                    print(f"[REFLECT] P2 reflected {reflect_damage} damage back to P1! P1 Health: {self.p1_health}/100")
                    if self.p1_health <= 0:
                        self.p1_health = 0
                        self.player1.health = 0
                        print(f"[GAME OVER] P1 defeated by reflect damage! P2 wins the game!")
                        self._end_game_immediately(winner=2)
                if self.p2_health <= 0:
                    self.p2_health = 0
                    self.player2.health = 0
                    print(f"[GAME OVER] P2 defeated! P1 wins the game!")
                    self._end_game_immediately(winner=1)

    def _check_collision(self, x, y, width=64, height=64):
        """Check if position collides with wall pixels in battle map"""
        if not hasattr(self, 'battle_map'):
            return False

        if x < 0 or y < 0 or x + width >= SCREEN_WIDTH or y + height >= SCREEN_HEIGHT:
            return True

        wall_colors = [
            (52, 35, 140),
            (26, 26, 70),
            (63, 63, 116),
        ]

        check_points = [
            (x + 8, y + 8),
            (x + width - 8, y + 8),
            (x + 8, y + height - 8),
            (x + width - 8, y + height - 8),
            (x + width // 2, y + height // 2)
        ]

        for px, py in check_points:
            if 0 <= px < SCREEN_WIDTH and 0 <= py < SCREEN_HEIGHT:
                try:
                    pixel_color = self.battle_map.get_at((int(px), int(py)))
                    pixel_rgb = pixel_color[:3]
                    if pixel_rgb in wall_colors:
                        return True
                except:
                    return True
        return False

    def _find_valid_teleport_position(self, player_width=64, player_height=64, max_attempts=50):
        """Find a random valid position on the map without colliding with walls"""
        for _ in range(max_attempts):
            margin = 32
            x = random.randint(margin, SCREEN_WIDTH - player_width - margin)
            y = random.randint(margin, SCREEN_HEIGHT - player_height - margin)

            if not self._check_collision(x, y, player_width, player_height):
                return [x, y]

        center_x = SCREEN_WIDTH // 2 - player_width // 2
        center_y = SCREEN_HEIGHT // 2 - player_height // 2
        print(f"[TELEPORT WARNING] Could not find valid position after {max_attempts} attempts, using center position")
        return [center_x, center_y]

    def _update_battle_animation(self):
        """Update battle animation frames"""
        self.battle_animation_timer += 1
        if self.battle_animation_timer >= 25:
            self.battle_animation_frame += 1
            self.battle_animation_timer = 0

            p1_max_frames = len(self.p1_small_frames[self.battle_p1_direction])
            p2_max_frames = len(self.p2_small_frames[self.battle_p2_direction])

            if self.battle_animation_frame >= max(p1_max_frames, p2_max_frames):
                self.battle_animation_frame = 0

    def _handle_battle_movement(self, keys):
        """Handle player movement and shooting in battle phase"""
        base_move_speed = 15
        current_time = time.time()

        p1_move_speed = int(base_move_speed * self.player1.buffs['movement_speed'])
        p2_move_speed = int(base_move_speed * self.player2.buffs['movement_speed'])

        any_key = keys[pygame.K_w] or keys[pygame.K_s] or keys[pygame.K_a] or keys[pygame.K_d] or keys[pygame.K_UP] or keys[pygame.K_DOWN] or keys[pygame.K_LEFT] or keys[pygame.K_RIGHT]
        if any_key:
            print(f"[DEBUG] Movement handler called, keys pressed: W:{keys[pygame.K_w]} S:{keys[pygame.K_s]} A:{keys[pygame.K_a]} D:{keys[pygame.K_d]} UP:{keys[pygame.K_UP]} DOWN:{keys[pygame.K_DOWN]} LEFT:{keys[pygame.K_LEFT]} RIGHT:{keys[pygame.K_RIGHT]}")

        old_p1_pos = self.battle_p1_pos.copy()
        p1_moved = False

        if self.p1_health > 0:
            if keys[pygame.K_w]:
                print("[DEBUG] P1 moving up")
                self.battle_p1_pos[1] -= p1_move_speed
                self.battle_p1_direction = 'up'
                p1_moved = True
            elif keys[pygame.K_s]:
                print("[DEBUG] P1 moving down")
                self.battle_p1_pos[1] += p1_move_speed
                self.battle_p1_direction = 'down'
                p1_moved = True
            elif keys[pygame.K_a]:
                print("[DEBUG] P1 moving left")
                self.battle_p1_pos[0] -= p1_move_speed
                self.battle_p1_direction = 'left'
                p1_moved = True
            elif keys[pygame.K_d]:
                print("[DEBUG] P1 moving right")
                self.battle_p1_pos[0] += p1_move_speed
                self.battle_p1_direction = 'right'
                p1_moved = True

            if p1_moved and self._check_collision(self.battle_p1_pos[0], self.battle_p1_pos[1]):
                print(f"[DEBUG] P1 collision detected at {self.battle_p1_pos}, reverting to {old_p1_pos}")
                self.battle_p1_pos = old_p1_pos
                p1_moved = False

        self.battle_p1_moving = p1_moved

        old_p2_pos = self.battle_p2_pos.copy()
        p2_moved = False

        if self.p2_health > 0:
            if keys[pygame.K_UP]:
                print("[DEBUG] P2 moving up")
                self.battle_p2_pos[1] -= p2_move_speed
                self.battle_p2_direction = 'up'
                p2_moved = True
            elif keys[pygame.K_DOWN]:
                print("[DEBUG] P2 moving down")
                self.battle_p2_pos[1] += p2_move_speed
                self.battle_p2_direction = 'down'
                p2_moved = True
            elif keys[pygame.K_LEFT]:
                print("[DEBUG] P2 moving left")
                self.battle_p2_pos[0] -= p2_move_speed
                self.battle_p2_direction = 'left'
                p2_moved = True
            elif keys[pygame.K_RIGHT]:
                print("[DEBUG] P2 moving right")
                self.battle_p2_pos[0] += p2_move_speed
                self.battle_p2_direction = 'right'
                p2_moved = True

            if p2_moved and self._check_collision(self.battle_p2_pos[0], self.battle_p2_pos[1]):
                print(f"[DEBUG] P2 collision detected at {self.battle_p2_pos}, reverting to {old_p2_pos}")
                self.battle_p2_pos = old_p2_pos
                p2_moved = False

        self.battle_p2_moving = p2_moved

        if keys[pygame.K_SPACE] and not self.p1_reloading and self.p1_health > 0:
            if self.p1_ammo > 0 and current_time - self.p1_last_shot_time >= self.shot_cooldown:
                self._shoot_bullet(1, self.battle_p1_pos, self.battle_p1_direction)
                self.p1_ammo -= 1
                self.p1_last_shot_time = current_time
                print(f"[COMBAT] P1 shot! Ammo: {self.p1_ammo}/{self.p1_max_ammo}")

                if self.p1_ammo == 0:
                    self._start_reload(1)

        if keys[pygame.K_RETURN] and not self.p2_reloading and self.p2_health > 0:
            if self.p2_ammo > 0 and current_time - self.p2_last_shot_time >= self.shot_cooldown:
                self._shoot_bullet(2, self.battle_p2_pos, self.battle_p2_direction)
                self.p2_ammo -= 1
                self.p2_last_shot_time = current_time
                print(f"[COMBAT] P2 shot! Ammo: {self.p2_ammo}/{self.p2_max_ammo}")

                if self.p2_ammo == 0:
                    self._start_reload(2)

        if self.p1_reloading and current_time - self.p1_reload_start_time >= self.reload_duration:
            self.p1_ammo = self.p1_max_ammo
            self.p1_reloading = False
            print(f"[COMBAT] P1 reload complete! Ammo: {self.p1_ammo}/{self.p1_max_ammo}")

        if self.p2_reloading and current_time - self.p2_reload_start_time >= self.reload_duration:
            self.p2_ammo = self.p2_max_ammo
            self.p2_reloading = False
            print(f"[COMBAT] P2 reload complete! Ammo: {self.p2_ammo}/{self.p2_max_ammo}")


    def draw_battle_phase(self):
        """Draw the top-down shooter battle phase"""
        try:
            bg_scaled = pygame.transform.scale(self.bg_player1, (SCREEN_WIDTH, SCREEN_HEIGHT))
            self.screen.blit(bg_scaled, (0, 0))
        except:
            self.screen.fill((40, 60, 40))

        self.screen.blit(self.battle_map, (0, 0))

        self._update_battle_animation()

        self._sync_battle_health()

        self._check_instant_reload()

        self._update_buff_timers()

        self._update_visual_effects()

        self._update_bullets()
        for bullet in self.bullets:
            if bullet.active:
                color = (255, 255, 0) if bullet.owner == 1 else (255, 0, 255)
                pygame.draw.circle(self.screen, color, (int(bullet.x), int(bullet.y)), 3)

        keys = pygame.key.get_pressed()
        p2_key_pressed = keys[pygame.K_UP] or keys[pygame.K_DOWN] or keys[pygame.K_LEFT] or keys[pygame.K_RIGHT]

        p1_frame_index = self.battle_animation_frame % len(self.p1_small_frames[self.battle_p1_direction])
        p2_frame_index = self.battle_animation_frame % len(self.p2_small_frames[self.battle_p2_direction])

        p1_frame = self.p1_small_frames[self.battle_p1_direction][p1_frame_index]
        p2_frame = self.p2_small_frames[self.battle_p2_direction][p2_frame_index]

        if not self.battle_p1_moving:
            p1_frame = self.p1_small_frames[self.battle_p1_direction][0]
        if not self.battle_p2_moving:
            p2_frame = self.p2_small_frames[self.battle_p2_direction][0]

        self.screen.blit(p1_frame, self.battle_p1_pos)
        self.screen.blit(p2_frame, self.battle_p2_pos)

        if self.p1_reloading:
            reload_text = self.font.render("RELOADING", True, (255, 255, 0))
            reload_rect = reload_text.get_rect(center=(self.battle_p1_pos[0] + 32, self.battle_p1_pos[1] - 20))
            self.screen.blit(reload_text, reload_rect)

        if self.p2_reloading:
            reload_text = self.font.render("RELOADING", True, (255, 255, 0))
            reload_rect = reload_text.get_rect(center=(self.battle_p2_pos[0] + 32, self.battle_p2_pos[1] - 20))
            self.screen.blit(reload_text, reload_rect)

        for effect in self.visual_effects:
            effect.draw(self.screen, self.font)

        battle_text = self.font.render(f"Battle {self.battle_count + 1}/3 - Phase: {self.phase.name}", True, WHITE)
        self.screen.blit(battle_text, (SCREEN_WIDTH // 2 - battle_text.get_width() // 2, 40))

        p1_health_color = (255, 0, 0) if self.p1_health <= 30 else (255, 255, 0) if self.p1_health <= 60 else (0, 255, 0)
        p1_health_text = self.font.render(f"P1 Health: {max(0, self.p1_health)}/100", True, p1_health_color)
        self.screen.blit(p1_health_text, (10, 10))

        p2_health_color = (255, 0, 0) if self.p2_health <= 30 else (255, 255, 0) if self.p2_health <= 60 else (0, 255, 0)
        p2_health_text = self.font.render(f"P2 Health: {max(0, self.p2_health)}/100", True, p2_health_color)
        p2_health_rect = p2_health_text.get_rect()
        p2_health_rect.topright = (SCREEN_WIDTH - 10, 10)
        self.screen.blit(p2_health_text, p2_health_rect)

        if self.phase in [GamePhase.SHOOTER, GamePhase.SHOOTER_BATTLE] and (not hasattr(self, 'battle_start_time') or self.battle_start_time <= 0):
            self.battle_start_time = time.time()
            print(f"[TIMER] Battle timer started!")

        if hasattr(self, 'battle_start_time') and self.battle_start_time > 0:
            current_time = time.time()
            time_remaining = max(0, self.battle_time_limit - (current_time - self.battle_start_time))
            timer_color = (255, 0, 0) if time_remaining <= 10 else (255, 255, 0) if time_remaining <= 20 else (255, 255, 255)
            timer_text = self.font.render(f"Time: {int(time_remaining)}s", True, timer_color)
            timer_rect = timer_text.get_rect(center=(SCREEN_WIDTH // 2, 40))
            timer_bg = pygame.Surface((timer_text.get_width() + 20, timer_text.get_height() + 10))
            timer_bg.fill((0, 0, 0))
            timer_bg.set_alpha(128)
            timer_bg_rect = timer_bg.get_rect(center=(SCREEN_WIDTH // 2, 40))
            self.screen.blit(timer_bg, timer_bg_rect)
            self.screen.blit(timer_text, timer_rect)

        p1_key_pressed = keys[pygame.K_w] or keys[pygame.K_s] or keys[pygame.K_a] or keys[pygame.K_d]
        debug_text1 = self.small_font.render(f"P1 keys: {p1_key_pressed} | P1 moving: {self.battle_p1_moving}", True, WHITE)
        self.screen.blit(debug_text1, (10, 80))
        debug_text2 = self.small_font.render(f"P2 keys: {p2_key_pressed} | P2 pos: {self.battle_p2_pos} | P2 moving: {self.battle_p2_moving}", True, WHITE)
        self.screen.blit(debug_text2, (10, 100))

        self._draw_active_cards()

        controls_text = self.small_font.render("P1: WASD move, SPACE shoot, XCV use cards | P2: Arrow keys move, ENTER shoot, L;' use cards | ESC end battle", True, WHITE)
        controls_rect = controls_text.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT - 30))
        self.screen.blit(controls_text, controls_rect)

        if self.show_win_screen and self.battle_winner:
            overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
            overlay.set_alpha(180)
            overlay.fill((0, 0, 0))
            self.screen.blit(overlay, (0, 0))

            winner_name = "PLAYER 1" if self.battle_winner == 1 else "PLAYER 2"

            if self.phase == GamePhase.GAME_OVER:
                winner_text = pygame.font.Font(None, 84).render(f"{winner_name} WINS THE GAME!", True, (255, 215, 0))
                winner_rect = winner_text.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 - 80))
                self.screen.blit(winner_text, winner_rect)

                game_over_text = pygame.font.Font(None, 48).render("GAME OVER", True, (255, 100, 100))
                game_over_rect = game_over_text.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 - 20))
                self.screen.blit(game_over_text, game_over_rect)

                restart_text = self.font.render("Press SPACE to return to main menu", True, WHITE)
                restart_rect = restart_text.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 + 50))
                self.screen.blit(restart_text, restart_rect)
            else:
                winner_text = pygame.font.Font(None, 72).render(f"{winner_name} WINS!", True, (255, 255, 0))
                winner_rect = winner_text.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 - 50))
                self.screen.blit(winner_text, winner_rect)

                continue_text = self.font.render("Press SPACE to continue to next round", True, WHITE)
                continue_rect = continue_text.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 + 50))
                self.screen.blit(continue_text, continue_rect)

    def _reset_battle_positions(self):
        """Reset player positions for battle phase and set appropriate map"""
        current_battle = min(3, max(1, self.battle_count + 1))
        self._set_battle_map(current_battle)

        self.battle_p1_direction = 'down'
        self.battle_p2_direction = 'down'
        self.battle_p1_moving = False
        self.battle_p2_moving = False
        self.battle_animation_frame = 0
        self.battle_animation_timer = 0

    def _find_safe_spawn_position(self, preferred_x, preferred_y, search_radius=100):
        """Find a safe spawn position near the preferred coordinates"""
        if not self._check_collision(preferred_x, preferred_y):
            return [preferred_x, preferred_y]

        for radius in range(32, search_radius, 32):
            for dx in range(-radius, radius + 1, 32):
                for dy in range(-radius, radius + 1, 32):
                    test_x = preferred_x + dx
                    test_y = preferred_y + dy

                    if (64 <= test_x <= SCREEN_WIDTH - 128 and
                        64 <= test_y <= SCREEN_HEIGHT - 128):
                        if not self._check_collision(test_x, test_y):
                            print(f"[Spawn] Found safe position at [{test_x}, {test_y}] (offset from [{preferred_x}, {preferred_y}])")
                            return [test_x, test_y]

        center_positions = [
            [SCREEN_WIDTH // 4, SCREEN_HEIGHT // 2],
            [3 * SCREEN_WIDTH // 4, SCREEN_HEIGHT // 2],
            [SCREEN_WIDTH // 2, SCREEN_HEIGHT // 4],
            [SCREEN_WIDTH // 2, 3 * SCREEN_HEIGHT // 4],
        ]

        for pos in center_positions:
            if not self._check_collision(pos[0], pos[1]):
                print(f"[Spawn] Using fallback safe position at {pos}")
                return pos

        print(f"[Spawn] WARNING: Could not find safe spawn position, using [{preferred_x}, {preferred_y}]")
        return [preferred_x, preferred_y]

    def _end_game_immediately(self, winner):
        """Immediately end the game when a player dies"""
        self.winner = f"Player {winner}"
        self.phase = GamePhase.GAME_OVER
        self.battle_winner = winner
        self.show_win_screen = True

        self.bullets.clear()
        self.battle_start_time = 0

        print(f"[GAME OVER] Game ended immediately! {self.winner} wins!")

    def _restart_game(self):
        """Restart the game back to the home screen"""
        self.phase = GamePhase.HOME
        self.battle_count = 0
        self.turn_count = 0
        self.winner = None
        self.battle_winner = None
        self.show_win_screen = False

        self.p1_health = 100
        self.p2_health = 100
        self.player1.health = 100
        self.player2.health = 100

        self.player1.life_tokens = 10
        self.player2.life_tokens = 10

        self.bullets.clear()
        self.battle_start_time = 0

        self.current_player = self.player1

        print(f"[RESTART] Game restarted, returning to home screen")

    def _draw_active_cards(self):
        """Draw active cards for both players during battle phase"""
        p1_start_y = 150
        p1_keys = ['X', 'C', 'V']

        p1_cards_to_show = self.player1.active_cards[:3]
        while len(p1_cards_to_show) < 3:
            p1_cards_to_show.append(None)

        for i in range(3):
            y_pos = p1_start_y + (i * 60)
            card = p1_cards_to_show[i] if i < len(p1_cards_to_show) else None

            if card is None:
                card_bg = pygame.Rect(10, y_pos, 120, 50)
                pygame.draw.rect(self.screen, (20, 20, 20), card_bg)
                pygame.draw.rect(self.screen, (60, 60, 60), card_bg, 2)
            else:
                card_bg = pygame.Rect(10, y_pos, 120, 50)
                pygame.draw.rect(self.screen, (40, 40, 80), card_bg)
                pygame.draw.rect(self.screen, (120, 120, 150), card_bg, 2)

            key_color = (100, 100, 100) if card is None else (255, 255, 0)
            key_text = self.small_font.render(f"{p1_keys[i]}:", True, key_color)
            self.screen.blit(key_text, (15, y_pos + 5))

            if card is None:
                used_text = self.mini_font.render("USED", True, (100, 100, 100))
                self.screen.blit(used_text, (50, y_pos + 20))
            else:
                if card.name in self.card_images:
                    card_image = self.card_images[card.name]
                    scaled_card = pygame.transform.scale(card_image, (35, 40))
                    self.screen.blit(scaled_card, (50, y_pos + 5))
                else:
                    card_text = self.mini_font.render(card.name, True, WHITE)
                    self.screen.blit(card_text, (50, y_pos + 15))

                short_name = card.name[:8] + "..." if len(card.name) > 8 else card.name
                name_text = self.mini_font.render(short_name, True, (200, 200, 200))
                self.screen.blit(name_text, (90, y_pos + 25))

        p2_start_y = 150
        p2_keys = ['L', ';', "'"]

        p2_cards_to_show = self.player2.active_cards[:3]
        while len(p2_cards_to_show) < 3:
            p2_cards_to_show.append(None)

        for i in range(3):
            y_pos = p2_start_y + (i * 60)
            card = p2_cards_to_show[i] if i < len(p2_cards_to_show) else None

            if card is None:
                card_bg = pygame.Rect(SCREEN_WIDTH - 130, y_pos, 120, 50)
                pygame.draw.rect(self.screen, (20, 20, 20), card_bg)
                pygame.draw.rect(self.screen, (60, 60, 60), card_bg, 2)
            else:
                card_bg = pygame.Rect(SCREEN_WIDTH - 130, y_pos, 120, 50)
                pygame.draw.rect(self.screen, (80, 40, 40), card_bg)
                pygame.draw.rect(self.screen, (150, 120, 120), card_bg, 2)

            key_color = (100, 100, 100) if card is None else (255, 255, 0)
            key_text = self.small_font.render(f"{p2_keys[i]}:", True, key_color)
            self.screen.blit(key_text, (SCREEN_WIDTH - 125, y_pos + 5))

            if card is None:
                used_text = self.mini_font.render("USED", True, (100, 100, 100))
                self.screen.blit(used_text, (SCREEN_WIDTH - 80, y_pos + 20))
            else:
                if card.name in self.card_images:
                    card_image = self.card_images[card.name]
                    scaled_card = pygame.transform.scale(card_image, (35, 40))
                    self.screen.blit(scaled_card, (SCREEN_WIDTH - 80, y_pos + 5))
                else:
                    card_text = self.mini_font.render(card.name, True, WHITE)
                    self.screen.blit(card_text, (SCREEN_WIDTH - 80, y_pos + 15))

                short_name = card.name[:8] + "..." if len(card.name) > 8 else card.name
                name_text = self.mini_font.render(short_name, True, (200, 200, 200))
                self.screen.blit(name_text, (SCREEN_WIDTH - 120, y_pos + 25))

    def _set_battle_map(self, battle_number):
        """Set the current battle map and spawn positions - now uses map 1 for all battles"""
        if hasattr(self, 'battle_maps') and 1 in self.battle_maps:
            self.battle_map = self.battle_maps[1]
            print(f"[Battle] Set to map 1 (walls1.png) for battle {battle_number}")
        else:
            print(f"[Battle] Warning: Map 1 not found, using fallback")
            self.battle_map = self.battle_maps.get(1, None)

        preferred_p1 = [128, 320]
        preferred_p2 = [1088, 320]

        self.battle_p1_pos = self._find_safe_spawn_position(preferred_p1[0], preferred_p1[1])
        self.battle_p2_pos = self._find_safe_spawn_position(preferred_p2[0], preferred_p2[1])

    def update_character_animation(self):
        """Update character animation frames"""
        self.animation_timer += 1

        if self.animation_timer >= self.blink_delay:
            self.current_frame = (self.current_frame + 1) % 4
            self.animation_timer = 0

            if self.current_frame == 1:
                self.blink_delay = 5
            elif self.current_frame == 2:
                self.blink_delay = 4
            elif self.current_frame == 3:
                self.blink_delay = 4
            else:
                self.blink_delay = 15

    def get_character_frame(self, player):
        """Get current animation frame for specified player"""
        if player == self.player1:
            return self.p1_frames[self.current_frame]
        else:
            return self.p2_frames[self.current_frame]

    def handle_home_events(self, event):
        """Handle events on the home screen using unified button system"""
        if event.type == pygame.KEYDOWN:
            if event.key in [pygame.K_SPACE, pygame.K_RETURN]:
                self.phase = GamePhase.CARD
        elif event.type == pygame.MOUSEBUTTONDOWN:
            self.mouse_pos = pygame.mouse.get_pos()
            self.mouse_clicked = True
            if 'play_button' in self.buttons:
                if self.buttons['play_button'].is_clicked(self.mouse_pos, self.mouse_clicked):
                    self.phase = GamePhase.CARD
        else:
            self.mouse_pos = pygame.mouse.get_pos()
            self.mouse_clicked = False

    def handle_card_phase_events(self, event):
        """Handle events during card phase using unified button system - cards cannot be played here"""
        if event.type == pygame.MOUSEBUTTONDOWN:
            self.mouse_pos = pygame.mouse.get_pos()
            self.mouse_clicked = True

            button_actions = {
                'draw_free': ('draw_card', {'card_type': 'free'}),
                'draw_extra': ('draw_card', {'card_type': 'extra'}),
                'draw_upgrade': ('draw_card', {'card_type': 'upgrade'}),
                'draw_ultimate': ('draw_card', {'card_type': 'ultimate'}),
                'end_turn': ('end_turn', {})
            }

            for button_name, (action, kwargs) in button_actions.items():
                if button_name in self.buttons:
                    if self.buttons[button_name].is_clicked(self.mouse_pos, self.mouse_clicked):
                        self.state_manager.execute_action(action, **kwargs)
                        break

        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_LEFT:
                if len(self.current_player.cards_in_hand) > 0:
                    self.focused_card_index = max(0, self.focused_card_index - 1)
                    print(f"[Focus] Card {self.focused_card_index + 1}/{len(self.current_player.cards_in_hand)} focused")
            elif event.key == pygame.K_RIGHT:
                if len(self.current_player.cards_in_hand) > 0:
                    self.focused_card_index = min(len(self.current_player.cards_in_hand) - 1, self.focused_card_index + 1)
                    print(f"[Focus] Card {self.focused_card_index + 1}/{len(self.current_player.cards_in_hand)} focused")
        elif event.type == pygame.MOUSEWHEEL:
            if len(self.current_player.cards_in_hand) > 0:
                if event.y > 0:
                    self.focused_card_index = max(0, self.focused_card_index - 1)
                elif event.y < 0:
                    self.focused_card_index = min(len(self.current_player.cards_in_hand) - 1, self.focused_card_index + 1)
                print(f"[Focus] Card {self.focused_card_index + 1}/{len(self.current_player.cards_in_hand)} focused")
        else:
            self.mouse_pos = pygame.mouse.get_pos()
            self.mouse_clicked = False

    def handle_shooter_prep_events(self, event):
        """Handle card selection for shooter prep phase with mouse clicks"""
        if event.type == pygame.MOUSEBUTTONDOWN:
            mouse_pos = pygame.mouse.get_pos()

            if hasattr(self, 'card_rects') and self.card_rects:
                for i, (card_rect, is_selectable) in enumerate(self.card_rects):
                    if card_rect.collidepoint(mouse_pos) and is_selectable:
                        if i < len(self.current_player.cards_in_hand) and len(self.current_player.active_cards) < 3:
                            card = self.current_player.cards_in_hand.pop(i)
                            self.current_player.active_cards.append(card)
                            print(f"[Prep] {self.current_player.name} selected {card.name} for battle (removed from inventory)")
                            print(f"[Prep] {self.current_player.name} now has {len(self.current_player.cards_in_hand)} cards in hand, {len(self.current_player.active_cards)} active cards")
                            break

        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_RETURN:
                if self.current_player == self.player1 and not hasattr(self, 'prep_done_p1'):
                    self.prep_done_p1 = True
                    self.current_player = self.player2
                elif self.current_player == self.player2 and not hasattr(self, 'prep_done_p2'):
                    self.prep_done_p2 = True
                    self.phase = GamePhase.SHOOTER

                    print(f"[Battle] Starting battle {self.battle_count + 1}/3")
                    self._reset_battle_positions()
                    self.battle_start_time = time.time()
                    self.battle_winner = None

                    self.p1_health = self.player1.health
                    self.p2_health = self.player2.health
                    print(f"[Battle] Health sync - P1: {self.p1_health}, P2: {self.p2_health}")

                    for player in [self.player1, self.player2]:
                        opponent = self.player2 if player == self.player1 else self.player1
                        for card in player.active_cards:
                            if card and 'remove_opponent_card' in card.effects:
                                continue
                            player._apply_card_effect(card, opponent)

    def handle_shooter_events(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_SPACE:
                if self.phase == GamePhase.GAME_OVER and self.show_win_screen:
                    print(f"[GAME OVER] Returning to main menu")
                    self._restart_game()
                    return

                if self.show_win_screen and self.battle_winner:
                    print(f"[WIN] Round ended! Winner: Player {self.battle_winner}")
                    self.end_shooter_phase()
                    return

                if self.phase == GamePhase.SHOOTER_PREP:
                    self.phase = GamePhase.SHOOTER
                    self.shooter_timer = 60.0
                    self._reset_battle_positions()
                    self.battle_start_time = time.time()
                    self.battle_winner = None
                    self.show_win_screen = False
                    print(f"[BATTLE] Battle started! 60 second timer begins.")
            elif event.key == pygame.K_ESCAPE:
                if self.phase in [GamePhase.SHOOTER, GamePhase.SHOOTER_BATTLE]:
                    self.end_shooter_phase()

            if self.p1_health > 0:
                if event.key == pygame.K_x:
                    card_index = 0
                elif event.key == pygame.K_c:
                    card_index = 1
                elif event.key == pygame.K_v:
                    card_index = 2
                else:
                    card_index = -1

                if 0 <= card_index < len(self.player1.active_cards):
                    card = self.player1.active_cards[card_index]
                    if card is not None:
                        print(f"[CARD] P1 used card {card_index + 1}: {card.name}")
                        self.state_manager.use_card_in_shooter(self.player1, card_index)
                    else:
                        print(f"[CARD] P1 tried to use card {card_index + 1} but it's already been used")

            if self.p2_health > 0:
                if event.key == pygame.K_l:
                    card_index = 0
                elif event.key == pygame.K_SEMICOLON:
                    card_index = 1
                elif event.key == pygame.K_QUOTE:
                    card_index = 2
                else:
                    card_index = -1

                if 0 <= card_index < len(self.player2.active_cards):
                    card = self.player2.active_cards[card_index]
                    if card is not None:
                        print(f"[CARD] P2 used card {card_index + 1}: {card.name}")
                        self.state_manager.use_card_in_shooter(self.player2, card_index)
                    else:
                        print(f"[CARD] P2 tried to use card {card_index + 1} but it's already been used")

    def _reset_shooter_positions(self):
        """Reset player positions for shooter phase"""
        if hasattr(self, 'player1') and hasattr(self, 'player2'):
            self.player1.x = 100
            self.player1.y = SCREEN_HEIGHT - GROUND_HEIGHT - self.player1.radius
            self.player2.x = SCREEN_WIDTH - 100
            self.player2.y = SCREEN_HEIGHT - GROUND_HEIGHT - self.player2.radius
            self.player1.bullets.clear()
            self.player2.bullets.clear()

    def _player_shoot(self, player, direction):
        """Handle player shooting"""
        if player and len(player.bullets) < 3:
            player.shoot()

    def card_phase_actions_available(self) -> bool:
        """Return True if any player can still perform a card phase action"""
        for player in (self.player1, self.player2):
            if player.deck and len(player.cards_in_hand) < player.max_hand_size:
                return True
            if player.life_tokens >= 1 and player.deck and len(player.cards_in_hand) < player.max_hand_size:
                return True

        turns_in_current_round = ((self.turn_count - 1) % 6) + 1 if self.turn_count > 0 else 0
        if turns_in_current_round < 6:
            return True

        return False

    def draw_card_phase(self):
        """Draw the card phase UI with 80-20 split and side-based layout using background images"""
        if hasattr(self, 'card_music') and self.card_music:
            if not pygame.mixer.get_busy():
                self.card_music.play(-1)
            """Draw the card phase UI with 80-20 split and side-based layout using background images"""
            self.screen.fill(BLACK)

            self.update_character_animation()

            if not hasattr(self, 'focused_card_index') and len(self.current_player.cards_in_hand) > 0:
                self.focused_card_index = len(self.current_player.cards_in_hand) // 2
                print(f"[Focus] Initialized to middle card ({self.focused_card_index + 1}/{len(self.current_player.cards_in_hand)})")

        large_panel_width = int(SCREEN_WIDTH * 0.80)
        small_panel_width = SCREEN_WIDTH - large_panel_width

        active_player = self.current_player
        inactive_player = self.player2 if active_player == self.player1 else self.player1

        if active_player == self.player1:
            active_panel_x = 0
            inactive_panel_x = large_panel_width
            active_panel_width = large_panel_width
            inactive_panel_width = small_panel_width
            active_bg = self.bg_player1
            inactive_bg = self.bg_player2
        else:
            active_panel_x = small_panel_width
            inactive_panel_x = 0
            active_panel_width = large_panel_width
            inactive_panel_width = small_panel_width
            active_bg = self.bg_player2
            inactive_bg = self.bg_player1


        active_aspect_ratio = active_panel_width / SCREEN_HEIGHT
        original_aspect_ratio = 640 / 360

        if active_aspect_ratio > original_aspect_ratio:
            crop_height = int(640 / active_aspect_ratio)
            crop_width = 640
            crop_x = 0
            crop_y = (360 - crop_height) // 2
        else:
            crop_width = int(360 * active_aspect_ratio)
            crop_height = 360
            crop_x = (640 - crop_width) // 2
            crop_y = 0

        active_crop_rect = pygame.Rect(crop_x, crop_y, crop_width, crop_height)
        active_bg_cropped = active_bg.subsurface(active_crop_rect)
        active_bg_final = pygame.transform.scale(active_bg_cropped, (active_panel_width, SCREEN_HEIGHT))
        self.screen.blit(active_bg_final, (active_panel_x, 0))

        inactive_aspect_ratio = inactive_panel_width / SCREEN_HEIGHT

        if inactive_aspect_ratio > original_aspect_ratio:
            crop_height = int(640 / inactive_aspect_ratio)
            crop_width = 640
            crop_x = 0
            crop_y = (360 - crop_height) // 2
        else:
            crop_width = int(360 * inactive_aspect_ratio)
            crop_height = 360
            crop_x = (640 - crop_width) // 2
            crop_y = 0

        inactive_crop_rect = pygame.Rect(crop_x, crop_y, crop_width, crop_height)
        inactive_bg_cropped = inactive_bg.subsurface(inactive_crop_rect)
        inactive_bg_final = pygame.transform.scale(inactive_bg_cropped, (inactive_panel_width, SCREEN_HEIGHT))
        self.screen.blit(inactive_bg_final, (inactive_panel_x, 0))

        divider_x = large_panel_width if active_player == self.player1 else small_panel_width
        pygame.draw.line(self.screen, (100, 100, 120), (divider_x, 0), (divider_x, SCREEN_HEIGHT), 4)

        self._draw_active_player_section(active_panel_x, active_panel_width, active_player)
        self._draw_inactive_player_section(inactive_panel_x, inactive_panel_width, inactive_player)

    def _draw_active_player_section(self, panel_x, panel_width, active_player):
        """Draw the active player's large section with character, buttons, and cards"""
        char_area_width = 650

        if active_player == self.player1:
            char_display_x = panel_x - 50
            cards_area_x = panel_x + 500
            cards_area_width = panel_width - 520
        else:
            char_display_x = panel_x + panel_width - char_area_width + 125
            cards_area_x = panel_x + 20
            cards_area_width = panel_width - 520

        char_display_y = SCREEN_HEIGHT - 576

        char_frame = self.get_character_frame(active_player)
        scale_factor = min(600/128, 600/192)
        scaled_width = int(128 * scale_factor)
        scaled_height = int(192 * scale_factor)
        big_char_image = pygame.transform.scale(char_frame, (scaled_width, scaled_height))


        centered_x = char_display_x + (600 - scaled_width) // 2
        centered_y = char_display_y + (600 - scaled_height) // 2
        self.screen.blit(big_char_image, (centered_x, centered_y))

        if active_player == self.player1:
            text_center_x = char_display_x + 300
        else:
            text_center_x = char_display_x + 300 + 50

        header_text = self.font.render(f"{active_player.name}'s Turn", True, WHITE)
        header_rect = header_text.get_rect(center=(text_center_x, 50))
        self.screen.blit(header_text, header_rect)

        tokens_text = self.font.render(f"Tokens: {active_player.life_tokens}", True, WHITE)
        tokens_rect = tokens_text.get_rect(center=(text_center_x, 80))
        self.screen.blit(tokens_text, tokens_rect)

        cards_in_hand = len(active_player.cards_in_hand)
        turns_in_round = ((self.turn_count - 1) % 6) + 1 if self.turn_count > 0 else 0
        player_turns = (turns_in_round + 1) // 2
        progress_text = self.small_font.render(f"Cards: {cards_in_hand} | Battle {self.battle_count + 1}/3 | Turn {turns_in_round}/6", True, LIGHT_GRAY)
        progress_rect = progress_text.get_rect(center=(text_center_x, char_display_y - 10))
        self.screen.blit(progress_text, progress_rect)

        self._create_card_phase_buttons(cards_area_x, cards_area_width, active_player)
        self._draw_cards_section(cards_area_x, cards_area_width, active_player)

    def _draw_inactive_player_section(self, panel_x, panel_width, inactive_player):
        """Draw the inactive player's small section"""
        original_width = 128
        original_height = 192
        aspect_ratio = original_width / original_height

        desired_height = 168
        char_width = int(desired_height * aspect_ratio)
        char_height = desired_height

        if inactive_player == self.player1:
            char_x = 10
        else:
            char_x = SCREEN_WIDTH - char_width - 10

        char_y = SCREEN_HEIGHT - char_height - 10

        small_char_frame = self.get_character_frame(inactive_player)
        small_char_image = pygame.transform.scale(small_char_frame, (char_width, char_height))

        char_bg = pygame.Rect(char_x - 5, char_y - 5, char_width + 10, char_height + 10)
        pygame.draw.rect(self.screen, (20, 20, 30), char_bg, border_radius=8)
        pygame.draw.rect(self.screen, (60, 60, 80), char_bg, 2, border_radius=8)

        self.screen.blit(small_char_image, (char_x, char_y))

        name_text = self.small_font.render(inactive_player.name, True, LIGHT_GRAY)
        name_rect = name_text.get_rect(center=(panel_x + panel_width // 2, 100))
        self.screen.blit(name_text, name_rect)

        tokens_text = self.small_font.render(f"Tokens: {inactive_player.life_tokens}", True, LIGHT_GRAY)
        tokens_rect = tokens_text.get_rect(center=(panel_x + panel_width // 2, 130))
        self.screen.blit(tokens_text, tokens_rect)

        cards_text = self.small_font.render(f"Cards: {len(inactive_player.cards_in_hand)}", True, LIGHT_GRAY)
        cards_rect = cards_text.get_rect(center=(panel_x + panel_width // 2, 160))
        self.screen.blit(cards_text, cards_rect)

        waiting_text = self.small_font.render("Waiting...", True, DARK_GRAY)
        waiting_rect = waiting_text.get_rect(center=(panel_x + panel_width // 2, 190))
        self.screen.blit(waiting_text, waiting_rect)

    def _draw_big_character_section(self, char_x, char_width, active_player, inactive_player):
        """Draw large character display with player info"""
        char_width = 150
        char_height = 180

        if active_player == self.player1:
            char_display_x = 10
        else:
            char_display_x = SCREEN_WIDTH - char_width - 10

        char_display_y = SCREEN_HEIGHT - char_height - 10

        char_bg = pygame.Rect(char_display_x - 5, char_display_y - 5, char_width + 10, char_height + 10)
        pygame.draw.rect(self.screen, (30, 30, 40), char_bg, border_radius=8)
        pygame.draw.rect(self.screen, (80, 80, 100), char_bg, 2, border_radius=8)

        char_frame = self.get_character_frame(active_player)
        char_image = pygame.transform.scale(char_frame, (char_width, char_height))
        self.screen.blit(char_image, (char_display_x, char_display_y))

        header_text = self.font.render(f"{active_player.name}'s Turn", True, WHITE)
        header_rect = header_text.get_rect(center=(char_x + char_width // 2, 50))
        self.screen.blit(header_text, header_rect)

        tokens_text = self.font.render(f"Tokens: {active_player.life_tokens}", True, WHITE)
        tokens_rect = tokens_text.get_rect(center=(char_x + char_width // 2, 80))
        self.screen.blit(tokens_text, tokens_rect)

        cards_in_hand = len(active_player.cards_in_hand)
        progress_text = self.small_font.render(f"Cards: {cards_in_hand}/7 (Turn {self.turn_count}/8)", True, LIGHT_GRAY)
        progress_rect = progress_text.get_rect(center=(char_x + char_width // 2, 110))
        self.screen.blit(progress_text, progress_rect)

        inactive_y = SCREEN_HEIGHT - 120
        inactive_header = self.small_font.render(f"{inactive_player.name} - Waiting", True, LIGHT_GRAY)
        inactive_rect = inactive_header.get_rect(center=(char_x + char_width // 2, inactive_y))
        self.screen.blit(inactive_header, inactive_rect)

        inactive_info = self.small_font.render(f"Tokens: {inactive_player.life_tokens} | Cards: {len(inactive_player.cards_in_hand)}", True, LIGHT_GRAY)
        inactive_info_rect = inactive_info.get_rect(center=(char_x + char_width // 2, inactive_y + 25))
        self.screen.blit(inactive_info, inactive_info_rect)

    def _draw_player_info(self, active_x, active_width, active_player):
        """Draw active player information"""
        header_text = self.font.render(f"{active_player.name}'s Turn", True, WHITE)
        self.screen.blit(header_text, (active_x + 20, 15))
        tokens_text = self.font.render(f"Tokens: {active_player.life_tokens}", True, WHITE)
        self.screen.blit(tokens_text, (active_x + 20, 55))

        cards_in_hand = len(active_player.cards_in_hand)
        progress_text = self.small_font.render(f"Cards: {cards_in_hand}/7 (Turn {self.turn_count}/8)", True, LIGHT_GRAY)
        self.screen.blit(progress_text, (active_x + 20, 85))

    def _draw_cards_section(self, cards_x, cards_width, active_player):
        """Draw player cards with center-focused view and smaller side cards"""
        if len(active_player.cards_in_hand) == 0:
            return

        card_area_y = 200

        self.focused_card_index = max(0, min(self.focused_card_index, len(active_player.cards_in_hand) - 1))

        center_card_width = 280
        center_card_height = 360
        side_card_width = 100
        side_card_height = 130

        viewport_center = cards_x + cards_width // 2

        if active_player == self.player1:
            center_offset = -60
        else:
            center_offset = 10

        center_card_x = viewport_center - center_card_width // 2 + center_offset
        center_card_y = card_area_y

        focused_card = active_player.cards_in_hand[self.focused_card_index]
        rarity_color = {
            'common': GRAY,
            'rare': BLUE,
            'epic': (128, 0, 128),
            'legendary': (255, 215, 0)
        }.get(focused_card.rarity, GRAY)

        rarity_text = self.small_font.render(f"[{focused_card.rarity.upper()}]", True, rarity_color)
        rarity_rect = rarity_text.get_rect(center=(center_card_x + center_card_width // 2, center_card_y - 25))
        self.screen.blit(rarity_text, rarity_rect)

        self._draw_single_card(focused_card, center_card_x, center_card_y,
                              center_card_width, center_card_height, True)

        side_spacing = 10

        if self.focused_card_index > 0:
            left_card = active_player.cards_in_hand[self.focused_card_index - 1]
            left_x = center_card_x - side_card_width - side_spacing
            left_y = center_card_y + (center_card_height - side_card_height) // 2
            self._draw_single_card(left_card, left_x, left_y,
                                  side_card_width, side_card_height, False)

        if self.focused_card_index < len(active_player.cards_in_hand) - 1:
            right_card = active_player.cards_in_hand[self.focused_card_index + 1]
            right_x = center_card_x + center_card_width + side_spacing
            right_y = center_card_y + (center_card_height - side_card_height) // 2
            self._draw_single_card(right_card, right_x, right_y,
                                  side_card_width, side_card_height, False)

        desc_y = center_card_y + center_card_height + 20
        self._draw_card_description(focused_card, center_card_x, desc_y, center_card_width)

        nav_y = desc_y + 100
        nav_text = self.small_font.render(f"Card {self.focused_card_index + 1}/{len(active_player.cards_in_hand)} (Use arrow keys or scroll)", True, GRAY)
        nav_rect = nav_text.get_rect(center=(viewport_center + center_offset, nav_y))
        self.screen.blit(nav_text, nav_rect)

    def _draw_card_description(self, card, x, y, width):
        """Draw detailed card description below the center card"""
        desc_bg_height = 70
        desc_bg = pygame.Rect(x, y, width, desc_bg_height)
        pygame.draw.rect(self.screen, (30, 30, 40), desc_bg, border_radius=5)
        pygame.draw.rect(self.screen, (80, 80, 100), desc_bg, 2, border_radius=5)

        name_text = self.small_font.render(f"{card.name} ({card.card_type.name})", True, WHITE)
        self.screen.blit(name_text, (x + 10, y + 8))

        desc_lines = self._wrap_text(card.description, width - 20, self.mini_font)
        for i, line in enumerate(desc_lines[:3]):
            desc_text = self.mini_font.render(line, True, LIGHT_GRAY)
            self.screen.blit(desc_text, (x + 10, y + 30 + i * 12))

    def _draw_single_card(self, card, x, y, width, height, is_focused):
        """Draw a single card with specified dimensions using card images"""
        if hasattr(self, 'card_images') and card.name in self.card_images:
            card_image = self.card_images[card.name]
            scaled_image = pygame.transform.scale(card_image, (width, height))
            self.screen.blit(scaled_image, (x, y))

            if is_focused:
                border_color = YELLOW
                border_width = 3
                card_rect = pygame.Rect(x, y, width, height)
                pygame.draw.rect(self.screen, border_color, card_rect, border_width, border_radius=8)
        else:
            bg_color = (50, 50, 60) if is_focused else (35, 35, 45)
            border_color = (120, 120, 140) if is_focused else (80, 80, 90)
            border_width = 3 if is_focused else 2

            card_bg = pygame.Rect(x, y, width, height)
            pygame.draw.rect(self.screen, bg_color, card_bg, border_radius=8)
            pygame.draw.rect(self.screen, border_color, card_bg, border_width, border_radius=8)

            name_font = self.font if is_focused else self.small_font
            desc_font = self.small_font if is_focused else self.mini_font

            name_text = name_font.render(card.name, True, WHITE)
            name_rect = name_text.get_rect()
            name_x = x + (width - name_rect.width) // 2
            name_y = y + 10
            self.screen.blit(name_text, (name_x, name_y))

            cost_text = name_font.render(str(card.cost), True, YELLOW)
            self.screen.blit(cost_text, (x + 8, y + 8))

            desc_start_y = y + 40 if is_focused else y + 30
            max_lines = 6 if is_focused else 4
            desc_lines = self._wrap_text(card.description, width - 16, desc_font)
            for i, line in enumerate(desc_lines[:max_lines]):
                desc_text = desc_font.render(line, True, GRAY)
                line_height = 20 if is_focused else 16
                self.screen.blit(desc_text, (x + 8, desc_start_y + i * line_height))

            rarity_color = {
                'common': GRAY,
                'rare': BLUE,
                'epic': (128, 0, 128),
                'legendary': (255, 215, 0)
            }.get(card.rarity, GRAY)

            rarity_text = desc_font.render(card.rarity.upper(), True, rarity_color)
            rarity_rect = rarity_text.get_rect()
            rarity_x = x + (width - rarity_rect.width) // 2
            rarity_y = y + height - 25
            self.screen.blit(rarity_text, (rarity_x, rarity_y))

            if is_focused:
                focus_rect = pygame.Rect(x - 2, y - 2, width + 4, height + 4)
                pygame.draw.rect(self.screen, YELLOW, focus_rect, 2, border_radius=10)

    def _wrap_text(self, text, max_width, font):
        """Wrap text to fit within specified width"""
        words = text.split(' ')
        lines = []
        current_line = []

        for word in words:
            test_line = ' '.join(current_line + [word])
            if font.size(test_line)[0] <= max_width:
                current_line.append(word)
            else:
                if current_line:
                    lines.append(' '.join(current_line))
                    current_line = [word]
                else:
                    lines.append(word)

        if current_line:
            lines.append(' '.join(current_line))

        return lines

    def _create_card_phase_buttons(self, cards_x, cards_width, active_player):
        """Create and draw card phase buttons above the card area"""
        button_area_y = 15
        button_width = 200
        button_height = 50

        button_spacing = 10

        row1_buttons = 3
        total_row1_width = row1_buttons * button_width + (row1_buttons - 1) * button_spacing

        if active_player == self.player1:
            max_right_edge = 1024 - 20
            button_start_x = min(cards_x + 20, max_right_edge - total_row1_width)
        else:
            button_start_x = max(cards_x + 20, 260)

        row2_button_width_ultimate = button_width
        row2_button_width_end = button_width + 50
        row2_spacing = 20
        total_row2_width = row2_button_width_ultimate + row2_spacing + row2_button_width_end

        row2_start_x = button_start_x + (total_row1_width - total_row2_width) // 2

        if active_player == self.player1:
            row2_max_right = row2_start_x + total_row2_width
            if row2_max_right > max_right_edge:
                row2_start_x = max_right_edge - total_row2_width

        self.buttons = {}

        can_draw_free, _ = self.validator.can_draw_card(active_player, "free")
        can_draw_extra, _ = self.validator.can_draw_card(active_player, "extra")
        can_draw_upgrade, _ = self.validator.can_draw_card(active_player, "upgrade")
        can_draw_ultimate, _ = self.validator.can_draw_card(active_player, "ultimate")
        can_end_turn, reason = self.validator.can_end_turn(self.turn_count, self.battle_count)
        no_actions_left = not self.card_phase_actions_available()

        end_turn_enabled = True

        if can_end_turn:
            if self.battle_count >= 3:
                end_turn_label = "GAME OVER"
            else:
                end_turn_label = f"START BATTLE {self.battle_count + 1}"
        else:
            turns_in_round = ((self.turn_count - 1) % 6) + 1 if self.turn_count > 0 else 0
            end_turn_label = f"END TURN ({turns_in_round}/6)"

        buttons_config = [
            ('draw_free', button_start_x, button_area_y, button_width, button_height,
             'DRAW FREE', (0, 80, 0), (0, 120, 0), can_draw_free),
            ('draw_extra', button_start_x + button_width + button_spacing, button_area_y, button_width, button_height,
             'EXTRA (-1)', (80, 60, 0), (120, 80, 0), can_draw_extra),
            ('draw_upgrade', button_start_x + 2 * (button_width + button_spacing), button_area_y, button_width, button_height,
             'UPGRADE (-2)', (70, 0, 80), (100, 0, 120), can_draw_upgrade),
            ('draw_ultimate', row2_start_x, button_area_y + button_height + 15, row2_button_width_ultimate, button_height,
             'ULTIMATE (-3)', (80, 0, 0), (120, 0, 0), can_draw_ultimate),
            ('end_turn', row2_start_x + row2_button_width_ultimate + row2_spacing, button_area_y + button_height + 15, row2_button_width_end, button_height + 10,
             end_turn_label, (0, 0, 80) if end_turn_enabled else (40, 40, 60), (0, 0, 120), end_turn_enabled)
        ]

        for name, x, y, w, h, text, color, hover_color, enabled in buttons_config:
            button = Button(x, y, w, h, text, self, enabled=enabled)
            button.update_hover(self.mouse_pos)
            button.draw(self.screen, self.small_font)
            self.buttons[name] = button

    def _draw_inactive_player_info(self, inactive_x, inactive_width, inactive_player):
        """Draw inactive player information"""
        opp_header = self.font.render(inactive_player.name, True, LIGHT_GRAY)
        self.screen.blit(opp_header, (inactive_x + 20, 15))
        opp_tokens = self.small_font.render(f"Tokens: {inactive_player.life_tokens}", True, LIGHT_GRAY)
        self.screen.blit(opp_tokens, (inactive_x + 20, 55))
        opp_cards_label = self.small_font.render("Cards in Hand:", True, LIGHT_GRAY)
        self.screen.blit(opp_cards_label, (inactive_x + 20, 95))

        back_start_y = 130
        card_back_w = 60
        card_back_h = 80
        cards_per_row = max(1, (inactive_width - 40) // (card_back_w + 5))

        for i in range(len(inactive_player.cards_in_hand)):
            row = i // cards_per_row
            col = i % cards_per_row

            back_x = inactive_x + 20 + col * (card_back_w + 5)
            back_y = back_start_y + row * (card_back_h + 10)

            back_rect = pygame.Rect(back_x, back_y, card_back_w, card_back_h)
            pygame.draw.rect(self.screen, (50, 30, 30), back_rect, border_radius=6)
            pygame.draw.rect(self.screen, (90, 60, 60), back_rect, 2, border_radius=6)

            num_text = self.small_font.render(str(i+1), True, (200, 160, 160))
            num_rect = num_text.get_rect()
            num_x = back_x + (card_back_w - num_rect.width) // 2
            num_y = back_y + (card_back_h - num_rect.height) // 2
            self.screen.blit(num_text, (num_x, num_y))

        rounds_text = self.small_font.render(f"Round: {self.round_count}", True, LIGHT_GRAY)
        self.screen.blit(rounds_text, (inactive_x + 20, SCREEN_HEIGHT - 100))
        phase_hint = self.small_font.render("Waiting for turn...", True, DARK_GRAY)
        self.screen.blit(phase_hint, (inactive_x + 20, SCREEN_HEIGHT - 70))
        control_hint = self.small_font.render("Cards playable in PvP phase", True, DARK_GRAY)
        self.screen.blit(control_hint, (inactive_x + 20, SCREEN_HEIGHT - 40))

    def draw_shooter_prep(self):
        """Draw shooter preparation screen with updated visuals and background images"""
        self.screen.fill(BLACK)

        self.update_character_animation()

        large_panel_width = int(SCREEN_WIDTH * 0.80)
        small_panel_width = SCREEN_WIDTH - large_panel_width

        active_player = self.current_player
        inactive_player = self.player2 if active_player == self.player1 else self.player1

        if active_player == self.player1:
            large_panel_x = 0
            small_panel_x = large_panel_width
            active_bg = self.bg_player1
            inactive_bg = self.bg_player2
        else:
            small_panel_x = 0
            large_panel_x = small_panel_width
            active_bg = self.bg_player2
            inactive_bg = self.bg_player1

        active_aspect_ratio = large_panel_width / SCREEN_HEIGHT
        original_aspect_ratio = 640 / 360

        if active_aspect_ratio > original_aspect_ratio:
            crop_height = int(640 / active_aspect_ratio)
            crop_width = 640
            crop_x = 0
            crop_y = (360 - crop_height) // 2
        else:
            crop_width = int(360 * active_aspect_ratio)
            crop_height = 360
            crop_x = (640 - crop_width) // 2
            crop_y = 0

        active_crop_rect = pygame.Rect(crop_x, crop_y, crop_width, crop_height)
        active_bg_cropped = active_bg.subsurface(active_crop_rect)
        active_bg_final = pygame.transform.scale(active_bg_cropped, (large_panel_width, SCREEN_HEIGHT))
        self.screen.blit(active_bg_final, (large_panel_x, 0))

        inactive_aspect_ratio = small_panel_width / SCREEN_HEIGHT

        if inactive_aspect_ratio > original_aspect_ratio:
            crop_height = int(640 / inactive_aspect_ratio)
            crop_width = 640
            crop_x = 0
            crop_y = (360 - crop_height) // 2
        else:
            crop_width = int(360 * inactive_aspect_ratio)
            crop_height = 360
            crop_x = (640 - crop_width) // 2
            crop_y = 0

        inactive_crop_rect = pygame.Rect(crop_x, crop_y, crop_width, crop_height)
        inactive_bg_cropped = inactive_bg.subsurface(inactive_crop_rect)
        inactive_bg_final = pygame.transform.scale(inactive_bg_cropped, (small_panel_width, SCREEN_HEIGHT))
        self.screen.blit(inactive_bg_final, (small_panel_x, 0))

        divider_x = large_panel_width if active_player == self.player1 else small_panel_width
        pygame.draw.line(self.screen, (100, 100, 120), (divider_x, 0), (divider_x, SCREEN_HEIGHT), 4)

        self._draw_prep_player_panel(large_panel_x, large_panel_width, active_player, True)

        self._draw_prep_player_panel(small_panel_x, small_panel_width, inactive_player, False)

        title_text = self.font.render("Battle Preparation", True, WHITE)
        title_rect = title_text.get_rect(center=(SCREEN_WIDTH // 2, 30))
        self.screen.blit(title_text, title_rect)

        divider_x = large_panel_width if active_player == self.player1 else small_panel_width
        pygame.draw.line(self.screen, (60, 60, 80), (divider_x, 0), (divider_x, SCREEN_HEIGHT), 3)

        self._draw_prep_player_panel(large_panel_x, large_panel_width, active_player, True)

        self._draw_prep_player_panel(small_panel_x, small_panel_width, inactive_player, False)

        title_text = self.font.render("Battle Preparation", True, WHITE)
        title_rect = title_text.get_rect(center=(SCREEN_WIDTH // 2, 30))
        self.screen.blit(title_text, title_rect)

    def _draw_prep_player_panel(self, panel_x, panel_width, player, is_active):
        """Draw player panel for shooter prep phase"""
        name_y = 70
        if is_active:
            name_text = self.font.render(f"{player.name} - SELECT CARDS", True, YELLOW)
            name_rect = name_text.get_rect(center=(panel_x + panel_width // 2, name_y))
            self.screen.blit(name_text, name_rect)

            tokens_text = self.small_font.render(f"Life Tokens: {player.life_tokens}", True, WHITE)
            tokens_rect = tokens_text.get_rect(center=(panel_x + panel_width // 2, name_y + 30))
            self.screen.blit(tokens_text, tokens_rect)

            self._draw_prep_card_selection(panel_x, panel_width, player)

        else:
            name_text = self.small_font.render(f"{player.name} - WAITING", True, GRAY)
            name_rect = name_text.get_rect(center=(panel_x + panel_width // 2, name_y))
            self.screen.blit(name_text, name_rect)

            if player.active_cards:
                selected_text = self.small_font.render("Selected:", True, GRAY)
                selected_rect = selected_text.get_rect(center=(panel_x + panel_width // 2, name_y + 40))
                self.screen.blit(selected_text, selected_rect)

                for i, card in enumerate(player.active_cards):
                    card_text = self.small_font.render(f"• {card.name}", True, GREEN)
                    card_rect = card_text.get_rect(center=(panel_x + panel_width // 2, name_y + 65 + i * 20))
                    self.screen.blit(card_text, card_rect)

        original_width = 128
        original_height = 192
        aspect_ratio = original_width / original_height

        if is_active:
            target_height = 280
            char_area_width = int(target_height * aspect_ratio)
            char_area_height = target_height
        else:
            target_height = 200
            char_area_width = int(target_height * aspect_ratio)
            char_area_height = target_height

        if player == self.player1:
            char_display_x = 15
        else:
            char_display_x = SCREEN_WIDTH - char_area_width - 15

        char_display_y = SCREEN_HEIGHT - char_area_height - 15

        char_bg = pygame.Rect(char_display_x - 5, char_display_y - 5, char_area_width + 10, char_area_height + 10)
        bg_color = (30, 30, 40) if is_active else (20, 20, 30)
        border_color = (80, 80, 100) if is_active else (60, 60, 80)
        pygame.draw.rect(self.screen, bg_color, char_bg, border_radius=8)
        pygame.draw.rect(self.screen, border_color, char_bg, 2, border_radius=8)

        if player == self.player1:
            if hasattr(self, 'p1_frames') and self.p1_frames:
                current_frame = self.p1_frames[self.current_frame % len(self.p1_frames)]
                scaled_sprite = pygame.transform.scale(current_frame, (char_area_width, char_area_height))
                self.screen.blit(scaled_sprite, (char_display_x, char_display_y))
            elif hasattr(self, 'p1_sprites') and self.p1_sprites:
                current_frame = self.p1_sprites[0]
                scaled_sprite = pygame.transform.scale(current_frame, (char_area_width, char_area_height))
                self.screen.blit(scaled_sprite, (char_display_x, char_display_y))
        else:
            if hasattr(self, 'p2_frames') and self.p2_frames:
                current_frame = self.p2_frames[self.current_frame % len(self.p2_frames)]
                scaled_sprite = pygame.transform.scale(current_frame, (char_area_width, char_area_height))
                self.screen.blit(scaled_sprite, (char_display_x, char_display_y))
            elif hasattr(self, 'p2_sprites') and self.p2_sprites:
                current_frame = self.p2_sprites[0]
                scaled_sprite = pygame.transform.scale(current_frame, (char_area_width, char_area_height))
                self.screen.blit(scaled_sprite, (char_display_x, char_display_y))

    def _draw_prep_card_selection(self, panel_x, panel_width, player):
        """Draw card selection interface for active player with proper card shapes and spacing"""
        cards_start_y = 140

        progress_text = self.font.render(f"Selected: {len(player.active_cards)}/3", True, WHITE)
        progress_rect = progress_text.get_rect(center=(panel_x + panel_width // 2, cards_start_y))
        self.screen.blit(progress_text, progress_rect)

        card_start_y = cards_start_y + 60
        card_width = 100
        card_height = 140
        card_spacing_x = 10
        card_spacing_y = 20
        total_cards = len(player.cards_in_hand)

        available_width = panel_width - 40
        if total_cards > 0:
            max_card_width = (available_width - (total_cards - 1) * card_spacing_x) // total_cards
            if max_card_width < card_width:
                card_width = max(60, max_card_width)
                card_height = int(card_width * 1.4)

        if player.cards_in_hand:
            cards_title = self.small_font.render("Available Cards (Click to select):", True, WHITE)
            cards_rect = cards_title.get_rect(center=(panel_x + panel_width // 2, cards_start_y + 30))
            self.screen.blit(cards_title, cards_rect)

            total_width = total_cards * card_width + (total_cards - 1) * card_spacing_x
            start_x = panel_x + (panel_width - total_width) // 2

            if not hasattr(self, 'card_rects'):
                self.card_rects = []
            self.card_rects.clear()

            for i, card in enumerate(player.cards_in_hand):
                card_x = start_x + i * (card_width + card_spacing_x)
                card_y = card_start_y

                is_selectable = len(player.active_cards) < 3

                card_rect = pygame.Rect(card_x, card_y, card_width, card_height)
                self.card_rects.append((card_rect, is_selectable))

                self._draw_prep_single_card(card, card_x, card_y, card_width, card_height, is_selectable)

        if player.active_cards:
            selected_start_y = card_start_y + card_height + 40

            selected_title = self.small_font.render("Selected for Battle:", True, GREEN)
            selected_rect = selected_title.get_rect(center=(panel_x + panel_width // 2, selected_start_y))
            self.screen.blit(selected_title, selected_rect)

            mini_card_width = 100
            mini_card_height = 140
            mini_spacing = 15
            selected_start_x = panel_x + (panel_width - (len(player.active_cards) * mini_card_width + (len(player.active_cards) - 1) * mini_spacing)) // 2

            for i, card in enumerate(player.active_cards):
                mini_x = selected_start_x + i * (mini_card_width + mini_spacing)
                mini_y = selected_start_y + 30
                self._draw_prep_mini_card(card, mini_x, mini_y, mini_card_width, mini_card_height)

        instruction_y = SCREEN_HEIGHT - 60
        if hasattr(self, 'prep_done_p1') and hasattr(self, 'prep_done_p2'):
            inst_text = "ENTER: Start Battle!"
            color = GREEN
        else:
            inst_text = "ENTER: Next Player"
            color = YELLOW

        instruction = self.small_font.render(inst_text, True, color)
        instruction_rect = instruction.get_rect(center=(panel_x + panel_width // 2, instruction_y))
        self.screen.blit(instruction, instruction_rect)

    def _draw_prep_single_card(self, card, x, y, width, height, is_selectable):
        """Draw a single card for selection using card images - now clickable"""
        if hasattr(self, 'card_images') and card.name in self.card_images:
            card_image = self.card_images[card.name]
            scaled_image = pygame.transform.scale(card_image, (width, height))

            if not is_selectable:
                try:
                    scaled_image = scaled_image.convert_alpha()

                    gray_overlay = pygame.Surface((width, height))
                    gray_overlay.fill((128, 128, 128))
                    gray_overlay.set_alpha(128)

                    scaled_image.blit(gray_overlay, (0, 0), special_flags=pygame.BLEND_MULT)
                except:
                    pass

            self.screen.blit(scaled_image, (x, y))

            if is_selectable:
                mouse_pos = pygame.mouse.get_pos()
                card_rect = pygame.Rect(x, y, width, height)
                is_hovering = card_rect.collidepoint(mouse_pos)

                if is_hovering:
                    border_color = (255, 255, 120)
                    border_width = 4
                else:
                    border_color = (100, 120, 140)
                    border_width = 3
                pygame.draw.rect(self.screen, border_color, (x, y, width, height), border_width, border_radius=8)
            else:
                border_color = (60, 60, 70)
                pygame.draw.rect(self.screen, border_color, (x, y, width, height), 2, border_radius=8)
        else:
            if is_selectable:
                mouse_pos = pygame.mouse.get_pos()
                card_rect = pygame.Rect(x, y, width, height)
                is_hovering = card_rect.collidepoint(mouse_pos)

                if is_hovering:
                    bg_color = (65, 75, 85)
                    border_color = (255, 255, 120)
                    text_color = (255, 255, 120)
                else:
                    bg_color = (45, 55, 65)
                    border_color = (100, 120, 140)
                    text_color = WHITE
            else:
                bg_color = (35, 35, 45)
                border_color = (60, 60, 70)
                text_color = GRAY

            card_bg = pygame.Rect(x, y, width, height)
            pygame.draw.rect(self.screen, bg_color, card_bg, border_radius=8)
            pygame.draw.rect(self.screen, border_color, card_bg, 2 if not is_selectable else 3, border_radius=8)

            cost_text = self.small_font.render(str(card.cost), True, YELLOW if is_selectable else GRAY)
            cost_rect = cost_text.get_rect()
            self.screen.blit(cost_text, (x + width - cost_rect.width - 6, y + 6))

            name_text = self.small_font.render(card.name, True, text_color)
            name_rect = name_text.get_rect()
            name_x = x + (width - name_rect.width) // 2
            name_y = y + 30
            self.screen.blit(name_text, (name_x, name_y))

            desc_lines = self._wrap_text(card.description, width - 16, self.mini_font)
            desc_start_y = y + 50
            for i, line in enumerate(desc_lines[:3]):
                desc_text = self.mini_font.render(line, True, text_color)
                line_x = x + 8
                line_y = desc_start_y + i * 16
                self.screen.blit(desc_text, (line_x, line_y))

            rarity_color = {
                'common': GRAY,
                'rare': BLUE,
                'epic': (128, 0, 128),
                'legendary': (255, 215, 0)
            }.get(card.rarity, GRAY)

            if not is_selectable:
                rarity_color = GRAY

            rarity_text = self.mini_font.render(card.rarity.upper(), True, rarity_color)
            rarity_rect = rarity_text.get_rect()
            rarity_x = x + (width - rarity_rect.width) // 2
            rarity_y = y + height - 20
            self.screen.blit(rarity_text, (rarity_x, rarity_y))

    def _draw_prep_mini_card(self, card, x, y, width, height):
        """Draw a mini card for selected cards display using card images"""
        if hasattr(self, 'card_images') and card.name in self.card_images:
            card_image = self.card_images[card.name]
            scaled_image = pygame.transform.scale(card_image, (width, height))
            self.screen.blit(scaled_image, (x, y))

            border_color = GREEN
            pygame.draw.rect(self.screen, border_color, (x, y, width, height), 3, border_radius=5)
        else:
            bg_color = (35, 55, 35)
            border_color = GREEN

            card_bg = pygame.Rect(x, y, width, height)
            pygame.draw.rect(self.screen, bg_color, card_bg, border_radius=5)
            pygame.draw.rect(self.screen, border_color, card_bg, 2, border_radius=5)

            name_text = self.tiny_font.render(card.name, True, WHITE)
            name_rect = name_text.get_rect()
            name_x = x + (width - name_rect.width) // 2
            name_y = y + 10
            self.screen.blit(name_text, (name_x, name_y))

            cost_text = self.mini_font.render(str(card.cost), True, YELLOW)
            self.screen.blit(cost_text, (x + 5, y + 5))

    def draw_shooter_phase(self):
        """Draw the shooter phase"""
        self.screen.fill((50, 50, 80))

        pygame.draw.rect(self.screen, (100, 50, 0), (0, SCREEN_HEIGHT - GROUND_HEIGHT, SCREEN_WIDTH, GROUND_HEIGHT))

        pygame.draw.circle(self.screen, RED if self.player1.health <= 0 else BLUE,
                         (int(self.player1.x), int(self.player1.y)), self.player1.radius)
        pygame.draw.circle(self.screen, RED if self.player2.health <= 0 else GREEN,
                         (int(self.player2.x), int(self.player2.y)), self.player2.radius)

        for bullet in self.player1.bullets + self.player2.bullets:
            bullet.draw(self.screen)

        p1_health = self.font.render(f"P1: {self.player1.health}HP", True, WHITE)
        self.screen.blit(p1_health, (10, 10))

        p2_health = self.font.render(f"P2: {self.player2.health}HP", True, WHITE)
        self.screen.blit(p2_health, (SCREEN_WIDTH - 150, 10))

        if hasattr(self, 'shooter_timer'):
            timer_text = self.font.render(f"Time: {int(self.shooter_timer)}s", True, WHITE)
            self.screen.blit(timer_text, (SCREEN_WIDTH//2 - 50, 10))

    def draw_game_over(self):
        """Draw game over screen"""
        self.screen.fill((40, 20, 20))

        title_text = self.font.render("GAME OVER", True, WHITE)
        title_rect = title_text.get_rect(center=(SCREEN_WIDTH // 2, 200))
        self.screen.blit(title_text, title_rect)

        if hasattr(self, 'winner') and self.winner:
            winner_text = self.font.render(f"{self.winner} WINS!", True, GREEN)
            winner_rect = winner_text.get_rect(center=(SCREEN_WIDTH // 2, 250))
            self.screen.blit(winner_text, winner_rect)
        else:
            tie_text = self.font.render("TIE GAME!", True, YELLOW)
            tie_rect = tie_text.get_rect(center=(SCREEN_WIDTH // 2, 250))
            self.screen.blit(tie_text, tie_rect)

        p1_score = self.font.render(f"{self.player1.name}: {self.player1.life_tokens} tokens", True, WHITE)
        p1_rect = p1_score.get_rect(center=(SCREEN_WIDTH // 2, 320))
        self.screen.blit(p1_score, p1_rect)

        p2_score = self.font.render(f"{self.player2.name}: {self.player2.life_tokens} tokens", True, WHITE)
        p2_rect = p2_score.get_rect(center=(SCREEN_WIDTH // 2, 350))
        self.screen.blit(p2_score, p2_rect)

        restart_text = self.small_font.render("Press R to restart or ESC to quit", True, YELLOW)
        restart_rect = restart_text.get_rect(center=(SCREEN_WIDTH // 2, 450))
        self.screen.blit(restart_text, restart_rect)

    def draw_home_screen(self):
        """Draw the home screen with unified button system"""
        self.screen.blit(self.background_image, (0, 0))

        bright_overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        bright_overlay.fill((60, 60, 60))
        bright_overlay.set_alpha(80)
        self.screen.blit(bright_overlay, (0, 0), special_flags=pygame.BLEND_ADD)

        if 'play_button' not in self.buttons:
            self.buttons['play_button'] = Button(
                SCREEN_WIDTH//2 - 280, SCREEN_HEIGHT//2 + 150, 560, 180,
                "PLAY", self
            )

        self.buttons['play_button'].update_hover(self.mouse_pos)
        self.buttons['play_button'].draw(self.screen, self.large_font)

    def _reset_card_effects_between_battles(self):
        """Reset one-time card effects that shouldn't persist between battles"""
        self.player1.buffs['next_hit_damage_boost'] = 0
        self.player2.buffs['next_hit_damage_boost'] = 0

        self.player1.buffs['instant_reload_requested'] = False
        self.player2.buffs['instant_reload_requested'] = False

        self.player1.buffs['movement_speed'] = 1.0
        self.player1.buffs['movement_speed_timer'] = 0
        self.player2.buffs['movement_speed'] = 1.0
        self.player2.buffs['movement_speed_timer'] = 0

        self.player1.buffs['dodge_active'] = False
        self.player1.buffs['dodge_timer'] = 0
        self.player1.buffs['dodge_shot_counter'] = 0
        self.player2.buffs['dodge_active'] = False
        self.player2.buffs['dodge_timer'] = 0
        self.player2.buffs['dodge_shot_counter'] = 0

        self.visual_effects.clear()


        print(f"[BATTLE] Reset card effects between battles")

    def end_shooter_phase(self):
        """End shooter phase and determine winner"""
        winner = None

        if self.player1.health <= 0:
            winner = self.player2
            print(f"[BATTLE] {self.player2.name} wins by elimination!")
        elif self.player2.health <= 0:
            winner = self.player1
            print(f"[BATTLE] {self.player1.name} wins by elimination!")
        else:
            if self.player1.health > self.player2.health:
                winner = self.player1
                print(f"[BATTLE] {self.player1.name} wins by health advantage!")
            elif self.player2.health > self.player1.health:
                winner = self.player2
                print(f"[BATTLE] {self.player2.name} wins by health advantage!")
            else:
                print(f"[BATTLE] Draw - no winner this round!")


        self._reset_card_effects_between_battles()

        self.battle_count += 1

        print(f"[Battle End] P1 health: {self.player1.health}/{self.player1.max_health} (carries over to next battle)")
        print(f"[Battle End] P2 health: {self.player2.health}/{self.player2.max_health} (carries over to next battle)")

        print(f"[Battle End] P1 permanently lost {len(self.player1.active_cards)} cards from inventory")
        print(f"[Battle End] P2 permanently lost {len(self.player2.active_cards)} cards from inventory")
        print(f"[Battle End] P1 remaining cards in hand: {len(self.player1.cards_in_hand)}")
        print(f"[Battle End] P2 remaining cards in hand: {len(self.player2.cards_in_hand)}")

        self.player1.active_cards.clear()
        self.player2.active_cards.clear()

        self.player1.cards_drawn_this_turn = 0
        self.player2.cards_drawn_this_turn = 0

        for player in [self.player1, self.player2]:
            player.buffs = {
                'movement_speed': 1.0,
                'reload_speed': 1.0,
                'damage': 1.0,
                'shield': 0,
                'dodge_chance': 0.0,
                'reflect_active': False,
                'reflect_timer': 0,
                'lifesteal_active': False,
                'lifesteal_timer': 0,
                'disabled_cards': 0
            }

        if self.battle_count >= 3:
            self.phase = GamePhase.GAME_OVER
            if self.player1.life_tokens > self.player2.life_tokens:
                self.winner = self.player1.name
                print(f"[GAME] {self.player1.name} wins with {self.player1.life_tokens} tokens!")
            elif self.player2.life_tokens > self.player1.life_tokens:
                self.winner = self.player2.name
                print(f"[GAME] {self.player2.name} wins with {self.player2.life_tokens} tokens!")
            else:
                self.winner = None
                print("[GAME] Game ends in a tie!")
            return

        if self.player1.life_tokens <= 0:
            self.phase = GamePhase.GAME_OVER
            self.winner = self.player2.name
            return
        elif self.player2.life_tokens <= 0:
            self.phase = GamePhase.GAME_OVER
            self.winner = self.player1.name
            return
        elif not self.player1.deck and not self.player2.deck:
            if self.player1.life_tokens > self.player2.life_tokens:
                self.winner = self.player1.name
            elif self.player2.life_tokens > self.player1.life_tokens:
                self.winner = self.player2.name
            else:
                self.winner = None
            self.phase = GamePhase.GAME_OVER
            return

        self.state_manager.reset_card_phase()
        self.round_count += 1

        self.shooter_timer = 60.0

        for _ in range(3):
            self.player1.draw_card()
            self.player2.draw_card()

async def main():
    game = Game()
    running = True

    while running:
        game.mouse_pos = pygame.mouse.get_pos()
        game.mouse_clicked = False

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False

            if game.phase == GamePhase.HOME:
                game.handle_home_events(event)
            elif game.phase == GamePhase.CARD:
                game.handle_card_phase_events(event)
            elif game.phase == GamePhase.SHOOTER_PREP:
                game.handle_shooter_prep_events(event)
            elif game.phase in [GamePhase.SHOOTER, GamePhase.SHOOTER_BATTLE]:
                game.handle_shooter_events(event)

        if hasattr(game, 'shooter_timer') and game.phase == GamePhase.SHOOTER:
            game.shooter_timer -= 1/60.0
            if game.shooter_timer <= 0:
                game.end_shooter_phase()

        if game.phase in [GamePhase.SHOOTER, GamePhase.SHOOTER_BATTLE] and hasattr(game, 'battle_start_time') and game.battle_start_time > 0:
            current_time = time.time()
            battle_elapsed = current_time - game.battle_start_time

            if battle_elapsed >= game.battle_time_limit and not game.show_win_screen:
                print(f"[BATTLE] Time limit reached! Battle ends in a draw.")
                game.end_shooter_phase()

            if not game.show_win_screen:
                if game.p1_health <= 0 and not game.battle_winner:
                    game.battle_winner = 2
                    game.show_win_screen = True
                    print(f"[BATTLE] P1 defeated! P2 wins this round!")
                elif game.p2_health <= 0 and not game.battle_winner:
                    game.battle_winner = 1
                    game.show_win_screen = True
                    print(f"[BATTLE] P2 defeated! P1 wins this round!")

        if game.phase in [GamePhase.SHOOTER, GamePhase.SHOOTER_BATTLE]:
            keys = pygame.key.get_pressed()
            game._handle_battle_movement(keys)

        if game.phase == GamePhase.HOME:
            game.draw_home_screen()
        elif game.phase == GamePhase.CARD:
            game.draw_card_phase()
        elif game.phase == GamePhase.SHOOTER_PREP:
            game.draw_shooter_prep()
        elif game.phase in [GamePhase.SHOOTER, GamePhase.SHOOTER_BATTLE]:
            game.draw_battle_phase()
        elif game.phase == GamePhase.GAME_OVER:
            game.draw_game_over()

        pygame.display.flip()
        game.clock.tick(FPS)

        await asyncio.sleep(0)

    pygame.quit()

if __name__ == "__main__":
    asyncio.run(main())