# hepta2obsidian

把 Heptabase「Export all data」備份轉成 Obsidian vault 的單檔腳本。
Python 3.9+,純標準函式庫,無任何相依套件。

```bash
python3 hepta2obsidian.py <備份資料夾> [-o 輸出vault] [--dry-run] [--verbose]
                          [--strip-title-heading] [--skip-insights]
```

- `<備份資料夾>` 需包含 `markdown-export/` 與 `All-Data.json`(也容忍六個匯出資料夾直接放在頂層的備份)。
- `-o` 省略時輸出到備份旁的 `<備份資料夾名>-vault`。
- `--dry-run`:跑完整 pipeline、只印統計報告,不寫任何檔案。
- `--verbose`:報告中的明細清單完整列出(預設每類最多 10 筆)。
- `--strip-title-heading`:卡片 body 開頭的 `# 標題` 若與檔名相符則移除(預設保留,忠實轉換)。
- `--skip-insights`:不轉換 AI 生成的 insight(指向它們的連結會退化成純文字並列入報告)。

## Vault 佈局(Zettelkasten:資料夾分「功能」不分主題)

| 來源 | 輸出 | 說明 |
|---|---|---|
| `Card Library/*.md` | `Notes/` | 卡片 = 永久筆記,扁平 |
| `Journal/YYYY-MM-DD.md` | `Journal/` | 每日筆記,檔名不變 |
| `Highlight/*.md` | `References/` | 文獻筆記;能解析來源時補上 `source:` frontmatter |
| `Insight/*.md` | `Inbox/` | AI 生成單句,當 fleeting notes |
| `Text Element/*.md` | (內嵌 canvas) | 只有「被其他筆記連結」的才落地成 `Inbox/` 筆記 |
| 白板(`All-Data.json`) | `Canvas/*.canvas` | 幾何/連線/分區只存在 JSON,故由 JSON 生成 |
| PDF/圖片/影音 | `Attachments/` | `Card Library/` 的 binaries + 各 `*-assets/` 全數集中 |

## 已確認的設計決策

1. **Highlight 維持獨立筆記**(不併入來源),原有 `![[…]]` embed 一對一改寫。
2. **Tag 只留 frontmatter,並無條件消毒成 Obsidian 合法 tag**。Obsidian 1.4+ 會把含空格的 tag 從空格切成兩個(例:`為你自己學 Rust` 變 `為你自己學` + `Rust`),且只接受字母、數字、`_`、`-`、`/` 與非標點 Unicode(CJK 可)。故 tag 內空白一律移除(`為你自己學 Rust` → `為你自己學Rust`);常見程式語言/框架透過 `PROGRAMMING_TAG_MAP` 對應成慣用乾淨形式(`C++`→`cpp`、`C#`→`csharp`、`Node.js`→`nodejs`、`.NET`→`dotnet` …,完整表見腳本頂部);`_ - /` 與所有非 ASCII(CJK、全形標點、emoji)原樣保留;其餘 Obsidian 擋掉的 ASCII 標點/符號(`# + . & ( ) %` …,連 `+` 都不收)直接移除。**關鍵安全網:若某 tag 需要這種移除、卻不在 `PROGRAMMING_TAG_MAP` 中,報告(含 dry-run)會以 `WARNING` 完整列出該 tag,提醒你把它加進對照表以免丟語意**(例如 `資料&演算法` → 移除成 `資料演算法` 並警告)。消毒後變空則丟棄、同卡內撞名者去重,皆計數。

`PROGRAMMING_TAG_MAP` 內建對照(可自行擴充):

| 原 tag | → | 原 tag | → | 原 tag | → |
|---|---|---|---|---|---|
| `C++` | `cpp` | `C#` | `csharp` | `F#` | `fsharp` |
| `Q#` | `qsharp` | `Objective-C++` | `objcpp` | `.NET` | `dotnet` |
| `.NET-Core` | `dotnet-core` | `ASP.NET` | `aspnet` | `ASP.NET-Core` | `aspnet-core` |
| `Node.js` | `nodejs` | `Next.js` | `nextjs` | `Nuxt.js` | `nuxtjs` |
| `Vue.js` | `vuejs` | `React.js` | `reactjs` | `Angular.js` | `angularjs` |
| `Ember.js` | `emberjs` | `Express.js` | `expressjs` | `Backbone.js` | `backbonejs` |
| `Three.js` | `threejs` | `D3.js` | `d3js` | `Socket.IO` | `socketio` |
| `C++11/14/17/20/23` | `cpp11…` | | | | |若 JSON `tagList` 有 `parentTagId` 階層,先映射成巢狀 tag `parent/child` 再消毒。全程只動 `tags:` 區塊的列項,不碰其他 YAML property 值(值可能含任意 markdown)。
3. **功能型資料夾**(上表),夾內扁平。
4. **Insight → Inbox/、Text Element 內嵌成 canvas text node**;Text Element 被連結時自動保留筆記檔以免斷鏈。

## 連結與檔名(SCHEMA.md「Filename & title edge cases」的落實)

