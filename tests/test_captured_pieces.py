import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import chess
import pygame

from index import ChessGUI


class CapturedPiecesTests(unittest.TestCase):
    def setUp(self):
        self.gui = ChessGUI()

    def tearDown(self):
        self.gui.ai.close()
        pygame.quit()

    def test_tracks_captures_for_both_sides(self):
        for move in ("e2e4", "d7d5", "e4d5", "d8d5"):
            self.gui.board.push_uci(move)
        original_fen = self.gui.board.fen()

        captures = self.gui.get_captured_pieces()

        self.assertEqual(
            captures[chess.WHITE], [chess.Piece(chess.PAWN, chess.BLACK)]
        )
        self.assertEqual(
            captures[chess.BLACK], [chess.Piece(chess.PAWN, chess.WHITE)]
        )
        self.assertEqual(original_fen, self.gui.board.fen())

    def test_tracks_en_passant_capture(self):
        for move in ("e2e4", "a7a6", "e4e5", "d7d5", "e5d6"):
            self.gui.board.push_uci(move)

        captures = self.gui.get_captured_pieces()

        self.assertEqual(
            captures[chess.WHITE], [chess.Piece(chess.PAWN, chess.BLACK)]
        )


if __name__ == "__main__":
    unittest.main()
