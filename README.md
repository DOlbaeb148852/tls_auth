# TLS и авторизация

Домашнее задание, пара 10. Нужны Linux или WSL, `gcc`, `make`, заголовки OpenSSL 3 (`libssl-dev`), Python 3.9+.

```sh
sh make_certs.sh                 # учебный УЦ и сертификат localhost
sh run_tls_demo.sh               # сборка и сравнение TCP с TLS
python3 -m pip install -r requirements.txt
python3 jwt_server/demo.py       # сценарий JWT
```

Запуск JWT-сервера вручную:

```sh
USER_PASSWORD='придумайте' ADMIN_PASSWORD='придумайте' python3 jwt_server/server.py
curl --cacert certs/root.crt https://localhost:8443/login -d '{"username":"alice","password":"придумайте"}'
curl --cacert certs/root.crt https://localhost:8443/api/tasks -H 'Authorization: Bearer ТОКЕН'
```

## 1. TLS против открытого TCP

`tls/sniff.py` стоит между клиентом и сервером и показывает, что видит наблюдатель в сети. Без TLS пароль читается целиком, с TLS — только зашифрованные байты. Клиент отклоняет чужое имя хоста и неизвестный УЦ.

```
=== Открытый TCP ===
30 байт, пароль виден: ДА
  login=alice password=qwerty123
Ответ: login=alice password=qwerty123

=== TLS ===
311 байт, пароль виден: нет
  ....2......!L.$p5[....5@.Q..IR...>>..C.}.X2 .U1;.m.P1EOx...v...~.J..'8
80 байт, пароль виден: нет
  ..........E......t........_...h7`.L.... t.W.~L...#.v...CT..oz..$aR....
52 байт, пароль виден: нет
  ..../...8..Ss..........m..X.r.........aN$f...=I.....
24 байт, пароль виден: нет
  .....lx.t.......(..`xHN.
Соединение: TLSv1.3, TLS_AES_256_GCM_SHA384, сертификат проверен
Ответ: login=alice password=qwerty123

=== Чужое имя хоста ===
Рукопожатие отклонено: hostname mismatch

=== Недоверенный УЦ ===
Рукопожатие отклонено: unable to get local issuer certificate
```

## 2. JWT-авторизация

| Запрос | Без токена | user | admin |
|---|---|---|---|
| `POST /login` | проверяет пароль | — | — |
| `GET /api/tasks`, `GET /api/tasks/{id}` | 401 | 200 | 200 |
| `POST /api/tasks`, `PUT /api/tasks/{id}` | 401 | 201 / 200 | 201 / 200 |
| `DELETE /api/tasks/{id}` | 401 | 403 | 204 |

Пароли хранятся как scrypt с уникальной солью, алгоритм JWT зафиксирован (`HS256`), токен живёт 15 минут. Ограничения учебной версии: нет защиты от перебора паролей и отзыва токенов, пользователи хранятся в памяти.

```
401  без токена: GET /api/tasks
401  неверный пароль: POST /login
200  вход alice: POST /login
200  вход admin: POST /login
201  user создаёт: POST /api/tasks
200  user читает: GET /api/tasks
403  user удаляет: DELETE /api/tasks/1
401  чужой секрет: GET /api/tasks
401  alg=none: GET /api/tasks
401  просроченный: GET /api/tasks
204  admin удаляет: DELETE /api/tasks/1
```

## 3. Эссе

[ESSAY.md](ESSAY.md)
