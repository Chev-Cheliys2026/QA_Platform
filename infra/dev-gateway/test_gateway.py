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
        handler.rfile = io.BytesIO(b"GET / HTTP/1.1\r\nHost: app.localhost\r\n\r\n")
        handler.close_connection = False
        handler.log_error = Mock()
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

    def test_tc_nfr_004_cancelled_client_does_not_report_server_error(self):
        """TC-NFR-004 [NFR-007]: A real downstream TCP reset produces no server error."""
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
    def test_tc_nfr_005_client_broken_pipe_closes_the_request(self, upstream):
        """TC-NFR-005 [NFR-007]: A downstream broken pipe closes the request."""
        self.upstream(upstream)
        handler = self.handler()
        handler.wfile = Mock()
        handler.wfile.write.side_effect = BrokenPipeError
        handler.handle_one_request()
        self.assertTrue(handler.close_connection)
        upstream.return_value.close.assert_called_once()

    @patch("gateway.http.client.HTTPConnection")
    def test_tc_nfr_006_upstream_transport_errors_propagate(self, upstream):
        """TC-NFR-006 [NFR-007]: Upstream transport errors remain visible."""
        response = self.upstream(upstream)
        for error in (BrokenPipeError, ConnectionResetError):
            with self.subTest(error=error):
                response.read.side_effect = error
                handler = self.handler()
                with self.assertRaises(error):
                    handler.handle_one_request()
                handler.send_response.assert_not_called()
        timeout = TimeoutError("upstream read timed out")
        response.read.side_effect = timeout
        handler = self.handler()
        handler.handle_one_request()
        handler.log_error.assert_called_once_with("Request timed out: %r", timeout)
        handler.send_response.assert_not_called()
        self.assertTrue(handler.close_connection)
        self.assertEqual(upstream.return_value.close.call_count, 3)

    @patch("gateway.http.client.HTTPConnection")
    def test_tc_nfr_007_http_error_response_is_forwarded(self, upstream):
        """TC-NFR-007 [NFR-007]: A valid upstream HTTP error response still reaches the client."""
        self.upstream(upstream, status=503)
        handler = self.handler()
        handler.handle_one_request()
        handler.send_response.assert_called_once_with(503)
        self.assertEqual(handler.wfile.getvalue(), b"result")
        upstream.return_value.close.assert_called_once()

    @patch("gateway.http.client.HTTPConnection")
    def test_tc_nfr_008_other_client_write_errors_propagate(self, upstream):
        """TC-NFR-008 [NFR-007]: Unexpected downstream write failures remain visible."""
        self.upstream(upstream)
        handler = self.handler()
        handler.end_headers.side_effect = OSError("unexpected response write failure")
        with self.assertRaisesRegex(OSError, "unexpected response write failure"):
            handler.handle_one_request()
        upstream.return_value.close.assert_called_once()

    @patch("gateway.http.client.HTTPConnection")
    def test_tc_nfr_009_client_resets_between_keep_alive_requests(self, upstream):
        """TC-NFR-009 [NFR-007]: a client reset while waiting for a request is quiet."""
        self.upstream(upstream)
        handler = self.handler()
        handler.handle_one_request()
        self.assertFalse(handler.close_connection)
        handler.send_response.assert_called_once_with(200)

        handler.rfile = Mock()
        handler.rfile.readline.side_effect = ConnectionResetError
        handler.handle_one_request()
        self.assertTrue(handler.close_connection)
        upstream.assert_called_once()


if __name__ == "__main__":
    unittest.main()
