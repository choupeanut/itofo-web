"""Minimal itofoo (愛托付) client, stdlib only."""
import http.cookiejar, json, os, urllib.error, urllib.request

BASE = "https://service.itofoo.com"
HDR = {"version": "10.4", "device": "Android", "screen": "1080x2400",
       "system": "Android/REL-0-35", "app": "com.zeon.GuardianCare/12.21.0"}


def load_env(path=None):
    path = path or os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    env = {}
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip("'\"")
    env.update({k: v for k, v in os.environ.items() if k.startswith("ITOFOO_")})
    return env


class AuthError(Exception):
    pass


class Itofoo:
    def __init__(self, env=None):
        self.env = env or load_env()
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.logged_in = False

    def _cookie(self, name):
        return next((c.value for c in self.jar if c.name == name), "")

    def _open(self, path, body=None):
        h = {"Authorization": "Basic " + self.env["ITOFOO_CLIENT_AUTH"], "Content-Type": "application/json", "Referer": BASE,
             "timezone": "+0800", "accept-language": "zh-TW", "X-CSRFToken": self._cookie("csrftoken")}
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(BASE + "/" + path.lstrip("/"), data=data, headers=h)
        try:
            with self.opener.open(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise AuthError(str(e.code))
            raise

    def login(self):
        self._open("auth/login")  # sets csrftoken cookie
        user, pw = self.env.get("ITOFOO_USERNAME"), self.env.get("ITOFOO_PASSWORD")
        if not user or not pw:
            raise SystemExit("ITOFOO_USERNAME / ITOFOO_PASSWORD missing")
        r = json.loads(self._open("auth/login", {"header": HDR, "request": "LOGIN", "parameters": {
            "username": user, "password": pw, "app": "com.zeon.GuardianCare"}}))
        if r.get("code") != 0:
            raise AuthError("login failed, code %s" % r.get("code"))
        self.logged_in = True

    def query(self, cmd, params=None):
        for attempt in (0, 1):
            if not self.logged_in:
                self.login()
            try:
                r = json.loads(self._open("kidsrun/service", {"header": HDR, "request": cmd, "parameters": params or {}}))
                if r.get("code") != -2:
                    return r
            except AuthError:
                pass
            self.logged_in = False  # re-login once and retry
        raise AuthError("not logged in after retry")

    def babies(self):
        return self.query("QUERYBABY")["babies"]

    def events(self, babyid, start_utc, end_utc):
        return self.query("QUERYBABYEVENT", {"babyid": babyid, "range": {
            "date1": {"utc": int(start_utc)}, "date2": {"utc": int(end_utc)}}})

    def download(self, path):
        for attempt in (0, 1):
            if not self.logged_in:
                self.login()
            try:
                return self._open(path)
            except (AuthError, urllib.error.HTTPError) as e:
                if attempt or (isinstance(e, urllib.error.HTTPError) and e.code != 404):
                    raise
                self.logged_in = False  # unauthenticated media returns 404: re-login once
