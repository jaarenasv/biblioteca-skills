"""Servidor HTTP falso compatible con /chat/completions, en 127.0.0.1 y en un hilo."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class ServidorFalso:
    def __init__(self, contenido: str = "{}"):
        self.contenido = contenido
        self.peticiones: list[dict] = []
        servidor = self

        class Manejador(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                largo = int(self.headers.get("Content-Length", "0"))
                cuerpo = json.loads(self.rfile.read(largo) or b"{}")
                servidor.peticiones.append({"ruta": self.path, "cabeceras": dict(self.headers), "cuerpo": cuerpo})
                datos = json.dumps({"choices": [{"message": {"content": servidor.contenido}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(datos)))
                self.end_headers()
                self.wfile.write(datos)

            def log_message(self, *a):
                pass

        self._http = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
        self.url = f"http://127.0.0.1:{self._http.server_address[1]}/v1"
        self._hilo = threading.Thread(target=self._http.serve_forever, daemon=True)

    def __enter__(self):
        self._hilo.start()
        return self

    def __exit__(self, *a):
        self._http.shutdown()
        self._http.server_close()

    @property
    def ultima(self) -> dict:
        return self.peticiones[-1]
