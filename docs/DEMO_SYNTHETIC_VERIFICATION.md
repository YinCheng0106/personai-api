# Phase 2C-3S 離線驗證紀錄

日期：2026-11-05，Asia/Taipei。結論：**離線資料與工具驗證通過**。
這不是帳號建立、PostgreSQL 匯入、RLS、應用程式啟動或 E2E 通過證明。
本次沒有啟動或連線專用叢集，沒有套用 migration／Auth SQL、建立真實帳號／憑證或寫入真實資料庫，
沒有啟動 Next.js／FastAPI、連線 Cloudflare／Supabase 或使用 emergency demo。

來源基準：API `3e88c665a045aafd37036e5cccdce7230bc056e6`；
Web `81c00e961a6d021ac59c45557c57d682784b03a7`。
實作使用原始 API checkout；Web 僅檢閱與執行離線相關測試，追蹤檔案沒有修改。
產物的 manifest 另釘選實際來源檔案與 generator 的 SHA-256，包含尚未提交的本次實作。

執行環境：Python 3.13.11、Pydantic 2.12.5、NumPy 2.4.4、Pandas 3.0.1、pytest 9.1.1、Ruff 0.16.2。
未驗證其他 Python／依賴版本；依賴升級後必須重驗證固定版本產物是否仍可重現。

## 測試結果

| 檢查 | 結果 | 邊界 |
| --- | --- | --- |
| 新增 `scripts/tests/test_demo_dataset.py` | **20 passed** | unittest，未載入 API conftest／app；OS deny network；CLI 子程序另設 audit/import/.env barrier |
| 既有 API 單元測試 | **52 passed** | inbody_service、pk_timer、biomechanics、pose_visibility、squat_false_positive；禁用 conftest 與外掛自動載入，拒絕網路／DB connect／子程序 |
| 既有 Web 相關測試 | **76 passed，7 files** | Vitest／jsdom／MSW；Auth 呼叫為測試 mock，沒有啟動 Next.js；OS deny network |
| 既有 Web database review | **47 passed** | 純離線 schema／RLS／權限契約負面測試；不代表 live catalog |
| Ruff | **PASS** | `src tests` 與新增 generator／tests；新增 Python 格式檢查通過 |
| `git diff --check` | **PASS** | 本次差異無 whitespace error |
| 實際 Hatch CLI | **PASS** | validate、dry-run 與 test-demo-fixtures 入口實測 |
| seed 負面測試 | **PASS** | 即使檔案不存在仍先拒絕，exit 2；沒有啟用旗標 |

新增測試涵蓋 deterministic bytes、manifest／來源／附屬範本完整性、schema／enum、
時區／日期／量測順序、體脂重量一致性、次數／組數／時間／熱量公式、實際 Dashboard 摘要函式、
帳號隔離、empty、PK 常數、缺少／錯誤／撞 ID 映射、fresh／partial／complete、
未知列／變更列／重複列／綁定變更拒絕、錯誤 target／profile／schema、
錯誤輸入遮罩、重複 JSON key／NaN、產物重跑不覆寫、被忽略的參數組合拒絕。

CLI 的子程序測試在 import 前攔截所有 socket／sqlite connect／subprocess／os.system audit events，
拒絕 SQLAlchemy、psycopg、sqlite3、dotenv、database／config／auth／main／routers 的匯入，
拒絕讀 `.env`／`.env.local`，並故意提供不可使用的 DATABASE_URL／JWKS 環境值。
六個 CLI 命令仍符合各自成功／拒絕契約。

既有 API 單元測試第一次跑出 45 passed／7 failed，原因是測試攔截器連
asyncio 事件迴圈內部的 AF_UNIX socketpair 都拒絕。
調整攔截器只允許 AF_UNIX socket 建立、維持所有 connect／bind／DNS／DB 拒絕後，
同樣 52 項全數通過。沒有修改既有測試或應用程式邏輯來通過。
Web 僅出現 Node module.register 棄用與 localStorage 實驗性警告。

