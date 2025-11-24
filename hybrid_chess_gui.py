import os
import sys
import textwrap
import tkinter as tk
from tkinter import messagebox, simpledialog

import chess

# We reuse the backend + explainer from your CLI script.
# Make sure hybrid_chess_cli.py is in the same folder.
from hybrid_chess_cli import StockfishBackend, ChatGPTExplainer


# Unicode pieces for nicer display
UNICODE_PIECES = {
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


class HybridChessGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Hybrid Chess Bot (Stockfish + ChatGPT)")

        # You can tweak these if you want
        self.engine_depth = 12
        self.engine_path = os.environ.get("STOCKFISH_PATH", "stockfish")

        # Ask user which color they want to play
        self.human_color = self.ask_human_color()

        # Backend engine + explainer
        self.engine = StockfishBackend(engine_path=self.engine_path,
                                       depth=self.engine_depth)
        self.explainer = ChatGPTExplainer()

        # Chess state
        self.board = chess.Board()
        self.selected_square = None   # tracks "from" square when user is moving
        self.buttons = {}             # map square index -> Button widget

        # Layout
        self.create_widgets()
        self.update_board_gui()
        self.update_status()

        # Handle window close to clean up engine
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        # If human chose Black, let engine move first
        if self.board.turn != self.human_color:
            self.root.after(300, self.engine_move)

    def ask_human_color(self):
        """
        GUI prompt for choosing White or Black.
        Defaults to White if user cancels or types something weird.
        """
        while True:
            answer = simpledialog.askstring(
                "Choose Color",
                "Play as (w)hite or (b)lack?",
                initialvalue="w",
            )
            if answer is None:
                # User closed dialog – default to White
                return chess.WHITE

            answer = answer.strip().lower()
            if answer in ("w", "white"):
                return chess.WHITE
            if answer in ("b", "black"):
                return chess.BLACK
            messagebox.showinfo("Invalid Input", "Please enter 'w' or 'b'.")

    def create_widgets(self):
        # Main frame
        main_frame = tk.Frame(self.root)
        main_frame.pack(padx=10, pady=10)

        # Board frame (8x8 grid)
        self.board_frame = tk.Frame(main_frame)
        self.board_frame.grid(row=0, column=0, rowspan=2)

        # Create 8x8 buttons
        # We display ranks 8 -> 1 from top to bottom
        for rank in range(7, -1, -1):
            for file in range(8):
                square_index = rank * 8 + file  # python-chess indexing (a1=0)
                btn = tk.Button(
                    self.board_frame,
                    width=4,
                    height=2,
                    font=("Arial", 20),
                    command=lambda sq=square_index: self.on_square_click(sq),
                )

                # Light/dark squares coloring
                if (rank + file) % 2 == 0:
                    btn.configure(bg="#EEEED2")
                else:
                    btn.configure(bg="#769656")

                btn.grid(row=7 - rank, column=file)  # row 0 is rank 8
                self.buttons[square_index] = btn

        # Right panel: status + explanation
        side_frame = tk.Frame(main_frame)
        side_frame.grid(row=0, column=1, sticky="n")

        self.status_label = tk.Label(side_frame, text="", font=("Arial", 12))
        self.status_label.pack(anchor="w", pady=(0, 10))

        # Explanation box
        explanation_label = tk.Label(
            side_frame,
            text="Engine Explanation:",
            font=("Arial", 12, "bold")
        )
        explanation_label.pack(anchor="w")

        self.explanation_text = tk.Text(
            side_frame,
            width=40,
            height=15,
            wrap="word",
            state="disabled"
        )
        self.explanation_text.pack()

        # Control buttons
        control_frame = tk.Frame(side_frame)
        control_frame.pack(pady=10, anchor="w")

        new_game_btn = tk.Button(
            control_frame,
            text="New Game",
            command=self.new_game
        )
        new_game_btn.grid(row=0, column=0, padx=5)

        quit_btn = tk.Button(
            control_frame,
            text="Quit",
            command=self.on_close
        )
        quit_btn.grid(row=0, column=1, padx=5)

    def new_game(self):
        if messagebox.askyesno("New Game", "Start a new game?"):
            self.board.reset()
            self.selected_square = None
            self.clear_explanation()
            self.update_board_gui()
            self.update_status()
            if self.board.turn != self.human_color:
                self.root.after(300, self.engine_move)

    def on_square_click(self, square_index):
        """
        Handle user clicking a square.
        Implements simple click-from, click-to move selection.
        """
        # If it's not human's turn, ignore clicks
        if self.board.turn != self.human_color or self.board.is_game_over():
            return

        piece = self.board.piece_at(square_index)

        # No square selected yet: this click chooses the "from" square
        if self.selected_square is None:
            if piece is None:
                return  # clicking empty square does nothing
            if piece.color != self.board.turn:
                return  # can't move opponent's piece

            self.selected_square = square_index
            self.highlight_selected_square()
            return

        # If you clicked the same square, deselect
        if self.selected_square == square_index:
            self.selected_square = None
            self.highlight_selected_square()
            return

        # Second click = "to" square
        from_sq = self.selected_square
        to_sq = square_index

        # Build move object (handle auto-promotion to queen)
        move = self.create_move_with_promo(from_sq, to_sq)

        if move in self.board.legal_moves:
            self.board.push(move)
            self.selected_square = None
            self.highlight_selected_square()
            self.clear_explanation()
            self.update_board_gui()
            self.update_status()

            if self.board.is_game_over():
                self.handle_game_over()
            else:
                # Let engine respond after a short delay
                self.root.after(300, self.engine_move)
        else:
            # Illegal move -> reset selection
            messagebox.showinfo("Illegal move", "That move is not legal.")
            self.selected_square = None
            self.highlight_selected_square()

    def create_move_with_promo(self, from_sq, to_sq):
        """
        Create a move and auto-promote pawns to queen when they reach last rank.
        """
        move = chess.Move(from_sq, to_sq)

        piece = self.board.piece_at(from_sq)
        if piece is None:
            return move

        if piece.piece_type == chess.PAWN:
            # White pawn promotes on rank 8 (square // 8 == 7)
            # Black pawn promotes on rank 1 (square // 8 == 0)
            to_rank = to_sq // 8
            if (piece.color == chess.WHITE and to_rank == 7) or \
               (piece.color == chess.BLACK and to_rank == 0):
                move = chess.Move(from_sq, to_sq, promotion=chess.QUEEN)
        return move

    def highlight_selected_square(self):
        """
        Reapply standard colors, then highlight selected square if any.
        """
        for sq, btn in self.buttons.items():
            rank = sq // 8
            file = sq % 8
            if (rank + file) % 2 == 0:
                base_color = "#EEEED2"
            else:
                base_color = "#769656"
            btn.configure(bg=base_color)

        if self.selected_square is not None:
            btn = self.buttons[self.selected_square]
            btn.configure(bg="#F6F669")  # highlight color

    def update_board_gui(self):
        """
        Push current board state into the GUI buttons.
        """
        for sq, btn in self.buttons.items():
            piece = self.board.piece_at(sq)
            if piece is None:
                btn.configure(text="")
            else:
                symbol = piece.symbol()  # 'P','p','N','n',...
                btn.configure(text=UNICODE_PIECES.get(symbol, symbol))

    def update_status(self):
        """
        Update status label with turn info and basic game state.
        """
        if self.board.is_game_over():
            outcome = self.board.outcome()
            if outcome.winner is None:
                text = "Game over: Draw"
            else:
                winner = "White" if outcome.winner == chess.WHITE else "Black"
                text = f"Game over: {winner} wins ({outcome.termination})"
        else:
            player = "White" if self.board.turn == chess.WHITE else "Black"
            human = "You" if self.board.turn == self.human_color else "Engine"
            text = f"Turn: {player} ({human})"
        self.status_label.configure(text=text)

    def engine_move(self):
        """
        Have Stockfish choose a move, then ask ChatGPT to explain it.
        """
        if self.board.is_game_over():
            self.handle_game_over()
            return

        if self.board.turn == self.human_color:
            # Human already moved while queued, do nothing
            return

        self.update_status()
        self.root.update_idletasks()

        try:
            # Quick eval for explanation
            score, _pv = self.engine.analyze(self.board, seconds=0.3)
            move = self.engine.get_best_move(self.board)
        except Exception as e:
            messagebox.showerror("Engine error", f"Stockfish failed: {e}")
            return

        # Explain from position BEFORE move is played
        explanation = self.explainer.explain_move(
            self.board,
            move,
            stockfish_score=score,
        )

        san = self.board.san(move)
        uci = move.uci()

        self.board.push(move)
        self.update_board_gui()
        self.update_status()
        self.show_explanation(f"Engine plays: {san} ({uci})\n\n{explanation}")

        if self.board.is_game_over():
            self.handle_game_over()

    def show_explanation(self, text):
        self.explanation_text.configure(state="normal")
        self.explanation_text.delete("1.0", tk.END)
        wrapped = textwrap.fill(text, width=60)
        self.explanation_text.insert(tk.END, wrapped)
        self.explanation_text.configure(state="disabled")

    def clear_explanation(self):
        self.explanation_text.configure(state="normal")
        self.explanation_text.delete("1.0", tk.END)
        self.explanation_text.configure(state="disabled")

    def handle_game_over(self):
        self.update_status()
        outcome = self.board.outcome()
        if outcome is None:
            return

        if outcome.winner is None:
            msg = f"Draw ({outcome.termination})"
        else:
            winner = "White" if outcome.winner == chess.WHITE else "Black"
            msg = f"{winner} wins ({outcome.termination})"
        messagebox.showinfo("Game Over", msg)

    def on_close(self):
        """
        Cleanly shut down engine and close window.
        """
        try:
            self.engine.close()
        except Exception:
            pass
        self.root.destroy()


def main():
    root = tk.Tk()
    app = HybridChessGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
