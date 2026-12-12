"""Live mode: log in with your own itofoo account and view the last 7 days. Nothing is written to disk.

    python3 live.py        # opens a small control window and http://127.0.0.1:8092 (LIVE_NO_GUI=1: console only)

- Listens on 127.0.0.1 only. The password is used once to log in and then dropped.
- Session, events and photos live in this process's memory only. Closing the page (or 30 min idle,
  or stopping this program) throws them away. Photos are sent with Cache-Control: no-store.
- One events query per login (cached 10 min) and each photo fetched at most once, to keep load on itofoo low.
"""
import html, json, mimetypes, os, secrets, sys, threading, time, urllib.parse, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from itofoo import Itofoo, load_env
from sync import media_paths, normalize

HERE = os.path.dirname(os.path.abspath(__file__))
# packaged exe (PyInstaller): bundled files unpack to sys._MEIPASS; an optional .env sits next to the exe
RES = getattr(sys, "_MEIPASS", HERE)
ENV = os.path.join(os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else HERE, ".env")
DAYS, IDLE, TTL = 7, 30 * 60, 10 * 60
SESS, LOCK = {}, threading.Lock()  # token -> {"api", "seen", "data", "data_t", "media"}

DISCLAIMER = """<ul class="disc">
<li>僅讀取最近一週資料，避免對愛托付 Itofoo 造成伺服器壓力。</li>
<li>完全不留存任何資料，也不記憶帳號密碼；關閉網頁即清除。</li>
<li>非官方工具，與愛托付無關。只在你自己的電腦上執行（127.0.0.1）。</li></ul>"""

LOGIN = """<!DOCTYPE html><html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>托育紀錄・即時模式</title>
<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#f7f5f2;color:#2b2b2b;
font:16px/1.6 system-ui,"Noto Sans TC","PingFang TC",sans-serif}
form{background:#fff;border:1px solid #e6e1da;border-radius:14px;padding:24px;width:min(380px,92vw)}
h1{font-size:1.3rem;margin:0 0 4px}label{display:block;margin-top:12px;font-size:.9rem}
input{width:100%;box-sizing:border-box;font:inherit;border:1px solid #e6e1da;border-radius:8px;padding:8px 10px}
button{margin-top:16px;width:100%;font:inherit;border:0;border-radius:8px;padding:10px;background:#e07a5f;color:#fff;cursor:pointer}
.disc{font-size:.82rem;color:#666;padding-left:18px;margin:14px 0 0}.err{color:#b3261e;font-size:.9rem;margin-top:10px}</style>
</head><body><form method="post" action="login"><h1>托育紀錄・即時模式</h1>
<div style="color:#777;font-size:.9rem">用你的愛托付帳號登入，即時讀取最近 7 天的紀錄。</div>
<label>愛托付帳號<input name="u" autocomplete="username" required autofocus></label>
<label>密碼<input name="p" type="password" autocomplete="current-password" required></label>
{auth}{err}<button>登入</button>{disc}</form></body></html>"""

AUTH_FIELD = """<label>App client 驗證字串（ITOFOO_CLIENT_AUTH，見 README）
<input name="a" autocomplete="off" required></label>"""

# injected into site/index.html: live banner, logout, and log out when the page is closed
BANNER = """<div id="live" style="background:#e07a5f;color:#fff;font-size:.85rem;padding:6px 16px;display:flex;gap:12px;
align-items:center;flex-wrap:wrap">即時模式・最近 7 天・資料只在記憶體，關閉或重新整理網頁即登出並清除
<button onclick="out()" style="margin-left:auto;border:1px solid #fff;background:none;color:#fff;border-radius:6px;padding:2px 10px">登出</button></div>
<script>function out(){fetch('logout',{method:'POST'}).finally(()=>location.href='./')}
addEventListener('pagehide',()=>navigator.sendBeacon('logout'))</script>"""


def client_auth():
    """.env / environment first; else the copy the release build bundles (client_auth.txt, from a CI secret)."""
    v = load_env(ENV).get("ITOFOO_CLIENT_AUTH") or os.environ.get("ITOFOO_CLIENT_AUTH", "")
    f = os.path.join(RES, "client_auth.txt")
    if not v and os.path.exists(f):
        v = open(f, encoding="utf-8").read().strip()
    return v


