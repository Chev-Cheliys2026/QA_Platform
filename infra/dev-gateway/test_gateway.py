import io
import select
import socket
import struct
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import Mock, patch

from gateway import GatewayHandler


class GatewayTests(unittest.TestCase):
    def handler(self):
        handler = GatewayHandler.__new__(GatewayHandler)
        handler.headers = {"Host": "app.localhost"}
        handler.command = "GET"
        handler.path = "/"
        handler.close_connection = False
        handler.send_response = Mock()
        handler.send_header = Mock()
        handler.end_headers = Mock()
        handler.wfile = io.BytesIO()
        return handler

    def upstream(self, factory, status=200):
        response = factory.return_value.getresponse.return_value
        response.status = status
        response.getheaders.return_value = []
        response.read.return_value = b"result"
        return response

    def test_cancelled_client_does_not_report_server_error(self):
        # NFR-007: cancel after the gateway has received the upstream response.
        ready = threading.Event()
        disconnects = []
        errors = []

        class Handler(GatewayHandler):
            def end_headers(self):
                ready.set()
                if not select.select([self.connection], [], [], 3)[0]:
                    raise TimeoutError("client did not disconnect")
                try:
                    super().end_headers()
                except (BrokenPipeError, ConnectionResetError) as error:
                    disconnects.append(type(error))
                    raise

            def log_request(self, code="-", size="-"):
                pass

        class Server(ThreadingHTTPServer):
            daemon_threads = False

            def handle_error(self, request, client_address):
                errors.append(type(sys.exc_info()[1]))

        with patch("gateway.http.client.HTTPConnection") as upstream:
            self.upstream(upstream)
            with Server(("127.0.0.1", 0), Handler) as server:
                thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
                thread.start()
                try:
                    with socket.create_connection(server.server_address, timeout=3) as client:
                        client.sendall(b"GET / HTTP/1.1\r\nHost: app.localhost\r\n\r\n")
                        self.assertTrue(ready.wait(3))
                        client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                finally:
                    server.shutdown()
                    thread.join()
            upstream.return_value.close.assert_called_once()
        self.assertEqual(len(disconnects), 1)
        self.assertEqual(errors, [])

    @patch("gateway.http.client.HTTPConnection")
    def test_client_broken_pipe_closes_the_request(self, upstream):
        self.upstream(upstream)
        handler = self.handler()
        handler.wfile = Mock()
        handler.wfile.write.side_effect = BrokenPipeError
        handler._proxy()
        self.assertTrue(handler.close_connection)
        upstream.return_value.close.assert_called_once()

    @patch("gateway.http.client.HTTPConnection")
    def test_upstream_transport_errors_propagate(self, upstream):
        response = self.upstream(upstream)
        for error in (TimeoutError, BrokenPipeError, ConnectionResetError):
            with self.subTest(error=error):
                response.read.side_effect = error
                handler = self.handler()
                with self.assertRaises(error):
                    handler._proxy()
                handler.send_response.assert_not_called()
        self.assertEqual(upstream.return_value.close.call_count, 3)

    @patch("gateway.http.client.HTTPConnection")
    def test_http_error_response_is_forwarded(self, upstream):
        self.upstream(upstream, status=503)
        handler = self.handler()
        handler._proxy()
        handler.send_response.assert_called_once_with(503)
        self.assertEqual(handler.wfile.getvalue(), b"result")
        upstream.return_value.close.assert_called_once()

    @patch("gateway.http.client.HTTPConnection")
    def test_other_client_write_errors_propagate(self, upstream):
        self.upstream(upstream)
        handler = self.handler()
        handler.end_headers.side_effect = OSError("unexpected response write failure")
        with self.assertRaisesRegex(OSError, "unexpected response write failure"):
            handler._proxy()
        upstream.return_value.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
