#!/usr/bin/env python3
# Creado por Jorge Pozo Escobar, CuantIA Ingeniería SpA + Claude (Anthropic). Ver AUTORIA.md.
# SPDX-License-Identifier: Apache-2.0
"""Proxy inverso que protege un motor de IA local (Ollama, LM Studio, etc.) con
token Bearer y TLS. Solo librería estándar; no instala nada.

El motor debe escuchar únicamente en 127.0.0.1; este proxy escucha en la IP de Tailscale.

  python3 proxy_ia_autenticado.py --listen <IP_TS>:<PUERTO> --upstream http://127.0.0.1:<PUERTO_MOTOR> \
      --token-file ~/.config/red-claude/ia.token --cert ia-cert.pem --key ia-key.pem

- Respuesta 401 sin token o con token incorrecto (comparación en tiempo constante, con retardo).
- Reenvía en streaming (respuestas SSE/NDJSON de Ollama y LM Studio).
- Solo reenvía una lista blanca de método+ruta de inferencia y consulta (no /api/pull, /api/create,
  /api/delete, /api/copy, /api/push ni /api/blobs): un token filtrado no sirve para cambiar los modelos.
- Límite de conexiones simultáneas (antes de autenticar), de cuerpo y de tiempo; rechaza Content-Length
  inválido o negativo y cuerpos "chunked".
- No registra cabeceras ni cuerpos: solo método, ruta y código.
"""
import argparse, hmac, http.client, os, ssl, sys, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SALTAR = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
          "transfer-encoding", "upgrade", "host", "content-length", "authorization"}
A = None
TOKEN = b""
CTX = None
CUPO = None   # semáforo de conexiones simultáneas
POR_IP = {}   # conexiones abiertas por origen
CERROJO = threading.Lock()

PERMITIDAS = {
    ("GET", "/api/tags"), ("GET", "/api/version"), ("GET", "/api/ps"), ("GET", "/v1/models"),
    ("POST", "/api/chat"), ("POST", "/api/generate"), ("POST", "/api/show"),
    ("POST", "/api/embed"), ("POST", "/api/embeddings"),
    ("POST", "/v1/chat/completions"), ("POST", "/v1/completions"), ("POST", "/v1/embeddings"),
}


class Manejador(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"      # cierra la conexión al terminar: simple y válido para streaming
    timeout = 60

    def log_message(self, fmt, *args):  # sin cabeceras ni cuerpos
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    def _autorizado(self):
        h = self.headers.get("Authorization", "")
        return h.startswith("Bearer ") and hmac.compare_digest(h[7:].strip().encode(), TOKEN)

    def _reenviar(self):
        if not self._autorizado():
            time.sleep(0.5)             # frena la fuerza bruta
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Bearer realm="ia"')
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        ruta = urllib.parse.urlsplit(self.path).path.rstrip("/") or "/"
        if (self.command, ruta) not in PERMITIDAS:
            self.send_error(403, "ruta no permitida"); return
        if self.headers.get("Transfer-Encoding"):
            self.send_error(411, "se requiere Content-Length"); return
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self.send_error(400, "Content-Length inválido"); return
        if n < 0:
            self.send_error(400, "Content-Length inválido"); return
        if n > A.max_cuerpo:
            self.send_error(413); return
        cuerpo = self.rfile.read(n) if n else None
        up = urllib.parse.urlsplit(A.upstream)
        con = http.client.HTTPConnection(up.hostname, up.port or 80, timeout=A.timeout)
        try:
            cab = {k: v for k, v in self.headers.items() if k.lower() not in SALTAR}
            con.request(self.command, self.path, cuerpo, cab)
            r = con.getresponse()
            self.send_response(r.status)
            for k, v in r.getheaders():
                if k.lower() not in SALTAR:
                    self.send_header(k, v)
            cl = r.getheader("Content-Length")
            if cl:
                self.send_header("Content-Length", cl)
            self.send_header("Connection", "close")
            self.end_headers()
            if self.command != "HEAD":
                while True:
                    trozo = r.read1(8192)
                    if not trozo:
                        break
                    self.wfile.write(trozo)
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ssl.SSLError):
            pass
        except Exception as e:
            try:
                self.send_error(502, "motor no disponible")
            except Exception:
                pass
            sys.stderr.write("error upstream: %s\n" % type(e).__name__)
        finally:
            con.close()

    do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = do_OPTIONS = do_PATCH = _reenviar


class Servidor(ThreadingHTTPServer):
    daemon_threads = True

    def finish_request(self, request, client_address):
        ip = client_address[0]
        with CERROJO:                              # tope por origen: un solo equipo no agota el cupo de los demás
            if POR_IP.get(ip, 0) >= A.max_por_ip:
                return
            POR_IP[ip] = POR_IP.get(ip, 0) + 1
        try:
            if not CUPO.acquire(blocking=False):  # demasiadas conexiones: se cierra sin gastar más
                return
            try:
                request.settimeout(5)
                try:
                    request = CTX.wrap_socket(request, server_side=True)   # el handshake va en el hilo, no bloquea el accept
                except (ssl.SSLError, OSError):
                    return
                super().finish_request(request, client_address)
            finally:
                CUPO.release()
        finally:
            with CERROJO:
                POR_IP[ip] -= 1


def main():
    global A, TOKEN, CTX, CUPO
    p = argparse.ArgumentParser()
    p.add_argument("--listen", required=True, help="IP:PUERTO (la IP de Tailscale)")
    p.add_argument("--upstream", required=True, help="p. ej. http://127.0.0.1:1234")
    p.add_argument("--token-file", required=True)
    p.add_argument("--cert", required=True)
    p.add_argument("--key", required=True)
    p.add_argument("--timeout", type=int, default=900)
    p.add_argument("--max-cuerpo", type=int, default=64 * 2**20)
    p.add_argument("--max-conexiones", type=int, default=32)
    p.add_argument("--max-por-ip", type=int, default=12)
    A = p.parse_args()
    CUPO = threading.BoundedSemaphore(A.max_conexiones)
    ruta = os.path.expanduser(A.token_file)
    if os.stat(ruta).st_mode & 0o077:
        sys.exit(f"{ruta} debe tener permisos 600")
    TOKEN = open(ruta).read().strip().encode()
    if len(TOKEN) < 32:
        sys.exit("el token es demasiado corto (mínimo 32 caracteres)")
    CTX = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    CTX.minimum_version = ssl.TLSVersion.TLSv1_2
    CTX.load_cert_chain(os.path.expanduser(A.cert), os.path.expanduser(A.key))
    host, _, puerto = A.listen.rpartition(":")
    Servidor((host, int(puerto)), Manejador).serve_forever()


if __name__ == "__main__":
    main()
