import os
import sys
import textwrap
import chess
import chess.engine

# OpenAI client is optional; game still works without explanations
try:
    from openai import OpenAI
except ImportError:
    OpenAI = None


class StockfishBackend:
    """
    Simple wrapper around the Stockfish engine using python-chess.
    """

    def __init__(self, engine_path=None, depth=12):
        if engine_path is None:
            engine_path = os.environ.get("STOCKFISH_PATH", "stockfish")

        self.engine_path = engine_path
        self.depth = depth

        try:
            self.engine = chess.engine.SimpleEngine.popen_uci(self.engine_path)
        except FileNotFoundError:
            print(f"[ERROR] Could not find Stockfish at: {self.engine_path}")
            print("Set STOCKFISH_PATH env var or pass --engine-path on the command line.")
            sys.exit(1)

    def get_best_move(self, board: chess.Board) -> chess.Move:
        """
        Ask Stockfish for the best move in the current position.
        """
        result = self.engine.play(board, chess.engine.Limit(depth=self.depth))
        return result.move

    def analyze(self, board: chess.Board, seconds: float = 0.5):
        """
        Get a basic evaluation from Stockfish.
        Returns a (score, pv_moves) tuple where score is a chess.engine.PovScore.
        """
        info = self.engine.analyse(board, chess.engine.Limit(time=seconds))
        score = info.get("score")
        pv = info.get("pv", [])
        return score, pv

    def close(self):
        try:
            self.engine.quit()
        except Exception:
            pass


class ChatGPTExplainer:
    """
    Uses ChatGPT (OpenAI API) to explain Stockfish's chosen move in natural language.
    If no API key or library is available, it falls back to a stub message.
    """

    def __init__(self, model: str = "gpt-4o-mini"):
        self.model = model
        self.client = None

        api_key = os.environ.get("OPENAI_API_KEY")
        if OpenAI is not None and api_key:
            try:
                self.client = OpenAI()
            except Exception as e:
                print(f"[WARN] Failed to initialize OpenAI client: {e}")
                self.client = None
        else:
            if OpenAI is None:
                print("[INFO] openai library not installed; explanations disabled.")
            else:
                print("[INFO] OPENAI_API_KEY not set; explanations disabled.")

    @staticmethod
    def _score_to_text(score):
        """
        Convert a python-chess engine score to a short human-readable string.
        """
        if score is None:
            return "unknown"
        # centipawn or mate scores
        try:
            if score.is_mate():
                m = score.mate()
                if m is None:
                    return "mate (unknown distance)"
                if m > 0:
                    return f"mate in {m}"
                else:
                    return f"mate for opponent in {abs(m)}"
            else:
                cp = score.score()
                if cp is None:
                    return "unknown"
                return f"{cp/100.0:.2f}"
        except Exception:
            return "unknown"

    def explain_move(self, board_before: chess.Board, move: chess.Move,
                     stockfish_score=None) -> str:
        """
        Given a position (board_before) and Stockfish's move, ask ChatGPT to
        explain the move in 2–4 sentences.
        """
        san = board_before.san(move)
        fen = board_before.fen()
        score_text = self._score_to_text(stockfish_score)

        if self.client is None:
            return (
                f"(Explanation disabled – set OPENAI_API_KEY and install openai "
                f"to enable ChatGPT explanations. Engine move: {san}, eval ~ {score_text})"
            )

        system_prompt = (
            "You are a strong chess coach explaining engine moves to a club-level player. "
            "Explain clearly but briefly, focusing on concrete ideas like tactics, threats, "
            "weak squares, king safety, and plans for the next few moves. "
            "Do NOT invent illegal moves or change the move you are given."
        )

        user_prompt = (
            "You are given a chess position and an engine move.\n\n"
            f"FEN position:\n{fen}\n\n"
            f"The engine (Stockfish) chose the move: {san}\n"
            f"Numeric evaluation (from White's perspective): {score_text}\n\n"
            "In at most 3–4 sentences, explain why this move makes sense. "
            "Mention key ideas (tactics, threats, improving pieces, king safety, endgame plan, etc.). "
            "Write as if talking to a human student, not another engine."
        )

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.7,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            return f"(Failed to contact ChatGPT API: {e})"


