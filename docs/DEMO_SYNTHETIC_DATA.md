# Phase 2C-3S：離線合成展示資料

本資料集版本為 `personai-synthetic-demo-v1`，標示 **SYNTHETIC DEMO DATA**。
所有人物、訓練、姿勢錯誤事件與身體組成數值皆為虛構；不是攝影機、真人或醫療儀器量測。
本階段只產生與驗證本機檔案，沒有建立帳號、連線資料庫、套用 migration 或寫入資料。

使用者提供的 2C-3B-1 狀態為 PASS：PostgreSQL 17.11 專用叢集已安全停止，
`public`、`personai_auth` 為空，0001–0004 與 Better Auth SQL 尚未安裝。
本階段沒有重新驗證伺服器狀態，也不應為了執行下列指令啟動叢集。

## 已核對的應用程式契約

API 來源是 `src/personai_api/db_models.py`、`models/*_schema.py`、
`routers/{workout,body_profile,inbody,pk}.py`、`services/inbody.py`、`auth.py`，
以及 Alembic 0001–0004。Web 來源是原始 `personai-web` 的 Better Auth 設定、註冊流程、
Dashboard／歷史頁、熱量覆蓋計算與已產生但未核准的 Auth DDL。完整 SHA-256 在 manifest。
沒有使用 `personai-demo`。

| 既有資料表 | 實際支援欄位 |
| --- | --- |
| `workout_records` | `id`、`user_id`、`exercise_type`、`reps`、`sets`、`duration_sec`、`calories_burned`（可為 null）、`avg_intensity`、`errors_count`、`timestamp` |
| `body_profiles` | `user_id`（主鍵）、`height_cm`、`weight_kg`、`updated_at`；身高體重可為 null |
| `body_measurements` | `id`、`user_id`、`source`、`source_label`、`measured_at`、`created_at`、`updated_at`、`height_cm`、`weight_kg`、`body_fat_pct`、`skeletal_muscle_mass_kg`、`body_fat_mass_kg`、`total_body_water_kg`、`visceral_fat_level`、`legacy_age`、`legacy_gender` |
| `inbody_profiles` | `user_id`（主鍵）、`weight_kg`、`height_cm`、`age`、`gender`、`body_fat_pct`、`skeletal_muscle_mass_kg`、`body_fat_mass_kg`、`total_body_water_kg`、`visceral_fat_level`、`measured_at` |

運動只有 **`squat`（深蹲）與 `pushup`（伏地挺身）**；強度為
`light`、`moderate`、`vigorous`。此資料集使用 light／moderate，沒有新增運動或 enum。
`source` 是長度 1–64 的字串，不是 enum；本資料集沿用應用程式慣例 `manual`／`inbody`，
並在 `source_label` 明確標示 Synthetic demo。

請求驗證：reps 0–10000、sets 1–1000、duration 0–86400 秒、calories 0–100000 或 null、
errors 0–10000；身高 >0–300 cm、體重 >0–500 kg、體脂 0–80%、骨骼肌 0–200 kg、
脂肪重 0–300 kg、水分 0–200 kg、內臟脂肪等級 1–20。
量測至少需要一個身體組成欄位，組成重量不可超過體重。
legacy InBody 的 age 為 10–120、gender 為 `male`／`female`；本資料集使用虛構成年男性資料。

實際 API：

- `GET /user/me`：驗證後的身分。
- `GET /wk/me`、`POST /wk/me/record`、`GET /wk/me/summary`、`GET /wk/me/daily`。
- `GET/PATCH /body-profile/me`；`GET/POST /body-profile/me/measurements`；
  `GET/PATCH /body-profile/me/measurements/{measurement_id}`。
- `GET/POST /inbody/me`、`POST /inbody/me/calories`。
- WebSocket `/ws/pk?room=四位數字&exercise_type=squat或pushup`。

`form_score`、BMI、LBM、BMR 都是衍生值，不是新增的資料庫欄位。
姿勢分數使用既有 `calculate_form_score(reps, errors_count)`；此處的錯誤次數是合成事件數。
Dashboard 的姿勢平均目前平均所有已載入訓練，不是文案所述的完整影像姿勢評估。
摘要使用既有 Pandas 函式，保留 session/calorie coverage；有缺漏熱量時總熱量應為 null。
本套資料的 88 筆訓練熱量皆有值，null 熱量行為由既有 Web 測試覆蓋。

`generate_daily_summary` 使用 timestamp 字串的日期部分；Dashboard 以 UTC 日期比較今天。
本套時間固定為台北中午量測、下午訓練，使台北與 UTC 日期一致。
這只避免本套資料遇到日期邊界，沒有修正或證明整個應用程式的時區處理。
展示「今日」與最近七天時仍依執行當天時鐘，固定資料不會自動滾動。

