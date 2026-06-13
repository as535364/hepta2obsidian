# hepta2obsidian — 設計規格(rewrite)

> 狀態:已通過 brainstorming,待落實作計畫(writing-plans)。
> 日期:2026-06-13。語言:Python 3,**純標準函式庫**。

## 0. 目標與背景

把一份 **Heptabase「Export all data」備份**轉成一個 **Obsidian vault**。

> **本次的實際轉換目標(canonical input)**:`/Users/as535364/Downloads/Heptabase-Data-Backup-2026-06-12T16-30-58-875Z`(614 卡真實備份)。
> 預設輸出 = `…-2026-06-12T16-30-58-875Z-vault`。`heptabase-sanitized-sample/` 從此**只當單元測試 fixture / 結構參考**,不是轉換對象。
> 程式仍以 `BACKUP_DIR` 參數驅動 + 自動偵測版面(§0.0),**不寫死任何路徑**。

- 輸入:備份資料夾路徑 + `All-Data.json`。**不可寫死樣本路徑。**
- 輸出:一個 Obsidian vault 資料夾(預設 `<BACKUP_DIR>-vault`)。
- 樣本(`heptabase-sanitized-sample/`)文字/檔名/UUID 是假的,但**欄位名、型別、enum、關聯、ProseMirror node 種類、x/y 幾何、時間戳是真的**。

### 0.0 ⚠ 輸入版面有兩種(已用真實備份校準,必須自動偵測)
**真實備份**與**樣本**的資料夾版面**不同**,轉換器要兩種都吃:

| | markdown 資料夾位置 |
|---|---|
| **真實備份**(`Heptabase-Data-Backup-…/`) | **直接在 BACKUP_DIR 根**:`Card Library/` `Journal/` `Highlight/` `Insight/` `Text Element/` `Whiteboard/` 與 `All-Data.json` 並排;另有一個頂層 `README - How to export all data….md` |
| **樣本**(`heptabase-sanitized-sample/`) | 包在 `BACKUP_DIR/markdown-export/` 底下 |

**偵測規則**:若 `BACKUP_DIR/markdown-export/` 存在 → markdown 根 = 它;否則 markdown 根 = `BACKUP_DIR`。只處理上述**已知子資料夾**;**忽略 markdown 根的散落 .md**(如頂層 README)。

### 0.1 真實備份規模(已校準,供測試/容量參考)
`cardList` 614(trashed 33)、`highlightElements` 805(trashed 1)、`journalList` 58、`insights` 35、`whiteBoardList` 32(trashed 0)、`cardInstances` 449、`connections` 240、`whiteboardInstances` 33、`sections` 47、`tagList` 20、`cardTagList` 728、`pdfCards` 245、`files` 655(image 400 / application(PDF) 245 / video 6)。`All-Data.json` 23MB。`content` 為 **JSON-encoded string**。

### 0.2 本次重寫的兩個硬性改善目標(使用者明確點名的「舊版不好」)

### 0.1 本次重寫的兩個硬性改善目標(使用者明確點名的「舊版不好」)
1. **檔名不可用全形 lookalike**(舊版 `A|B #tag [x]`→`A｜B ＃tag 【x】`、`[…]`→`【…】`,使用者嫌醜)。→ 用真正消毒(非法 ASCII → 空格)。
2. **架構不可是單檔 1398 行**。→ 多模組、單一職責、可獨立測。

### 0.3 順帶修正的舊版 bug(非使用者指定,但實打實)
- 舊版除了從 JSON 真幾何產 canvas,還從 `markdown-export/Whiteboard/*.md`(無座標)**多產一張 `grid-0000` 假網格 canvas**。→ 新版 **canvas 只吃 All-Data.json**。
- 舊版 ProseMirror 渲染爛(flat list-item 變空 bullet `- \n\n 文字`、numbered list 數字亂跳)。→ 重寫 PM renderer。

---

## 1. 已拍板的設計決策(brainstorming 11 題)