def print_board(board: chess.Board):
    """
    Pretty-print the board using ASCII or Unicode.
    """
    try:
        # Use unicode pieces if available (nicely readable in most terminals)
        print(board.unicode(borders=True))
    except Exception:
        print(board)


def ask_human_move(board: chess.Board) -> chess.Move:
    """
    Ask the user for a move in SAN (e.g., 'e4', 'Nf3', 'O-O') or UCI (e.g., 'e2e4') format.
    """
    while True:
        move_str = input("Your move (e.g., e4, Nf3, O-O, or e2e4; 'quit' to exit): ").strip()

        if move_str.lower() in ("quit", "exit"):
            return None

        # Try SAN first
        try:
            move = board.parse_san(move_str)
            if move in board.legal_moves:
                return move
        except Exception:
            pass

        # Try UCI
        try:
            move = chess.Move.from_uci(move_str)
            if move in board.legal_moves:
                return move
        except Exception:
            pass

        print("Invalid move. Please enter a legal SAN/UCImove.")


def choose_color() -> chess.Color:
    """
    Let the user choose to play White or Black.
    """
    while True:
        choice = input("Play as (w)hite or (b)lack? ").strip().lower()
        if choice in ("w", "white"):
            return chess.WHITE
        if choice in ("b", "black"):
            return chess.BLACK
        print("Please type 'w' or 'b'.")


def main():
    print("=== Hybrid Chess Bot (Stockfish + ChatGPT) ===")
    print("You will play against Stockfish; ChatGPT will explain the engine's moves.")
    print("Make sure Stockfish is installed and reachable (STOCKFISH_PATH or 'stockfish' on PATH).")
    print()

    human_color = choose_color()

    # Optional: allow overriding engine path / depth from CLI
    engine_path = None
    depth = 12

    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--engine-path" and i + 1 < len(args):
            engine_path = args[i + 1]
            i += 2
        elif args[i] == "--depth" and i + 1 < len(args):
            try:
                depth = int(args[i + 1])
            except ValueError:
                print(f"[WARN] Invalid depth '{args[i+1]}', using default {depth}")
            i += 2
        else:
            i += 1

    engine = StockfishBackend(engine_path=engine_path, depth=depth)
    explainer = ChatGPTExplainer()

    board = chess.Board()

    try:
        while not board.is_game_over():
            print("\n" + "=" * 40)
            print_board(board)
            print(f"Turn: {'White' if board.turn == chess.WHITE else 'Black'}")
            print(f"FEN: {board.fen()}\n")

            if board.turn == human_color:
                move = ask_human_move(board)
                if move is None:
                    print("You chose to quit. Exiting game.")
                    return
                board.push(move)
            else:
                # Engine's turn
                print("Engine is thinking...")
                # Optional: get a quick evaluation for the explanation
                score, _pv = engine.analyze(board, seconds=0.3)
                engine_move = engine.get_best_move(board)

                # Explain the move from the position BEFORE the move is played
                explanation = explainer.explain_move(board, engine_move, stockfish_score=score)

                san = board.san(engine_move)
                uci = engine_move.uci()
                print(f"\nEngine plays: {san} ({uci})")
                print("\nExplanation:")
                print(textwrap.fill(explanation, width=80))
                board.push(engine_move)

        # Game over
        print("\n" + "=" * 40)
        print_board(board)
        print("\nGame over.")
        result = board.result()
        print(f"Result: {result}")
        print(f"Reason: {board.outcome().termination if board.outcome() else 'Unknown'}")

    finally:
        engine.close()


if __name__ == "__main__":
    main()
