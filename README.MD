# Trix Online — Multiplayer Card Game & Custom HTTP Server

An online 4-player **Trix** card game web application powered by a custom multi-threaded **HTTP/1.1 & REST JSON server** built from scratch in pure Python (`socket` and `threading`), with zero external dependencies.

Designed to demonstrate low-level client-server networking, concurrent request handling, thread-safe shared state, and live TCP/HTTP packet inspection in **Wireshark**.

## Key Features

- **Custom HTTP/1.1 & REST Server (`server.py`):** Built directly on raw TCP sockets using a **Thread-per-Connection** model, custom HTTP request parsing, JSON API routing, and a `STATIC_FILES` whitelist.
- **Thread-Safe Concurrency:** Dedicated synchronization locks (`game.lock`, `results_lock`, `stats_lock`) protect shared game state, persistent match history, and real-time connection metrics across concurrent players.
- **Trix Game Engine (`trix_rules.py`):** Full 4-player Trix rules engine with contract selection, trick validation, scoring, and automated bot players.
- **Interactive Web Frontend:** Separate `HTML`, `CSS`, and `JavaScript` client files supporting live game state updates, match results, and a leaderboard (`results.html`).
- **Wireshark-Ready Traffic Analysis:** Runs over unencrypted HTTP (default port `8080`) so TCP streams, HTTP headers, and JSON payloads can be captured and inspected directly.

## Project Structure

| File | Description |
| :--- | :--- |
| `server.py` | Pure Python multi-threaded HTTP/1.1 & REST JSON server (`socket` + `threading`) |
| `trix_rules.py` | Core 4-player Trix game rules, state machine, and bot logic |
| `index.html` | Main game interface *(if hosted in the project directory)* |
| `game.js` | Client-side game state polling, card actions, and UI updates |
| `results.html` | Match history and leaderboard page |
| `results.js` | Client-side logic for fetching and rendering match results |
| `style.css` | Responsive styling for the game table and results views |
| `results.json` | Persistent JSON storage for completed matches |
| `تحليل-المشروع.md` | Detailed Arabic technical analysis and architecture documentation |

## Getting Started

### Prerequisites

- **Python 3.8+** (uses the Python standard library only — no `pip install` required)

### Run the Server

```bash
git clone [https://github.com/basherzenalabden2-wq/Trix_Online_Network_Project.git](https://github.com/basherzenalabden2-wq/Trix_Online_Network_Project.git)
cd Trix_Online_Network_Project
python server.py
```

Once running, open in your browser:

- **Game:** `http://127.0.0.1:8080/`
- **Results & Leaderboard:** `http://127.0.0.1:8080/results.html`

### Configuration (Optional)

You can override the default bind host (`0.0.0.0`) and port (`8080`) using environment variables:

```powershell
# Windows PowerShell
$env:TRIX_HOST="0.0.0.0"
$env:TRIX_PORT="8080"
python server.py
```

## REST API Endpoints

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Server health status and concurrency metrics (`active_connections`, `peak_concurrent_connections`) |
| `GET` | `/api/state` | Fetch current table, hands, scores, and active contract state |
| `POST` | `/api/join` | Join an open player seat |
| `POST` | `/api/add_bot` | Fill an empty seat with an automated bot |
| `POST` | `/api/start` | Start the 4-player Trix match |
| `POST` | `/api/choose_contract` | Select the contract for the current kingdom |
| `POST` | `/api/play` | Play a card on the current player's turn |
| `POST` | `/api/next_contract` | Advance to the next contract |
| `POST` | `/api/finish_now` | End the current match and save the result |
| `POST` | `/api/reset` | Reset the table for a new match |
| `GET` / `POST` | `/api/results` | Retrieve or manage saved match history and leaderboard data |

## Wireshark Traffic Analysis

To inspect live client-server packets while players interact with the game:

1. Start a capture on the loopback or active network interface in **Wireshark**.
2. Apply the display filter:
   ```text
   tcp.port == 8080
   ```
3. Right-click a `GET /api/state` or `POST /api/play` packet and choose **Follow → HTTP Stream** to inspect the raw HTTP/1.1 headers and JSON payloads.

## Tech Stack

- **Backend:** Python 3 (`socket`, `threading`, `json`)
- **Protocols & Architecture:** HTTP/1.1, RESTful JSON API, Thread-per-Connection concurrency
- **Frontend:** HTML5, CSS3, Vanilla JavaScript
- **Networking & Analysis:** Wireshark
