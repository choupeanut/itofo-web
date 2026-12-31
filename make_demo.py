"""Build the GitHub Pages demo in docs/: site/index.html + 7 days of made-up records and drawn pictures.

    python3 make_demo.py

Everything here is fictional (baby, school, teachers, photos). No itofoo data is used.
"""
import datetime, json, os, random, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "docs")
REPO = "https://github.com/choupeanut/itofoo-web"
rnd = random.Random(7)

# Keeps the demo current without rebuilding: on load, the n-th most recent sample day is moved to the
# n-th most recent weekday (today included), so records never land on a weekend. Baby's age moves along,
# and today's records later than now stay hidden until their time.
REDATE = """<script>(()=>{const f=window.fetch,DAY=864e5,ymd=d=>d.toISOString().slice(0,10);
function redate(j){const days=[...new Set(j.events.map(e=>e.time.slice(0,10)))].sort().reverse(),t=new Date(),tgt=[];
  for(let d=Date.UTC(t.getFullYear(),t.getMonth(),t.getDate());tgt.length<days.length;d-=DAY)if(new Date(d).getUTCDay()%6)tgt.push(ymd(new Date(d)));
  const sh={};days.forEach((k,i)=>sh[k]=Date.parse(tgt[i])-Date.parse(k));
  j.events.forEach(e=>{const s=sh[e.time.slice(0,10)];e.utc+=s/1000;e.time=new Date(Date.parse(e.time+'Z')+s).toISOString().slice(0,19);if(e.days)e.days=[e.time.slice(0,10)]});
  j.events=j.events.filter(e=>e.utc*1000<=Date.now());  // today's later records appear as the day goes on
  j.babies.forEach(b=>b.born=ymd(new Date(Date.parse(b.born)+sh[days[0]])));j.generated=new Date().toISOString();return j}
window.fetch=(u,o)=>String(u).endsWith('data/events.json')?f(u,o).then(r=>r.json()).then(j=>new Response(JSON.stringify(redate(j)))):f(u,o)})()</script>"""

BANNER = f"""<div style="background:#3d5a80;color:#fff;font-size:.85rem;padding:8px 16px;line-height:1.5">
<b>示範頁面</b>・寶寶、托嬰中心、老師、照片全部是虛構的範例資料。
想看自己孩子的紀錄：Windows 下載 <a href="{REPO}/releases/latest" style="color:#ffd6a5">itofoo-live.exe</a> 雙擊執行（或從 <a href="{REPO}" style="color:#ffd6a5">原始碼</a> 執行 <code>python3 live.py</code>），用愛托付帳號登入即可即時讀取最近 7 天。
<details style="margin-top:2px"><summary style="cursor:pointer">免責聲明</summary><ol style="margin:4px 0;padding-left:20px">
<li>即時模式僅讀取一週資料，避免對愛托付 Itofoo 造成伺服器壓力。</li>
<li>完全不留存任何資料，也不記憶帳號密碼，關閉網頁即清除。</li>
<li>非官方工具，與愛托付無關。</li></ol></details></div>""" + REDATE

PICS = [("🧸", "#fde2e4", "抱抱熊時間"), ("🎨", "#e2ece9", "手指畫"), ("🧩", "#dfe7fd", "拼圖探索"), ("🎵", "#fff1e6", "音樂律動"),
        ("🌳", "#e9f5db", "戶外散步"), ("🍎", "#ffe5d9", "認識水果"), ("🫧", "#e0fbfc", "吹泡泡"), ("📚", "#f1e8ff", "繪本時間"),
        ("🚂", "#fef9c3", "小火車"), ("🐟", "#dbeafe", "看魚缸")]
ACTS = ["今天玩{t}，寶寶專心看了好久，還伸手去摸，好奇心滿滿！", "{t}的時候寶寶笑得好開心，一直發出咿咿呀呀的聲音～",
        "我們今天的主題是{t}，寶寶會主動抓握，小手越來越有力了。"]
REPORTS = ["今天精神很好，喝奶順利，午睡也睡得很安穩。下午和老師玩了一下趴趴練習，抬頭越來越穩囉！",
           "早上剛來有點想睡，抱抱之後就安心了。今天大便一次，顏色正常。再麻煩爸媽補充尿布，謝謝！",
           "今天很愛笑，看到小朋友會一直盯著看。體溫正常，喝奶量也很穩定，是開心的一天～",
           "午睡前有一點哭鬧，老師拍拍後很快就睡著了。今天天氣變涼，明天可以多帶一件薄外套喔。",
           "今天第一次嘗試翻身到一半，老師們都好驚喜！奶量正常，下午精神很好。"]
NOTICES = ["【公告】本週五下午 3 點有家長座談會，歡迎爸爸媽媽一起來，詳細議程請見附件。\n活動說明：https://example.com/demo-notice",
           "【提醒】天氣轉涼，請幫寶寶準備一件備用外套與兩套換洗衣物，放在置物櫃裡，謝謝配合！"]
TEACHERS = ["小花老師", "阿草老師", "米米老師"]


