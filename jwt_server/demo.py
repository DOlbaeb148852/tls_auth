#!/usr/bin/env python3
"""Сценарий: вход, роли, 401/403, поддельные и просроченные токены."""
import json
import secrets
import ssl
import threading
import time
import urllib.error
import urllib.request

import jwt

import server

server.Handler.log_message = lambda *args: None
passwords = {"alice": secrets.token_urlsafe(12), "admin": secrets.token_urlsafe(12)}
server.add_user("alice", passwords["alice"], "user")
server.add_user("admin", passwords["admin"], "admin")

srv = server.make_server(0)
threading.Thread(target=srv.serve_forever, daemon=True).start()
context = ssl.create_default_context(cafile=server.CERTS / "root.crt")
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                     urllib.request.HTTPSHandler(context=context))


def check(expected, title, method, path, data=None, token=None):
    body = None if data is None else json.dumps(data).encode()
    request = urllib.request.Request(f"https://localhost:{srv.server_port}{path}", body, method=method)
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with opener.open(request, timeout=10) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    print(f"{status}  {title}: {method} {path}")
    assert status == expected, (title, status, raw)
    return json.loads(raw) if raw else None


def login(name):
    return check(200, f"вход {name}", "POST", "/login",
                 {"username": name, "password": passwords[name]})["access_token"]


check(401, "без токена", "GET", "/api/tasks")
check(401, "неверный пароль", "POST", "/login", {"username": "alice", "password": "wrong"})
user, admin = login("alice"), login("admin")
check(201, "user создаёт", "POST", "/api/tasks", {"title": "тест"}, user)
check(200, "user читает", "GET", "/api/tasks", token=user)
check(403, "user удаляет", "DELETE", "/api/tasks/1", token=user)
claims = {"sub": "alice", "role": "admin", "iss": "tasks-api", "exp": int(time.time()) + 60}
check(401, "чужой секрет", "GET", "/api/tasks", token=jwt.encode(claims, secrets.token_hex(32), "HS256"))
check(401, "alg=none", "GET", "/api/tasks", token=jwt.encode(claims, None, "none"))
claims["exp"] = int(time.time()) - 60
check(401, "просроченный", "GET", "/api/tasks", token=jwt.encode(claims, server.SECRET, "HS256"))
check(204, "admin удаляет", "DELETE", "/api/tasks/1", token=admin)
srv.shutdown()
srv.server_close()
