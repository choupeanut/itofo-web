"""Static server for site/, only for clients on 192.168.0.0/16 or this machine.
Behind a proxy or a VM (Colima) every client looks local, so that check does nothing there: set a login.

With WEB_USERNAME and WEB_PASSWORD set, everything needs a login. The login cookie is a fixed token derived from
both values: it never expires on the server, is renewed on every visit, and stops working when either value changes.
"""
import functools, hashlib, hmac, io, ipaddress, os, threading, time, urllib.parse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ALLOW = [ipaddress.ip_network(n) for n in ("192.168.0.0/16", "127.0.0.0/8")]
GUESS = threading.Lock()  # one password check at a time, 1 s per wrong one, no matter how many connections
KEEP = 400 * 86400  # longest cookie lifetime browsers accept; every visit starts it again

LOGIN = """<!DOCTYPE html><html lang="zh-TW"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>托育紀錄・登入</title>
<style>:root{--bg:#f7f5f2;--card:#fff;--fg:#2b2b2b;--line:#e6e1da}
@media(prefers-color-scheme:dark){:root{--bg:#161616;--card:#222;--fg:#eee;--line:#444}}
body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);color:var(--fg);
font:16px/1.6 system-ui,-apple-system,"Noto Sans TC","PingFang TC",sans-serif}
form{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:24px;width:min(360px,92vw);box-sizing:border-box}
h1{font-size:1.3rem;margin:0}label{display:block;margin-top:14px;font-size:.9rem}
input{width:100%;box-sizing:border-box;font:inherit;font-size:16px;color:inherit;background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:10px}
button{margin-top:18px;width:100%;font:inherit;border:0;border-radius:8px;padding:11px;background:#c8553d;color:#fff;cursor:pointer}
.err{color:#d9483b;font-size:.9rem;margin-top:10px}</style></head>
<body><form method="post" action="/login"><h1>托育紀錄</h1>
<label>帳號<input name="username" autocomplete="username" autocapitalize="none" required autofocus></label>
<label>密碼<input name="password" type="password" autocomplete="current-password" required></label>
<!--err--><button>登入</button></form></body></html>"""


def allowed(ip):
    return any(ipaddress.ip_address(ip) in n for n in ALLOW)


def token(user, pw):
    """Login cookie value; scrypt so that a leaked cookie does not make a weak password easy to guess."""
    # "itofo" (old spelling) stays here and in the cookie name: changing either logs out every device
    return hashlib.scrypt(pw.encode(), salt=b"itofo-web:" + user.encode(), n=2**14, r=8, p=1, dklen=32).hex()


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, user="", pw="", tok="", **k):
        self.user, self.pw, self.tok = user, pw, tok
        super().__init__(*a, **k)

    def logged_in(self):
        if not self.tok:
            return True
        c = [p.strip().partition("=")[2] for p in (self.headers.get("Cookie") or "").split(";") if p.strip().startswith("itofo=")]
        return any(hmac.compare_digest(v.encode(), self.tok.encode()) for v in c)

    def cookie(self):
        https = self.headers.get("X-Forwarded-Proto") == "https"
        self.send_header("Set-Cookie", f"itofo={self.tok}; Max-Age={KEEP}; Path=/; HttpOnly; SameSite=Lax" + "; Secure" * https)

    def end_headers(self):  # always revalidate, so a page or data update shows on the next load
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def login_page(self, code, err=""):
        body = LOGIN.replace("<!--err-->", f'<div class="err" role="alert">{err}</div>' if err else "").encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        return io.BytesIO(body)

    def send_head(self):  # GET and HEAD both come through here
        if not self.logged_in():
            return self.login_page(200 if self.path.split("?")[0] == "/" else 401)
        return super().send_head()

    def send_response(self, code, message=None):
        super().send_response(code, message)
        if self.tok and code in (200, 304) and self.command == "GET" and self.path.split("?")[0] == "/" and self.logged_in():
            self.cookie()  # a visit renews the 400 days

    def do_POST(self):
        if self.path != "/login" or not self.tok:
            return self.send_error(404)
        n = min(int(self.headers.get("Content-Length") or 0), 4096)
        f = urllib.parse.parse_qs(self.rfile.read(n).decode("utf-8", "replace"))
        u, p = (f.get(k, [""])[0].encode() for k in ("username", "password"))
        with GUESS:
            ok = hmac.compare_digest(u, self.user.encode()) & hmac.compare_digest(p, self.pw.encode())
            if not ok:
                time.sleep(1)
        if ok:
            self.send_response(303)
            self.cookie()
            self.send_header("Location", "/")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        self.wfile.write(self.login_page(401, "帳號或密碼不正確").read())


class Server(ThreadingHTTPServer):
    def verify_request(self, request, client_address):  # False = connection closed unanswered
        return allowed(client_address[0])


def make_handler(directory, user="", pw=""):
    if bool(user) != bool(pw):
        raise SystemExit("set both WEB_USERNAME and WEB_PASSWORD, or neither")
    return functools.partial(Handler, directory=directory, user=user, pw=pw, tok=token(user, pw) if pw else "")


if __name__ == "__main__":
    assert allowed("192.168.0.10") and allowed("127.0.0.1") and not allowed("10.0.0.5") and not allowed("172.17.0.1")
    port = int(os.environ.get("WEB_PORT", "8091"))
    handler = make_handler("site", os.environ.get("WEB_USERNAME", ""), os.environ.get("WEB_PASSWORD", ""))
    print(f"serving site/ on 0.0.0.0:{port} for 192.168.0.0/16 + localhost, login {'on' if handler.keywords['tok'] else 'OFF'}", flush=True)
    Server(("0.0.0.0", port), handler).serve_forever()
