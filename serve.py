"""Static server for site/, only for clients on 192.168.0.0/16 or this machine."""
import functools, ipaddress, os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ALLOW = [ipaddress.ip_network(n) for n in ("192.168.0.0/16", "127.0.0.0/8")]


def allowed(ip):
    return any(ipaddress.ip_address(ip) in n for n in ALLOW)


class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):  # always revalidate, so a page or data update shows on the next load
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()


class Server(ThreadingHTTPServer):
    def verify_request(self, request, client_address):  # False = connection closed unanswered
        return allowed(client_address[0])


if __name__ == "__main__":
    assert allowed("192.168.0.10") and allowed("127.0.0.1") and not allowed("10.0.0.5") and not allowed("172.17.0.1")
    port = int(os.environ.get("WEB_PORT", "8091"))
    handler = functools.partial(Handler, directory="site")
    print(f"serving site/ on 0.0.0.0:{port} for 192.168.0.0/16 + localhost", flush=True)
    Server(("0.0.0.0", port), handler).serve_forever()
