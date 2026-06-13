# hepta2obsidian

Convert a **Heptabase "Export all data" backup** into an **Obsidian vault** — notes,
journals, highlights, tags, attachments, and whiteboards-as-Canvas.

Pure Python 3 standard library. No dependencies. Deterministic and idempotent
(same input → byte-for-byte identical output).

## Usage

```bash
python3 hepta2obsidian.py BACKUP_DIR [-o OUT] [--dry-run] [--verbose] \
                          [--strip-title-heading] [--skip-insights]
```

- `BACKUP_DIR` — the unzipped Heptabase backup folder (contains `All-Data.json`
  and the markdown folders, either at the root or under `markdown-export/` — both
  layouts are auto-detected).
- `-o, --out` — output vault folder (default: `<BACKUP_DIR>-vault`).
- `--dry-run` — run the whole pipeline and print the report **without writing any files**.
- `--verbose` — also print the output path / sha-style notes.
- `--strip-title-heading` — drop the leading `# Title` H1 in each note (default: keep it).
- `--skip-insights` — don't convert AI insights (links to them degrade to plain text).

Example:

```bash
python3 hepta2obsidian.py ~/Downloads/Heptabase-Data-Backup-2026-...Z --dry-run
# inspect the report, then for real:
python3 hepta2obsidian.py ~/Downloads/Heptabase-Data-Backup-2026-...Z
```

Open the resulting folder with Obsidian via **"Open folder as vault"**. The tool
does **not** create a `.obsidian/` folder, and **only writes / overwrites** — it
never deletes, so point `-o` at a fresh directory when re-running on changed input.

## Output vault structure

Functional Zettelkasten layout (flat within each folder):

```
Notes/         cards (permanent notes)
Journal/       YYYY-MM-DD.md daily notes
References/    highlights (literature notes)
Canvas/        whiteboards → Obsidian Canvas (.canvas)
Attachments/   all PDFs / images / media
Inbox/         AI insights + text elements that other notes link to
```

## How it works

- **Note bodies** are taken from the rendered `markdown-export/` files (correct
  nested lists, code, math), so there's no risk of a lossy re-render. `All-Data.json`
  supplies everything the Markdown loses: whiteboard geometry, connections,
  sections, tag hierarchy, and file metadata.
- **Links & embeds** are URL-decoded and rewritten through one global rename map
  (`[X.md](../Card Library/X.md)` → `[[X]]`, `![[../Folder/Y.md]]` → `![[Y]]`),
  protecting code fences, inline code, and frontmatter. Unresolvable links degrade
  to plain text.
- **Tags** are sanitized into valid Obsidian frontmatter tags while **preserving
  meaning** (3-layer): an alias table seeded from GitHub Linguist / GitHub Topics
  (`C++`→`cpp`, `C#`→`csharp`, `.NET`→`dotnet`, …), then constrained
  transliteration (`++`→`pp`, `#`→`sharp`), then a lossy strip of remaining illegal
  ASCII. Spaces become `-`. Every non-verbatim tag is listed in the report
  (`before -> after`), and genuinely lossy ones are flagged as `WARNING`.
- **Whiteboards** become Obsidian Canvas files from `All-Data.json` geometry:
  instances → nodes (real x/y/w/h), connections → edges, sections → groups, nested
  whiteboards → sub-canvas links.
- `isTrashed` objects are skipped (including their exported markdown files).

## Requirements

- Python 3.8+ (standard library only).

## Tests

```bash
python3 -m unittest discover -s tests
```

## Known limitations

- Note→whiteboard links are not rewritten to `.canvas` targets (they degrade to
  plain text).
- Highlight elements placed on a whiteboard render as inline text nodes (not file
  links back to their `References/` note).
- A trashed highlight (unlike a trashed card) is not excluded.

## License

MIT — see [LICENSE](LICENSE).