0001 建立 legacy InBody 與 workout；0002 對兩表啟用 RLS／撤銷 Data API 角色權限；
0003 建立新身體資料架構、回填 legacy 並啟用新表 RLS；0004 允許未知訓練熱量。
本階段只讀取這些檔案。ORM 的 `user_id` 沒有跨 schema Auth FK，不能以存在一個字串推論合法所有權。

## 計畫帳號與資料量

| 用途 | 顯示名稱 | 計畫 Email | 實際 ID |
| --- | --- | --- | --- |
| 主帳號 | Demo Athlete | demo.athlete@example.test | 尚未產生；映射為 null |
| 副帳號 | Demo Rival | demo.rival@example.test | 尚未產生；映射為 null |

Better Auth 1.6.9 啟用 email/password 與 UUID ID，資料庫 search_path 為 `personai_auth`；
註冊頁呼叫真正的 `authClient.signUp.email({name,email,password})`。
JWT `sub` 來自 `session.user.id`；API 驗證 issuer／audience／expiration／簽章後，
將 `sub` 作為 `CurrentUser.id`，REST 再以 `user_id` 篩選所有權。
Email 或顯示名稱不是 API 所有權鍵。離線資料沒有模擬 JWT、密碼或密碼雜湊。

固定亂數種子 **20261105**；時區 **Asia/Taipei**；含首尾的 56 天為
**2026-09-11–2026-11-05**（參考日整天的合成快照，不代表執行當下已發生）。

| 項目 | Demo Athlete | Demo Rival | 合計 |
| --- | ---: | ---: | ---: |
| 訓練日 | 32 | 12（最後四週） | 44 個帳號訓練日 |
| workout_records | 64 | 24 | 88 |
| body_measurements | 8 | 4 | 12 |
| 其中 source=inbody 的歷史快照 | 4 | 2 | 6（已含在上述 12 筆） |
| body_profiles 最新基本資料 | 1 | 1 | 2 |
| inbody_profiles 最新相容資料 | 1 | 1 | 2 |
| **資料列模板總數** | **74** | **30** | **104** |

主帳號八次體重為 73.4、73.1、73.3、72.8、72.6、72.7、72.3、72.2 kg；
身高 175 cm，體脂率由 22.4% 到 21.1%，含短暫反彈。
副帳號身高 168 cm，體重 65.5、65.6、65.2、65.0 kg。
主帳號四筆 InBody 歷史日期為 09-11、09-25、10-09、11-05；其他四筆為合成手動組成量測。
`inbody_profiles` 不能存四筆同帳號歷史；只規劃最新一筆。
也不應重播四次 `/inbody/me` 來匯入，該路徑會覆寫 current profile 並另增歷史紀錄。

| 統計 | Demo Athlete | Demo Rival |
| --- | ---: | ---: |
| 總次數 | 1554 | 524 |
| 總組數 | 168 | 67 |
| 深蹲次數 | 1005 | 339 |
| 伏地挺身次數 | 549 | 185 |
| 動作時間（分鐘，原始秒數加總後四捨五入） | 112.03 | 37.66 |
| 估計熱量 kcal | 618.5 | 188.1 |
| 56 天內無訓練紀錄天數 | 24 | 44 |

這是短時間徒手練習：每個動作 2–3 組；duration 只包含動作時間，不含休息、暖身或整趟健身時間。
熱量沿用實際 `calculate_calories(get_mets(...), synthetic_weekly_weight, duration/60)`，
不是根據攝影機量測，也沒有宣稱體重變化全由這些短訓練造成。
Dashboard 各摘要先四捨五入到一位小數，摘要分鐘相加可能與原始秒數總計差 0.1 分鐘。

| 週起日 | 主帳號訓練日／次數 | 副帳號訓練日／次數 |
| --- | ---: | ---: |
| 09-11 | 4 / 156 | 0 / 0 |
| 09-18 | 4 / 141 | 0 / 0 |
| 09-25 | 4 / 197 | 0 / 0 |
| 10-02 | 4 / 167 | 0 / 0 |
| 10-09 | 4 / 196 | 3 / 117 |
| 10-16 | 4 / 232 | 3 / 112 |
| 10-23 | 4 / 233 | 3 / 147 |
| 10-30 | 4 / 232 | 3 / 148 |

其他情境在 `dataset.json.scenarios`：empty 為無資料的獨立符號情境，沒有規劃第三個真實帳號；
cross_user 指定副帳號不能 GET／PATCH 主帳號量測（預期 404），訓練列表只能看自己。
兩個 PK 情境分別為深蹲勝負、伏地挺身平手，10 秒準備／60 秒比賽、逐次 +1 分，
並列出重複身分、運動不符、跳分、逾時分數、斷線、未驗證等負面案例。
這些是離線測試輸入與預期，不是已發生的競賽；PK 沒有持久化資料表，沒有建立 PK history。

