# ScamSentinel

個人化訊息防詐代理系統。使用者在 Android App 選取簡訊、通知或貼上文字送審，取得訊息威脅、個人情境評分及查證建議，並可追問或查看歷史風險卡片。

## 專案內容

- `backend/`：Python 後端、PySide6 桌面介面、CAI／DAI 與共用 SQLite 記憶。
- `android-app/`：Kotlin／Jetpack Compose 手機介面。
- `backend/demo-notifier/`：Android 模擬通知產生器。
- `backend/docs/`：操作與既有驗收說明。歷史驗收不代表目前版本的評分品質。

本次從開發工作區整理的快照日期為 2026-12-17。原始碼不含 API 金鑰、個人資料庫、模型權重或 APK。既有文件及啟動腳本可能引用原開發電腦路徑；在新電腦上優先使用以下步驟。

## 後端啟動

安裝 Python 3.12、uv 及 Ollama。於 PowerShell 執行：

```powershell
cd backend
uv sync --frozen --python 3.12
ollama pull qwen2.5:7b
ollama pull nomic-embed-text:latest
uv run python -m scamsentinel.mobile_api
```

確認 Ollama 已在背景執行；未執行時可在另一個終端機執行 `ollama serve`。API 綁定 `127.0.0.1:8787`，可從 `/health` 查看狀態。桌面版執行 `uv run scamsentinel`。

Gemini 為可選服務。自行在 `backend/data/gemini_keys.txt` 填入金鑰，依帳號可用模型設定 `GEMINI_MODEL`。未設定或不可用時使用本機 Ollama；向量檢索仍需要 Ollama。模型輸入使用 Gemini 時會傳送到雲端。

## Android 建置及連線

以 Android Studio 開啟 `android-app`，完成指定 SDK 與相容 Gradle JDK 設定。手機開啟 USB 偵錯並授權：

```powershell
cd android-app
.\gradlew.bat assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb reverse tcp:8787 tcp:8787
```

App 連至 `http://127.0.0.1:8787`，透過 ADB 轉送到電腦後端。單純同一個 Wi-Fi 不會自動連線。通知產生器需另建置安裝，並開啟發送通知及 ScamSentinel 的通知存取權限。

## 設計與測試

CAI 使用 Planner／Executor／Replanner；DAI 為獨立 ReAct，分別呼叫情境與威脅 Skill。兩項 1–10 分由程式矩陣整合為低、中、高風險。案例庫為模擬資料，分數不是詐騙機率。

```powershell
cd backend
uv run pytest tests -q
```

本儲存庫是單使用者 Demo，不具正式多人服務的帳號隔離與對外部署保護。評分品質需另外以真實案例及人工標註驗證。第三方程式庫版本請參閱 `backend/uv.lock` 與 `android-app/gradle/libs.versions.toml`。
