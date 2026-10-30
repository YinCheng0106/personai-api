# PersonAI API Demo 設定檢查 — Phase 1

## 範圍

Demo Configuration Doctor 位於相鄰 Web 儲存庫的 `scripts/demo_doctor.py`。它僅離線、唯讀比對明確提供的兩份環境檔，不匯入 API 模組、不讀取既有 `.env` 作為預設、不查詢 Supabase 或其他遠端設定。

完整 CLI、解析規則及全部穩定診斷碼請見 [Web DEMO 文件](../../personai-web/docs/DEMO.md)。此連結假設兩個儲存庫位於同一層。

## 安全命令

Python 3.10 以上與標準函式庫即可；不需 Hatch、dotenv 或資料庫 driver。以下路徑與目標是範例，需由操作者明確替換成核准的專用 demo 設定。指令不會建立檔案、資料庫或服務。

```bash
cd /Users/yincheng/development/personai-api
python3 -B ../personai-web/scripts/demo_doctor.py \
  --web-env /absolute/path/to/demo-web.env \
  --api-env /absolute/path/to/demo-api.env \
  --mode local \
  --db-host 127.0.0.1 \
  --db-port 5544 \
  --db-name personai_demo \
  --db-isolation isolated-demo

python3 -B -m unittest discover \
  -s ../personai-web/scripts/tests -p 'test_demo_doctor.py' -v
```

公開 demo 使用 `--mode public`，仍維持本機專用資料庫政策。勿把密碼、JWT 或完整連線字串放進命令列或診斷回報。

## API 設定期待

| 必填 API 欄位 | 契約 |
| --- | --- |
| `DATABASE_URL` | 明確的 PostgreSQL 帳密、loopback 主機、連接埠與專用 demo 資料庫名稱，精確符合 CLI 核准目標與 Web 目標 |
| `AUTH_ISSUER` | 與 Web 的 `AUTH_ISSUER`、`BETTER_AUTH_URL` 字串完全相同 |
| `AUTH_AUDIENCE` | 與 Web 相同的單一非空值，無空白或逗號 |
| `AUTH_JWKS_URL` | 精確等於 Web `BETTER_AUTH_URL` 加 `/api/auth/jwks`；不依賴 API 自動推導預設值 |
| `CORS_ORIGINS` | 逗號分隔的完整 origin，包含主要 Web origin，且集合等於 Web `BETTER_AUTH_TRUSTED_ORIGINS` |

Web 的九個必填欄位與詳細期待列於 Web 文件。Web／WS 根 URL 必須 host、有效埠一致並對應 HTTP／WS 或 HTTPS／WSS；根 origin 不可附尾端 `/`、路徑、帳密、query、fragment。公開模式相關 URL 一律 HTTPS／WSS；本機模式只允許 literal loopback host。

Trusted origins 與 CORS 不接受萬用字元、空項目、重複項目、路徑或參數。API 的 CORS 原始碼也用於 WebSocket origin 驗證，不能只確認 REST 設定。工具只比對設定，不建立 WebSocket 或下載 JWKS。

資料庫接受 `postgres://`、`postgresql://`，API 另接受 `postgresql+psycopg://`；Web 僅接受前兩者。兩個元件可使用不同資料庫角色與密碼，但主機、明確埠、名稱須完全一致。URL 不可有任何 query／fragment，包含 `sslmode`、`host`、`port`、`dbname`、`options`。保留字元須百分比編碼，帳密不可空白或使用已知 placeholder。

`--db-host` 只接受 `localhost`、`127.0.0.1`、`::1`；不接受遠端、LAN、Supabase 或 pooler，也不做 DNS 解析。URL 的 IPv6 使用 `[::1]`。埠必須在 1–65535；資料庫名稱只含小寫英數字與底線、英文字開頭，並以底線區隔的 `demo` 命名，例如 `personai_demo`。既有一般開發資料庫 `personai` 或共用的 `postgres` 不符合政策。

`--db-isolation isolated-demo` 僅為操作者聲明，無法證明資料庫真實隔離。本機埠可能轉送至別處；名稱含 demo 也無法證明資料內容安全。資料庫擁有者、權限、schema、資料內容、轉送與 migration 狀態都不查驗。API 既有 SQLite fallback 不適用此 demo 政策。

輸入採受限的 literal dotenv 語法，不執行 shell、不展開 `$` 或反引號、不支援跨行與反斜線 escape。重複 key 即失敗。檔案必須是最多 1 MiB 的 UTF-8 一般檔案，檔案本身不可為 symlink。詳見 Web 文件；勿用 `source` 執行環境檔。