def build(api):
    """Last DAYS days for every baby, in events.json format; media point at m/<itofoo path>."""
    now, babies, events, seen = int(time.time()), [], [], set()
    for b in api.babies():
        bid, r = int(b["babyid"]), b["born"]
        photo = b.get("photo")
        if photo:
            seen.add(photo)
        babies.append({"babyid": bid, "name": b.get("name"), "born": "%04d-%02d-%02d" % (r["y"], r["m"], r["d"]),
                       "school": b.get("communityname") or "", "class": b.get("departmentname") or "",
                       "photo": "m/" + photo if photo else None})
        for e in api.events(bid, now - DAYS * 86400, now).get("events", []):
            n, paths = normalize(e), media_paths(e.get("event") or {})
            seen.update(paths)
            n["media"] = ["m/" + p for p in paths]
            events.append(n)
    events.sort(key=lambda n: (-n["utc"], -n["id"]))
    data = {"generated": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "window": "近 %d 天" % DAYS, "babies": babies, "events": events}
    return json.dumps(data, ensure_ascii=False).encode(), seen


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # no request log: URLs carry no secrets, but keep the terminal quiet
        pass

    def send(self, code, body=b"", ctype="text/html; charset=utf-8", extra=()):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in extra:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def session(self):
        c = self.headers.get("Cookie") or ""
        tok = next((p.split("=", 1)[1] for p in c.split("; ") if p.startswith("live=")), "")
        with LOCK:
            s = SESS.get(tok)
            if s and time.time() - s["t"] < IDLE:
                s["t"] = time.time()
                return tok, s
            SESS.pop(tok, None)
        return tok, None

    def login_page(self, err=""):
        page = LOGIN.replace("{auth}", "" if client_auth() else AUTH_FIELD).replace("{disc}", DISCLAIMER)
        self.send(200, page.replace("{err}", f'<div class="err">{html.escape(err)}</div>' if err else "").encode())

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        tok, s = self.session()
        if not s:
            return self.login_page() if path == "/" else self.send(401, b"login required", "text/plain")
        if path == "/":
            page = open(os.path.join(RES, "site", "index.html"), encoding="utf-8").read()
            return self.send(200, page.replace("<body>", "<body>" + BANNER, 1).encode())
        try:
            if path == "/data/events.json":
                with s["lock"]:
                    if not s["data"] or time.time() - s["data_t"] > TTL:
                        s["data"], s["seen"] = build(s["api"])
                        s["data_t"] = time.time()
                return self.send(200, s["data"], "application/json")
            if path.startswith("/m/"):
                p = urllib.parse.unquote(path[3:])
                if p not in s["seen"]:  # only proxy media that this session's events reference
                    return self.send(404, b"", "text/plain")
                with s["lock"]:
                    if p not in s["media"]:
                        s["media"][p] = s["api"].download(p)
                ctype = mimetypes.guess_type(p)[0] or "application/octet-stream"
                return self.send(200, s["media"][p], ctype)
        except (Exception, SystemExit) as e:  # SystemExit: itofoo session expired and the password is gone
            with LOCK:
                SESS.pop(tok, None)
            return self.send(401, f"session ended ({type(e).__name__}), log in again".encode(), "text/plain")
        self.send(404, b"", "text/plain")

    def do_POST(self):
        path = urllib.parse.urlsplit(self.path).path
        if path == "/logout":
            tok, _ = self.session()
            with LOCK:
                SESS.pop(tok, None)
            return self.send(204, extra=[("Set-Cookie", "live=; Max-Age=0; Path=/; HttpOnly; SameSite=Strict")])
        if path != "/login":
            return self.send(404, b"", "text/plain")
        n = min(int(self.headers.get("Content-Length") or 0), 4096)
        f = {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(n).decode()).items()}
        auth = client_auth() or f.get("a", "").strip()
        api = Itofoo(env={"ITOFOO_USERNAME": f.get("u", ""), "ITOFOO_PASSWORD": f.get("p", ""), "ITOFOO_CLIENT_AUTH": auth})
        try:
            api.login()
        except (Exception, SystemExit) as e:
            return self.login_page("登入失敗：" + type(e).__name__)
        finally:
            f.clear()
        api.env = {"ITOFOO_CLIENT_AUTH": auth}  # drop username and password: nothing is remembered
        tok = secrets.token_urlsafe(32)
        with LOCK:
            SESS[tok] = {"api": api, "t": time.time(), "lock": threading.Lock(), "data": None, "data_t": 0,
                         "seen": set(), "media": {}}
        self.send(303, extra=[("Location", "./"),
                              ("Set-Cookie", f"live={tok}; Path=/; HttpOnly; SameSite=Strict")])


