# itofoo-web

把「愛托付」(itofoo) 托嬰中心 App 裡的寶寶紀錄抓下來，整理成一個好讀的家用網頁。

- 每天以照片牆為主畫面（只放「活動」與「報告」的照片），報告與活動文字放旁邊
- 每日概述：喝奶、尿布、睡眠、體溫，入離園獨立一塊，大便以 💩 印章標示
- 一條橫式時間軸，點一下看細節
- 左側月曆直接跳日期；請假日蓋紅色「假」印章，滑鼠移過去（手機點一下）顯示原因
- 上方 🔔 公告、🎒 需求 顯示近三日的內容（公告附件自動連結／預覽）
- 可設定網站登入，瀏覽器長期記住，不必重複輸入
- 每 10 分鐘自動同步新資料
- 選填：照片與影片自動上傳到 [Immich](https://immich.app/)

只用 Python 標準函式庫，沒有任何第三方套件。

**線上示範（虛構範例資料）：https://choupeanut.github.io/itofoo-web/**
（範例日期會在瀏覽器端自動換成最近幾個上班日，所以每天打開都是「最新」的。）

## 即時模式（不架後端、不存資料）

想直接看自己孩子最近一週的紀錄，又不想架同步服務：

**Windows 免安裝：** 到 [Releases](https://github.com/choupeanut/itofoo-web/releases/latest) 下載 `itofoo-live.exe`，雙擊執行，會出現一個小視窗並自動打開登入頁；小視窗顯示登入狀態，可「開啟網頁」或「登出並清除」，關掉它就結束並清除。
（exe 沒有數位簽章，Windows 可能跳出「Windows 已保護您的電腦」，按「其他資訊 → 仍要執行」。）

有 Python 的話也可以直接：

```bash
python3 live.py            # 自動打開 http://127.0.0.1:8092，用愛托付帳號登入
```

- 只讀取最近 7 天，每次登入只查一次（10 分鐘內重整用快取），照片每張最多抓一次。
- 帳號密碼只用來登入一次就丟掉；資料只放在這個程式的記憶體，照片以 `no-store` 送出，瀏覽器不留快取。
- 關閉或重新整理網頁即登出並清除；閒置 30 分鐘或關掉程式也會清除。
- 只聽 `127.0.0.1`，密碼只在你的電腦和愛托付之間傳送。
- Windows exe 已內建 App 驗證字串，只需輸入帳號密碼。從原始碼執行且沒有 `.env` 時，登入頁會多一欄 `ITOFOO_CLIENT_AUTH`（同樣不保存）。

> 為什麼不能直接做成 GitHub Pages 線上登入？愛托付伺服器只允許 `www.itofoo.com` 跨網域呼叫，瀏覽器會擋下其他網站的請求，所以一定要經過你自己電腦上的這個小程式轉送。

免責聲明：
1. 僅讀取一週資料，避免對愛托付 Itofoo 造成伺服器壓力。
2. 完全不留存任何資料，也不記憶帳號密碼，關閉網頁即清除。

## 架構

| 檔案 | 作用 |
|---|---|
| `itofoo.py` | 最小的 itofoo API client（登入、查寶寶、查事件、下載媒體） |
| `sync.py` | 增量同步到 SQLite（`data/itofoo.db`），下載照片／附件，輸出 `site/data/events.json` |
| `immich.py` | 選填，把新照片與影片上傳到 Immich 相簿 |
| `serve.py` | 靜態網站伺服器，只回應 `192.168.0.0/16` 與本機；設了 `WEB_USERNAME`／`WEB_PASSWORD` 就需要登入 |
| `site/index.html` | 單頁前端，讀 `site/data/events.json` |
| `live.py` | 即時模式：登入後讀最近 7 天，全部只在記憶體 |
| `make_demo.py` | 產生 `docs/` 的 GitHub Pages 示範（虛構資料與圖片） |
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
python3 test_sync.py && python3 test_serve.py   # 自我檢查
```

`ITOFOO_CLIENT_AUTH` 是愛托付 App 內建的 client 驗證字串（base64 的 `client_id:secret`，每個使用者都一樣）。原始碼不附，Release 的 exe 在打包時由 GitHub Actions Secret 放入；自行執行原始碼請自行從 App 取得。

## 注意

- 內容是孩子的照片與紀錄，請在 `.env` 設定 `WEB_USERNAME` 與 `WEB_PASSWORD` 啟用登入（沒設定就不需登入）。改完執行 `docker compose up -d`；改密碼會登出所有裝置。
- 內網限制靠來源 IP 判斷。經過反向代理或虛擬機（例如 Mac 的 Colima）時，所有訪客看起來都是本機，這道限制會失效，務必啟用登入。
- `.env`、`data/`、`site/data/` 都已列入 `.gitignore`。
- 這是個人用的非官方工具，與愛托付無關。請只存取自己孩子的資料。

## CI/CD

`.github/workflows/ci.yml`：每次推送與 PR 都跑測試、產生示範頁並確認即時模式能啟動；推到 main 時在 Windows 打包 `itofoo-live.exe`（Actions 的 artifact）；推送 `v*` tag（例如 `git tag v0.2.0 && git push --tags`）會自動建立 GitHub Release 並附上 exe。
