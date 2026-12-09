# Live2D 模型存放目錄

將你下載的 Live2D 模型資料夾（支援 Cubism 4 `.model3.json` 與 Cubism 2 `.model.json`）直接放進這個目錄即可！

範例目錄結構：
```text
models/
└── furina/
    ├── furina.model3.json
    ├── furina.moc3
    ├── furina.physics3.json
    ├── textures/
    └── motions/
```

放好之後：
1. 重新整理網頁，點右上角 **「角色 / Live2D 管理」**
2. 系統會自動掃描 `models/` 下的 `.model3.json` 檔案並出現在下拉選單中
3. 選擇模型並設定情緒映射（`idle` / `happy` / `smug` / `annoyed` / `shy` / `serious`），即可一鍵切換！