| # | 主題 | 決策 |
|---|---|---|
| Q1 | 內文來源真相 | **混合**:`markdown-export/` 為 card/journal/highlight 內文主來源;`All-Data.json` 補 metadata / highlight 來源 / property 型別 / 幾何 / tag 階層 / 連線;**PM renderer 只當「無 markdown-export 對應」的 fallback**(canvas text node、connection label、退化情況) |
| Q2 | Vault 結構 | **功能型 Zettelkasten,夾內扁平**:`Notes/`(卡片)`Journal/` `References/`(highlight)`Canvas/` `Attachments/` `Inbox/`(insight + 被連到的 text element) |
| Q3 | Highlight | **獨立筆記到 `References/`**,原 `![[...]]` embed 一對一改寫;可選 `source:` frontmatter 指回來源 |
| Q4 | Tag 呈現 | **frontmatter 原生 Obsidian tag**;`tagList.parentTagId` 階層 → nested tag `parent/child`;不轉資料夾 |
| Q5 | Tag 字元消毒 | **三層**(見 §4):alias 表(語意保留)→ 限定式 transliteration → strip + WARNING;**空白 → dash**;nested `/` **逐段**消毒;**報告列出所有「非原樣套用」的 tag 之 before→after** |
| Q6 | 檔名非法 ASCII | **換成空格**(全形標點 `：，？（）！…` 與 `→` U+2192 一律保留) |
| Q7 | Insight | **`Inbox/`** fleeting note;`--skip-insights` 可整批不轉(被跳過的連結退化純文字 + 計數) |
| Q8 | Text Element | **預設內嵌成 canvas text node**;**只有被其他筆記連結到的才額外落地成 `Inbox/` 筆記**(需連結預掃 phase) |
| Q9 | 白板 | **完整 Obsidian Canvas(`.canvas`)**,只吃 `All-Data.json` |
| Q10 | 標題 H1 | body 開頭 `# Title` **預設保留**;`--strip-title-heading` 可移除 |
| Q11 | 附件 | **複製所有存在的 binary** 進 `Attachments/`,引用一併改寫 |

---

## 2. 工程鐵則(使用者本次硬需求,不可違反)

- **Idempotent**:同輸入重跑 **byte-for-byte 相同**。命名/排序/iteration 全程確定性;以 sha256 自檢(`--verbose` 印)。
- **`--dry-run`**:跑完整 pipeline、印報告、**不寫任何檔**。
- **只覆寫、永不刪除**。來源變動請轉新的 `-o` 目錄。
- **略過所有 `isTrashed` 物件**;對應的 markdown-export 檔也排除(見 §7 認領順序,避免誤殺同名 live 卡)。
- **純標準函式庫**;Python 3。
- **不建 `.obsidian/`**(用 Obsidian「Open folder as vault」開)。
- 防禦性處理「樣本沒出現但 SCHEMA/handoff 有記載」者:CJK + 特殊字元檔名、空 section / 空白板、ProseMirror 各種 node、NFD↔NFC。
- 編碼/FS:**NFC 正規化**;讀檔 `utf-8-sig`(容 BOM);寫檔 `newline=""`;跳過 `.DS_Store`、`._*`。

### CLI
```
python3 hepta2obsidian.py BACKUP_DIR [-o OUT] [--dry-run] [--verbose] \
                          [--strip-title-heading] [--skip-insights]
```
`-o` 預設 `<BACKUP_DIR>-vault`。

---

## 3. 架構(模組)

CLI 仍是 `python3 hepta2obsidian.py BACKUP_DIR …`,但邏輯拆成小模組:

```
hepta2obsidian.py     進入點:argv 解析、偵測 markdown 根(markdown-export/ 或 BACKUP_DIR,§0.0)、orchestrate pipeline、退出碼
h2o/
  __init__.py
  model.py            載入 All-Data.json(string/object content 兩種)、entity 索引、isTrashed 標記
  scan.py             P1 連結預掃 → text-element 落地清單 + 全域連結目標集合
  names.py            檔名消毒(→空格)、NFC、UTF-8 byte cap(200)、全域 rename map、碰撞 dedupe、兩命名空間
  tags.py             ALIAS 表 + 三層 sanitize_tag、nested `/` 逐段、before→after 記錄
  links.py            連結/embed 改寫(wikilink pass→md-link pass、code-fence/inline-code/frontmatter 安全)
  prosemirror.py      PM→markdown(fallback only);pm_to_text(未知 node)
  notes.py            card/journal/highlight/insight/text-element → 各目標夾
  matching.py         JSON 物件 title ↔ 匯出檔名 配對(live 先認領、trashed 認剩餘)
  canvas.py           whiteboard → .canvas(只吃 All-Data.json)
  attachments.py      複製所有 binary、改寫引用
  report.py           計數、WARNING(不截斷)、tag before→after 全量表
```
每模組:單一職責、明確介面、可獨立測。

---

## 4. Tag 消毒(§Q5 詳規,已用 code 實跑驗證)

