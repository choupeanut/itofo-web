"""Sync itofoo events -> data/itofoo.db, media -> site/data/media, site/data/events.json."""
import datetime, html, json, os, re, sqlite3, time
from itofoo import Itofoo

ROOT = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(ROOT, "data", "itofoo.db")
SITE = os.path.join(ROOT, "site")
MEDIA_RE = re.compile(r"""(?:loadimg|itpdocimage|dldocument)/[^"'\s<>\\]+""")  # dldocument = announcement attachments (need login)
DAY = 86400
LABELS = {0: "入園", 1: "離園", 4: "喝奶", 5: "喝水", 6: "副食品", 7: "早餐", 8: "午餐", 9: "晚餐", 10: "大便",
          11: "尿布", 12: "活動", 13: "情緒", 14: "睡覺", 15: "起床", 16: "洗澡", 17: "刷牙", 18: "剪指甲",
          19: "用藥", 20: "清鼻涕", 21: "意外", 23: "清潔", 24: "需求", 25: "食慾", 26: "新發現", 27: "備註",
          28: "照片", 29: "體溫", 30: "請假", 31: "母乳", 32: "公告", 33: "加餐", 34: "影片", 35: "托藥單",
          36: "接送授權", 37: "一般授權", 38: "健康", 39: "大便", 40: "家長聯絡簿簽名", 41: "托藥單",
          42: "請假", 43: "問卷", 44: "個人發展", 45: "接送提醒", 46: "點心", 47: "換衣服", 48: "報告",
          49: "交通車", 50: "如廁訓練", 51: "洗手", 52: "收費", 53: "洗臉", 54: "提醒", 55: "清潔屁股",
          56: "加入", 57: "點名", 58: "課程", 59: "學習區", 256: "自訂", 512: "其他"}


def media_paths(event):
    """Unique itofoo media paths found anywhere in an event's `event` object, in order."""
    found = MEDIA_RE.findall(json.dumps(event, ensure_ascii=False))
    return list(dict.fromkeys(p.rstrip(".,;:)") for p in found))


def _plain(s):
    s = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>", "\n", s)
    s = html.unescape(re.sub(r"<[^>]+>", "", s)).replace("\xa0", " ")
    lines = [l.strip() for l in s.splitlines()]
    return re.sub(r"\n{2,}", "\n", "\n".join(lines)).strip()


def _strs(v):
    if isinstance(v, list):
        return [x for i in v for x in _strs(i)]
    return [str(v)] if isinstance(v, (str, int, float)) and not isinstance(v, bool) and str(v).strip() else []


def extract_text(ev):
    parts = []
    for k in ("content", "detail", "note", "activities"):  # plain fields first
        v = ev.get(k)
        if k == "activities":
            v = [a.get("detail", "") for a in v if isinstance(a, dict)] if isinstance(v, list) else None
        parts += [_plain(s) for s in _strs(v)]
    if not any(parts):  # fall back to HTML only when no plain text
        parts += [_plain(s) for k in ("richnote", "richcontent") for s in _strs(ev.get(k))]
    return "\n".join(dict.fromkeys(p for p in parts if p))


def _hm(utc, off):
    return datetime.datetime.fromtimestamp(utc + off, datetime.timezone.utc).strftime("%H:%M")


def _list(v):
    return "、".join(_strs(v))


def _items(ev):
    """需求: "尿布(diaper)" + amount 1 -> "尿布 ×1"."""
    amt = ev.get("amount") if isinstance(ev.get("amount"), list) else []
    names = [re.sub(r"\s*\([\x20-\x7e]*\)\s*$", "", s) for s in _strs(ev.get("content"))]
    return "、".join("%s ×%s" % (n, amt[i]) if i < len(amt) and amt[i] else n for i, n in enumerate(names))


def leave_range(ev):
    """(start, end) utc of a leave record: type 42 has time1/time2, type 30 a two-item time list."""
    t = [ev.get("time1"), ev.get("time2")] if ev.get("time1") else ev.get("time")
    u = [x["utc"] for x in t if isinstance(x, dict) and x.get("utc")] if isinstance(t, list) else []
    return (u[0], max(u)) if u else None


