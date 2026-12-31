"""Login check for serve.py: nothing under site/ is readable without the cookie."""
import http.client, os, tempfile, threading, urllib.parse
from serve import Handler, Server, make_handler

Handler.log_message = lambda *a: None

root = tempfile.mkdtemp()
os.mkdir(os.path.join(root, "data"))
for p, s in (("index.html", "PAGE"), ("data/events.json", "SECRET")):
    open(os.path.join(root, p), "w").write(s)


def start(*cred):
    srv = Server(("127.0.0.1", 0), make_handler(root, *cred))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


def req(port, method, path, cookie=None, form=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    h = {"Cookie": cookie} if cookie else {}
    c.request(method, path, urllib.parse.urlencode(form) if form else None, h)
    r = c.getresponse()
    return r.status, r.read().decode(), r.getheader("Set-Cookie") or ""


port = start("me", "pä ss$1")
for path in ("/", "/index.html", "/data/events.json", "/data/", "//data/events.json", "/x/../data/events.json"):
    for cookie in (None, "itofoo=", "itofoo=" + "0" * 64):
        s, body, ck = req(port, "GET", path, cookie)
        assert "SECRET" not in body and "PAGE" not in body and "events.json" not in body and not ck, (path, cookie, s)
        assert s == (200 if path == "/" else 401), (path, s)
assert req(port, "HEAD", "/data/events.json")[0] == 401
s, body, ck = req(port, "POST", "/login", form={"username": "me", "password": "wrong"})
assert s == 401 and "不正確" in body and not ck
s, _, ck = req(port, "POST", "/login", form={"username": "me", "password": "pä ss$1"})
assert s == 303 and "Max-Age=34560000" in ck and "HttpOnly" in ck, ck
mine = "other=1; " + ck.split(";")[0]
assert req(port, "GET", "/data/events.json", mine)[1] == "SECRET"
s, body, renewed = req(port, "GET", "/", mine)
assert body == "PAGE" and renewed == ck  # each visit renews the cookie
assert req(start("me", "changed"), "GET", "/data/events.json", mine)[0] == 401  # a new password logs everyone out
assert req(start(), "GET", "/data/events.json")[1] == "SECRET"  # no credentials set: open, as before
print("ok")