### 4.1 已查證的 Obsidian tag 規則(附來源,第一手 + 官方)
- 允許字元:**字母、數字、`_`、`-`、`/`(nested)、常見非 ASCII Unicode(CJK / 全形 / emoji)**。官方 help:<https://obsidian.md/help/tags>
- **不允許空白**(1.4+ 會把含空格的 tag 切成多個);官方版主明言「We don't support multi word tags」:<https://forum.obsidian.md/t/1-4-frontmatter-and-properties-tags/67146>
- **擋掉 ASCII 標點/符號**(`# + . & ( ) %` 等,連 `+` 也擋):<https://forum.obsidian.md/t/support-special-characters-in-tags-etc/71870>
- **雙引號救不了 tag**:YAML 引號只影響「語法層 / 字串-數字辨別」,parse 完字串值不變,Obsidian 仍對該值套 tag 規則。引號「mostly no difference」:<https://forum.obsidian.md/t/is-there-a-difference-for-using-quotation-marks-in-frontmatter/43508>;obsidian-linter 反而主動移除 frontmatter tag 裡的 `#`(因為無效)。
- 官方文件字元清單不準:<https://github.com/obsidianmd/obsidian-help/issues/816>

### 4.2 業界做法(deep-research 結論,高信心 3–0)
標準做法 = **維護一張 alias/slug 對照表**(slug 與顯示名分離),而非 strip。GitHub Topics、GitHub Linguist 都這樣;官方 obsidian-importer 反而沒做(只把空格換連字號 → `C++` 仍壞)。

第一手拉到的真實 slug(可重現):
- **Linguist `languages.yml`**:`C#`→`csharp`、`C++`→`cpp`、`F#`→`fsharp`、`Q#`→`qsharp`、`Objective-C`→`objc/objectivec`、`Objective-C++`→`objc++/objectivec++`(注意這 alias 仍帶 `++`)、`Visual Basic .NET`→`vbnet`
- **GitHub Topics**:`.NET`→`dotnet`、`ASP.NET`→`aspnet`、`Node.js`→`nodejs`、`Next.js`→`nextjs`、`Socket.IO`→`socket-io`、`C++`→`cpp`(+ `cpp11/14/17/20`)
- 規律:`#`→`sharp`、`++`→`pp`、`.`/空格 → 去掉

### 4.3 sanitize_tag 演算法(逐段)
輸入單一 tag 字串:
1. **NFC** 正規化、去頭尾空白。
2. **以 `/` 切段**(nested);對**每一段**做 3–7;再以 `/` 接回。
3. **Layer 1 — alias 表**(whole-segment、大小寫不敏感)。命中 → 該段 = 對照值,status `map`。
4. **Layer 2 — 限定式 transliteration**(僅當「字母後綴」):
   - `(?<=\w)\+\+` → `pp`(`C++`→`Cpp`)
   - `(?<=\w)#` → `sharp`(`C#`→`Csharp`;`#hashtag` 開頭 `#` 不符 → 不展開,留給 Layer 3 丟棄)
5. **空白 → `-`**(dash)。
6. **Layer 3 — strip**:丟棄其餘非法字元(保留:ASCII 字母數字、`_ - /`、所有非 ASCII)。collapse 連續 `-`、strip 頭尾 `-`。
7. 段為空 → 該段丟棄;整個 tag 全空 → 整個 tag 丟棄(計數)。
8. **status**:`map` / `translit` / `dashed` / `strip`(有丟字 = 語意有損)/ `clean`。

### 4.4 ALIAS 種子(精簡常見語言/框架,取自 Linguist/Topics)
`c++→cpp, c#→csharp, f#→fsharp, q#→qsharp, objective-c→objc, objective-c++→objcpp,
.net→dotnet, asp.net→aspnet, vb.net→vbnet, node.js→nodejs, next.js→nextjs,
vue.js→vuejs, react.js→reactjs, angular.js→angularjs, three.js→threejs, d3.js→d3js,
socket.io→socketio` + `c++{11,14,17,20,23}→cpp{…}`。其餘靠 WARNING 安全網補。

### 4.5 報告(使用者明確要求)
- **列出所有「非原樣套用」的 tag(status ≠ clean)的 before→after**(map/dashed/translit/strip 全列)。
- 其中 **status=strip(語意有損、不在表)以 `WARNING` 標記**,提醒補進 ALIAS。
- WARNING **完整呈現,不被預設前 N 筆截斷**。

