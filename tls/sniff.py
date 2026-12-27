#!/usr/bin/env python3
"""Посредник, показывающий байты клиента в сети: sniff.py порт_приёма порт_сервера"""
import socket
import sys
import threading


def pump(src, dst, show):
    try:
        while data := src.recv(4096):
            if show:
                text = "".join(chr(b) if 32 <= b < 127 else "." for b in data)
                found = b"password=qwerty123" in data
                print(f"{len(data)} байт, пароль виден: {'ДА' if found else 'нет'}\n  {text[:70]}", flush=True)
            dst.sendall(data)
    except ConnectionError:
        pass    # клиент закрыл соединение, не дочитав хвост
    try:
        dst.shutdown(socket.SHUT_WR)
    except OSError:
        pass


with socket.create_server(("127.0.0.1", int(sys.argv[1]))) as listener:
    client, _ = listener.accept()
    with client, socket.create_connection(("127.0.0.1", int(sys.argv[2]))) as server:
        back = threading.Thread(target=pump, args=(server, client, False))
        back.start()
        pump(client, server, True)
        back.join()
