#!/usr/bin/env python3
"""REST API задач с JWT-авторизацией по HTTPS.

Читать и создавать задачи может любой вошедший пользователь, удалять — только admin.
Пароли берутся из USER_PASSWORD и ADMIN_PASSWORD, секрет подписи — из JWT_SECRET.
"""
import hashlib
import hmac
import json
import os
import secrets
import ssl
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import jwt

import base_server as base

CERTS = Path(__file__).parent.parent / "certs"
SECRET = os.environ.get("JWT_SECRET") or secrets.token_hex(32)
TTL = 15 * 60
users = {}


def hash_password(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def add_user(name, password, role):
    salt = secrets.token_bytes(16)
    users[name] = (salt, hash_password(password, salt), role)


def check_password(name, password):
    # для неизвестного имени хеш тоже считается, чтобы время ответа не выдавало логины
    salt, digest, role = users.get(name, (b"0" * 16, b"", None))
    return role if hmac.compare_digest(hash_password(password, salt), digest) else None


def issue_token(name, role):
    now = int(time.time())
    claims = {"sub": name, "role": role, "iat": now, "exp": now + TTL, "iss": "tasks-api"}
    return jwt.encode(claims, SECRET, algorithm="HS256")


class Handler(base.Handler):
    def deny(self, status, message):
        self.close_connection = True     # тело запроса не прочитано
        headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
        self.json(status, {"error": message}, headers)

    def allowed(self, role=None):
        if self.route()[0] is None:      # не API: проверит базовый обработчик
            return True
        scheme, _, token = self.headers.get("Authorization", "").partition(" ")
        if scheme != "Bearer" or not token:
            self.deny(401, "нет токена")
            return False
        try:
            claims = jwt.decode(token, SECRET, algorithms=["HS256"], issuer="tasks-api",
                                options={"require": ["exp", "sub", "role", "iss"]})
        except jwt.InvalidTokenError:
            self.deny(401, "неверный или просроченный токен")
            return False
        if role and claims["role"] != role:
            self.deny(403, "недостаточно прав")
            return False
        return True

    def do_GET(self):
        if self.allowed():
            super().do_GET()

    def do_PUT(self):
        if self.allowed():
            super().do_PUT()

    def do_DELETE(self):
        if self.allowed("admin"):
            super().do_DELETE()

    def do_POST(self):
        if urlsplit(self.path).path != "/login":
            if self.allowed():
                super().do_POST()
            return
        try:
            data = json.loads(self.read_body() or b"")
            name, password = data["username"], data["password"]
            if not isinstance(name, str) or not isinstance(password, str):
                raise ValueError
            role = check_password(name, password)
        except (ValueError, KeyError, TypeError, RecursionError):
            return self.error(400, "нужны username и password")
        if not role:
            return self.error(401, "неверный логин или пароль")
        self.json(200, {"access_token": issue_token(name, role), "token_type": "Bearer"})


class Server(base.ThreadingHTTPServer):
    context = None

    def finish_request(self, request, client_address):
        request.settimeout(10)
        try:
            with self.context.wrap_socket(request, server_side=True) as tls:
                super().finish_request(tls, client_address)
        except (ssl.SSLError, ConnectionError, TimeoutError) as exc:
            print(f"ошибка TLS: {exc}", flush=True)


def make_server(port):
    server = Server(("127.0.0.1", port), Handler)
    server.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.context.minimum_version = ssl.TLSVersion.TLSv1_2
    server.context.load_cert_chain(CERTS / "fullchain.pem", CERTS / "server.key")
    return server


if __name__ == "__main__":
    for name, role, variable in (("alice", "user", "USER_PASSWORD"), ("admin", "admin", "ADMIN_PASSWORD")):
        password = os.environ.get(variable)
        if not password:
            sys.exit(f"Задайте переменную окружения {variable}")
        add_user(name, password, role)
    with make_server(8443) as srv:
        print("https://localhost:8443", flush=True)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            print("Остановка")
