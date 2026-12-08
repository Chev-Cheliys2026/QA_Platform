import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

TARGETS = {
    "app.localhost": ("web", 3000),
    "lab.localhost": ("shop-lab", 8080),
}
HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers", "transfer-encoding", "upgrade"}


class GatewayHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def handle_one_request(self) -> None:
        self._upstream_active = False
        try:
            super().handle_one_request()
        except (BrokenPipeError, ConnectionResetError):
            if self._upstream_active:
                raise
            self.close_connection = True

    def _proxy(self) -> None:
        hostname = self.headers.get("Host", "").split(":", 1)[0].casefold()
        target = TARGETS.get(hostname)
        parsed = urlsplit(self.path)
        if target is None or (hostname == "lab.localhost" and parsed.path.startswith("/internal/")):
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length) if length else None
        headers = {
            key: value
            for key, value in self.headers.items()
            if key.casefold() not in HOP_BY_HOP and key.casefold() != "host"
        }
        headers["Host"] = hostname
        headers["X-Forwarded-Host"] = hostname
        headers["X-Forwarded-Proto"] = "http"
        upstream_path = parsed.path or "/"
        if parsed.query:
            upstream_path = f"{upstream_path}?{parsed.query}"
        self._upstream_active = True
        connection = http.client.HTTPConnection(*target, timeout=30)
        try:
            connection.request(self.command, upstream_path, body=body, headers=headers)
            response = connection.getresponse()
            payload = response.read()
            status = response.status
            response_headers = response.getheaders()
        finally:
            connection.close()
        # Keep the marker set when any upstream operation fails, including close.
        self._upstream_active = False

        self.send_response(status)
        for key, value in response_headers:
            if key.casefold() not in HOP_BY_HOP and key.casefold() != "content-length":
                self.send_header(key, value)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_GET = _proxy
    do_POST = _proxy
    do_PUT = _proxy
    do_PATCH = _proxy
    do_DELETE = _proxy
    do_OPTIONS = _proxy
    do_HEAD = _proxy


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), GatewayHandler).serve_forever()
