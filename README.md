# rounds-brief：交班晨報

下班前用醫院信箱寄一封主旨含 `[交班]` 的信到 Gmail（病人清單寫在內文或附 `.txt` 檔皆可） → Mac mini 自動以 Claude（opus）＋ Codex（gpt-6.2-sol）
獨立分析、Claude 整合 → 寫入 Obsidian `Medicine/Daily_Rounds/<日期>.md` → 05:00 由 Mail.app 寄到醫院信箱。

獨立程序，不經過 Hermes gateway。`~/.hermes-email/SOUL.md` 加了規則 0：主旨含「交班」的信 email gateway 不處理
（備份：`SOUL.md.bak-20261210`）。

## 排程（launchd）
- `com.morgan.rounds-brief.poll`：每 5 分鐘透過 Mail.app（Google 帳號，與寄信同一個）唯讀收件匣並分析
- `com.morgan.rounds-brief.send`：05:00 寄出晨報日期 <= 今天、尚未寄出的晨報（分析未完成最多等 90 分鐘）
- `com.morgan.rounds-brief.remind`：每天 16:00 在既有 Discord 狀態通知頻道提醒從醫院寄交班資料。
- 05:00 後若才收到或完成分析，或寄信失敗，輪詢會在待寄工作均處理完後自動補寄；寄送程序共用鎖避免同時重複寄送。
- 收信時間 < 05:00 → 當天晨報；>= 05:00 → 隔天晨報

## 共用設定（唯讀）
- 收信：Mail.app，不需 Gmail 應用程式密碼；寄件人白名單讀 `~/.hermes-email/.env` 的 EMAIL_ALLOWED_USERS（只讀這一個值）
- Gmail 帳號：以 `local_config.json` 的 sender 比對 Mail.app 帳號
- 收件者：`~/medical-answer-email-workflow/local_config.json`；寄信用該專案的 `medmail.mail.MacOSMailAdapter`
- Discord 狀態通知（不含臨床內容）：`~/.hermes/.env` 的 DISCORD_BOT_TOKEN

## 防呆
身分證字號、病歷號、`姓名：` → 擋下，不送任何 AI，05:00 晨報與 Discord 會通知。`ROUNDS_ID_GUARD=0` 關閉。

## 指令（Hermes venv python）
```sh
PY=~/.hermes/hermes-agent/venv/bin/python
$PY rounds_brief.py status
$PY rounds_brief.py analyze-file <handoff.txt> --workdir <暫存資料夾>   # 試跑，不寄信
$PY rounds_brief.py send --no-wait                                     # 手動補寄
$PY -m unittest discover -s tests -v
tail -f data/events.log
```

## 報告長度（2026-12-10 使用者要求）
每床最多約 6 行／150 字，不附連結與參考資料清單；信件只放精簡報告。兩個引擎的原始分析只留在 Obsidian 附錄。

## 更新診斷（2026-12-10 使用者要求）
主要用途之一：每床輸出「更新診斷」英文編號清單（純文字，可直接貼病歷）+「修改」差異（+新增、↑特異性、?建議確認）。不刪原診斷；格式規則在 `DX_RULES`（rounds_brief.py 內 prompt）。
- 寫法範例：`style/diagnosis_examples.txt`（由使用者 12/2 寄的「學長出院診斷.txt」挑選，去日期、修錯字、縮寫全展開）。改範例檔即可調整風格。
- 診斷一律全文、禁止縮寫（使用者要求）。`diagnosis_abbreviations()` 檢查編號診斷行，殘留縮寫時由 Claude 只修診斷行再檢查一次（標題數不符就保留原版）。
- 版面（使用者要求）：程式從 AI 輸出抽出診斷清單（`split_diagnoses`）與注意／追蹤／出院條件（`clinical_summary_entries`），集中在報告最上方「🛏️ 逐床查房重點」，每床一框，固定四項：1. 診斷　2. 該注意事項　3. 建議追蹤的檢驗／檢查　4. 出院條件（信件純文字框線、HTML 藍框、Obsidian 程式碼區塊）。下方「🩺 逐床分析」可用簡寫。

## 交班範本（2026-12-23）
`style/handoff_template.txt`（已寄到醫院信箱，主旨「範本：每日交班清單欄位」）。每床一段，床與床之間空一行：
```
806
*. Community acquired pneumonia, right lower lobe
抽血：12/21 Cr 2.1, K 5.6 → 12/23 Cr 1.7, K 4.8
檢查：12/20 blood culture: no growth
用藥：ceftriaxone 2 g IV qd (12/20~)
生命徵象：T 37.2 BP 128/76 HR 88 RR 18 SpO2 96% RA
進食：／活動：／管路：／備註：
```
- 床號與 `*. ` 診斷必填；其餘欄位選填，沒寫的欄位模型不推測。
- 抽血、檢查寫日期並列兩次以上，模型才判斷趨勢。
- 不寫姓名、病歷號、身分證字號（防呆會擋下整封信）。

## 分析提示詞（2026-12-23 改為嚴格版）
只改 `ANALYSIS_PROMPT`（Claude、Codex 共用）；`SYNTHESIS_PROMPT`、`ABBREV_FIX_PROMPT`、`DX_RULES` 未動。輸出格式不變。
- 嚴格規則 11 條：有依據才寫、不可捏造、逐床必查（劑量與腎肝功能、檢驗異常與用藥對應、交互作用與風險、抽血趨勢）、確定程度、治療方向具體、床位不可遺漏、每床 150 字、只輸出逐床內容等。
- 病人清單欄位說明：告訴模型範本各欄位對應哪些判斷。

## 出院條件（2026-12-23）
每床「出院條件」一行（程式只抓這一行，點與點用「；」分隔），最多 3 點，只挑最卡住出院的條件。依通用清單逐項檢查：
1. 臨床穩定（退燒、生命徵象、血氧、意識）　2. 檢驗趨勢　3. 治療轉換（IV → PO、胰島素點滴 → 皮下注射）　4. 出院用藥（腎肝功能劑量、交互作用、抗凝血劑）　5. 待追結果　6. 管路與功能（進食、下床）　7. 追蹤安排

每點標示狀態：✅ 已達到（附數據）、⏳ 尚未達到（寫原因）、❓ 資料不足。交班沒寫生命徵象／進食／活動／管路時，最多合併成一點「❓需補：…」。疾病別條件（肺炎、心衰竭、GI bleeding 等）尚未加入。整合提示詞只寫「出院條件：最多 3 點」，✅⏳❓ 格式能否保留待實際報告確認。

## 主旨規則
- 以「交班」開頭即可（`[交班]`、`交班`、`Fwd: 交班` 皆可）。
- 含「即時／立即／馬上」→ 分析完立刻寄回（報告日期 = 當天）；否則 05:00 寄。
- 收件匣與垃圾郵件都會檢查（醫院信曾被 Gmail 判為垃圾郵件）。