### 4.6 實跑驗證(範例輸出,非推測)
```
C++→cpp  C#→csharp  .NET→dotnet  Node.js→nodejs  Objective-C++→objcpp  C++17→cpp17  [map]
為你自己學 Rust→為你自己學-Rust   Big Data→Big-Data   深度學習 / NLP→深度學習/NLP        [dashed]
資料 & 演算法→資料-演算法  R&D→RD  100%純→100純  #hashtag→hashtag                  [strip ⚠WARNING]
機器學習 / Rust🦀 / 前端/React → 原樣                                              [clean]
```

### 4.7 其他 tag 規則
- 只動 frontmatter **`tags:` 區塊的列項**,不可碰其他 property 值(值可能是含空格/連結的 markdown)。
- 同卡消毒後撞名 → 去重;消毒後變空 → 丟棄。兩者計數。
- **全形 lookalike 方案(`C++`→`C＋＋`)已被使用者否決,不採。**

---

## 5. 檔名 & 命名(§Q6 + handoff §2-A)

- **絕不從 `title` 反推檔名**。一律讀 `.md` body 內**實際的 link-target 字串**,URL-decode(`%20`→空格、`%E2%86%92`→`→`),相對於「檔案所在資料夾」解析,把解析後路徑(NFC)當 source-of-truth key。
- **全域 `old-path → new-vault-path` 對照表**;每個 target 只消毒一次、到處重用(不可每連結獨立消毒)。
- 消毒新檔名:
  - 非法 ASCII `\ / : * ? " < > | # ^ [ ]` → **空格**;collapse 連續空格;trim 頭尾空白與 `.`。
  - **全形 `：，？（）！…` 與 `→` 保留**。
  - **UTF-8 bytes 截斷 ≤ 200**(非字元數;APFS/NTFS 單元件上限 255 bytes)。
  - 退化標題(純 `?` / `？` / 空)→ fallback `Untitled`。
- **碰撞 dedupe**:消毒後撞名加數字後綴 ` 1`、` 2`,記進對照表。
- **兩個命名空間**:① `.md`(Notes/Journal/References/Inbox/Canvas — Obsidian wikilink 以 basename 解析)② 附件(Attachments)。
- **NFD↔NFC**:macOS 磁碟回傳 NFD、連結字串通常 NFC → 一律 NFC 後比對 / 當 key。
- **markdown 跳脫標題**:body heading 的 `\[ \]` **原樣保留**(Obsidian 會渲染成 `[`);但**算連結 alias / 做 `--strip-title-heading` 比對前先 unescape** `\[`→`[`。

---

## 6. 連結 & 嵌入改寫(handoff §2-B)

- `[X.md](../Card%20Library/X.md)` → `[[X]]`;`![[../Folder/Y.md]]` → `![[Y]]`。
- **先 URL-decode 再處理**;經全域對照表解析新名。
- **wikilink pass 先於 md-link pass**(md-link 改寫會「產生」`[[...]]`,不能被 wikilink pass 再掃)。
- **code fence ` ``` ` 與 inline code `` ` `` 內不可改寫**。
- **frontmatter 區塊內不改寫**(property 值可能含 markdown 連結)。
- `<https://…>` autolink、外部 URL(http/https/mailto/…)不動。
- 連結文字可能含 `[方括號]`(一層巢狀)或 `\[ \]` 跳脫 → regex 要支援。
- **alias 規則**:連結文字與目標檔名「只差消毒」時不留 alias;真正自訂文字才產生 `[[新名|別名]]`(別名內 `| [ ] # ^` 處理;算 alias 前先 unescape)。
- 指向被排除檔案(trashed / 跳過的 insight / 未落地 text element)的連結 → 退化純文字 + 計數。

---

## 7. JSON 物件 ↔ 匯出檔配對(matching.py)

canvas file node 需要把 JSON 的 title 配到實際匯出檔名。策略**依序**:
1. stem 完全相符
2. Heptabase 碰撞後綴(`title N`)
3. 匯出端截斷(stem 是 title 前綴)
4. 寬鬆(兩側剝除非法字元/全形對應後比對)

**每檔只認領一次、順序確定**;**live 物件先認領、trashed 物件認領剩餘**(以排除 trashed 對應檔,且不誤殺同名 live 卡)。配不到 → canvas 退化 `text` node(PM 渲染)+ 計數,**不可無聲消失**。

---

## 8. 白板 → Obsidian Canvas(canvas.py;只吃 All-Data.json)

JSONCanvas 格式:<https://jsoncanvas.org/>(nodes: text/file/link/group;edges: fromNode/toNode/fromSide/toSide/…)。

