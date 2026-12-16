# ScamSentinel Demo

Demo 快速切換：先執行 `安裝Demo工具.cmd` 安裝手機工具，再啟動後端與 `Demo控制台.cmd`。提供包裹正常／可疑、銀行本人有／無交易四組案例。操作方式見 [Demo 情境控制台](docs/Demo情境控制台.md)。

更新：2026-10-23。已實作 CAI、共用記憶與獨立 DAI ReAct。案例庫為模擬資料；流程測試不等於風險評分品質已驗證。

2026-10-24 新增 Android 行動介面與本機 API：手動送審、執行進度、補充選項、雙軸結果與歷史恢復。啟動與驗證方式見 [行動介面 Demo](docs/行動介面Demo.md)。行動 API 是單使用者版本，並未修正前輪已知的評分漏判。

## 啟動

在專案目錄執行 `uv sync --python 3.12`，確認 Ollama 服務與 `qwen2.5:7b`、`nomic-embed-text:latest` 已安裝。雙擊 `啟動Demo.cmd`，或執行 `uv run scamsentinel`。

若要優先使用 Gemini，在 `data/gemini_keys.txt` 每行放一支金鑰，然後重新啟動服務或桌面程式。依檔案順序嘗試；失敗的金鑰暫停 60 秒，再依序嘗試下一支；全部不可用時使用本機 Ollama。可用 `GEMINI_MODEL` 指定模型，預設 `gemini-3.5-flash`。金鑰檔在已忽略的 `data` 目錄，請勿放入版控或分享。使用 Gemini 時，模型輸入會傳送到 Google API；對話與報告仍保存在本機 SQLite。Gemini 額度按 Google 專案計算，同專案多支金鑰共用額度。RAG 的 `nomic-embed-text` 仍在本機執行，所以 Demo 全程都要啟動 Ollama。[Google 額度說明](https://ai.google.dev/gemini-api/docs/rate-limits)、[模型清單](https://ai.google.dev/gemini-api/docs/models)。

預設 Ollama 位址為 http://localhost:11434；桌面視窗的位址與模型欄位是本機備援設定。沒有假對話模式或離線假分數。桌面是 Python/PySide6 應用，尚未打包獨立 EXE。

手機後端已在執行時，更新金鑰檔後可雙擊 `重啟手機服務.cmd`；它會確認沒有執行中的評估、停止舊後端，再以原本的 8787 埠啟動。

## Demo 操作

隊友操作手機時，先雙擊 `Demo一鍵啟動.cmd`，照 [現場操作卡](docs/Demo操作卡.md) 的四個步驟執行。

1. 在「個人資料」填寫並保存常用管道，例如 LINE,SMS。留白表示未知。
2. 在「DAI 送審」貼上訊息，選擇 Demo 通知來源（模擬手機 packageName），按送審。
3. 查看訊息威脅與情境各 1–10 分、理由及程式計算的低／中／高。下方可檢查案例、相似度與版本紀錄。
4. 若情境不足，頁面呈現問題與選項；也能自由回答。最多追問一輪。略過或不確定不會被補成中風險。
5. 補充資料只屬於本次評估，不寫 Profile。威脅結果保留，不因情境補充重新跑 RAG。
6. 關閉重開，可從同一 Session 的評估清單讀取報告或接續待補充評估。
7. 對話入口也能要求 CAI 送審；CAI 只能委派 DAI，不能直接呼叫 DAI 內部 Skill。CAI 可讀同一 Session 的評估報告。

## 結構與隔離

- CAI：Planner → Executor → Observation → Replanner；一個 Session 一份目前 task。
- DAI：獨立 LangGraph ReAct → Skill → Observation → ReAct；沒有獨立 Planner/Replanner。
- DAI Skill 分為 `dai/skills/context/SKILL.md` 與 `dai/skills/threat/SKILL.md`。Skill 載入各自提示詞；可執行動作由程式白名單限制。
- 情境 Skill 使用常用管道、來源比對與本次補充問答；年齡、職業、投資經驗不作為交易矛盾證據。僅來源符合使用習慣時只評管道一致性，沒有相關事實且來源無法支持一致性時提出問題。威脅 Skill 讀編號正文與檢索案例，不讀 Profile。
- DAI 不取得 CAI 工具，不修改 CAI 的 task、Profile 或摘要；由評估服務保存報告。
- 共用 SQLite：Session、Profile、assessments 與 embedding_cache。評估 ID 由程式產生並綁定 Session；更新使用 revision 驗證。
- 不提供多使用者 API 或任意節點自動當機恢復。執行中斷可保留已保存紀錄，但不能把未完成當完成。

## 評估規則

兩軸均為整數 1–10；只有兩份有效結果才計算矩陣。情境低／中／高三列分別為：低中高、低中高、中高高；欄為訊息威脅低／中／高。分段為 1–3、4–6、7–10。

只有來源 APP 這類背景時，已相符只能支持管道一致性，分數上限 3；未列為常用不當成事件矛盾，沒有本次相關補充時回傳資訊不足。中高情境分數必須引用 supplement 並列出 inconsistencies；known_facts 由程式從引用事實還原，不接受模型編造內容。

模型仍可能寫出不充分或混淆兩軸的理由；程式能驗證資料引用與分數範圍，不能保證自然語言論證正確。尚需真實資料集與人工標註驗證。

威脅 Skill 只輸出原文片段 ID，程式還原原文引用。格式、片段 ID 或案例 ID 無效時最多修正一次，錯誤與可取得的原始無效輸出保存於 Assessment.diagnostics；服務錯誤不重試。情境補充後只重新評估情境，不重跑已完成的威脅評估。ReAct 最多 6 次決策；正文上限 12000 字，補充上限 2000 字。

v2.1 威脅輸出先辨識 requested_actions；明確的憑證交付、外部APK搭配敏感權限、遠端控制、異常轉帳或點數付款，與低於7分的已完成結果視為不一致，進入一次修正流程。這依賴模型的行動分類，不是關鍵字加分。

結構與引用驗證不等於語意保證：片段真實存在仍可能不支持模型理由，行動也可能分類錯誤，supplement 可能無關，需繼續人工抽查。診斷紀錄可能含本次正文，與評估一樣保存在本機資料庫，不應公開上傳。

## RAG 與模擬資料

`src/scamsentinel/dai/cases.json` 是 6 筆明確標記的模擬資料，含正常與詐騙近似通知。使用既有 nomic-embed-text 與純 Python 餘弦比對 Top-3，資料規模小，沒有新增向量資料庫依賴。

案例向量按模型位址／名稱與案例內容雜湊快取；變更案例會重建。若在同一名稱下替換 Embedding 模型權重，需清除 embedding_cache 後重建，目前未自動偵測權重替換。模型是否適合繁體中文仍需資料驗證。

相似度只用於排序，沒有以未校準的固定閾值當成風險判斷，也不換算成分數。LLM 必須判斷案例是否相關，並引用實際提供的案例 ID。真實資料尚未匯入；替換資料時須一併更新真實來源標記與版本，不把模擬案例冒充真實命中。

## 測試

```powershell
uv run pytest -q
uv run python scripts/smoke_dai_live.py
uv run python scripts/smoke_dai_followup.py
```

單元測試使用受控模型回覆、真實 LangGraph 與臨時 SQLite；live scripts 使用真正的本機模型及 Embedding。合成測試報告可見 docs/，不含使用者私人資料。

本次驗收結果與限制見 [第二段驗收](docs/第二段驗收.md)。

資料保存於 `data/scamsentinel.sqlite`，可用 SCAMSENTINEL_DATA 指定目錄。不要提交個資資料庫。對話摘要每 10 則 user/assistant 訊息更新，原文保留。Profile 目前由表單保存。
