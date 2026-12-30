# AI Year in Review · User guide

[Project overview](../README.md) · [中文使用指南](guide.zh-CN.md) · [Example poster](../assets/annual.png) · [Example grid](../assets/preview.png)

Run the commands from the directory containing `SKILL.md`. Python 3.9 or later is required. On Windows, use `py -3` in place of `python3`. The report uses the Python standard library and bundled fonts. Some compressed logs need a Zstandard decoder already installed on the computer.

## First run

1. Start with the sample. It skips local discovery and uses fictional data. The dates in the sample do not describe when models were released.
2. Open `demo/report.html` locally in a browser. Check the controls below.
3. Run `--discover` to list candidate sources. Then generate your own report in a new directory.

```sh
python3 scripts/review.py --demo-extended --year 2026 --nickname "Karry" --out demo
python3 scripts/review.py --discover
python3 scripts/review.py --out my-ai-year
```

The last command uses the current calendar year and your computer's time zone. For a specific year and time zone, use a fresh output directory.

```sh
python3 scripts/review.py --year 2026 --tz +08:00 --out review-2026
```

On macOS or Windows you can also launch `macOS.command` or `Windows.cmd`. At the year prompt press Enter for the current year, enter four digits, or choose `i` to add an export. Use `d` to inspect known formats or `q` to stop after discovery. Launcher results go to `AI-Year-in-Review` in your home directory.

**Optional public name.** Type `2026 Karry` at the year prompt or use `--nickname "Karry"`. Enter only a year for “我的 AI 使用年报” (My AI Year in Review). The report, images and `summary.json` use the same display name. Up to 8 Chinese characters or 14 English letters fit, including combinations such as 4 Chinese characters and 7 letters. Longer names end in three dots (`...`). Use common Chinese characters, letters or digits and choose a name you are happy to share.

## Install as a skill

Copy the entire directory, including `scripts`, `references` and `assets`. Rename it to `ai-year-in-review` if a GitHub download added a branch suffix. Your local agent must have permission to access the source files and run Python.

| Client | File to look for after installation |
| --- | --- |
| Codex and compatible skill hosts | `~/.agents/skills/ai-year-in-review/SKILL.md` |
| Claude Code | `~/.claude/skills/ai-year-in-review/SKILL.md` |
| A single project with project skills enabled | `.agents/skills/ai-year-in-review/SKILL.md` |

Reload the skill and ask for the year, time zone and comparisons you want. For example,

> Use $ai-year-in-review for 2026 in UTC. Compare the models I used in Cursor and Codex. Include a table of reported tokens and unmetered records. Tell me which months might be missing.

If your agent runs in the cloud, the local command on your own machine has access to the relevant logs. The generator itself runs offline. If you ask an online agent to interpret the results, its own data handling rules apply.

## Read the report

The interactive report and the image captions use Chinese. These controls will help you navigate.

| Control | What it shows |
| --- | --- |
| 总览 · 最佳搭子 | Overview and the combination of model, provider and client used most with the leading model |
| 用量分布 → 查看全部客户端 | Usage distribution and all client sources, including those outside the top ten |
| 全年趋势 | Trends for the first and second half of each month |
| 模型 · 厂商 · 客户端 | Group by model, model provider or client |
| Token 数 · 记录数 | Reported tokens or number of records |
| 用量 · 占比 | Absolute usage or share of the period total |
| 全选 · 展开全部 | Select all curves or expand the legend |
| 榜首变化 | Changes in the leading model, provider or client |
| 全年排行 → 客户端明细 | Full ranking and a per-client breakdown for each model |
| 只看匹配项的趋势 | Show only the curves matching the search |
| 按记录数查看匹配项的趋势 | Compare matches by record count when some lack token data |
| 月度用量 · 各端覆盖情况 | Monthly totals by client and an explanation of coverage |
| 打印 / PDF | Open the print dialog to save a PDF |
| 模拟数据 · 其他 | Sample data and the catch-all category for unresolved labels |

Search for `Grok` in the model ranking to compare versions. Searching for `Hermes` in that ranking finds models seen in Hermes, but each model's total includes all its clients. Expand the row for the breakdown or switch to the client ranking to see Hermes alone.

Days 1–15 and 16 through the end of each month form separate periods in the chosen time zone. Missing observations leave gaps. A change in the lead requires two consecutive periods with a clear winner. The first observed date refers to records available for the chosen year.

## Combine sources

Local discovery looks in known locations for supported file formats. An application directory only indicates that a client might be installed. In `--discover`, `app_hints` lists these clues, `files` counts candidate files and `needs_export` suggests which applications may need exports. Check the final report for the records that actually qualified.

