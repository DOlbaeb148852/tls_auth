/* Клиент: client [--plain] [--port N] [--ca файл] [--host имя] */
#define _POSIX_C_SOURCE 200809L
#include <arpa/inet.h>
#include <openssl/err.h>
#include <openssl/ssl.h>
#include <openssl/x509v3.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

#define SECRET "login=alice password=qwerty123"

int main(int argc, char **argv)
{
    int plain = 0, port = 0;
    const char *ca = "certs/root.crt", *host = "localhost";
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--plain")) plain = 1;
        else if (!strcmp(argv[i], "--port") && i + 1 < argc) port = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--ca") && i + 1 < argc) ca = argv[++i];
        else if (!strcmp(argv[i], "--host") && i + 1 < argc) host = argv[++i];
    }
    if (!port) port = plain ? 9000 : 9443;
    signal(SIGPIPE, SIG_IGN);

    int fd = socket(AF_INET, SOCK_STREAM, 0);
    struct sockaddr_in addr = {
        .sin_family = AF_INET,
        .sin_port = htons((unsigned short)port),
        .sin_addr.s_addr = htonl(INADDR_LOOPBACK),
    };
    if (connect(fd, (struct sockaddr *)&addr, sizeof addr) < 0) {
        perror("connect");
        close(fd);
        return 1;
    }

    char buf[1024];
    int len = (int)strlen(SECRET), n = 0, status = 1;
    SSL_CTX *ctx = NULL;
    SSL *ssl = NULL;

    if (plain) {
        if (send(fd, SECRET, (size_t)len, 0) == len)
            n = (int)recv(fd, buf, sizeof buf - 1, 0);
    } else {
        ctx = SSL_CTX_new(TLS_client_method());
        if (!ctx || !SSL_CTX_set_min_proto_version(ctx, TLS1_2_VERSION)
            || SSL_CTX_load_verify_locations(ctx, ca, NULL) != 1) {
            ERR_print_errors_fp(stderr);
            goto out;
        }
        SSL_CTX_set_verify(ctx, SSL_VERIFY_PEER, NULL);   /* проверять сертификат */
        ssl = SSL_new(ctx);
        if (!ssl || SSL_set_tlsext_host_name(ssl, host) != 1    /* SNI */
            || SSL_set1_host(ssl, host) != 1                    /* имя хоста */
            || SSL_set_fd(ssl, fd) != 1) {
            ERR_print_errors_fp(stderr);
            goto out;
        }
        if (SSL_connect(ssl) != 1) {
            printf("Рукопожатие отклонено: %s\n",
                   X509_verify_cert_error_string(SSL_get_verify_result(ssl)));
            goto out;
        }
        printf("Соединение: %s, %s, сертификат проверен\n",
               SSL_get_version(ssl), SSL_get_cipher(ssl));
        if (SSL_write(ssl, SECRET, len) == len)
            n = SSL_read(ssl, buf, sizeof buf - 1);
    }
    if (n > 0) {
        buf[n] = '\0';
        printf("Ответ: %s\n", buf);
        status = 0;
    }
    if (ssl) SSL_shutdown(ssl);
out:
    SSL_free(ssl);
    SSL_CTX_free(ctx);
    close(fd);
    return status;
}
