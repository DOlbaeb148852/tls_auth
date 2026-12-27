#!/usr/bin/env python3
"""HTTP/1.1-сервер: REST API задач и раздача статических файлов."""
import json
import mimetypes
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

STATIC = (Path(__file__).parent / "static").resolve()
MAX_BODY = 64 * 1024

tasks = {}
next_id = 1
lock = threading.Lock()  # защищает tasks и next_id


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 10

    def reply(self, status, body=b"", ctype=None, headers=None):
        self.send_response(status)
        if ctype:
            self.send_header("Content-Type", ctype)
        if status != 204:
            self.send_header("Content-Length", str(len(body)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if body:
            self.wfile.write(body)

    def json(self, status, data, headers=None):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.reply(status, body, "application/json; charset=utf-8", headers)

    def error(self, status, message):
        self.json(status, {"error": message})

    def read_body(self):
        """Читает тело целиком, чтобы не сломать keep-alive. None — длина неверна."""
        raw = self.headers.get("Content-Length", "0")
        if (self.headers.get("Transfer-Encoding") or not raw.isascii()
                or not raw.isdigit() or int(raw) > MAX_BODY):
            self.close_connection = True
            return None
        return self.rfile.read(int(raw))

    @staticmethod
    def parse_task(body):
        """Возвращает (title, done) или бросает ValueError."""
        data = json.loads(body.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("ожидается JSON-объект")
        title, done = data.get("title"), data.get("done", False)
        if not isinstance(title, str) or not title.strip():
            raise ValueError("поле title — непустая строка")
        if not isinstance(done, bool):
            raise ValueError("поле done — true или false")
        return title.strip(), done

    def route(self):
        """('list', None), ('item', id) или (None, None)."""
        parts = urlsplit(self.path).path.split("/")
        if parts == ["", "api", "tasks"]:
            return "list", None
        if (len(parts) == 4 and parts[:3] == ["", "api", "tasks"]
                and parts[3].isascii() and parts[3].isdigit()):
            return "item", int(parts[3])
        return None, None

    def do_GET(self):
        if self.read_body() is None:
            return self.error(400, "неверная длина тела")
        kind, task_id = self.route()
        if kind == "list":
            with lock:
                items = [dict(t) for t in tasks.values()]
            return self.json(200, items)
        if kind == "item":
            with lock:
                task = dict(tasks[task_id]) if task_id in tasks else None
            if task:
                return self.json(200, task)
            return self.error(404, "задача не найдена")
        self.serve_static()

    def serve_static(self):
        path = unquote(urlsplit(self.path).path).lstrip("/") or "index.html"
        try:
            file = (STATIC / path).resolve()
            # защита от выхода за пределы static/ (../)
            if not file.is_relative_to(STATIC) or not file.is_file():
                return self.error(404, "не найдено")
            data = file.read_bytes()
        except (OSError, ValueError):
            return self.error(404, "не найдено")
        ctype = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        if ctype.startswith("text/"):
            ctype += "; charset=utf-8"
        self.reply(200, data, ctype)

    def do_POST(self):
        global next_id
        body = self.read_body()
        if body is None:
            return self.error(400, "неверная длина тела")
        if self.route()[0] != "list":
            return self.error(404, "не найдено")
        try:
            title, done = self.parse_task(body)
        except (ValueError, RecursionError) as exc:
            return self.error(400, str(exc))
        with lock:
            task = {"id": next_id, "title": title, "done": done}
            tasks[next_id] = task
            next_id += 1
        self.json(201, task, {"Location": f"/api/tasks/{task['id']}"})

    def do_PUT(self):
        body = self.read_body()
        if body is None:
            return self.error(400, "неверная длина тела")
        kind, task_id = self.route()
        if kind != "item":
            return self.error(404, "не найдено")
        try:
            title, done = self.parse_task(body)
        except (ValueError, RecursionError) as exc:
            return self.error(400, str(exc))
        task = {"id": task_id, "title": title, "done": done}
        with lock:
            found = task_id in tasks
            if found:
                tasks[task_id] = task
        if found:
            return self.json(200, task)
        self.error(404, "задача не найдена")

    def do_DELETE(self):
        if self.read_body() is None:
            return self.error(400, "неверная длина тела")
        kind, task_id = self.route()
        with lock:
            removed = tasks.pop(task_id, None) if kind == "item" else None
        if removed:
            return self.reply(204)
        self.error(404, "задача не найдена")


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"Сервер: http://127.0.0.1:{port}  (Ctrl+C — остановка)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nОстановка")
