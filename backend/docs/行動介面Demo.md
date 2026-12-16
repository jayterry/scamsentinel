# 行動介面 Demo

Android 專案：`C:\Users\labpc\AndroidStudioProjects\smsagent`。
後端：`C:\Users\labpc\Desktop\agent\scamsentinel`。

## 啟動

在同一台 Demo 電腦交由隊友操作時，直接雙擊專案根目錄的 `Demo一鍵啟動.cmd`；檢查流程與現場說明見 [Demo 操作卡](Demo操作卡.md)。以下是手動啟動步驟。

1. 啟動 Ollama，保留既有 `qwen2.5:7b`、`nomic-embed-text`。Gemini 啟用時，Ollama 仍負責案例向量檢索與 API 全部不可用時的備援。
2. 如要使用 Gemini，在後端 `data/gemini_keys.txt` 每行放一支金鑰。存檔後重新啟動後端；同一 Google 專案的金鑰共用 API 額度。
3. 在後端目錄執行 `啟動手機服務.cmd`，或在 PowerShell 執行 `& ".\.venv\Scripts\python.exe" -m scamsentinel.mobile_api`。API 監聽 `127.0.0.1:8787`。
4. USB 連接已開啟偵錯的 Android 手機，執行 `adb reverse tcp:8787 tcp:8787`；模擬器也可使用相同轉送。
5. 安裝 `smsagent\app\build\outputs\apk\debug\app-debug.apk`。
6. 開啟 App、設定稱呼；點「個人資料」填入實際常用管道。未提供的資料維持空白。

本版是單一使用者的本機 Demo；API 沒有多帳戶登入。手機與桌面預設使用同一份 `data/scamsentinel.sqlite`，請勿同時透過兩個介面執行模型工作，也只啟動一個 API 程序。可透過 `SCAMSENTINEL_DATA` 指定獨立資料目錄。

金鑰檔更新後，可雙擊 `重啟手機服務.cmd` 重載後端。若有評估正在執行，腳本會拒絕重啟。`GET /health` 的 `model_mode` 可確認是否載入金鑰；`last_provider` 顯示最近一次實際使用的供應端。

## 操作

- 簡訊：手動選取，確認全文與寄件者，再按送審。寄件者不當成 App 套件名稱。
- 通知：授予通知讀取權限後，從新進通知中手動選取。只有送審才會呼叫 DAI；套件名稱供常用管道比對。
- 貼上：點「貼上送審」，編輯全文後送審；來源標示未知。
- 對話：底部輸入框的送出鍵呼叫 CAI。
- 評估：送審訊息與風險卡片顯示在同一段對話中。卡片列出兩個 1–10 分、低／中／高風險、判斷依據及執行步驟；補充資料後會更新同一張卡片。
- 補充：選擇 DAI 提供的選項或自行輸入，接續同一評估；已完成的威脅評估不重算。
- 連線中斷：重新連線或重送同一請求 ID，不重複建立工作。停止重送只清除手機上的待送請求，不取消已在電腦執行的工作。
- 歷史：手機保存目前 Session ID，完整對話、風險卡片與工作步驟保存在後端 SQLite。重開 App 或選取歷史對話，仍可在原對話中查看過往卡片。
- 資訊不足與評估失敗會明確顯示，不以零分或低風險替代。

通知收件匣目前仍只保存在 App 記憶體；已送審內容會保存到後端。首次安裝需能連上後端才能完成建檔。畫面展示的是執行步驟與判斷依據，不是模型私有思考鏈。

## API

- `GET /health`：服務狀態、是否啟用 Gemini 優先與最近一次模型呼叫的供應端；不顯示金鑰。
- `GET/PUT /v1/profile`：單一使用者已確認資料。
- `GET/POST /v1/sessions`：列出或建立對話。
- `GET /v1/sessions/{id}`：一致快照，含 session、assessments、jobs。
- `POST /v1/sessions/{id}/jobs`：送出 review／answer／chat，立即回傳 202。

請求必須帶 `request_id`，重送同內容會返回既有工作；相同 ID 搭配不同內容回應 409。模型工作串行執行，忙碌時拒絕另一筆工作與 Profile 寫入。服務中斷後，未完成工作會標示 interrupted，不自動重跑模型。

## 驗證方式

後端：`.venv\Scripts\python.exe -m pytest -q`。

Android：`gradlew.bat :app:assembleDebug :app:testDebugUnitTest`。

完整介面測試需在獨立模擬器執行。先啟動 `scripts/mobile_ui_fixture.py`（占用相同 8787 埠，測試資料寫入 `runs/mobile-ui-test`），設定 adb reverse，再執行：

`gradlew.bat :app:connectedDebugAndroidTest -Pandroid.testInstrumentationRunnerArguments.class=com.example.smsagent.MobileFlowTest -Pandroid.testInstrumentationRunnerArguments.testMode=fixture`

該測試使用固定模型回覆驗證通知選取、補充與畫面恢復，不能用來衡量評分品質。測試會清除模擬器 App 的本機偏好，請勿對實際使用者裝置執行。

真實模型測試 `MobileLiveTest#liveReviewAndScreenshot` 需明確指定 `testMode=live`，並先用獨立資料目錄啟動真實服務。未指定 testMode 時，這兩組會修改個人資料的測試會跳過。

## 本次驗證結果

- Python：41 項通過，包含送審／補充、資料恢復、重送去重、來源驗證、忙碌時拒絕寫入、服務中斷標示與 Gemini 金鑰切換。
- Android：Debug APK 編譯與單元測試成功。
- Android 17 Pixel 9 Pro 模擬器：通知送審 → 補充 → 結果 → 重建 Activity 恢復，固定模型測試通過。
- 同一模擬器呼叫真實 Ollama：設定常用 LINE，送審索取網銀帳密與驗證碼的訊息，得到威脅 7／10、情境 1／10、最終高風險。這是連線與操作驗證，不是準確率驗收。
- 真實結果保存於 `runs/mobile-live/result.json`；實際畫面於 `artifacts/mobile_live_result.png`；安裝檔於 `artifacts/scamsentinel-debug.apk`。
- 原 Android 測試依賴無法在 Android 17 執行，已更新 Espresso 3.7.0 與 JUnit extension 1.3.0；[官方修正紀錄](https://developer.android.com/jetpack/androidx/releases/test)。

本輪未修改 DAI 評分規則或擴充案例庫；仍使用原本 6 則模擬案例。前一輪已知的漏判問題仍待修正。

API 採用 [FastAPI](https://fastapi.tiangolo.com/tutorial/testing/)；可從本機 `/docs` 檢查實際結構。