def svg(emoji, bg, caption):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400"><rect width="400" height="400" fill="{bg}"/>
<circle cx="80" cy="70" r="30" fill="#fff" opacity=".5"/><circle cx="330" cy="330" r="50" fill="#fff" opacity=".4"/>
<text x="200" y="215" font-size="150" text-anchor="middle" dominant-baseline="middle">{emoji}</text>
<text x="200" y="355" font-size="28" text-anchor="middle" fill="#555" font-family="sans-serif">{caption}・範例照片</text></svg>"""


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(os.path.join(OUT, "data", "media"))
    page = open(os.path.join(HERE, "site", "index.html"), encoding="utf-8").read()
    open(os.path.join(OUT, "index.html"), "w", encoding="utf-8").write(page.replace("<body>", "<body>" + BANNER, 1))
    open(os.path.join(OUT, ".nojekyll"), "w").close()
    for i, (e, bg, cap) in enumerate(PICS):
        open(os.path.join(OUT, "data", "media", f"p{i}.svg"), "w", encoding="utf-8").write(svg(e, bg, cap))
    open(os.path.join(OUT, "data", "media", "baby.svg"), "w", encoding="utf-8").write(svg("👶", "#ffe8d6", "小米"))

    tz = datetime.timezone(datetime.timedelta(hours=8))
    today = datetime.datetime.now(tz).date()
    born = today - datetime.timedelta(days=130)
    events, eid = [], 1000
    labels = {0: "入園", 1: "離園", 4: "喝奶", 11: "尿布", 39: "大便", 14: "睡覺", 29: "體溫", 13: "情緒", 12: "活動", 48: "報告", 32: "公告", 24: "需求", 30: "請假"}

    def add(day, hm, t, details=None, text="", media=(), teacher=True):
        nonlocal eid
        eid += 1
        dt = datetime.datetime.combine(day, datetime.time(*hm), tz)
        events.append({"id": eid, "babyid": 1, "type": t, "label": labels[t], "time": dt.strftime("%Y-%m-%dT%H:%M:%S"),
                       "utc": int(dt.timestamp()), "isteacher": teacher, "author": rnd.choice(TEACHERS) if teacher else "家長",
                       "text": text, "details": details or {}, "media": list(media)})

    days = [today - datetime.timedelta(days=d) for d in range(10) if (today - datetime.timedelta(days=d)).weekday() < 5][:6]
    for n, day in enumerate(days):
        if n == 2:  # one leave day: a seal on the calendar, no records
            add(day, (8, 0), 30, text="感冒在家休息", teacher=False)
            events[-1]["days"] = [day.isoformat()]
            continue
        add(day, (8, rnd.randint(0, 30)), 0, teacher=False)
        for h in (9, 12, 15) if n == 0 else (9, 12, 15, 17):
            add(day, (h, rnd.choice([0, 10, 20])), 4, {"品項": "配方奶", "奶量": f"{rnd.choice([120, 140, 150, 160])} ml"})
        for h in (9, 11, 13, 15, 16)[: rnd.randint(4, 5)]:
            add(day, (h, rnd.randint(30, 50)), 11, {"狀況": rnd.choice(["正常"] * 5 + ["濕"])})
        for _ in range(rnd.choice([0, 1, 1, 2])):
            add(day, (rnd.randint(9, 16), rnd.randint(0, 59)), 39, {"狀態": "正常", "顏色": "黃色", "份量": rnd.choice(["少", "中"])})
        s, e = (12, rnd.choice([0, 10, 20])), (14, rnd.choice([30, 40, 50]))
        add(day, s, 14, {"開始": "%02d:%02d" % s, "結束": "%02d:%02d" % e, "時長": f"{(e[0]-s[0])*60+e[1]-s[1]} 分鐘", "狀態": "安穩"})
        add(day, (10, 0), 29, {"體溫": f"{rnd.choice([36.5, 36.6, 36.7, 36.8])} °C"})
        add(day, (10, 5), 13, {"情緒": rnd.choice(["快樂", "平靜", "快樂"])})
        pics = rnd.sample(range(len(PICS)), rnd.randint(3, 7))
        add(day, (10, 45), 12, text=rnd.choice(ACTS).format(t=PICS[pics[0]][2]), media=[f"data/media/p{i}.svg" for i in pics])
        add(day, (13, 20), 48, text=REPORTS[n % len(REPORTS)])
        if n in (0, 3):
            add(day, (8, 50), 32, text=NOTICES[0 if n == 0 else 1])
        if n in (1, 4):
            add(day, (9, 50), 24, {"項目": rnd.choice(["尿布 ×1、濕紙巾 ×2", "圍兜 ×3、蓋被 ×1"])})
        if n:
            add(day, (17, rnd.randint(0, 20)), 1, teacher=False)
    events.sort(key=lambda e: (-e["utc"], -e["id"]))
    data = {"generated": datetime.datetime.now(tz).isoformat(timespec="seconds"), "window": "範例資料・近一週",
            "babies": [{"babyid": 1, "name": "小米", "born": born.isoformat(), "school": "示範托嬰中心", "class": "小星星班",
                        "photo": "data/media/baby.svg"}],
            "events": events}
    json.dump(data, open(os.path.join(OUT, "data", "events.json"), "w", encoding="utf-8"), ensure_ascii=False)
    assert len({e["time"][:10] for e in events}) == len(days) and any(e["type"] == 39 for e in events)
    print(f"docs/: {len(events)} events over {len(days)} days")


if __name__ == "__main__":
    main()