- **nodes**(x/y/width/height 取整):
  - `cardInstances`/`pdfCardInstances` → `file` node(配到的卡 vault 路徑);配不到 → `text` node。
  - `textElements` → `text` node(PM→markdown);**被其他筆記連結則改 `file` node** 指向其 `Inbox/` 落地檔。
  - `mediaElements` → `file` node(`fileId`→`files.name`→ Attachments);只有 `link` 則 `link` node。
  - `highlightElementInstances` → `file` node(References);`insightInstances` → `file`(Inbox);`journalInstances` → `file`(Journal,欄位試 `date`/`journalId`);解析不到退化 `text` node。**(真實備份中 `journalInstances`/`insightInstances` 為空、`highlightElementInstances` 僅 1 → 此分支主要是防禦性。)**
  - `webCardInstances` → `link` node(webCard.url)。
  - `whiteboardInstances`(nested)→ `file` node 指向子白板 `.canvas`。
- **edges**(`connections`):
  - `beginPos/endPos` → `fromSide/toSide`。真實 enum = `{top, right, bottom, left, auto}`;**`auto` 必須省略該 side**(Obsidian Canvas 只收 top/right/bottom/left,讓它自動連)。
  - `beginStyle/endStyle` → `fromEnd/toEnd`。真實 enum = `{none, default, lineArrow}`;`default`/`lineArrow` → `arrow`、`none` → `none`。**Obsidian 預設:`toEnd` 預設 arrow、`fromEnd` 預設 none → 等於預設就省略**(故 endStyle=default/lineArrow 省 `toEnd`;beginStyle=none 省 `fromEnd`)。
  - `description`(PM)→ `label`(空則省略);`color`(字串)→ 見下方色彩映射。
- **色彩映射**(`color` 是**字串 enum**,非數字;真實分佈以 `white` 為大宗):`white` → **省略**(Obsidian 預設);`red→"1"` `orange→"2"` `yellow→"3"` `green→"4"` `blue→"5"` `purple→"6"`;`black` 等無對應 → 省略(或之後改十六進位)。node 與 edge 同此表。
- **groups**(`sections`)→ `group` node(**先輸出,墊在內容下層**);`sectionObjectRelations` 在 Obsidian 靠幾何包含表達 → 不特別處理。
- **`connection.controlPoints` Obsidian 無對應 → 丟棄 + 計數**(真實資料 7/240 有 controlPoints)。
- **nested whiteboard(已用真實資料確認)**:`whiteboardInstances` = 「`whiteboardId`=被嵌入子板、`containerId`=容器、`containerType ∈ {map, whiteboard}`」。**只有 `containerType=="whiteboard"` 才在容器板的 canvas 裡產子板 `file` node**(指向子板 `.canvas`);`containerType=="map"`(放在頂層 Heptabase map)→ 該板照常各自出一張 `.canvas`,不做 nesting。(真實:map=18、whiteboard=15。)`mapState`(頂層 map 本身)**不轉**。
- **空 section、空白板**正常產出(空 nodes/edges)。
- edge 端點指向被跳過的 node(trashed/missing)→ 丟棄該 edge + 計數。

---

## 9. ProseMirror 渲染(prosemirror.py;fallback only)

- **只在「沒有 markdown-export 對應」時用**(canvas text node、connection label、退化 fallback)。筆記 body 一律以 markdown-export 為準。
- node:`doc, heading(attrs.level 1-3), paragraph, text(marks), bullet_list_item, numbered_list_item, todo_list_item, code_block, blockquote, link, hard_break, image`。marks:`strong, color, link`。
- **Heptabase list-item 是 flat node(非巢狀),但可能帶 nested children → 兩種都處理。**(舊版死在這。)
- `content` 欄位**可能是 JSON-encoded string 或已是 object → 兩種都處理**。
- 未知 node → `pm_to_text` 純文字 fallback。

---

## 10. 附件(attachments.py)

**全部**複製進 `Attachments/`(Q11),引用一併經對照表改寫。來源(真實備份已校準):
- `Card Library/` 直接下層的**非 .md binary**(真實 245 個,多為 PDF — 對應 `pdfCards`)。
- **各 markdown 資料夾下的子資料夾**(`*-assets/` 等)裡的檔。注意:真實 `Card Library/` 自己就有 33 個子資料夾(非只有 Whiteboard 有 assets),`Whiteboard/`、`Highlight/` 等也各有 asset 子夾 → **掃所有已知 markdown 資料夾的子層**,不要寫死只掃 Whiteboard。
- 附件命名空間與 .md 分開(§5)。

