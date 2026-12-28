#!/usr/bin/env python3
"""
خادم لعبة التركس الأونلاين (Pure Python Socket + Threading)
يدعم تعدد العملاء المتزامن، REST HTTP/JSON API، وحفظ النتائج في results.json.
قواعد اللعبة موجودة في ملف trix_rules.py.
"""

import json
import os
import socket
import sys
import threading
import uuid
from datetime import datetime
from urllib.parse import parse_qs, urlparse

from trix_rules import TrixGame

# ===================== الإعدادات =====================
HOST = os.environ.get("TRIX_HOST", "0.0.0.0")
PORT = int(os.environ.get("TRIX_PORT", "8080"))
BOT_DELAY = float(os.environ.get("BOT_DELAY", "0.65"))
TRICK_PAUSE_DELAY = float(os.environ.get("TRICK_PAUSE_DELAY", "1.8"))
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RESULTS_FILE = os.path.join(BASE_DIR, "results.json")

STATIC_FILES = {
    "index.html": "text/html; charset=utf-8",
    "results.html": "text/html; charset=utf-8",
    "style.css": "text/css; charset=utf-8",
    "game.js": "application/javascript; charset=utf-8",
    "results.js": "application/javascript; charset=utf-8",
}

STATUS_TEXT = {200: "OK", 201: "Created", 204: "No Content", 400: "Bad Request", 404: "Not Found", 500: "Internal Server Error"}

