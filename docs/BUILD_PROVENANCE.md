# PersonAI API Demo Build Provenance — Phase 2A

共用契約、schema、標準函式庫工具及離線測試由原 Web 儲存庫維護：

- [完整契約、信任邊界、Phase 2B／2C 與回復原則](../../personai-web/docs/BUILD_PROVENANCE.md)
- [Manifest schema v1](../../personai-web/scripts/demo_provenance.schema.v1.json)
- [離線產生器／驗證器](../../personai-web/scripts/demo_provenance.py)

兩個儲存庫必須各自提供明確的 repository 根路徑。工具記錄 Web 與 API 的完整 commit SHA、Git dirty 狀態，以及人工核准的三個 Web 瀏覽器 origin；API 端點由 `NEXT_PUBLIC_API_BASE` 與 `NEXT_PUBLIC_WS_BASE` 表示。API 的 JWT、CORS、資料庫與 secrets 不在此公開指紋範圍，Phase 1 Doctor 仍處理其明確設定輸入。

`generate` 只輸出 `NOT VERIFIED` 草稿，Next.js build identity／release artifact digest 預設都是 `null`。來源 dirty 時即使 stdout 有 JSON，仍退出 `1`。`check` 的 `0` 只表示離線紀錄一致；`verify` 在 Phase 2A 固定非零，不能據此啟用 release。指定封裝檔與 ID 檔的位元組比對不證明建置來源，也不證明正在執行的 API 身分。

不傳入 `.env`、完整環境、資料庫 URL、password、token、Better Auth secret 或私鑰；工具對未知欄位及未核准公開值直接拒絕，不替秘密做公開 hash。人工核准清單是外部信任前提，不能用待測設定自我核准。

```bash
cd /Users/yincheng/development/personai-api
TMPDIR=/Users/yincheng/development/personai-api python3 -B -m unittest discover \
  -s ../personai-web/scripts/tests -p 'test_demo_*.py' -v
```

本階段沒有建置／啟動 API、安裝依賴、操作 PostgreSQL／Supabase、執行 migration、啟停服務、更動 Cloudflare 或 emergency demo，也沒有 Git commit／push／PR。Phase 1 文件與程式保留原內容。

Phase 2B 需另行授權受控 production build，產生獨立可信證據，綁定 Web／API 來源、實際 invocation、有效公開設定、工具鏈與完整 release 封裝 digest；擴充 attestation 時另開 schema 版本。Phase 2C 再驗證實際 PID／工作目錄／載入產物與受控 runtime 設定。資料庫隔離與功能 readiness 仍需各自驗收。

回復時只採用保存且重新驗證過的完整 Web／API release 與證據，不能依 manifest 自我宣告或時間戳決定。不可混搭版本、覆寫原來源或為了 clean 狀態刪除 Phase 1 檔案；應用程式回復不等於資料庫回復。本階段只定義原則，不實作部署、回復或 Phase 2B／2C 自動化。
