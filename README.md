# AI Year in Review · 我的 AI 使用年报

[中文](#中文) · [English](#english) · [模型与厂商 / Brands](assets/brands.png) · [长图 / Poster](assets/annual.png) · [九宫格 / Cards](assets/preview.png) · [Agent Skill](SKILL.md)

**今年用了多少 Token？年初用得最多的模型，到了年底还是主力吗？**

`ai-year-in-review` 是一个可以独立运行的 Agent Skill。它把 Codex、Claude Code、Cursor、Kimi、千问等工具的记录汇成一份离线交互年报，按半月比较模型用量，还能生成一张突出「最佳 AI 搭子」的横幅、一张手机长图和九张分享卡片。

**Which models did you use most, and when did your go-to model change?** This offline Agent Skill compares usage across tools over 24 half-month periods. It creates a banner featuring your top model and client, a poster and nine shareable cards.

![模拟年报横幅，左下角展示最佳 AI 搭子，右侧展示五个模型的半月趋势。Sample banner with the top model, provider and client alongside five usage trends.](assets/cover.png)

*模拟数据 · Sample data*　|　macOS · Windows · Linux　|　Python 3.9+　|　无需 API Key · No API key

## 中文

### 一眼看出什么时候换了主力

上图的模拟用户年初最常用 Claude Sonnet 4，4 月上半月换成 GPT-5.4，6 月下半月又换成 Qwen3-Coder。年报把每月分成 **1 日至 15 日** 和 **16 日至月底**，全年共 24 期。

- **查模型版本。** 在「全年模型排行」搜 `Grok`，点「只看匹配项的趋势」，比较不同版本的用量与占比。
- **查使用入口。** 比如在 Qoder 里使用 Qwen3-Coder，模型是 Qwen3-Coder，厂商是阿里巴巴，客户端是 Qoder。展开「客户端明细」就能看清。
- **查缺口。** 「查看全部客户端」列出各端读到了多少条记录、有多少条提供了 Token。没有 Token 的对话或视频生成任务，可以按记录数查看。

**看图标认品牌。** 用 Cursor 调用 Claude 时，「模型」显示 Claude 的标志，「厂商」显示 Anthropic，「客户端」显示 Cursor。年报、长图和九宫格都能离线显示图标。部分产品共用系列或厂商的标志，无法可靠匹配时保留文字。[图标来源与许可](references/brand-licenses.txt)

### 先试一下

从 GitHub 的 **Code → Download ZIP** 下载并解压，在含 `SKILL.md` 的目录中运行。Windows 可以把 `python3` 换成 `py -3`。

```sh
python3 scripts/review.py --demo-extended --year 2026 --nickname "Karry" --out demo
```

打开 `demo/report.html`。这条命令只用模拟数据，跳过本机扫描。

**给年报署上自己的名字**　在启动器里输入 `2026 Karry`，或在命令中加 `--nickname "Karry"`，标题就会写成「Karry 的 AI 使用年报」。只填年份时显示「我的 AI 使用年报」。网页和分享图都最多显示 8 个汉字或 14 个英文字母，混排按比例折算，超出部分用 `...` 代替。

**生成自己的年报**　Mac 双击 `macOS.command`，Windows 双击 `Windows.cmd`。选择年份后，报告保存到主目录的 `AI-Year-in-Review` 文件夹。也可以在终端运行下面两条命令，第一条盘点来源，第二条生成当年报告。

```sh
python3 scripts/review.py --discover
python3 scripts/review.py --out my-ai-year
```

在 `my-ai-year/report.html` 里看结果。默认生成的 `share/cover.png` 是你的年报横幅，左下角显示「最佳 AI 搭子」的型号、厂商和客户端。也可以分享 `share/annual.png` 长图，或按顺序选取 `share/moments/` 里的九张方图。

**作为 Skill 使用**　将解压后的整个文件夹命名为 `ai-year-in-review`，放到 `~/.agents/skills/` 或 Claude Code 的 `~/.claude/skills/`。重新加载技能后，可以直接说

> 用 $ai-year-in-review 做一份今年的 AI 年报。列出我最常用的五个模型，找出主力模型切换的月份，告诉我哪些客户端缺数据，再生成能发朋友圈的九宫格。

### 能统计哪些记录

| 来源 | 典型例子 | 怎样计入 |
| --- | --- | --- |
| 本机 Agent 与开发工具 | Codex、Claude Code、OpenCode、Hermes、OpenClaw、Grok Build、Kimi Code、Qwen Code、DeepSeek Harness、Qoder | 自动查找受支持的日志和数据库 |
| 桌面端与 IDE | Cursor、Google Antigravity、百度搭子、千问办公、WorkBuddy | 支持部分本地格式。Cursor 也可补充完整日期范围的用量表 |
| 网页、手机和办公工具 | ChatGPT、Grok、DeepSeek 网页、文心 AI、WPS AI、飞书、钉钉 | 导入支持的导出文件或填写[通用用量表](references/office-template.csv) |
| 视频生成 | LibTV、Seedance、HappyWan、可灵 | 从支持的任务结果或[生成记录表](references/creation-template.csv)读取，与其他模型一起排行 |

网页和手机记录通常需要导入。可见历史取决于版本、留存时间和权限。积分和视频时长都不会换算成 Token。生成器在本机运行，无需登录。分享前请核对图片里的模型名、工具和日期，把原始记录和明细表留在本机。

[中文使用指南](references/guide.zh-CN.md) · [来源与统计口径](references/sources.md) · [看长图](assets/annual.png) · [看九宫格](assets/preview.png)

## English

### See when your go-to model changed

In the sample above, Claude Sonnet 4 led in January. GPT-5.4 took the lead in early April, followed by Qwen3-Coder in late June. The report splits each month into **days 1–15 and days 16 through month-end** so you can spot changes that annual totals hide.

- **Compare versions.** Search for `Grok` in the model ranking and isolate the matching curves. Switch between token counts, records and share of usage.
- **Trace usage across tools.** A Qwen3-Coder call from Qoder counts once. View it by model (Qwen3-Coder), provider (Alibaba) or client (Qoder).
- **Check coverage.** See which clients contributed records and how many reported tokens. Switch to record counts for unmetered chats and video jobs.

**Recognize each brand at a glance.** Use Claude in Cursor and you'll see Claude under models, Anthropic under providers and Cursor under clients. The report, poster and cards include offline logos. Some products share a family or company logo. Labels stay text-only when there’s no reliable match. [Icon sources and licenses](references/brand-licenses.txt)

### Try the demo

Choose **Code → Download ZIP** on GitHub. Unzip the project and run this command from the directory containing `SKILL.md`. On Windows, replace `python3` with `py -3`.

```sh
python3 scripts/review.py --demo-extended --year 2026 --nickname "Karry" --out demo
```

Open `demo/report.html`. The demo uses synthetic data and skips local discovery. The report interface and image captions are in Chinese. The [English guide](references/guide.en.md) includes a translation of the controls.

**Personalize the title.** Enter `2026 Karry` in the launcher or add `--nickname "Karry"` to get “Karry 的 AI 使用年报”. Leave the name out for “我的 AI 使用年报” (My AI Year in Review). The report and images display up to 8 Chinese characters or 14 English letters. Mixed names use the same proportional limit. Longer names end in `...`.

**Make your own report.** Double-click `macOS.command` or `Windows.cmd` and choose a year. The launcher saves results under `AI-Year-in-Review` in your home directory. For the command line, list candidate sources first, then generate the current year's report.

```sh
python3 scripts/review.py --discover
python3 scripts/review.py --out my-ai-year
```

Open `my-ai-year/report.html`. The default banner, `share/cover.png`, highlights your top model, provider and client in the lower left. The poster is in `share/annual.png` and the nine numbered cards are in `share/moments/`.

**Use it as an Agent Skill.** Rename the extracted directory to `ai-year-in-review` and place it under `~/.agents/skills/` or `~/.claude/skills/` for Claude Code. Reload your skills and try this prompt.

> Use $ai-year-in-review to recap my AI usage this year. Show my top five models, when the leader changed, and which tools have gaps. Generate a poster and nine cards I can share.

### What gets counted

| Source | Examples | How to include it |
| --- | --- | --- |
| Local agents and developer tools | Codex, Claude Code, OpenCode, Hermes, OpenClaw, Grok Build, Kimi Code, Qwen Code, DeepSeek Harness, Qoder | Automatically finds supported logs and databases |
| Desktop apps and IDEs | Cursor, Google Antigravity, Baidu DuMate, QwenWorkCN, WorkBuddy | Reads selected formats. Cursor also accepts full-day usage exports |
| Web, mobile and productivity apps | ChatGPT, Grok, DeepSeek web, Wenxin AI, WPS AI, Feishu, DingTalk | Import a supported export or a [usage CSV](references/guide.en.md#csv) |
| Video generation | LibTV, Seedance, HappyWan, Kling | Includes supported task results and imported records in the same model ranking |

Coverage depends on the client version, permissions and retained history. The script runs locally without account access. It never converts credits or video duration to tokens. Review the names and dates on the images before sharing. Keep raw logs and detailed exports private.

[English guide](references/guide.en.md) · [Sample poster](assets/annual.png) · [Nine-card preview](assets/preview.png) · [Skill instructions](SKILL.md)

---

**Agent Skill**　`ai-year-in-review`　·　**作者 / Author**　`@kkkarry`　·　**GitHub**　[github.com/kkkarry-dev](https://github.com/kkkarry-dev)