def normalize(e):
    """Raw API event -> events.json entry (without media)."""
    ev, t, tm = e.get("event") or {}, e.get("type"), e.get("time") or {}
    off = 8 * 3600  # API's y/m/d/h fields are UTC; show Taipei time. ponytail: fixed +08:00, use zoneinfo if a non-TW child appears
    d = {}
    if t == 4:
        d = {"品項": _list(ev.get("content")), "奶量": "%s ml" % ev["vol"] if ev.get("vol") else ""}
    elif t == 5 and ev.get("vol"):
        d = {"水量": "%s ml" % ev["vol"]}
    elif t == 14:
        t1, t2 = (ev.get("time1") or {}).get("utc"), (ev.get("time2") or {}).get("utc")
        d = {"開始": _hm(t1, off) if t1 else "", "結束": _hm(t2, off) if t2 else "",
             "時長": "%d 分鐘" % ((t2 - t1) // 60) if t1 and t2 else "", "狀態": _list(ev.get("state"))}
    elif t == 29 and ev.get("temp"):
        d = {"體溫": "%s °C" % ev["temp"]}
    elif t in (10, 39):
        d = {"狀態": _list(ev.get("state")), "顏色": _list(ev.get("color")), "份量": _list(ev.get("amount"))}
    elif t == 11:
        d = {"狀況": _list(ev.get("detail"))}
    elif t == 13:
        d = {"情緒": _list(ev.get("emtion"))}
    elif t == 24:
        d = {"項目": _items(ev)}
        ev = {k: v for k, v in ev.items() if k != "content"}  # items are in details; text keeps only a note
    days = None
    if t in (30, 42):  # leave: every local date it covers
        a, b = leave_range(ev) or (tm["utc"], tm["utc"])
        f = lambda u: datetime.datetime.fromtimestamp(u + off, datetime.timezone.utc)
        d0, d1 = f(a).date(), f(max(a, b - 1)).date()
        days = [(d0 + datetime.timedelta(n)).isoformat() for n in range((d1 - d0).days + 1)]
        d = {"假別": {"sick": "病假"}.get(ev.get("reasonindex"), ""),
             "期間": "%s – %s" % (f(a).strftime("%m/%d %H:%M"), f(b).strftime("%m/%d %H:%M"))}
    text = extract_text(ev)
    if text in d.values():  # already shown in details
        text = ""
    out = {"id": e["eventid"], "babyid": (e.get("baby") or {}).get("babyid"), "type": t,
           "label": LABELS.get(t, "其他(%s)" % t),
           "time": datetime.datetime.fromtimestamp(tm["utc"] + off, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"),
           "utc": tm.get("utc"), "author": e.get("username") or "", "isteacher": bool(e.get("isteacher")),
           "text": text, "details": {k: v for k, v in d.items() if v}}
    return dict(out, days=days) if days else out


def open_db():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    db = sqlite3.connect(DB)
    db.executescript("""
CREATE TABLE IF NOT EXISTS events (
  eventid INTEGER PRIMARY KEY, babyid INTEGER, type INTEGER,
  utc INTEGER, modify_utc INTEGER, raw TEXT);
CREATE TABLE IF NOT EXISTS media (
  path TEXT PRIMARY KEY, eventid INTEGER, babyid INTEGER, utc INTEGER,
  local TEXT, immich_id TEXT);""")
    return db


def born_utc(b):
    r = b["born"]
    return int(datetime.datetime(r["y"], r["m"], r["d"], tzinfo=datetime.timezone.utc).timestamp())


def save_file(api, path, rel):
    dest = os.path.join(SITE, rel)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    data = api.download(path)
    tmp = dest + ".part"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, dest)


def sync():
    t0 = time.time()
    api, db = Itofoo(), open_db()
    stats = dict(new=0, upd=0, deleted=0, media=0, errors=0)
    babies = api.babies()
    now = int(time.time())
    for b in babies:
        bid = int(b["babyid"])
        first = not db.execute("SELECT 1 FROM events WHERE babyid=? LIMIT 1", (bid,)).fetchone()
        start = born_utc(b) - DAY if first else now - 14 * DAY
        while start < now:
            end = min(start + 30 * DAY, now) if first else now
            try:
                r = api.events(bid, start, end)
            except Exception as ex:
                stats["errors"] += 1
                print("events error:", type(ex).__name__, ex)
                break
            for e in r.get("events", []):
                eid = e["eventid"]
                old = db.execute("SELECT modify_utc FROM events WHERE eventid=?", (eid,)).fetchone()
                mod = (e.get("modifytime") or {}).get("utc")
                if old is None:
                    stats["new"] += 1
                elif old[0] != mod:
                    stats["upd"] += 1
                db.execute("INSERT OR REPLACE INTO events VALUES (?,?,?,?,?,?)",
                           (eid, bid, e["type"], e["time"]["utc"], mod, json.dumps(e, ensure_ascii=False)))
                for p in media_paths(e.get("event") or {}):
                    db.execute("INSERT OR IGNORE INTO media (path,eventid,babyid,utc) VALUES (?,?,?,?)",
                               (p, eid, bid, e["time"]["utc"]))
            for eid in r.get("deleted") or []:
                stats["deleted"] += db.execute("DELETE FROM events WHERE eventid=?", (eid,)).rowcount
                db.execute("DELETE FROM media WHERE eventid=?", (eid,))
            db.commit()
            start = end
            if not first:
                break
    # media rows for every stored event, so a widened MEDIA_RE also picks up older events
    for eid, bid, utc, raw in db.execute("SELECT eventid,babyid,utc,raw FROM events").fetchall():
        for p in media_paths(json.loads(raw).get("event") or {}):
            db.execute("INSERT OR IGNORE INTO media (path,eventid,babyid,utc) VALUES (?,?,?,?)", (p, eid, bid, utc))
    db.commit()
    # media downloads (one failure must not abort)
    for path, bid in db.execute("SELECT path,babyid FROM media WHERE local IS NULL").fetchall():
        rel = "data/media/%s/%s" % (bid, os.path.basename(path))
        try:
            save_file(api, path, rel)
            db.execute("UPDATE media SET local=? WHERE path=?", (rel, path))
            db.commit()
            stats["media"] += 1
        except Exception as ex:
            stats["errors"] += 1
            print("media error:", path, type(ex).__name__, ex)
    # events.json
    out_babies = []
    for b in babies:
        photo = None
        if b.get("photo"):
            rel = "data/media/%s/%s" % (b["babyid"], os.path.basename(b["photo"]))
            try:
                if not os.path.exists(os.path.join(SITE, rel)):
                    save_file(api, b["photo"], rel)
                photo = rel
            except Exception as ex:
                stats["errors"] += 1
                print("baby photo error:", type(ex).__name__, ex)
        r = b["born"]
        out_babies.append({"babyid": int(b["babyid"]), "name": b.get("name"),
                           "born": "%04d-%02d-%02d" % (r["y"], r["m"], r["d"]),
                           "school": b.get("communityname") or "", "class": b.get("departmentname") or "",
                           "photo": photo})
    local = {}
    for p, eid, rel in db.execute("SELECT path,eventid,local FROM media WHERE local IS NOT NULL ORDER BY path"):
        local.setdefault(eid, {})[p] = rel
    events = []
    for eid, raw in db.execute("SELECT eventid,raw FROM events ORDER BY utc DESC, eventid DESC"):
        e = json.loads(raw)
        n = normalize(e)
        n["media"] = [local[eid][p] for p in media_paths(e.get("event") or {}) if p in local.get(eid, {})]
        events.append(n)
    dest = os.path.join(SITE, "data", "events.json")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"generated": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                   "babies": out_babies, "events": events}, f, ensure_ascii=False)
    os.replace(tmp, dest)
    print("events new=%(new)d updated=%(upd)d deleted=%(deleted)d, media downloaded=%(media)d, errors=%(errors)d" % stats,
          "(%.1fs)" % (time.time() - t0))


if __name__ == "__main__":
    sync()