沒有執行完整 API TestClient／WebSocket server 測試、SQLite／PostgreSQL migration、
PostgreSQL integration、瀏覽器 E2E、build 或部署。這符合本階段禁止應用程式啟動與 migration 的範圍；
本次沒有宣稱完整 CI／coverage gate 通過。

## 可重現命令

使用已存在的 Hatch 環境，不在本階段安裝套件或建立新環境。
macOS 的 OS 層網路限制為：

```bash
cd /Users/yincheng/development/personai-api
sandbox-exec -p '(version 1)(allow default)(deny network*)' hatch run test-demo-fixtures
sandbox-exec -p '(version 1)(allow default)(deny network*)' hatch run demo-fixtures validate
sandbox-exec -p '(version 1)(allow default)(deny network*)' hatch run demo-fixtures dry-run
hatch run ruff check src tests scripts/demo_dataset.py scripts/tests/test_demo_dataset.py
hatch run ruff format --check scripts/demo_dataset.py scripts/tests/test_demo_dataset.py
git diff --check
```

既有 API 單元測試實際以 Hatch 環境內的 Python 執行下列 bootstrap，外層同樣包 OS deny network，
並設 `DATABASE_URL=sqlite+pysqlite:///:memory:`、`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`。
這只防止 import 時選到開發環境 URL，audit 仍拒絕任何 SQLite 連線。

```python
import sys

def deny_io(event, args):
    if event == 'socket.__new__' and args[1] == 1:  # AF_UNIX for asyncio socketpair
        return
    if event.startswith(('socket.', 'sqlite3.connect', 'subprocess.', 'os.system')):
        raise RuntimeError('Offline test boundary blocked unexpected I/O')

sys.addaudithook(deny_io)
import pytest
code = pytest.main([
    '--noconftest', 'tests/test_inbody_service.py', 'tests/test_pk_timer.py',
    'tests/test_biomechanics.py', 'tests/test_pose_visibility.py',
    'tests/test_squat_false_positive.py', '-q',
])
assert 'personai_api.main' not in sys.modules
raise SystemExit(code)
```

Web：

```bash
cd /Users/yincheng/development/personai-web
sandbox-exec -p '(version 1)(allow default)(deny network*)' npm test -- \
  tests/register-validation.test.ts tests/calorie-coverage.test.ts \
  tests/workout-pages.test.tsx tests/inbody-components.test.tsx \
  tests/body-profile-page.test.tsx tests/auth-forms.test.tsx tests/auth-route.test.ts
python3 -m unittest discover -s scripts/tests -p test_demo_database_review.py -v
```

## 產物完整性

固定 seed：`20261105`；版本：`personai-synthetic-demo-v1`；104 列未綁定模板。
`dataset.json` 的 canonical JSON 就是產物位元組；manifest 同時記錄附屬範本與 23 個來源檔案的 hash。
重新產生會比對既有位元組，拒絕覆寫不同檔案。

| 檔案 | SHA-256 |
| --- | --- |
| `dataset.json` | `9514ee911629e9a202c099516ecaef40e9a8bd8439e010db05ca5142992f5005` |
| `manifest.json` | `a9f016467c025089902bfa258ac143a8426d9c302a22e00cd8882b30475cfcca` |
| `mapping.NOT_BOUND.json` | `543bd78bc4cb0f7c487e27c1d81e739e8f96592469ff4275d51da37973876c8e` |
| `target.REQUIRED_NOT_VERIFIED.json` | `afa908c899663b6d1dcb56994c0980b7850499e97caad3c2208913dc4a7130de` |

這些 hash 證明交付檔案的內容關係，不是簽章、資料庫就緒或操作授權。
`mapping.NOT_BOUND.json` 兩個 user_id／jwt_subject 仍為 null。
`status`／`dry-run` 預設為 unbound，`database_verified=false`、`writes_enabled=false`。
未來的真實帳號建立與匯入必要條件見 [操作指南](DEMO_SYNTHETIC_DATA.md#未來真實操作的必要條件現在未授權)。