- **不從 title 反推檔名**。一律讀取 `.md` body 裡實際的 link target,先 URL-decode、相對於檔案所在資料夾解析,作為 source-of-truth key。
- **一份全域 old-path → new-name 對照表**,所有連結/embed 統一經由它改寫;每個目標只消毒一次。
- 消毒政策:OS/Obsidian 禁用 ASCII(`\ / : * ? " < > |`)與 wikilink 危險字元(`# ^ [ ]`)換成對應全形字;**全形 CJK 標點與 `→` 合法,一律保留**;NFC 正規化(macOS 磁碟是 NFD,連結字串通常是 NFC,兩側都正規化後比對);檔名 stem 上限 200 UTF-8 bytes;空/退化標題 → `Untitled`。
- 碰撞 dedupe:確定性排序後補 ` 1`、` 2` 後綴,.md 與附件各佔一個 vault 全域命名空間(Obsidian wikilink 以 basename 解析)。
- `[文字](路徑)` → `[[新名]]`;文字與新名只差消毒時不留 alias,真正自訂文字才產生 `[[新名|別名]]`(別名中的 `| [ ]` 會換成全形以免弄壞語法)。連結文字含 `[方括號]`(一層巢狀)或 Heptabase 跳脫的 `\[ \]`(真實標題常見,如 `[為你自己學 Rust] …`)regex 都支援;計算 alias 與 `--strip-title-heading` 比對前會先還原 markdown 跳脫(`\[`→`[`),body 內的 heading 則原樣保留(Obsidian 自己會渲染跳脫)。
- 程式碼 fence 與 inline code 內的「連結」不改寫;`<https://…>` autolink 與外部 URL 不動;frontmatter 內容原樣保留(不改寫其中的連結)。

## Canvas 對應

| Heptabase(All-Data.json) | Obsidian Canvas |
|---|---|
| `cardInstances` / `pdfCardInstances` | `file` node(x/y/width/height 取整) |
| `textElements` | `text` node(ProseMirror→Markdown);被連結者改 `file` node |
| `mediaElements` | `file` node(`fileId`→`files.name`→實體檔);有 `link` 則 `link` node |
| `highlightElementInstances` / `insightInstances` / `journalInstances` | `file` node,解析不到退化成 `text` node |
| `webCardInstances` | `link` node(webCard.url) |
| `whiteboardInstances`(`containerId` == 本板) | `file` node 指向子白板 `.canvas` |
| `sections` | `group` node(先輸出,墊在內容下層) |
| `connections` | edge:`beginPos/endPos`→`fromSide/toSide`、`endStyle:"none"`→`toEnd:"none"`、description→label、顏色對應 `1–6` |

- **JSON 物件 ↔ 匯出檔案的配對**(canvas file node 需要):依序嘗試「stem 完全相符 → Heptabase 碰撞後綴 `標題 N` → 匯出端截斷(stem 是標題的前綴)→ 寬鬆比對(兩側剝除禁用字元與其全形對應後比對)」,每個檔案只被認領一次、順序確定。配不到的物件退化成 `text` node(內容由 ProseMirror 渲染),數量列入報告——**不會無聲消失**。
- trashed 物件(`isTrashed`)一律略過:其 markdown-export 檔案由「live 物件先認領、trashed 物件認領剩餘檔案」的順序排除,避免同名誤殺;指向被排除檔案的連結退化成純文字並列入報告。
- `connections.controlPoints` 與 `sectionObjectRelations` 在 Obsidian Canvas 無對應(group 靠幾何包含),捨棄並計數。
- 找不到 JSON 記錄的白板 `.md`(理論上不該發生)會用其物件清單排成 grid 的 fallback canvas,列入報告。

## 假設(樣本未涵蓋、依 SCHEMA 推定)

- `whiteboardInstances` 語意採「`whiteboardId` 是被嵌入的子白板、`containerId` 是所在容器」;板 B 的 canvas 取 `containerId == B` 的記錄。若實際備份相反,子白板 node 會缺席(但每個白板自身的 .canvas 都在,資料不丟失),報告會顯示 nested whiteboard 數量供核對。
- `journalInstances` 欄位形狀未見過,嘗試 `date`/`journalId` 兩種鍵,失敗退化 text node。
- Insight 檔名 = 內容句子去尾端句點(樣本觀察),配對時兩側都做此處理。
- ProseMirror 渲染器只用於「沒有 markdown-export 對應」的內容(canvas text node、連線 label、fallback);筆記 body 一律以 markdown-export 的渲染結果為準。

## Idempotency 與安全性

- 同一份輸入重跑,輸出 byte-for-byte 相同(命名/排序全部確定性;以 sha256 驗證)。
- 只覆寫、**永不刪除**:來源變動後重轉請用全新的 `-o` 目錄,避免殘留舊檔。
- 不會建立 `.obsidian/`;用 Obsidian「Open folder as vault」開啟即可。

## 測試

```bash
python3 tests/edge_test.py
```

自建一份合成備份,涵蓋:CJK/假名與全形標點檔名、Obsidian 禁用字元、碰撞後綴、>200 bytes 長標題截斷、NFD 磁碟檔名 vs NFC 連結、**含空格的 CJK tag(書名當 tag)去空格、程式語言 tag(`C++`→`cpp` 等)經 `PROGRAMMING_TAG_MAP` 映射、未對應的特殊字元 tag(`資料&演算法`)觸發 `WARNING`**、**markdown 跳脫 `\[ \]` 標題的保留與連結 alias 還原**、tag 階層、nested whiteboard、trashed 卡片排除、text element 升格/內嵌、半形↔全形標題寬鬆配對、edge 端點消失時的丟棄——並驗證重跑 byte-level idempotent。
