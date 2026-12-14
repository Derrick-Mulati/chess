"""Explainable chess search with optional Stockfish NNUE analysis."""

import os
import shutil
import time
from typing import Dict, List, NamedTuple, Optional, Tuple

import chess
import chess.engine
import chess.polyglot


MATE_SCORE = 100_000
INFINITY = 1_000_000
PIECE_VALUES = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 335,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 0,
}


class TableEntry(NamedTuple):
    depth: int
    score: int
    bound: int
    move: Optional[chess.Move]


class SearchTimeout(Exception):
    """Raised when an iterative-deepening search reaches its time limit."""


class ExplainableChessAI:
    """Stockfish-powered analysis with a local alpha-beta fallback."""

    def __init__(
        self,
        depth: int = 4,
        time_limit: float = 1.5,
        stockfish_path: Optional[str] = None,
        prefer_stockfish: bool = True,
    ) -> None:
        self.depth = max(1, depth)
        self.time_limit = max(0.1, time_limit)
        self.last_explanation = ["Ready to play.", "Search: iterative deepening"]
        self.last_search_depth = 0
        self._table: Dict[Tuple[int, int], TableEntry] = {}
        self._killers: Dict[int, List[chess.Move]] = {}
        self._nodes = 0
        self._deadline = 0.0
        self._engine: Optional[chess.engine.SimpleEngine] = None

        configured_path = stockfish_path or (
            os.environ.get("STOCKFISH_PATH") if prefer_stockfish else None
        )
        discovered_path = shutil.which("stockfish") if prefer_stockfish else None
        engine_path = configured_path or discovered_path
        if configured_path and not os.path.isfile(configured_path):
            engine_path = shutil.which(configured_path)
            if engine_path is None:
                raise FileNotFoundError(
                    "STOCKFISH_PATH must point to an installed Stockfish executable."
                )
        self.backend = "Native alpha-beta"
        if engine_path:
            self._engine = chess.engine.SimpleEngine.popen_uci(engine_path)
            try:
                self._engine.configure({"Threads": 2, "Hash": 128, "MultiPV": 3})
            except Exception:
                self._engine.quit()
                self._engine = None
                raise
            self.backend = "Stockfish NNUE"

    def close(self) -> None:
        if self._engine is not None:
            self._engine.quit()
            self._engine = None

    def get_best_move(
        self, board: chess.Board
    ) -> Tuple[Optional[chess.Move], List[Tuple[chess.Move, int]]]:
        if board.is_game_over():
            self.last_explanation = ["Game over.", "No legal move to analyze."]
            return None, []
        if self._engine is not None:
            return self._get_stockfish_move(board)
        return self._get_native_move(board)

    def _get_stockfish_move(
        self, board: chess.Board
    ) -> Tuple[Optional[chess.Move], List[Tuple[chess.Move, int]]]:
        assert self._engine is not None
        infos = self._engine.analyse(
            board, chess.engine.Limit(time=self.time_limit), multipv=3
        )
        if isinstance(infos, dict):
            infos = [infos]

        candidates: List[Tuple[chess.Move, int]] = []
        for info in infos:
            line = info.get("pv")
            score = info.get("score")
            if not line or score is None:
                continue
            score_value = score.pov(board.turn).score(mate_score=MATE_SCORE)
            if score_value is None:
                continue
            candidates.append((line[0], score_value))

        if not candidates:
            self.last_explanation = ["Stockfish returned no principal variation."]
            return None, []

        candidates.sort(key=lambda candidate: candidate[1], reverse=True)
        self.last_search_depth = max(info.get("depth", 0) for info in infos)
        best_move = candidates[0][0]
        self.last_explanation = self._describe_candidates(
            board, candidates, "Stockfish NNUE"
        )
        return best_move, candidates

    def _get_native_move(
        self, board: chess.Board
    ) -> Tuple[Optional[chess.Move], List[Tuple[chess.Move, int]]]:
        legal_moves = list(board.legal_moves)
        if not legal_moves:
            return None, []

        if len(self._table) > 100_000:
            self._table.clear()
        self._deadline = time.monotonic() + self.time_limit
        self._nodes = 0
        self._killers.clear()
        best_candidates = [(legal_moves[0], self._evaluate_for_turn(board))]
        self.last_search_depth = 0

        for depth in range(1, self.depth + 1):
            alpha = -INFINITY
            iteration: List[Tuple[chess.Move, int]] = []
            try:
                ordered_moves = self._ordered_moves(board, legal_moves, None, 0)
                for move in ordered_moves:
                    board.push(move)
                    try:
                        score = -self._negamax(
                            board, depth - 1, -INFINITY, -alpha, 1
                        )
                    finally:
                        board.pop()
                    iteration.append((move, score))
                    alpha = max(alpha, score)
            except SearchTimeout:
                break

            if iteration:
                iteration.sort(key=lambda candidate: candidate[1], reverse=True)
                best_candidates = iteration[:3]
                self.last_search_depth = depth

        best_move = best_candidates[0][0]
        self.last_explanation = self._describe_candidates(
            board, best_candidates, "Native alpha-beta"
        )
        return best_move, best_candidates

    def _negamax(
        self, board: chess.Board, depth: int, alpha: int, beta: int, ply: int
    ) -> int:
        self._check_time()
        if board.is_checkmate():
            return -MATE_SCORE + ply
        if (
            board.is_stalemate()
            or board.is_insufficient_material()
            or board.is_fifty_moves()
            or board.is_repetition(3)
        ):
            return 0
        if depth <= 0:
            return self._quiescence(board, alpha, beta, ply, 0)

        key = (
            chess.polyglot.zobrist_hash(board),
            min(board.halfmove_clock, 100),
        )
        original_alpha = alpha
        entry = self._table.get(key)
        original_beta = beta
        tt_move = entry.move if entry else None
        if entry and entry.depth >= depth:
            score = self._score_from_table(entry.score, ply)
            if entry.bound == 0:
                return score
            if entry.bound == 1:
                alpha = max(alpha, score)
            else:
                beta = min(beta, score)
            if alpha >= beta:
                return score

        best_score = -INFINITY
        best_move = None
        moves = self._ordered_moves(board, list(board.legal_moves), tt_move, ply)
        for move in moves:
            board.push(move)
            try:
                score = -self._negamax(
                    board, depth - 1, -beta, -alpha, ply + 1
                )
            finally:
                board.pop()
            if score > best_score:
                best_score = score
                best_move = move
            alpha = max(alpha, score)
            if alpha >= beta:
                if not board.is_capture(move):
                    killers = self._killers.setdefault(ply, [])
                    if move not in killers:
                        killers.insert(0, move)
                        del killers[2:]
                break

        bound = (
            2
            if best_score <= original_alpha
            else 1
            if best_score >= original_beta
            else 0
        )
        self._table[key] = TableEntry(
            depth, self._score_for_table(best_score, ply), bound, best_move
        )
        return best_score

    def _quiescence(
        self, board: chess.Board, alpha: int, beta: int, ply: int, qdepth: int
    ) -> int:
        self._check_time()
        if board.is_checkmate():
            return -MATE_SCORE + ply
        if (
            board.is_stalemate()
            or board.is_insufficient_material()
            or board.is_fifty_moves()
            or board.is_repetition(3)
        ):
            return 0

        in_check = board.is_check()
        stand_pat = self._evaluate_for_turn(board)
        if not in_check:
            if stand_pat >= beta:
                return beta
            alpha = max(alpha, stand_pat)
        if qdepth >= 8:
            return stand_pat

        moves = list(board.legal_moves)
        if not in_check:
            moves = [move for move in moves if board.is_capture(move) or move.promotion]
        moves = self._ordered_moves(board, moves, None, ply)
        for move in moves:
            board.push(move)
            try:
                score = -self._quiescence(
                    board, -beta, -alpha, ply + 1, qdepth + 1
                )
            finally:
                board.pop()
            if score >= beta:
                return beta
            alpha = max(alpha, score)
        return alpha

    def _ordered_moves(
        self,
        board: chess.Board,
        moves: List[chess.Move],
        tt_move: Optional[chess.Move],
        ply: int,
    ) -> List[chess.Move]:
        killers = self._killers.get(ply, [])

        def move_score(move: chess.Move) -> int:
            if move == tt_move:
                return 1_000_000
            if board.is_capture(move):
                victim = board.piece_at(move.to_square)
                if board.is_en_passant(move):
                    victim_value = PIECE_VALUES[chess.PAWN]
                else:
                    victim_value = PIECE_VALUES[victim.piece_type] if victim else 0
                attacker = board.piece_at(move.from_square)
                attacker_value = PIECE_VALUES[attacker.piece_type] if attacker else 0
                return 100_000 + 10 * victim_value - attacker_value
            if move.promotion:
                return 90_000 + PIECE_VALUES[move.promotion]
            if move in killers:
                return 80_000 - killers.index(move)
            return 0

        return sorted(moves, key=move_score, reverse=True)

    def _evaluate(self, board: chess.Board) -> int:
        score = 0
        bishops = {chess.WHITE: 0, chess.BLACK: 0}
        for square, piece in board.piece_map().items():
            sign = 1 if piece.color == chess.WHITE else -1
            file_index = chess.square_file(square)
            rank = chess.square_rank(square)
            relative_rank = rank if piece.color == chess.WHITE else 7 - rank
            center = 7 - (abs(3.5 - file_index) + abs(3.5 - rank))
            value = PIECE_VALUES[piece.piece_type]
            score += sign * value

            if piece.piece_type == chess.PAWN:
                score += sign * (relative_rank * 7 + center * 2)
            elif piece.piece_type == chess.KNIGHT:
                score += sign * center * 5
            elif piece.piece_type == chess.BISHOP:
                bishops[piece.color] += 1
                score += sign * center * 3
            elif piece.piece_type == chess.QUEEN:
                score += sign * center
            if piece.piece_type in (
                chess.KNIGHT,
                chess.BISHOP,
                chess.ROOK,
                chess.QUEEN,
            ):
                score += sign * chess.popcount(board.attacks(square))

        for color in (chess.WHITE, chess.BLACK):
            if bishops[color] >= 2:
                score += 25 if color == chess.WHITE else -25

        return score

    def _evaluate_for_turn(self, board: chess.Board) -> int:
        score = self._evaluate(board)
        return score if board.turn == chess.WHITE else -score

    def _check_time(self) -> None:
        self._nodes += 1
        if self._nodes % 256 == 0 and time.monotonic() >= self._deadline:
            raise SearchTimeout()

    @staticmethod
    def _score_for_table(score: int, ply: int) -> int:
        if score > MATE_SCORE - 1_000:
            return score + ply
        if score < -MATE_SCORE + 1_000:
            return score - ply
        return score

    @staticmethod
    def _score_from_table(score: int, ply: int) -> int:
        if score > MATE_SCORE - 1_000:
            return score - ply
        if score < -MATE_SCORE + 1_000:
            return score + ply
        return score

    def _describe_candidates(
        self,
        board: chess.Board,
        candidates: List[Tuple[chess.Move, int]],
        backend: str,
    ) -> List[str]:
        lines = [
            f"Engine: {backend}",
            f"Depth: {self.last_search_depth} ply",
            "Eval: material, activity & center",
            "      pawn progress, bishop pair",
        ]
        for index, (move, score) in enumerate(candidates, start=1):
            san = board.san(move)
            lines.append(f"{index}. {san}  {score / 100:+.2f}")
        return lines
