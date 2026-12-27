#!/bin/sh
# Сравнение TCP и TLS и проверка отказов. Результат: tls_output.txt
set -eu
cd "$(dirname "$0")"
[ -f certs/server.key ] || sh make_certs.sh >/dev/null 2>&1
make -s
tls/server --plain >/dev/null 2>&1 & p1=$!
tls/server >/dev/null 2>&1 & p2=$!
trap 'kill $p1 $p2 2>/dev/null || true' EXIT
sleep 1
{
    echo "=== Открытый TCP ==="
    python3 tls/sniff.py 9100 9000 & s=$!; sleep 0.5
    tls/client --plain --port 9100; wait $s
    echo; echo "=== TLS ==="
    python3 tls/sniff.py 9101 9443 & s=$!; sleep 0.5
    tls/client --port 9101; wait $s
    echo; echo "=== Чужое имя хоста ==="
    tls/client --host evil.example || true
    echo; echo "=== Недоверенный УЦ ==="
    tls/client --ca certs/self.crt || true
} > tls_output.txt 2>&1
cat tls_output.txt
