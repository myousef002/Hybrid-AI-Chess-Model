Requirements

Install required Python packages:

    pip install python-chess openai


You must also install Stockfish on your system.
Either add it to your PATH as stockfish or set an environment variable pointing to it:

    export STOCKFISH_PATH="/path/to/stockfish"

IMPORTANT: OpenAI API Key Required for Explanations

To generate natural-language explanations for engine moves, you MUST provide an OpenAI API key.

Set it like this:

    export OPENAI_API_KEY="your_api_key_here"

If you have an API key, the bot gives full explanations

If you do not have an API key, the bot still plays chess, but explanations are disabled

The program will still run normally without explanations.

Project Structure
hybrid_chess_cli.py      # Terminal version
hybrid_chess_gui.py      # GUI version
README.md                # Documentation

Both programs rely on the same backend classes.

Running the CLI Version

    python hybrid_chess_cli.py

Enter moves using SAN (e4, Nf3, O-O) or UCI (e2e4)

Engine responds with its move

If an API key is set, ChatGPT explains the move

Running the GUI Version

    python hybrid_chess_gui.py

The GUI includes:

    - A clickable chessboard

    - Move explanations displayed on the right

    - Buttons for "New Game" and "Quit"

At launch, you choose your color (white or black).

Environment Variables Summary
Environment Variable	Purpose
    OPENAI_API_KEY	Enables ChatGPT move explanations
    STOCKFISH_PATH	Points to your Stockfish engine

Troubleshooting

Stockfish not found:
Set the correct path:

    export STOCKFISH_PATH="/path/to/stockfish"


Move explanations not showing:
Make sure:

    OPENAI_API_KEY is set

    The openai package is installed

    You have internet access