## 操作方式

在原始 API checkout，使用既有 Python 3.11+ Hatch 環境與已安裝的依賴；不需要 .env 或 DB URL。
下列命令不啟動 API／Next.js、不載入資料庫模組、不讀取 .env、不存取網路：

```bash
cd /Users/yincheng/development/personai-api
hatch run demo-fixtures validate
hatch run demo-fixtures preview
hatch run demo-fixtures dry-run
hatch run demo-fixtures status
hatch run test-demo-fixtures
```

等價入口為 `python scripts/demo_dataset.py <command>`。
`generate` 會在 `fixtures/synthetic-demo/v1/` 建立四個版本化檔案；
同位元組重跑不改檔，已有不同內容則拒絕覆寫。可用 `--artifacts <新目錄>` 離線重新產生比對。
完整驗證需要原始 Web checkout 的來源證據；預設取同層 `personai-web`，可用 `--web-root` 明確指定來源。
不會在來源不完整時悄悄跳過 schema／來源完整性驗證。

`validate` 檢查實際 Pydantic、AST 欄位、時間、組成、資料版本與來源 SHA，
並比對固定版本生成結果，拒絕把任意修改仍稱為 v1。
`preview` 顯示完整每日／每週／運動別統計。
未綁定時 `dry-run`／`status` 顯示 **unbound**、`writes_enabled=false`、`database_verified=false`；
不能把離線成功解讀成目標 DB schema 已就緒。

```bash
# 永遠以 exit 2 拒絕，且早於檔案讀取或應用程式匯入：
hatch run demo-fixtures seed
# demo-public、development、Supabase、emergency-demo、unknown 均拒絕：
hatch run demo-fixtures dry-run --profile demo-public
```

`--target` 只能接受 `target.REQUIRED_NOT_VERIFIED.json` 的精確契約，包含 schema、版本與 system identifier。
這只是比較本機聲明，完全沒有查驗伺服器，不能授予寫入權限。
輸入 JSON 拒絕重複鍵與非有限數值；錯誤只輸出固定代碼，避免洩漏錯誤輸入或憑證。

## 重跑與中斷的離線規劃

`owner_ref` 是檔案中繼資料，不是 user_id 欄位；`values` 只有實際持久化欄位，暫時省略 user_id。
Workout／measurement 的 ID 為 UUIDv5(dataset_version, owner_ref, kind, ordinal)，
時間、欄位與排序均固定。`mapping.NOT_BOUND.json` 的 user_id／jwt_subject 保持 null。
未來要填入 Better Auth 真正產生的兩個 UUIDv4、精確 name／email 與驗證後的 JWT subject；
缺漏、兩帳號撞 ID、不符身分或 subject 不符都會拒絕。
不把 JWT 本體放入映射。

`materialize()` 僅在記憶體中把已核對映射套入每列 `user_id`。
`plan()` 比對完整的離線 inventory，輸出 fresh／partial／complete 和待新增主鍵；
對不相等的既有列、未知列、重複列與版本／綁定 hash 不符一律拒絕。
部分計畫不會自行續寫，也不會用 UPDATE 或 DELETE 修復。

供離線演練的 inventory JSON 格式如下；`rows` 的元素為 `{table, row}`，row 是綁定後的全部欄位。
不要在目前用虛構 UUID 填入正式映射。測試使用的 UUID 僅限測試程序記憶體。

```text
{
  "dataset_version": "personai-synthetic-demo-v1",
  "fixture_sha256": "<dataset.json 的 SHA-256>",
  "binding_sha256": "<映射 JSON canonical bytes 的 SHA-256>",
  "rows": []
}
```

```bash
# 僅在未來取得實際映射與完整 inventory 後，仍然只是離線比對：
hatch run demo-fixtures status --mapping /private/mapping.json --inventory /private/inventory.json
hatch run demo-fixtures dry-run --mapping /private/mapping.json --inventory /private/inventory.json
```

Inventory 是**未受信任的離線輸入**。省略真實列或填假資料就會得到錯誤的計畫；
此工具不能偵測外部檔案是否完整、及時或真正取自資料庫。
離線 fixture identity 與 partial 測試不構成資料庫冪等性、原子性或 RLS 證據。

現有新增 API 不接受 workout ID／歷史 timestamp，也不接受 measurement ID／created_at；
沒有 Idempotency-Key。重送 POST 會新增重複資料。
最小的未來方案是另行審查一個只在 demo-local 執行的匯入器，保留現有主鍵，
不新增資料表、不更改公開 API、不新增 schema 欄位。
四張表都有足夠的主鍵可供該匯入器逐列碰撞檢查；singleton profile 則以真實 user_id 檢查。
未來匯入器必須：

