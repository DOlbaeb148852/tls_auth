/* Эхо-сервер: TLS или открытый TCP (--plain). Клиенты обслуживаются по одному. */
#define _POSIX_C_SOURCE 200809L
#include <arpa/inet.h>
#include <openssl/err.h>
#include <openssl/ssl.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    int plain = argc > 1 && strcmp(argv[1], "--plain") == 0;
    signal(SIGPIPE, SIG_IGN);
    setvbuf(stdout, NULL, _IOLBF, 0);

    SSL_CTX *ctx = NULL;
    if (!plain) {
        ctx = SSL_CTX_new(TLS_server_method());
        if (!ctx || !SSL_CTX_set_min_proto_version(ctx, TLS1_2_VERSION)
            || SSL_CTX_use_certificate_chain_file(ctx, "certs/fullchain.pem") != 1
            || SSL_CTX_use_PrivateKey_file(ctx, "certs/server.key", SSL_FILETYPE_PEM) != 1
            || SSL_CTX_check_private_key(ctx) != 1) {
            ERR_print_errors_fp(stderr);
            SSL_CTX_free(ctx);
            return 1;
        }
    }

    int port = plain ? 9000 : 9443;
    int listener = socket(AF_INET, SOCK_STREAM, 0);
    int yes = 1;
    setsockopt(listener, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof yes);
    struct sockaddr_in addr = {
        .sin_family = AF_INET,
        .sin_port = htons((unsigned short)port),
        .sin_addr.s_addr = htonl(INADDR_LOOPBACK),
    };
    if (bind(listener, (struct sockaddr *)&addr, sizeof addr) < 0 || listen(listener, 8) < 0) {
        perror("bind/listen");
        return 1;
    }
    printf("%s-сервер на 127.0.0.1:%d\n", plain ? "TCP" : "TLS", port);

    for (;;) {
        int fd = accept(listener, NULL, NULL);
        if (fd < 0) continue;
        struct timeval tv = { .tv_sec = 10 };   /* молчащий клиент не вешает сервер */
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv);

        char buf[1024];
        if (plain) {
            ssize_t n = recv(fd, buf, sizeof buf, 0);
            if (n > 0 && send(fd, buf, (size_t)n, 0) != n) perror("send");
        } else {
            SSL *ssl = SSL_new(ctx);
            if (ssl && SSL_set_fd(ssl, fd) == 1 && SSL_accept(ssl) == 1) {
                int n = SSL_read(ssl, buf, sizeof buf);
                if (n > 0 && SSL_write(ssl, buf, n) != n) ERR_print_errors_fp(stderr);
                SSL_shutdown(ssl);
            } else {
                ERR_print_errors_fp(stderr);
            }
            SSL_free(ssl);
        }
        close(fd);
    }
}
