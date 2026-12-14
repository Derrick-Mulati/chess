import unittest

import chess

from chess_ai import ExplainableChessAI


class ExplainableChessAITests(unittest.TestCase):
    def setUp(self):
        self.ai = ExplainableChessAI(
            depth=4, time_limit=0.3, prefer_stockfish=False
        )

    def tearDown(self):
        self.ai.close()

    def test_search_returns_legal_candidates_without_mutating_position(self):
        board = chess.Board()
        original_fen = board.fen()

        move, candidates = self.ai.get_best_move(board)

        self.assertIn(move, board.legal_moves)
        self.assertTrue(candidates)
        self.assertEqual(original_fen, board.fen())
        self.assertIn("Native alpha-beta", self.ai.last_explanation[0])

    def test_search_finds_mate_in_one(self):
        board = chess.Board("7k/6pp/5KQ1/8/8/8/8/8 w - - 0 1")

        move, _ = self.ai.get_best_move(board)
        board.push(move)

        self.assertTrue(board.is_checkmate())

    def test_terminal_position_has_no_move(self):
        board = chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
        self.assertTrue(board.is_stalemate())

        move, candidates = self.ai.get_best_move(board)

        self.assertIsNone(move)
        self.assertEqual([], candidates)

    def test_black_candidates_are_ranked_for_side_to_move(self):
        board = chess.Board()
        board.push_uci("e2e4")

        _, candidates = self.ai.get_best_move(board)

        scores = [score for _, score in candidates]
        self.assertEqual(scores, sorted(scores, reverse=True))


if __name__ == "__main__":
    unittest.main()