stats_lock = threading.Lock()
results_lock = threading.Lock()
server_stats = {"started_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "total_requests": 0, "active_connections": 0, "peak_concurrent_connections": 0}


def load_results():
    with results_lock:
        if not os.path.exists(RESULTS_FILE):
            return []
        try:
            with open(RESULTS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except (json.JSONDecodeError, OSError):
            return []


def save_result_entry(entry):
    with results_lock:
        results = []
        if os.path.exists(RESULTS_FILE):
            try:
                with open(RESULTS_FILE, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, list):
                        results = loaded
            except (json.JSONDecodeError, OSError):
                pass
        results.insert(0, entry)
        with open(RESULTS_FILE, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
        return entry


def clear_results_file():
    with results_lock:
        with open(RESULTS_FILE, "w", encoding="utf-8") as f:
            json.dump([], f, ensure_ascii=False, indent=2)


def compute_leaderboard(results):
    board = {}
    for match in results:
        winner = match.get("winner", "")
        for p in match.get("players", []):
            name = p.get("name", "لاعب")
            score = int(p.get("score", 0))
            if name not in board:
                board[name] = {"name": name, "matches": 0, "wins": 0, "total_score": 0, "best_score": score}
            board[name]["matches"] += 1
            board[name]["total_score"] += score
            board[name]["best_score"] = max(board[name]["best_score"], score)
            if name == winner:
                board[name]["wins"] += 1
    return sorted(board.values(), key=lambda x: (x["wins"], x["total_score"]), reverse=True)


game = TrixGame(bot_delay=BOT_DELAY, trick_pause_delay=TRICK_PAUSE_DELAY, on_save_result=save_result_entry)


def recv_http_request(conn):
    conn.settimeout(5.0)
    buf = b""
    while b"\r\n\r\n" not in buf:
        chunk = conn.recv(4096)
        if not chunk:
            break
        buf += chunk
        if len(buf) > 65536:
            break
    if not buf:
        return None

    head, _, body = buf.partition(b"\r\n\r\n")
    lines = head.decode("utf-8", errors="replace").split("\r\n")
    first = lines[0].split(" ")
    if len(first) < 2:
        return None

    headers = {k.strip().lower(): v.strip() for line in lines[1:] if ":" in line for k, v in [line.split(":", 1)]}
    length = int(headers.get("content-length", "0") or "0")
    while len(body) < length:
        chunk = conn.recv(min(4096, length - len(body)))
        if not chunk:
            break
        body += chunk

    url = urlparse(first[1])
    return {"method": first[0].upper(), "path": url.path, "query": parse_qs(url.query), "body": body.decode("utf-8", errors="replace")}


def http_response(status, body_bytes, content_type="application/json; charset=utf-8"):
    headers = [
        f"HTTP/1.1 {status} {STATUS_TEXT.get(status, 'OK')}",
        f"Content-Type: {content_type}",
        f"Content-Length: {len(body_bytes)}",
        "Access-Control-Allow-Origin: *",
        "Access-Control-Allow-Methods: GET, POST, DELETE, OPTIONS",
        "Access-Control-Allow-Headers: Content-Type",
        "X-Server-Engine: Pure-Python-Socket",
        f"X-Handled-By-Thread: {threading.current_thread().name}",
        "Connection: close",
    ]
    return ("\r\n".join(headers) + "\r\n\r\n").encode("utf-8") + body_bytes


def json_resp(status, payload):
    return http_response(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"))


# ===================== موجه الطلبات (Router) =====================
def route_request(req):
    method, path = req["method"], req["path"]
    if method == "OPTIONS":
        return http_response(204, b"", "text/plain")

    # قراءة JSON للطلبات التي ترسل بيانات
    data = {}
    if method == "POST" and req["body"].strip():
        try:
            data = json.loads(req["body"])
        except json.JSONDecodeError:
            return json_resp(400, {"ok": False, "error": "صيغة JSON غير صالحة."})

    # ---- مسارات اللعبة و الـ API ----
    if path == "/api/health" and method == "GET":
        with stats_lock:
            snap = dict(server_stats)
        return json_resp(200, {"status": "ok", "engine": "Pure Python socket + threading", "thread": threading.current_thread().name, "stats": snap})

    if path == "/api/state" and method == "GET":
        pid = req["query"].get("player_id", [None])[0]
        return json_resp(200, {"ok": True, "state": game.get_state_for(pid)})

    if path == "/api/join" and method == "POST":
        player, err = game.join_player(data.get("name", ""))
        if err:
            return json_resp(400, {"ok": False, "error": err})
        return json_resp(200, {"ok": True, "player_id": player["id"], "player_name": player["name"], "state": game.get_state_for(player["id"])})

    if path == "/api/add_bot" and method == "POST":
        bot, err = game.add_bot()
        return json_resp(400, {"ok": False, "error": err}) if err else json_resp(200, {"ok": True, "bot": bot["name"], "state": game.get_state_for()})

    if path == "/api/start" and method == "POST":
        ok, err = game.start_game(data.get("mode", "single_kingdom"))
        return json_resp(200, {"ok": True, "state": game.get_state_for(data.get("player_id"))}) if ok else json_resp(400, {"ok": False, "error": err})

    if path == "/api/choose_contract" and method == "POST":
        ok, err = game.choose_contract(data.get("player_id"), data.get("contract"))
        return json_resp(200, {"ok": True, "state": game.get_state_for(data.get("player_id"))}) if ok else json_resp(400, {"ok": False, "error": err})

    if path == "/api/play" and method == "POST":
        ok, err = game.play_card(data.get("player_id"), data.get("card"))
        return json_resp(200, {"ok": True, "state": game.get_state_for(data.get("player_id"))}) if ok else json_resp(400, {"ok": False, "error": err})

    if path == "/api/next_contract" and method == "POST":
        ok, err = game.next_contract()
        return json_resp(200, {"ok": True, "state": game.get_state_for(data.get("player_id"))}) if ok else json_resp(400, {"ok": False, "error": err})

    if path == "/api/finish_now" and method == "POST":
        ok, res = game.finish_and_save_now()
        return json_resp(200, {"ok": True, "saved_result": res, "state": game.get_state_for()}) if ok else json_resp(400, {"ok": False, "error": res})

    if path == "/api/reset" and method == "POST":
        with game.lock:
            game.reset_game()
        return json_resp(200, {"ok": True, "state": game.get_state_for()})

    # ---- مسارات النتائج ----
    if path == "/api/results":
        if method == "GET":
            results = load_results()
            return json_resp(200, {"ok": True, "count": len(results), "results": results, "leaderboard": compute_leaderboard(results)})
        if method == "POST":
            if not isinstance(data.get("players"), list) or not data["players"]:
                return json_resp(400, {"ok": False, "error": "يجب إرسال قائمة اللاعبين والنتائج."})
            players = sorted(
                [{"name": str(p.get("name", "لاعب")).strip()[:24], "score": int(p.get("score", 0)), "is_bot": bool(p.get("is_bot", False))} for p in data["players"]],
                key=lambda x: x["score"], reverse=True,
            )
            entry = {
                "match_id": data.get("match_id") or str(uuid.uuid4())[:8],
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "mode": data.get("mode", "تسجيل يدوي"),
                "contracts_played": int(data.get("contracts_played", 5)),
                "winner": data.get("winner") or players[0]["name"],
                "players": players,
            }
            return json_resp(201, {"ok": True, "saved": save_result_entry(entry)})
        if method == "DELETE":
            clear_results_file()
            return json_resp(200, {"ok": True, "message": "تم مسح سجل النتائج."})

    # ---- ملفات الواجهة الأمامية ----
    if method == "GET":
        rel = "index.html" if path == "/" else path.lstrip("/")
        if rel in STATIC_FILES:
            fpath = os.path.join(BASE_DIR, rel)
            if os.path.isfile(fpath):
                with open(fpath, "rb") as f:
                    return http_response(200, f.read(), STATIC_FILES[rel])

    return json_resp(404, {"ok": False, "error": f"المسار غير موجود: {path}"})


# ===================== معالجة الاتصالات وتشغيل الخادم =====================
def handle_client(conn, addr):
    with stats_lock:
        server_stats["total_requests"] += 1
        server_stats["active_connections"] += 1
        server_stats["peak_concurrent_connections"] = max(server_stats["peak_concurrent_connections"], server_stats["active_connections"])
    try:
        req = recv_http_request(conn)
        if req:
            conn.sendall(route_request(req))
            print(f"[{datetime.now().strftime('%H:%M:%S')}] {threading.current_thread().name} | {addr[0]}:{addr[1]} | {req['method']} {req['path']}")
    except Exception as exc:
        try:
            conn.sendall(json_resp(500, {"ok": False, "error": f"خطأ داخلي: {exc}"}))
        except OSError:
            pass
    finally:
        with stats_lock:
            server_stats["active_connections"] = max(0, server_stats["active_connections"] - 1)
        try:
            conn.close()
        except OSError:
            pass


def start_server():
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((HOST, PORT))
    srv.listen(50)

    print("=" * 60)
    print("  Trix Online Server (Pure Python Socket + Threading)")
    print(f"  Game URL        : http://127.0.0.1:{PORT}/")
    print(f"  Results URL     : http://127.0.0.1:{PORT}/results.html")
    print(f"  Wireshark Filter: tcp.port == {PORT}")
    print("  Press Ctrl+C to stop the server.")
    print("=" * 60)

    try:
        while True:
            conn, addr = srv.accept()
            threading.Thread(target=handle_client, args=(conn, addr), daemon=True).start()
    except KeyboardInterrupt:
        print("\nServer stopped successfully.")
    finally:
        srv.close()


if __name__ == "__main__":
    start_server()
