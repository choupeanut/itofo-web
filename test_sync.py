from sync import media_paths, normalize

def ev(t, event, **kw):
    e = {"eventid": 1, "type": t, "username": "T", "isteacher": True, "baby": {"babyid": 9},
         "time": {"y": 2026, "m": 1, "d": 2, "h": 0, "mm": 30, "s": 0, "utc": 1767313800}, "event": event}
    return normalize({**e, **kw})

n = ev(4, {"content": "配方奶", "vol": 90})
assert n["label"] == "喝奶" and n["details"] == {"品項": "配方奶", "奶量": "90 ml"}, n
assert n["time"] == "2026-01-02T08:30:00" and n["author"] == "T"
n = ev(14, {"time1": {"utc": 1767313800}, "time2": {"utc": 1767318300}, "state": "安穩"})
assert n["details"] == {"開始": "08:30", "結束": "09:45", "時長": "75 分鐘", "狀態": "安穩"}, n
assert ev(29, {"temp": 36.6})["details"] == {"體溫": "36.6 °C"}
n = ev(11, {"detail": "正常"}); assert n["details"] == {"狀況": "正常"} and n["text"] == ""
assert ev(13, {"emtion": ["穩定"]})["details"] == {"情緒": "穩定"}
assert ev(999, {})["details"] == {}
n = ev(48, {"richnote": '<p style="x">哈&amp;囉<br>第二行</p><p></p><p>三</p>'})
assert n["text"] == "哈&囉\n第二行\n三", repr(n["text"])
n = ev(27, {"note": "same", "richnote": "<p>other</p>"}); assert n["text"] == "same"
n = ev(12, {"activities": [{"detail": "玩", "media": [{"mediaurl": "loadimg/1/9/a.jpg"}]}]})
assert n["text"] == "玩"
assert media_paths({"photo": ["loadimg/1/9/a.jpg"], "attachments": [{"src": "itpdocimage/x/b.png"}],
                    "richnote": '<img src="loadimg/1/9/a.jpg">, <img src=\'loadimg/1/9/c.jpg\'/>'}) == \
    ["loadimg/1/9/a.jpg", "itpdocimage/x/b.png", "loadimg/1/9/c.jpg"]
# announcement attachments arrive as full URLs inside the text
assert media_paths({"content": "請看 https://service.itofoo.com/dldocument/document-outer/1/2/x.pdf\n謝謝"}) == ["dldocument/document-outer/1/2/x.pdf"]
# needs: quantities, English names dropped
n = ev(24, {"content": ["尿布墊(Reusable Underpad)", "奶粉"], "amount": [2]})
assert n["details"] == {"項目": "尿布墊 ×2、奶粉"} and n["text"] == "" and "days" not in n, n
# leave: 01/02 08:00 - 01/03 17:00 covers two days; both record types carry the range
R = [{"utc": 1767312000}, {"utc": 1767430800}]
n = ev(42, {"time1": R[0], "time2": R[1], "reasonindex": "sick", "detail": "感冒"})
assert n["days"] == ["2026-01-02", "2026-01-03"] and n["text"] == "感冒" and n["details"]["假別"] == "病假", n
assert ev(30, {"time": R, "note": "發燒"})["days"] == n["days"]
assert ev(30, {"note": "x"})["days"] == ["2026-01-02"]
print("ok")
