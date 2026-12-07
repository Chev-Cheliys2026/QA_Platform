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
        connection = http.client.HTTPConnection(*target, timeout=30)
        try:
            connection.request(self.command, upstream_path, body=body, headers=headers)
            response = connection.getresponse()
            payload = response.read()
            self.send_response(response.status)
            for key, value in response.getheaders():
                if key.casefold() not in HOP_BY_HOP and key.casefold() != "content-length":
                    self.send_header(key, value)
            self.send_header("Content-Length", str(len(payload)))
            try:
                self.end_headers()
                self.wfile.write(payload)
            except (BrokenPipeError, ConnectionResetError):
                # The browser cancelled after the upstream response was ready.
                self.close_connection = True
        finally:
            connection.close()

    do_GET = _proxy
    do_POST = _proxy
    do_PUT = _proxy
    do_PATCH = _proxy
    do_DELETE = _proxy
    do_OPTIONS = _proxy
    do_HEAD = _proxy


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), GatewayHandler).serve_forever()
