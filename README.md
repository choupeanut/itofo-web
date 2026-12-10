# itofo-web

把「愛托付」(itofoo) 托嬰中心 App 裡的寶寶紀錄抓下來，整理成一個好讀的家用網頁。

- 每天以照片牆為主畫面，報告與活動文字放旁邊
- 每日概述：喝奶、尿布、睡眠、體溫，入離園獨立一塊，大便以 💩 印章標示
- 一條橫式時間軸，點一下看細節
- 左側月曆直接跳日期；右上角 🔔 顯示近三日公告（附件自動連結／預覽）
- 每 10 分鐘自動同步新資料
- 選填：照片與影片自動上傳到 [Immich](https://immich.app/)

只用 Python 標準函式庫，沒有任何第三方套件。

## 架構

| 檔案 | 作用 |
|---|---|
| `itofoo.py` | 最小的 itofoo API client（登入、查寶寶、查事件、下載媒體） |
| `sync.py` | 增量同步到 SQLite（`data/itofoo.db`），下載照片／附件，輸出 `site/data/events.json` |
| `immich.py` | 選填，把新照片與影片上傳到 Immich 相簿 |
| `serve.py` | 靜態網站伺服器，只回應 `192.168.0.0/16` 與本機 |
| `site/index.html` | 單頁前端，讀 `site/data/events.json` |
| `compose.yaml` | `sync`（每 10 分鐘跑一次）+ `web`（預設 port 8091） |

## 使用

```bash
cp .env.example .env && chmod 600 .env   # 填入帳號、密碼與 ITOFOO_CLIENT_AUTH
docker compose up -d
```

打開 `http://<主機 IP>:8091`。第一次同步會從寶寶出生日開始回補，需要幾分鐘。

不用 Docker 也可以：

```bash
python3 sync.py            # 同步一次
python3 serve.py           # 開網站
python3 test_sync.py       # 自我檢查
```

`ITOFOO_CLIENT_AUTH` 是愛托付 App 內建的 client 驗證字串（base64 的 `client_id:secret`），本 repo 不附，請自行從 App 取得。

## 注意

- 網站沒有登入機制，內容是孩子的照片與紀錄，請只在家用區網使用，不要對外開放。
- `.env`、`data/`、`site/data/` 都已列入 `.gitignore`。
- 這是個人用的非官方工具，與愛托付無關。請只存取自己孩子的資料。
