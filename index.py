import math
import queue
import threading

import chess
import pygame

from chess_ai import ExplainableChessAI


WIDTH, HEIGHT = 1240, 840
BOARD_SIZE = 600
SQ_SIZE = BOARD_SIZE // 8
BOARD_X, BOARD_Y = 74, 173
BOARD_FRAME = pygame.Rect(34, 133, 680, 680)
PANEL = pygame.Rect(744, 133, 464, 680)
FPS = 60

BACKGROUND = (11, 16, 25)
SURFACE = (19, 27, 40)
SURFACE_RAISED = (27, 38, 53)
BORDER = (42, 55, 72)
TEXT = (239, 244, 238)
MUTED = (142, 158, 174)
ACCENT = (146, 211, 165)
ACCENT_DARK = (29, 55, 43)
GOLD = (236, 193, 110)
RED = (239, 125, 125)
LIGHT_SQUARE = (228, 233, 219)
DARK_SQUARE = (105, 139, 113)


class ChessGUI:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("Chess Lab | Intelligent Play")
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        self.clock = pygame.time.Clock()
        piece_font_path = (
            pygame.font.match_font("Apple Symbols")
            or pygame.font.match_font("Segoe UI Symbol")
            or pygame.font.match_font("Noto Sans Symbols 2")
            or pygame.font.match_font("DejaVu Sans")
        )
        self.fonts = {
            "brand": pygame.font.SysFont("Arial", 27, bold=True),
            "title": pygame.font.SysFont("Arial", 21, bold=True),
            "section": pygame.font.SysFont("Arial", 15, bold=True),
            "body": pygame.font.SysFont("Arial", 16),
            "small": pygame.font.SysFont("Arial", 13),
            "tiny": pygame.font.SysFont("Arial", 11, bold=True),
            "piece": pygame.font.Font(piece_font_path, 67),
            "piece_small": pygame.font.Font(piece_font_path, 19),
            "capture": pygame.font.Font(piece_font_path, 23),
            "score": pygame.font.SysFont("Arial", 20, bold=True),
        }

        self.board = chess.Board()
        self.ai = ExplainableChessAI(depth=5, time_limit=1.5)
        self.selected_square = None
        self.training_mode = False
        self.ai_thinking = False
        self.ai_failed = False
        self.game_over = False
        self.ai_candidates = []
        self.ai_result_queue = queue.Queue()
        self.ai_thread = None
        self.restart_button_rect = pygame.Rect(PANEL.x + 24, 724, 196, 52)
        self.mode_button_rect = pygame.Rect(PANEL.x + 234, 724, 206, 52)

    def get_pos(self, square):
        col = chess.square_file(square)
        row = 7 - chess.square_rank(square)
        return BOARD_X + col * SQ_SIZE, BOARD_Y + row * SQ_SIZE

    def draw_text(self, text, font, color, position):
        self.screen.blit(font.render(text, True, color), position)

    def fit_text(self, text, font, max_width):
        while text and font.size(text)[0] > max_width:
            text = text[:-4] + "..."
        return text

    def draw_card(self, rect, fill=SURFACE):
        pygame.draw.rect(self.screen, (7, 11, 18), rect.move(0, 4), border_radius=18)
        pygame.draw.rect(self.screen, fill, rect, border_radius=18)
        pygame.draw.rect(self.screen, BORDER, rect, width=1, border_radius=18)

    def draw_pill(self, rect, label, color, fill):
        pygame.draw.rect(self.screen, fill, rect, border_radius=rect.height // 2)
        text = self.fonts["tiny"].render(label, True, color)
        self.screen.blit(text, text.get_rect(center=rect.center))

    def draw_board(self):
        pygame.draw.rect(
            self.screen, (7, 11, 18), BOARD_FRAME.move(0, 5), border_radius=24
        )
        pygame.draw.rect(self.screen, SURFACE, BOARD_FRAME, border_radius=24)
        pygame.draw.rect(
            self.screen, BORDER, BOARD_FRAME, width=1, border_radius=24
        )

        previous_move = self.board.peek() if self.board.move_stack else None
        last_squares = (
            {previous_move.from_square, previous_move.to_square}
            if previous_move
            else set()
        )
        destinations = {}
        if self.selected_square is not None:
            for move in self.board.legal_moves:
                if move.from_square == self.selected_square:
                    destinations[move.to_square] = self.board.is_capture(move)

        overlay = pygame.Surface((SQ_SIZE, SQ_SIZE), pygame.SRCALPHA)
        for row in range(8):
            for col in range(8):
                square = chess.square(col, 7 - row)
                rect = pygame.Rect(
                    BOARD_X + col * SQ_SIZE,
                    BOARD_Y + row * SQ_SIZE,
                    SQ_SIZE,
                    SQ_SIZE,
                )
                color = LIGHT_SQUARE if (row + col) % 2 == 0 else DARK_SQUARE
                pygame.draw.rect(self.screen, color, rect)

                if square in last_squares:
                    overlay.fill((*ACCENT, 68))
                    self.screen.blit(overlay, rect.topleft)
                if square == self.selected_square:
                    overlay.fill((*GOLD, 90))
                    self.screen.blit(overlay, rect.topleft)
                    pygame.draw.rect(
                        self.screen, GOLD, rect.inflate(-6, -6), width=3, border_radius=9
                    )

                if square in destinations:
                    center = rect.center
                    if destinations[square]:
                        pygame.draw.circle(
                            self.screen, (29, 42, 35), center, 33, width=3
                        )
                    else:
                        pygame.draw.circle(
                            self.screen, (43, 68, 51), center, 8
                        )

                if row == 7:
                    label = self.fonts["tiny"].render(
                        chess.FILE_NAMES[col],
                        True,
                        DARK_SQUARE if color == LIGHT_SQUARE else LIGHT_SQUARE,
                    )
                    self.screen.blit(
                        label,
                        (rect.right - label.get_width() - 6, rect.bottom - 16),
                    )
                if col == 0:
                    label = self.fonts["tiny"].render(
                        str(8 - row),
                        True,
                        DARK_SQUARE if color == LIGHT_SQUARE else LIGHT_SQUARE,
                    )
                    self.screen.blit(label, (rect.x + 6, rect.y + 5))

    def draw_candidates(self):
        if not self.ai_candidates:
            return

        best_move = self.ai_candidates[0][0]
        start = self.get_pos(best_move.from_square)
        end = self.get_pos(best_move.to_square)
        start_center = (start[0] + SQ_SIZE // 2, start[1] + SQ_SIZE // 2)
        end_center = (end[0] + SQ_SIZE // 2, end[1] + SQ_SIZE // 2)
        pygame.draw.line(self.screen, ACCENT, start_center, end_center, 5)

        angle = math.atan2(
            end_center[1] - start_center[1], end_center[0] - start_center[0]
        )
        arrow_length = 17
        arrow_points = [
            end_center,
            (
                end_center[0] - arrow_length * math.cos(angle - math.pi / 6),
                end_center[1] - arrow_length * math.sin(angle - math.pi / 6),
            ),
            (
                end_center[0] - arrow_length * math.cos(angle + math.pi / 6),
                end_center[1] - arrow_length * math.sin(angle + math.pi / 6),
            ),
        ]
        pygame.draw.polygon(self.screen, ACCENT, arrow_points)

        for index, (move, _) in enumerate(self.ai_candidates[1:]):
            position = self.get_pos(move.to_square)
            center = (position[0] + SQ_SIZE // 2, position[1] + SQ_SIZE // 2)
            color = GOLD if index == 0 else (175, 157, 223)
            pygame.draw.circle(self.screen, color, center, 11, width=3)

    def draw_pieces(self):
        pieces = {
            "P": "♙",
            "N": "♘",
            "B": "♗",
            "R": "♖",
            "Q": "♕",
            "K": "♔",
            "p": "♟",
            "n": "♞",
            "b": "♝",
            "r": "♜",
            "q": "♛",
            "k": "♚",
        }
        for square in chess.SQUARES:
            piece = self.board.piece_at(square)
            if not piece:
                continue
            symbol = pieces[piece.symbol()]
            position = self.get_pos(square)
            center = (position[0] + SQ_SIZE // 2, position[1] + SQ_SIZE // 2)
            piece_color = TEXT if piece.color == chess.WHITE else (27, 37, 32)
            text = self.fonts["piece"].render(symbol, True, piece_color)
            shadow = self.fonts["piece"].render(symbol, True, (0, 0, 0, 80))
            self.screen.blit(shadow, text.get_rect(center=(center[0] + 2, center[1] + 4)))
            self.screen.blit(text, text.get_rect(center=center))

    def draw_game_over_overlay(self):
        shade = pygame.Surface((BOARD_SIZE, BOARD_SIZE), pygame.SRCALPHA)
        shade.fill((8, 13, 20, 170))
        self.screen.blit(shade, (BOARD_X, BOARD_Y))
        card = pygame.Rect(BOARD_X + 120, BOARD_Y + 250, 400, 140)
        pygame.draw.rect(self.screen, SURFACE, card, border_radius=22)
        pygame.draw.rect(self.screen, BORDER, card, width=1, border_radius=22)
        self.draw_text(
            "GAME COMPLETE",
            self.fonts["section"],
            ACCENT,
            (card.x + 30, card.y + 25),
        )
        result = self.board.result()
        self.draw_text(
            result,
            self.fonts["title"],
            TEXT,
            (card.x + 30, card.y + 55),
        )
        self.draw_text(
            "Start a new game to play again",
            self.fonts["small"],
            MUTED,
            (card.x + 30, card.y + 94),
        )

    def candidate_san(self, move, analysis_board):
        if move in analysis_board.legal_moves:
            return analysis_board.san(move)
        return move.uci()

    def get_analysis_board(self):
        analysis_board = self.board.copy()
        if (
            self.ai_candidates
            and analysis_board.move_stack
            and analysis_board.peek() == self.ai_candidates[0][0]
        ):
            analysis_board.pop()
        return analysis_board

    def get_recent_moves(self):
        history = self.board.copy()
        moves = list(history.move_stack)
        for _ in moves:
            history.pop()

        tokens = []
        start = max(0, len(moves) - 4)
        for index, move in enumerate(moves):
            san = history.san(move)
            if index >= start:
                tokens.append(f"{index // 2 + 1}. {san}" if index % 2 == 0 else san)
            history.push(move)
        return "  ".join(tokens) if tokens else "No moves yet"

    def get_captured_pieces(self):
        captures = {chess.WHITE: [], chess.BLACK: []}
        history = self.board.copy()
        moves = list(history.move_stack)
        for _ in moves:
            history.pop()

        for move in moves:
            if history.is_capture(move):
                if history.is_en_passant(move):
                    captured_piece = chess.Piece(chess.PAWN, not history.turn)
                else:
                    captured_piece = history.piece_at(move.to_square)
                if captured_piece is not None:
                    captures[history.turn].append(captured_piece)
            history.push(move)

        piece_values = {
            chess.PAWN: 1,
            chess.KNIGHT: 3,
            chess.BISHOP: 3,
            chess.ROOK: 5,
            chess.QUEEN: 9,
            chess.KING: 0,
        }
        for color in captures:
            captures[color].sort(
                key=lambda piece: piece_values[piece.piece_type], reverse=True
            )
        return captures

    def draw_capture_trays(self):
        captures = self.get_captured_pieces()
        piece_values = {
            chess.PAWN: 1,
            chess.KNIGHT: 3,
            chess.BISHOP: 3,
            chess.ROOK: 5,
            chess.QUEEN: 9,
            chess.KING: 0,
        }
        piece_symbols = {
            chess.PAWN: "♟",
            chess.KNIGHT: "♞",
            chess.BISHOP: "♝",
            chess.ROOK: "♜",
            chess.QUEEN: "♛",
            chess.KING: "♚",
        }
        rows = (
            ("BLACK CAPTURES", chess.BLACK, BOARD_FRAME.y + 14, TEXT),
            ("WHITE CAPTURES", chess.WHITE, BOARD_FRAME.bottom - 34, (179, 197, 183)),
        )
        for label, capturer, y, piece_color in rows:
            self.draw_text(
                label,
                self.fonts["tiny"],
                MUTED,
                (BOARD_FRAME.x + 20, y + 7),
            )
            x = BOARD_FRAME.x + 150
            for piece in captures[capturer]:
                icon = self.fonts["capture"].render(
                    piece_symbols[piece.piece_type], True, piece_color
                )
                self.screen.blit(icon, (x, y))
                x += 25
            material = sum(piece_values[piece.piece_type] for piece in captures[capturer])
            value_text = f"+{material} MATERIAL" if material else "—"
            value = self.fonts["tiny"].render(value_text, True, ACCENT if material else MUTED)
            self.screen.blit(value, value.get_rect(midright=(BOARD_FRAME.right - 20, y + 16)))

    def draw_ui(self):
        self.screen.fill(BACKGROUND)
        pygame.draw.circle(self.screen, (17, 29, 34), (1100, 100), 235)
        pygame.draw.line(self.screen, (32, 43, 56), (34, 96), (WIDTH - 34, 96), 1)

        logo_rect = pygame.Rect(44, 24, 52, 52)
        pygame.draw.rect(self.screen, ACCENT_DARK, logo_rect, border_radius=16)
        pygame.draw.rect(self.screen, (46, 79, 59), logo_rect, width=1, border_radius=16)
        logo = self.fonts["piece_small"].render("♞", True, ACCENT)
        self.screen.blit(logo, logo.get_rect(center=logo_rect.center))
        self.draw_text("CHESS LAB", self.fonts["brand"], TEXT, (110, 26))
        self.draw_text(
            "INTELLIGENT PLAY  /  EXPLAINABLE ANALYSIS",
            self.fonts["tiny"],
            MUTED,
            (112, 60),
        )

        header_status = (
            "LOCAL ENGINE  •  ERROR"
            if self.ai_failed
            else "LOCAL ENGINE  •  SEARCHING"
            if self.ai_thinking
            else "LOCAL ENGINE  •  READY"
        )
        header_color = RED if self.ai_failed else GOLD if self.ai_thinking else ACCENT
        header_fill = (65, 36, 42) if self.ai_failed else ACCENT_DARK
        self.draw_pill(
            pygame.Rect(WIDTH - 247, 33, 203, 36),
            header_status,
            header_color,
            header_fill,
        )

        turn_text = "WHITE TO MOVE" if self.board.turn else "BLACK TO MOVE"
        self.draw_text("PLAYING BOARD", self.fonts["tiny"], MUTED, (BOARD_X, 111))
        turn_width = self.fonts["tiny"].size(turn_text)[0]
        self.draw_text(
            turn_text,
            self.fonts["tiny"],
            ACCENT if self.board.turn == chess.WHITE else GOLD,
            (BOARD_X + BOARD_SIZE - turn_width, 111),
        )

        self.draw_card(BOARD_FRAME)
        self.draw_board()
        self.draw_candidates()
        self.draw_pieces()
        self.draw_capture_trays()
        if self.game_over:
            self.draw_game_over_overlay()

        self.draw_card(PANEL)
        panel_x = PANEL.x + 24
        panel_width = PANEL.width - 48
        self.draw_text("ANALYSIS", self.fonts["title"], TEXT, (panel_x, PANEL.y + 18))

        if self.ai_failed:
            status, status_color, status_fill = "ERROR", RED, (65, 36, 42)
        elif self.ai_thinking:
            status, status_color, status_fill = "SEARCHING", GOLD, (67, 55, 35)
        elif self.game_over:
            status, status_color, status_fill = "FINISHED", MUTED, SURFACE_RAISED
        else:
            status, status_color, status_fill = "LIVE", ACCENT, ACCENT_DARK
        self.draw_pill(
            pygame.Rect(PANEL.right - 112, PANEL.y + 17, 88, 28),
            status,
            status_color,
            status_fill,
        )

        engine_card = pygame.Rect(panel_x, PANEL.y + 62, panel_width, 66)
        self.draw_card(engine_card, SURFACE_RAISED)
        dot_color = RED if self.ai_failed else GOLD if self.ai_thinking else ACCENT
        pygame.draw.circle(self.screen, dot_color, (engine_card.x + 22, engine_card.y + 24), 5)
        self.draw_text(
            "ACTIVE ENGINE",
            self.fonts["tiny"],
            MUTED,
            (engine_card.x + 36, engine_card.y + 12),
        )
        engine_name = self.ai.last_explanation[0] if self.ai_failed else self.ai.backend
        self.draw_text(
            self.fit_text(engine_name, self.fonts["body"], panel_width - 62),
            self.fonts["body"],
            TEXT,
            (engine_card.x + 36, engine_card.y + 31),
        )
        depth_label = (
            "Search in progress"
            if self.ai_thinking
            else f"Depth {self.ai.last_search_depth} ply  ·  MultiPV 3"
        )
        self.draw_text(
            depth_label,
            self.fonts["tiny"],
            MUTED,
            (engine_card.x + 36, engine_card.y + 49),
        )

        evaluation_card = pygame.Rect(panel_x, PANEL.y + 141, panel_width, 78)
        self.draw_card(evaluation_card, SURFACE_RAISED)
        self.draw_text(
            "POSITION EVALUATION",
            self.fonts["tiny"],
            MUTED,
            (evaluation_card.x + 16, evaluation_card.y + 12),
        )
        if self.ai_candidates:
            evaluation = self.ai_candidates[0][1] / 100
            score_label = f"{evaluation:+.2f}"
            score_color = ACCENT if evaluation >= 0 else GOLD
            marker = max(-0.45, min(0.45, evaluation / 8))
        else:
            score_label = "—"
            score_color = MUTED
            marker = 0
        score_text = self.fonts["score"].render(score_label, True, score_color)
        self.screen.blit(
            score_text,
            score_text.get_rect(
                midright=(evaluation_card.right - 16, evaluation_card.y + 22)
            ),
        )
        self.draw_text(
            "from side to move",
            self.fonts["tiny"],
            MUTED,
            (evaluation_card.x + 16, evaluation_card.y + 30),
        )
        bar = pygame.Rect(
            evaluation_card.x + 16,
            evaluation_card.y + 56,
            evaluation_card.width - 32,
            5,
        )
        pygame.draw.rect(self.screen, BORDER, bar, border_radius=3)
        mid_x = bar.centerx
        marker_x = int(mid_x + marker * (bar.width - 10))
        pygame.draw.circle(self.screen, ACCENT, (marker_x, bar.centery), 6)

        self.draw_text(
            "TOP LINES",
            self.fonts["section"],
            TEXT,
            (panel_x, PANEL.y + 235),
        )
        self.draw_text(
            "BEST 3",
            self.fonts["tiny"],
            MUTED,
            (PANEL.right - 68, PANEL.y + 238),
        )
        analysis_board = self.get_analysis_board()
        for index in range(3):
            card = pygame.Rect(panel_x, PANEL.y + 263 + index * 70, panel_width, 60)
            is_best = index == 0
            fill = (31, 48, 42) if is_best else SURFACE_RAISED
            self.draw_card(card, fill)
            if index < len(self.ai_candidates):
                move, score = self.ai_candidates[index]
                san = self.candidate_san(move, analysis_board)
                score_label = f"{score / 100:+.2f}"
                label = "PRINCIPAL VARIATION" if is_best else "ALTERNATIVE LINE"
                color = ACCENT if is_best else MUTED
            else:
                san = "Analyzing..." if self.ai_thinking else "—"
                score_label = ""
                label = "ENGINE CANDIDATE" if not self.ai_failed else "RESTART TO RETRY"
                color = MUTED

            number = self.fonts["tiny"].render(f"0{index + 1}", True, color)
            self.screen.blit(number, (card.x + 14, card.y + 13))
            self.draw_text(san, self.fonts["score"], TEXT, (card.x + 48, card.y + 7))
            self.draw_text(
                label,
                self.fonts["tiny"],
                color,
                (card.x + 49, card.y + 36),
            )
            if score_label:
                score = self.fonts["body"].render(score_label, True, color)
                self.screen.blit(
                    score,
                    score.get_rect(midright=(card.right - 15, card.y + 22)),
                )

        history_card = pygame.Rect(panel_x, PANEL.y + 485, panel_width, 78)
        self.draw_card(history_card)
        self.draw_text(
            "RECENT MOVES",
            self.fonts["tiny"],
            MUTED,
            (history_card.x + 16, history_card.y + 13),
        )
        history_text = self.fit_text(
            self.get_recent_moves(), self.fonts["body"], panel_width - 32
        )
        self.draw_text(
            history_text,
            self.fonts["body"],
            TEXT,
            (history_card.x + 16, history_card.y + 39),
        )

        restart_hover = self.restart_button_rect.collidepoint(pygame.mouse.get_pos())
        restart_fill = (48, 83, 61) if restart_hover else ACCENT_DARK
        pygame.draw.rect(
            self.screen, restart_fill, self.restart_button_rect, border_radius=15
        )
        pygame.draw.rect(
            self.screen,
            (56, 95, 69),
            self.restart_button_rect,
            width=1,
            border_radius=15,
        )
        restart_text = self.fonts["section"].render("NEW GAME", True, ACCENT)
        self.screen.blit(
            restart_text, restart_text.get_rect(center=self.restart_button_rect.center)
        )

        mode_hover = self.mode_button_rect.collidepoint(pygame.mouse.get_pos())
        mode_fill = (38, 52, 68) if mode_hover else SURFACE_RAISED
        pygame.draw.rect(
            self.screen, mode_fill, self.mode_button_rect, border_radius=15
        )
        pygame.draw.rect(
            self.screen, BORDER, self.mode_button_rect, width=1, border_radius=15
        )
        mode_text = "PLAY SOLO" if self.training_mode else "AI VS AI"
        mode_label = self.fonts["section"].render(mode_text, True, TEXT)
        self.screen.blit(
            mode_label, mode_label.get_rect(center=self.mode_button_rect.center)
        )
        self.draw_text(
            "T  TOGGLE MODE",
            self.fonts["tiny"],
            MUTED,
            (panel_x, PANEL.y + 657),
        )
        self.draw_text(
            f"MOVE {self.board.fullmove_number:02d}",
            self.fonts["tiny"],
            MUTED,
            (PANEL.right - 83, PANEL.y + 657),
        )

    def toggle_mode(self):
        self.training_mode = not self.training_mode
        self.selected_square = None
        self.ai_candidates = []
        self.ai.last_explanation = [
            "AI vs AI mode" if self.training_mode else "Human vs AI mode"
        ]

    def handle_controls(self, click_pos):
        if self.restart_button_rect.collidepoint(click_pos):
            self.board.reset()
            self.game_over = False
            self.selected_square = None
            self.ai_candidates = []
            self.ai_failed = False
            self.ai.last_explanation = [
                "New game started.",
                f"Engine: {self.ai.backend}",
            ]
            return True
        if self.mode_button_rect.collidepoint(click_pos):
            self.toggle_mode()
            return True
        return False

    def run_ai_move(self):
        if self.ai_thinking:
            return

        self.ai_thinking = True
        self.ai_candidates = []
        position = self.board.copy()
        position_fen = position.fen()

        def search():
            try:
                result = self.ai.get_best_move(position)
                self.ai_result_queue.put((position_fen, result, None))
            except Exception as error:
                self.ai_result_queue.put((position_fen, None, error))

        self.ai_thread = threading.Thread(target=search, daemon=True)
        self.ai_thread.start()

    def collect_ai_result(self):
        try:
            position_fen, result, error = self.ai_result_queue.get_nowait()
        except queue.Empty:
            return

        self.ai_thinking = False
        if self.board.fen() != position_fen:
            return
        if error is not None:
            self.ai_failed = True
            self.ai.last_explanation = [f"Engine error: {error}"]
            return
        if result is None:
            self.ai_failed = True
            self.ai.last_explanation = ["Engine returned no result."]
            return

        best_move, self.ai_candidates = result
        if best_move is None or best_move not in self.board.legal_moves:
            self.ai_failed = True
            self.ai.last_explanation = [
                "Engine returned no legal move.",
                "Restart the game to retry.",
            ]
            return
        self.board.push(best_move)

    def handle_game_over(self):
        outcome = self.board.outcome()
        self.ai_candidates = []
        if outcome is not None:
            self.ai.last_explanation = [
                "Game complete.",
                f"Result: {outcome.result()}",
                f"Reason: {outcome.termination.name.replace('_', ' ').title()}",
            ]
        if self.training_mode:
            self.board.reset()
        else:
            self.game_over = True

    def handle_board_click(self, position):
        x, y = position
        if not (
            BOARD_X <= x < BOARD_X + BOARD_SIZE
            and BOARD_Y <= y < BOARD_Y + BOARD_SIZE
        ):
            self.selected_square = None
            return

        col = (x - BOARD_X) // SQ_SIZE
        row = 7 - (y - BOARD_Y) // SQ_SIZE
        clicked_square = chess.square(col, row)
        if self.selected_square is not None:
            moving_piece = self.board.piece_at(self.selected_square)
            promotion = (
                chess.QUEEN
                if moving_piece
                and moving_piece.piece_type == chess.PAWN
                and chess.square_rank(clicked_square) == 7
                else None
            )
            move = chess.Move(
                self.selected_square, clicked_square, promotion=promotion
            )
            if move in self.board.legal_moves:
                self.board.push(move)
                self.selected_square = None
                self.ai_candidates = []
                return

        clicked_piece = self.board.piece_at(clicked_square)
        self.selected_square = (
            clicked_square
            if clicked_piece and clicked_piece.color == chess.WHITE
            else None
        )

    def main_loop(self):
        running = True
        while running:
            self.clock.tick(FPS)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                    break
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                        break
                    if event.key == pygame.K_t:
                        self.toggle_mode()
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if self.handle_controls(event.pos):
                        continue
                    if (
                        not self.game_over
                        and not self.training_mode
                        and self.board.turn == chess.WHITE
                    ):
                        self.handle_board_click(event.pos)

            if not running:
                break

            self.collect_ai_result()
            if not self.game_over:
                if self.board.is_game_over():
                    self.handle_game_over()
                elif not self.ai_failed and (
                    self.training_mode
                    or (self.board.turn == chess.BLACK and not self.ai_thinking)
                ):
                    self.run_ai_move()

            self.draw_ui()
            pygame.display.flip()

        if self.ai_thread is not None:
            self.ai_thread.join(timeout=self.ai.time_limit + 1)
        self.ai.close()
        pygame.quit()


if __name__ == "__main__":
    ChessGUI().main_loop()