| Client or source | Coverage and caveats |
| --- | --- |
| Codex, Claude Code, Gemini CLI, OpenCode, Kimi Code, Qwen Code, DeepSeek Harness | Known local logs or databases. Compressed or incomplete histories can leave gaps |
| Cursor | Selected desktop databases and dashboard exports. On overlapping days, metered dashboard JSON takes priority, followed by CSV and local records. Export complete days |
| Hermes Agent, OpenClaw | Hermes uses session start dates, including profiles. OpenClaw can read active sessions and reset archives |
| Grok Build, Grok | Local build sessions and the account export `prod-grok-backend.json` are separate sources |
| ChatGPT, Claude.ai, DeepSeek web, Gemini web | Supported conversation JSON or Takeout activity exports. Some omit tokens or precise model names |
| Office apps and video tools | Supported task results and usage imports. Credits and video duration stay separate from tokens |

Extract ZIP archives first. Pass only the files needed for the report. Use `--input` alone for exports only, or add `--local` to include local discovery. For example, replace these paths with your actual exports.

```sh
python3 scripts/review.py --local --input "exports/conversations.json" --input "exports/cursor.csv" --out combined
```

Use `--home "/path/to/home-backup"` to scan a backup with the original directory structure. To inspect the shape of an unfamiliar export without generating a report, use `--diagnose --input "exports/usage.json" --out formats`. If a single-source export lacks a client name, add `--as-client "Meta AI"` or another supported value from `--help`.

## CSV

Use UTF-8, one usage event per row. Leave unknown token counts blank. Include a timestamp with an offset and a unique request ID if available. Do not include prompts, file paths or credentials. The following is synthetic.

```csv
timestamp,client,vendor,model,total_tokens,request_id
2026-01-15T10:30:00+08:00,OpenClaw,Meta,muse-spark,1800,example-1
2026-01-16T11:00:00+08:00,Hermes,xAI,grok-4.5,1200,example-2
2026-01-16T11:05:00+08:00,ChatGPT,OpenAI,gpt-5.4,,example-3
```

Save it as `usage.csv` and run the command below. The expected result is 3 records, 2 with reported usage, totaling 3,000 tokens. The third record contributes to activity counts.

```sh
python3 scripts/review.py --year 2026 --tz +08:00 --input usage.csv --out csv-example
```

Explicit totals take priority over paired input and output counters. The same request may appear in both gateway bills and client history. Deduplication depends on the available identifiers, so avoid combining overlapping exports. A record can represent a response, an event or a summary. Treat counts as a measure of activity.

## Output and privacy

| File | Use |
| --- | --- |
| `report.html` | Interactive offline report with embedded aggregates |
| `share/cover.png` | Default 1280 × 640 banner with the top model, provider and client in the lower left and half-month trends on the right. If the combination is unavailable or private, the banner shows active days instead. |
| `share/annual.png` | 1080 × 3240 poster |
| `share/moments/01.png` through `09.png` | Nine 1080 × 1080 images in posting order |
| `share/preview.png` | 1096 × 1096 grid for checking the layout |
| `summary.json` and `half-month.csv` | Personal totals and the 24-period breakdown |
| `monthly-coverage.csv` and `diagnostics.json` | Coverage by source, skipped formats and access problems |
| `model-evidence.csv` | Model aliases and how they were resolved |
| `events.csv` | Optional usage timestamps and counts when `--events` is enabled |

Use `--no-images` for reports and tables only. The alternative `--image-style classic` writes `share/long.png`, `share/cards/01.png` through `09.png` and a grid. Both styles credit `ai-year-in-review` by `@kkkarry` and show the author's GitHub profile, [github.com/kkkarry-dev](https://github.com/kkkarry-dev).

The banner, poster and first card show your optional display name in the title. Cards 2–9 put it in the upper left so each image can stand alone. The grid uses exactly the same shortened name on all nine tiles in either style.

To refresh the images from an existing summary without reading any chat history again, run

```sh
python3 scripts/review.py --from-summary my-ai-year/summary.json --out refreshed
```

Both `--from-summary` and the image-only command `python3 scripts/share.py my-ai-year/summary.json images-only` reuse the saved display name. Add `--nickname "Alex"` to change it or `--nickname ""` to clear it. The original file and author credit stay unchanged.

A saved summary cannot recover logs it did not include. Rescan if you need a new source. If no records qualify, the tool returns exit code 3 and writes diagnostics and monthly coverage. Check the year, permissions and file formats.

The generator reads local files that may contain messages. It excludes conversation text from the report and limits names shown in the images. Review names, dates and volumes before posting. Keep the source logs, report and tables private unless you intend to share their contents. The generator does not upload or post anything.

[Back to the project](../README.md) · [Detailed paths and counting rules in Chinese](sources.md)
