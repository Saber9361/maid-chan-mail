# 女僕醬郵件系統（Maid-chan Mail System）

致敬《櫻花莊的寵物女孩》赤坂龍之介所開發的自律型郵件代理程式 **「女僕醬（メイドちゃん）」**。

## 核心特色

- **真實信箱收發（IMAP / SMTP）**：零外部依賴，內建 Gmail / Outlook / QQ / 163 / iCloud 一鍵預設，支援手動同步與背景定時輪詢。
- **主人審批模式**：所有來信先由女僕醬判斷優先級（緊急 / 一般 / 雜訊）、向主人吐槽匯報並代擬回信草稿；主人可編輯草稿、下達語氣修改指示、重新生成，確認後再真正透過 SMTP 寄出。
- **可插拔角色 & Live2D 接口**：
  - 內建原作人設 **女僕醬（メイドちゃん）**（附滑鼠眼動追蹤、眨眼與 6 種表情的互動立繪）。
  - 內建 **原神・芙寧娜** 擴展模板與標準 Live2D WebGL 接口（支援 Cubism 4 `.model3.json` / Cubism 2 `.model.json`）。
  - 將下載的 Live2D 模型放進 `models/` 目錄後，系統會自動掃描並在「角色 / Live2D 管理」介面中一鍵掛載與切換。

## 快速啟動

```bash
cd /Users/jerry/.mirasim/assistants/maid-chan-mail
python3 server.py
```

啟動後在瀏覽器開啟：`http://127.0.0.1:8765`

## 如何替換成原神或其他 Live2D 角色

1. 將 Live2D 模型資料夾（包含 `.model3.json`、`.moc3`、貼圖與動作檔）放進 `models/` 目錄，例如：`models/furina/furina.model3.json`。
2. 開啟網頁右上角 **「🎭 角色 / Live2D 管理」**。
3. 在「本地掃描到的 Live2D 模型」選單選擇剛放入的模型，自訂角色名稱、對你的稱呼（如「旅行者」）、人設 Prompt 與 `emotionMap`（情緒對應的 Expression / Motion 名稱）。
4. 點擊 **「儲存並套用角色」** 即可即時切換！
