# Fallback build (tested build from before spec 10)

Run from the project root, ONLY if the main build misbehaves:

    .venv/Scripts/python fallback/main.py

Uses the project .env and logs/ (same memory, same decisions.jsonl). Restart between rounds (after offers_sent).