## 診斷與排解

| 代碼 | 意義／處理方向 |
| --- | --- |
| `E_ARGUMENTS` | 補齊 CLI 引數、檢查 `--help` |
| `E_ENV_FILE`、`E_ENV_SYNTAX`、`E_ENV_DUPLICATE`、`E_REQUIRED` | 確認明確輸入、UTF-8 literal 語法與唯一必填值 |
| `E_AUTH_SECRET` | Web secret 不符合最低形式要求；由負責人處理，不回傳秘密 |
| `E_URL`、`E_PUBLIC_TRANSPORT`、`E_LOCAL_ORIGIN`、`E_MIXED_CONTENT` | URL 結構、模式或 HTTPS／WSS 不符合政策 |
| `E_AUTH_ORIGIN`、`E_JWT_ISSUER`、`E_JWT_AUDIENCE`、`E_JWKS` | 逐一比對 Web／API 認證契約；勿改用另一套 production 憑證 |
| `E_API_WS` | Web 的 API／WS 主機、有效埠或 scheme 不一致 |
| `E_ORIGIN_LIST`、`E_ORIGIN_MISSING`、`E_ORIGIN_SET` | 清理清單、補齊核准的 Web origin、確認兩個集合相同；不要直接放寬 CORS |
| `E_QUICK_TUNNEL` | 輸入含淘汰的 `trycloudflare.com` 主機，含未使用的舊欄位；人工確認新 origin，不操作 Cloudflare |
| `E_DB_POLICY` | 核准目標或隔離聲明不合規 |
| `E_DB_URL`、`E_DB_CREDENTIALS`、`E_DB_PARAMETERS` | PostgreSQL 結構、帳密或 URL 參數不合規；不要公開連線字串 |
| `E_DB_HOST`、`E_DB_PORT`、`E_DB_NAME`、`E_DB_TARGET` | 比對明確核准的本機 demo 目標與 Web 目標，勿以遠端資料庫消除錯誤 |

診斷僅含固定欄位標籤、行號與通用訊息，不列出秘密、值、完整連線 URL、輸入路徑或原始例外。多個診斷可能來自同一個錯誤，應先處理檔案／語法／必填值。

`PASS P_CONFIGURATION` 只表示本次輸入符合離線政策；`FAIL E_*` 表示必須修正；`NOT VERIFIED N_*` 表示沒有足夠證據。退出碼 `0` 仍可能且固定包含 NOT VERIFIED；設定／檔案失敗是 `1`，引數錯誤是 `2`。

工具固定標示：

- `N_BUILD_PROVENANCE`：未建立 Next.js 產物與 source commit、環境指紋的可靠連結；不以 `BUILD_ID` 或時間戳猜測。
- `N_DB_ISOLATION`：未查驗實際資料庫隔離、權限或 schema。
- `N_RUNTIME`：未驗證 DNS、TLS、JWKS、服務、登入、相機、MediaPipe 或 PK。
- `N_ENV_EFFECTIVE`：明確輸入檔不證明執行中行程與已建置瀏覽器 bundle 使用相同環境。
- `N_READINESS`：設定 PASS 不代表應用程式就緒。

## 環境與階段界線

development、demo、production 的檔案、secret 與資料庫應各自管理。Doctor 不自動使用既有 `.env`，不測試 production，也不保證本機目標內沒有真實資料。`NEXT_PUBLIC_*` 在 Web 建置時嵌入，修改輸入檔不會使現有 `.next` 自動更新；Phase 1 不讀取、重建或清除該目錄。

測試僅使用合成字典、暫存檔與 CLI 子行程，透過標準函式庫 `unittest` 執行，涵蓋正確設定、缺漏、JWT、URL、資料庫目標／參數、秘密遮蔽、退出碼與 NOT VERIFIED。不連線真實資料庫、Cloudflare、Supabase 或其他網路服務。

本階段不安裝依賴、不執行 migration、不建立／連線資料庫、不啟停服務、不改埠、DNS 或 Cloudflare、不修改正式資料，也不修改 `/Users/yincheng/development/personai-demo`。不包含 Git branch、commit、push、PR 或 workflow 變更。

最小 Phase 2 建議為另行核准建置 provenance manifest 契約，綁定 commit 與可公開的 client 設定指紋，排除 server secret 與資料庫憑證。尚未實作或執行；服務管理、部署與真實 E2E 也需新的授權。