1. 鎖定 dataset version、fixture hash、實際身分映射 hash 與目標指紋，避免版本或帳號重綁。
2. 在單一可回復交易內序列化相同 dataset／帳號的並行匯入，重讀完整 inventory。
3. 已存在且**全部持久化欄位與 owner 相等**才略過；缺少才 INSERT；任何不同或額外資料就回滾。
   PostgreSQL 讀回時須按欄位型別正規化 UTC instant／浮點 round-trip，再進行完整比較。
4. 禁止 blind ON CONFLICT DO NOTHING、UPSERT UPDATE、reset、DELETE 或覆寫 unrelated data。
5. 中斷後重新驗證 live inventory；交易未 commit 應為 fresh，已 commit 應為 complete。
   偵測到 partial 就先呈現具體差異並重新審查，不從不可信 receipt 盲目續寫。
6. 私密本機 receipt 使用暫存檔＋原子 rename，記錄目標、資料／映射 hash、每列主鍵與 digest，
   但不把 receipt 當作 DB 內容的替代證明；receipt 遺失仍應可由完整逐列比對重建。

## 未來真實操作的必要條件（現在未授權）

帳號註冊與訓練匯入是兩個分開核准的執行工作流程。不能用本文件或 JSON 中的旗標取代核准。

1. 先取得對「啟動專用叢集、查驗目標、安裝 schema／必要權限」的明確獨立授權。
   在 live 來源驗證 PostgreSQL **17.11**、system identifier **7704493845288903069**、
   **127.0.0.1:55433/personai_demo_release**；精確 profile 為 **demo-local**。
   `public` 的 Alembic 必須實際到 **0004** 且所有表／欄位／型別／constraint 正確。
   `personai_auth` 須實際安裝並核對 Better Auth 1.6.9 的 user、account、session、verification、jwks、
   欄位、UUID／FK／unique index 與來源 DDL；只核對 SQL hash 不足以證明已安裝。
2. 檢查完整 Auth 與應用資料清單、RLS／FORCE RLS、role grants、實際連線角色。
   拒絕 Supabase、既有 development DB、emergency demo、public profile、未知目標、
   unexpected real user／account／training records。schema 不完整或身分不一致就停止。
   不得用 table owner／superuser／BYPASSRLS／停用 RLS 讓匯入通過。
   沿用先前已審查的 demo-local 最小權限政策；任何額外權限需先審查。
3. 再獨立核准建立上述兩個 synthetic 帳號，以及啟動受限的 localhost Auth 執行環境。
   以 **OS CSPRNG** 各自產生獨立強密碼，符合實際註冊驗證；現在不產生。
   憑證僅存核准的 demo-local 私密目錄／密碼儲存區（目錄 0700、檔案 0600），
   不進 Git、manifest、命令列、shell history、測試輸出或一般 log。
   先確認沒有寄信 hook、沒有外寄 Email，必要時限制網路；`example.test` 不能代替外寄防護。
4. 透過真實 Better Auth 註冊流程取得實際 user IDs；不可直接 INSERT Auth 表或自製雜湊。
   登入後以實際簽發且驗證過的 JWT／`GET /user/me` 核對 ID、name、email，
   確認 `sub == Better Auth user.id == API CurrentUser.id`。Token 不寫入 fixture／一般 log。
   精確保存映射；遇到同 Email 的既有帳號要另行確認，不能接管或改密碼。
5. 在這些證據完成後，對「匯入此版本 104 列、指定實際帳號與目標」取得**另一個明確寫入授權**。
   先完成並審查尚未實作的受防護匯入器、最小權限／所有權檢查、交易、並行與中斷測試。
   同一連線、同一交易內重新驗證 target／schema／完整 inventory，避免先檢查後變更。
6. 完成後才以真正帳號驗證 Dashboard、歷史、InBody、empty／cross-user 與 PK runtime。
   目前 runtime startup、real registration、PostgreSQL import、RLS 與 E2E 皆未驗證。

## 產物與驗證

- `fixtures/synthetic-demo/v1/dataset.json`：104 列模板與 A–E 情境。
- `manifest.json`：版本、完整性 hash、映射／目標範本 hash、來源 SHA、每日／週／運動別統計、明確零寫入狀態。
- `mapping.NOT_BOUND.json`：未綁定身分；不能通過 materialize。
- `target.REQUIRED_NOT_VERIFIED.json`：必要目標契約，沒有連線資訊或秘密。
- `scripts/demo_dataset.py`：離線產生、驗證、預覽、狀態與冪等性規劃。
- `scripts/tests/test_demo_dataset.py`：determinism、實際 schema／enum、所有權、empty／PK、
  數值／時間、重跑／partial／conflict、錯誤 profile／schema、遮罩與 IO barrier 測試。

實際測試命令、結果、限制與檔案完整性證據見 [DEMO_SYNTHETIC_VERIFICATION.md](DEMO_SYNTHETIC_VERIFICATION.md)。
