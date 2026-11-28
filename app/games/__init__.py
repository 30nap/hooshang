"""Registry mapping game keys to multiplayer game engine instances."""

from __future__ import annotations

from app.games.base import BaseGame
from app.games.dice_duel import DiceDuelGame
from app.games.quiz import QuizGame
from app.games.rps import RpsGame
from app.games.spy import SpyGame
from app.games.tictactoe import TicTacToeGame
from app.games.word_guess import WordGuessGame


class GameRegistry:
    """Stores available multiplayer games in display order."""

    def __init__(self) -> None:
        self._games: dict[str, BaseGame] = {}

    def register(self, game: BaseGame) -> None:
        self._games[game.game_type] = game

    def get(self, game_type: str) -> BaseGame | None:
        return self._games.get(game_type)

    def all_games(self) -> list[BaseGame]:
        return list(self._games.values())


def build_game_registry() -> GameRegistry:
    """Build default game registry with all 6 group games."""
    registry = GameRegistry()
    registry.register(SpyGame())
    registry.register(TicTacToeGame())
    registry.register(RpsGame())
    registry.register(QuizGame())
    registry.register(WordGuessGame())
    registry.register(DiceDuelGame())
    return registry
