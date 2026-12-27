CFLAGS ?= -std=c11 -Wall -Wextra -O2

all: tls/server tls/client

tls/%: tls/%.c
	$(CC) $(CFLAGS) -o $@ $< -lssl -lcrypto

clean:
	rm -f tls/server tls/client