---

## 11. Pipeline

```
P0 load   偵測 markdown 根版面(§0.0)、讀 JSON(utf-8-sig)、建索引、標 isTrashed
P1 scan   掃所有 markdown-export body 連結目標(URL-decode→NFC) → text-element 落地清單
P2 names  建全域 old-path→new-vault-path:消毒一次/target、dedupe、byte-cap;兩命名空間
P3 match  JSON title ↔ 匯出檔名(①stem 全等 ②碰撞後綴 ③截斷前綴 ④寬鬆);live 先認、trashed 認剩餘
P4 notes  markdown-export 為來源 → Notes/Journal/References/Inbox;frontmatter tag 三層消毒;連結改寫;H1 預設保留
P5 attach 複製所有 binary → Attachments/,改寫引用
P6 canvas All-Data.json:instance→node(真幾何)、connection→edge、section→group、nested→子canvas;配不到→text node
P7 verify idempotency 自檢(--verbose 印 sha256)
P8 report 計數 + WARNING(不截斷) + tag before→after;--dry-run 在此停、不寫檔
```

---

## 12. 測試策略(TDD)

測試分兩層——**邏輯靠合成 fixture(可重跑、無隱私)**,**正確性靠真實備份(主要驗收目標)**:

- **單元測試**(每模組,合成 fixture,不含私人內容):`sanitize_tag`、`sanitize_filename`(byte-cap/dedupe)、link 改寫(code-fence/frontmatter/alias)、PM 渲染(flat + nested list-item)、canvas edge(auto 省略、lineArrow→arrow、預設箭頭省略)、color 映射、matching 順序、markdown-root 偵測。
- **自建 edge fixture**(沿用 `_old/tests/edge_test.py` 的 **case 清單**,**預期值改正**:檔名→空格而非全形 lookalike):CJK / 全形標點 / 碰撞後綴 / 超長標題(UTF-8 byte cap)/ NFD-on-disk / nested tag / nested 白板 / trashed 排除 / text-element promotion / `\[ \]` 跳脫標題 / 程式語言 tag 映射。
- **sample 整合測試**:`heptabase-sanitized-sample/` 實跑 + `--dry-run`(版面在 `markdown-export/` 下,驗自動偵測)。
- **★ 真實備份驗收(主要)**:對 canonical input 真跑出 vault → 比對報告(counts vs §0.1)、檢查無 crash、**用 Obsidian「Open folder as vault」實際打開**核對 Notes/Canvas/tag/連結;核對 §14 待驗項。
- **idempotency**:真實備份**跑兩次比 sha256,byte-for-byte 相同**。
- **報告**:tag before→after 全量 + WARNING 完整呈現。

---

## 13. 非目標(YAGNI)

- 不轉 `chats/AI artifacts/action items/goals/preferences` 等(SCHEMA §「intentionally emptied」)。
- 不重建 collections/collectionViews 的 table/board 視圖。
- 不做 tag→資料夾、不做 Highlight 併入來源、不建 `.obsidian/`。
- PM renderer 不追求完美還原,只求 fallback 夠用且不出亂碼。

---

## 14. 風險 / 真實資料核對結果

**已用真實備份(`Heptabase-Data-Backup-2026-06-12…/`)核對、解除的疑問:**
- ✅ nested whiteboard 方向:**確認** `whiteboardId`=子板、`containerId`=容器、`containerType ∈ {map, whiteboard}`,只有 `whiteboard` 做 nesting(§8)。
- ✅ `journalInstances`/`insightInstances`:真實為空 → 防禦性處理即可(§8)。
- ✅ `color`:字串 enum(非數字)→ 需色彩名映射表(§8)。
- ✅ `beginPos/endPos` 有 `auto`、`beginStyle/endStyle` 有 `lineArrow`(§8)。
- ✅ 真實 tag 全部 clean/dashed,**零 lossy WARNING**;ALIAS 為純防禦。
- ✅ 輸入版面:真實備份**無 `markdown-export/` wrapper** → 自動偵測(§0.0)。

**仍待實作後期 smoke test 確認:**
- `highlightElements.sourceId` → `sources`(11)→ pdf/web 的兩段解析(影響可選 `source:` frontmatter)。
- 超長「整句/整段」標題(真實存在,含被截斷到未閉合 `[` 的)在 byte-cap + dedupe 下的實際結果。
- 大量 binary(image 400 + PDF 245)複製的耗時 / 重名跨夾碰撞。