def reaper():
    while True:
        time.sleep(60)
        with LOCK:
            for t in [t for t, s in SESS.items() if time.time() - s["t"] > IDLE]:
                del SESS[t]


def gui(url, srv):
    """Small control window instead of a console. Closing it stops the server and drops everything."""
    import tkinter as tk
    root = tk.Tk()
    root.title("托育紀錄・即時模式")
    root.geometry("420x300")
    root.resizable(False, False)
    root.configure(bg="#f7f5f2")
    font = ("Microsoft JhengHei UI", 10) if sys.platform == "win32" else ("Noto Sans CJK TC", 10)
    big = (font[0], 14, "bold")
    tk.Frame(root, bg="#e07a5f", height=6).pack(fill="x")
    tk.Label(root, text="托育紀錄・即時模式", font=big, bg="#f7f5f2", fg="#2b2b2b").pack(pady=(16, 2))
    status = tk.Label(root, font=font, bg="#f7f5f2", fg="#777")
    status.pack()
    link = tk.Label(root, text=url, font=(font[0], 10, "underline"), bg="#f7f5f2", fg="#e07a5f", cursor="hand2")
    link.pack(pady=(2, 10))
    link.bind("<Button-1>", lambda e: webbrowser.open(url))
    row = tk.Frame(root, bg="#f7f5f2")
    row.pack()
    btn = dict(font=font, relief="flat", padx=14, pady=6, cursor="hand2", bd=0)
    tk.Button(row, text="開啟網頁", bg="#e07a5f", fg="#fff", activebackground="#c96a51", activeforeground="#fff",
              command=lambda: webbrowser.open(url), **btn).pack(side="left", padx=6)

    def logout():
        with LOCK:
            SESS.clear()
        refresh()
    tk.Button(row, text="登出並清除", bg="#e6e1da", fg="#2b2b2b", activebackground="#d6d0c8",
              command=logout, **btn).pack(side="left", padx=6)
    tk.Label(root, font=(font[0], 9), bg="#f7f5f2", fg="#888", justify="left", wraplength=370,
             text="・僅讀取最近一週資料，避免對愛托付 Itofoo 造成伺服器壓力。\n"
                  "・完全不留存任何資料，也不記憶帳號密碼；關閉網頁即清除。\n"
                  "・關閉這個視窗即結束程式，記憶體中的資料隨之清除。\n"
                  "・非官方工具，與愛托付無關。").pack(padx=20, pady=(16, 0), anchor="w")

    def refresh():
        with LOCK:
            n = len(SESS)
        status.config(text="● 已登入（資料只在記憶體）" if n else "○ 尚未登入，請在網頁登入",
                      fg="#2e7d32" if n else "#777")
    def tick():
        refresh()
        root.after(2000, tick)
    root.protocol("WM_DELETE_WINDOW", lambda: (srv.shutdown(), root.destroy()))
    tick()
    root.mainloop()


if __name__ == "__main__":
    if sys.stderr is None:  # windowed exe has no console; http.server still writes errors to stderr
        sys.stderr = sys.stdout = open(os.devnull, "w")
    port = int(os.environ.get("LIVE_PORT", "8092"))
    url = f"http://127.0.0.1:{port}"
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError:  # already running (e.g. double-clicked twice): just open the page
        webbrowser.open(url)
        sys.exit(0)
    threading.Thread(target=reaper, daemon=True).start()
    if os.environ.get("LIVE_NO_BROWSER") != "1":
        webbrowser.open(url)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        if os.environ.get("LIVE_NO_GUI") == "1":
            raise RuntimeError("console mode")
        gui(url, srv)
    except Exception:  # no tkinter / no display: plain console mode
        print(f"即時模式：{url}  （按 Ctrl+C 結束，記憶體中的資料隨之清除）")
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            pass
