# AI Year in Review · 中文使用指南

[回到中英双语首页](../README.md) · [English guide](guide.en.md)

以下命令都在解压后的项目根目录运行。建议先用模拟数据看效果，再盘点本机有哪些来源。

## 从这里开始

解压后打开含 `SKILL.md` 的 `ai-year-in-review` 文件夹。运行环境需要 Python 3.9 或更新版本，普通日志只用标准库，少数压缩日志的要求见下文。脚本不会联网，不需要账号或 API Key。

**Mac 优先**　双击 `macOS.command`，先看发现的客户端，再输入年份或按回车用当年。生成后可选择打开离线报告。Windows 请先全部解压，再双击 `Windows.cmd`。两者都将结果放在用户主目录下的 `AI-Year-in-Review`。Mac 在访达按 ⇧⌘G 输入 `~/AI-Year-in-Review`，Windows 在资源管理器地址栏输入 `%USERPROFILE%\AI-Year-in-Review`。

**公开昵称可选**　在年份处输入 `2026 Karry`，或在生成命令中加 `--nickname "Karry"`。只填年份会得到「我的 AI 使用年报」。昵称最多显示 8 个汉字或 14 个英文字母，混排按比例折算，例如 4 个汉字加 7 个字母。超出部分替换成三个英文点 `...`。网页、图片和 `summary.json` 使用同一份显示名。请只填写愿意公开的名字，建议用常用汉字、字母或数字。

启动器会先在这个目录保存一份 `coverage-*.json`，仅列已知应用目录的名称提示、候选日志文件数量与诊断。发现某应用不代表用过该应用，找不到也不能证明没用过。只想检查覆盖时，在年份选择处输入 `q` 即可。要反馈适配情况可以先审阅这份文件，无需提供原始日志。

年份选择处输入 `d`，只生成字段格式诊断 `formats.json`。默认诊断已知来源，未知位置需要通过 `--diagnose --input` 指定专用导出文件。诊断统计固定字段名、数据类型与数量，不输出路径、字段值、正文或会话 ID。读取受限时会跳过并显示缺权限，遵循设备管理要求即可。

另行提供的 Mac 单文件版 `AI-Year-Mac.command` 包含相同的统计代码和 HTML 模板。可双击或在允许执行本地脚本的终端用 `zsh "$HOME/Downloads/AI-Year-Mac.command"`。它也接受下文命令中的脚本参数。无需 Python 的 `--inventory` 仅用 zsh 粗略检查常见位置，完整统计需要 Python 3.9+。

如果系统不允许执行脚本，请遵循设备管理策略。在 Mac 终端输入 `cd `，把解压后的文件夹拖进窗口并回车，就能进入该目录。如果需要 Python，可用 [Python 官方下载](https://www.python.org/downloads/)。读取 DeepSeek Harness 和 Codex 压缩日志优先使用 Python 自带或已有的 Zstandard 解码器，也会尝试本机现有的 zstd、新版 Python 或支持 Zstandard 的 Node.js。没有解码器会报告跳过的文件数，不会自动安装任何软件。

**直接运行**　从该文件夹打开终端，执行下面两条命令。第一条只数候选文件，第二条按电脑当前年份和本地时区生成个人报告。Windows 可将 `python3` 换成 `py -3`。

```sh
python3 scripts/review.py --discover
python3 scripts/review.py --out my-ai-year
```

双击 `my-ai-year/report.html`。点选图例可隐藏曲线，在排行中勾选要比较的模型。选择「记录数」可以看到没有 Token 的聊天导出。重新运行请换一个新目录。

**作为 Skill 使用**　把包含 `SKILL.md`、`scripts` 和 `references` 的整个文件夹复制到下面任一位置，让本机 Agent 重新加载技能。放到个人目录只需一次。

| 使用入口 | 安装后应能看到 |
| --- | --- |
| Codex 等支持 Agent Skills 的本地客户端 | `~/.agents/skills/ai-year-in-review/SKILL.md` |
| Claude Code | `~/.claude/skills/ai-year-in-review/SKILL.md` |
| 只给当前项目用 | 项目中的 `.agents/skills/ai-year-in-review/SKILL.md`，需客户端支持 |

然后对本地 Agent 说

> 用 $ai-year-in-review 按北京时间做今年的 AI 年报。列出用量前五的模型和厂商，看看哪半个月开始换主力，并告诉我还缺哪些数据。

**先试效果**　只使用内置模拟数据，完全跳过本机扫描。

```sh
python3 scripts/review.py --demo --year 2026 --tz +08:00 --out example
```

模拟样本包含 33,052,780 Token、3,708 条记录和 336 个活跃日。用 `--demo-extended` 可查看含 Antigravity、国产 Agent 和办公工具的扩展示例，所有数值均为模拟。

**重画旧版报告**　已有本机的 `summary.json` 时，可用下列命令重画网页和分享图。它会核对 24 期合计，使用原汇总的年份、时区和模拟标记，全程跳过本机扫描。建议保留原汇总和明细以便核对。

```sh
python3 scripts/review.py --from-summary example/summary.json --out replay
```

如只需分享图片，可直接运行 `python3 scripts/share.py example/summary.json images-only`。Mac 单文件版支持 `--from-summary`。

两种重画方式都沿用汇总中的公开昵称。加 `--nickname "阿凯同学"` 可换名，加 `--nickname ""` 可恢复「我的」。原始汇总和右下角的项目署名保持不变。

## 报告里有什么

| 文件 | 内容 |
| --- | --- |
| `report.html` | 单文件报告，可离线浏览或打印。内嵌汇总数据 |
| `share/cover.png` | 1280 × 640 默认横幅，左下角突出最佳 AI 搭子的具体型号、厂商与客户端，右侧展示每半月的用量变化 |
| `share/annual.png` | 1080 × 3240 手机长图，含全年总量、日均、最佳搭子、型号、月度趋势、厂商和入口占比 |
| `share/moments/01.png` 至 `09.png` | 九张独立的 1080 × 1080 方图，按文件名顺序选择即可排成九宫格 |
| `share/preview.png` | 1096 × 1096 拼版，卡片间隔 8 像素，底部显示统一署名 |
| `summary.json` | display 内为页面同口径排行、最佳搭子、占比和 24 期趋势。其余字段保留本地统计、模型依据和诊断 |
| `half-month.csv` | 按半月、客户端、厂商、模型和识别依据分组，适合制图或后续排版 |
| `model-evidence.csv` | 全年每个客户端各型号、别名和模式的识别依据、Token、记录数及起止日 |
| `monthly-coverage.csv` | 每个客户端逐月列出有无记录、已知 Token、计量条数、首条记录与首笔用量日期 |
| `diagnostics.json` | 各端可用情况、权限问题、去重情况和 Orca 关联数量 |
| `events.csv` | 仅启用 `--events` 时输出，包含使用时间、客户端、厂商、模型和用量 |

没有找到可用记录时仍会写出 `monthly-coverage.csv` 和 `diagnostics.json`，不会生成个人年报。报告只代表所读记录。没有明确 Token 的记录保留为空，不能当零。用量可能包含上下文缓存、工具调用、推理和子 Agent，不代表本人打字数量、问答轮数或账单费用。首次记录也不代表官方发布日期。

## 怎样看年报

- **最佳搭子**　总览右侧显示「厂商 · 客户端」及具体型号。三项全年 Token 榜首实际搭配过时，优先展示这个组合。否则固定用量最高的具体模型，选择该模型下累计 Token 最高的一对厂商与客户端。排除「其他」等汇总项。没有正 Token 时单独按记录数评选并标明口径。缺少可展示组合时省略这一栏。
- **用量分布**　总览下方是模型、厂商和客户端三张全年 Token 占比图。每张最多显示 10 个具名项，长尾和原有「其他」合为一项。点选扇区或图例查看具体数值。全年没有正 Token 时，网页按记录数展示占比并明确标明。
- **全年趋势**　每月 1–15 日和 16 日至月底各一个数据点。曲线只连接相邻半月的观测值。某型号在一期里缺少所选指标时断开，只有实际记录的零值才会画在零线上。三种维度默认勾选全部可用曲线，勾选或取消「全选」即可全部显示或清空，点击图例也能切换单条曲线。下方排行中的选择与图例同步。页面打开期间，切换维度或指标后再切回会保留之前的选择。
- **全年排行**　智谱的不同厂商写法和同名 Kimi-K3 已合并。GLM-5.1、Kimi-K3 等直接显示型号。自动选模、路由、产品档位和缺少可靠名称的用量归入「其他」。排行展示全部条目，饼图才将第 10 名后的小项并入「其他」。按模型查看时搜索 Codex，可找到通过 Codex 使用的型号。展开「客户端明细」查看每个型号在不同入口的用量。筛选小计包含这些型号的全年用量，勾选「全选结果」只改变命中的曲线。要看 Codex 自身的合计请切到「客户端」。
- **月度用量**　按客户端分列 12 个月、上下半年和全年合计。点选单元格查看确切 Token 和有计量的记录数。展开「各端覆盖情况」检查缺失月份、未提供用量的客户端和权限问题。
- **章节导航**　顶部导航会一直显示，滚动时高亮当前章节，橙线显示阅读进度。点击任一标签可直接跳转。

## 先确认哪些数据能统计

**不用先选 Agent。** 从哪个 Agent 启动 Skill 都可以统计本机其他受支持的客户端。也可以直接运行随包启动器。工具会在已知目录里按文件格式查找，不扫描全盘。安装痕迹、候选日志和当年实际用量分开列出。例如在 VS Code 的 Claude 插件中使用 GLM，会按实际模型识别智谱。若旧记录缺少入口标记，客户端只能写作 Claude Code。

**只想盘点这台机器**　Mac 单文件版启动后输入 `q` 退出。也可以运行 `python3 scripts/review.py --discover`。清单的 `app_hints` 是应用痕迹，`files` 是可识别的候选文件数，`needs_export` 是建议补充导出的应用。要确认哪些端真的有当年的记录，请再看年报中的「各端覆盖情况」。

| 处理方式 | 入口 |
| --- | --- |
| 自动查找本地记录 | 百度搭子、DeepSeek Harness、Qoder CLI、Qoder Desktop、Qoder IDE、QoderWork、千问办公 QwenWorkCN、Qwen Code、Kimi CLI、Kimi Code、WorkBuddy、CodeBuddy |
| 新增国产入口 | TRAE CLI 用量记录、通义灵码、ZCode、iFlow CLI、QwenPaw（原 CoPaw）日汇总、悟空 Wukong 任务用量。各自仅覆盖已适配的本机格式 |
| 自动查找开发工具与插件 | Codex 的 CLI、桌面端和 IDE 共用会话，Claude Code 及其 VS Code 插件、Claude Desktop 本地 Agent、Gemini CLI、OpenCode、Kilo CLI、Copilot CLI、Pi、Grok Build、Cursor 部分桌面会话、OpenClaw、Hermes、Cline、Roo Code、Kilo Code |
| 部分格式可用 | Google Antigravity 桌面、IDE、CLI、ACP 的本地 SQLite 用量记录和部分回复日志。旧版 .pb 仅提示文件数。Orca 关联后端会话并为 OpenCode 和千问办公提供模型目录，不额外累加用量 |
| 需要导入 | ChatGPT、Claude.ai、DeepSeek 网页、Gemini 网页、Grok 网页、Meta AI。Cherry Studio 可导入含 indexedDB.topics 的 JSON。TRAE 编辑器自带聊天、豆包办公、钉钉 AI、飞书 Aily、腾讯元宝、WPS AI、扣子等可提供通用表格或 JSON。没有直接拉取这些应用的云端聊天 |

例如在 Cursor、Windsurf、TRAE 或 Antigravity IDE 中使用 Cline，脚本会检查插件日志。Cursor 自带聊天也会检查受支持的桌面数据库。其余编辑器的内置聊天须按各自的覆盖说明处理。陌生客户端可用 `--diagnose --input` 在本地检查导出的字段结构。只在已知目录自动找，不会猜测任意数据库的含义。Cline 的本机任务只有一个明确的模型 ID 时，才用该 ID 补全缺失的型号。

有时间但没给用量的消息只记为记录。没有记录的月份保留未知。自动识别依赖本机保存的格式，版本、保留期限、权限和系统都可能影响覆盖。

## 加入网页记录或其他电脑的用量

网页和手机的聊天通常需要自己导出。将导出包在本地解压，选择对应会话 JSON 或用量 CSV。不要把整个下载目录或带账号配置的备份作为输入。

```sh
python3 scripts/review.py --year 2026 --tz +08:00 --local --input "exports/conversations.json" --input "exports/cursor.csv" --out combined-2026
```

通用文件没有客户端标签时，可用 `--as-client` 补充。下面两条分别做诊断和导入，输入文件名为示例。

```sh
python3 scripts/review.py --diagnose --input "exports/usage.json" --out formats
python3 scripts/review.py --year 2026 --input "exports/usage.json" --as-client "豆包办公" --out doubao-2026
```

不用 `--local` 时，`--input` 只统计指定文件。用 `--home` 可指定一份保留客户端目录结构的主目录备份。不同设备也可分别加 `--events` 生成标准 CSV，再用多个 `--input` 离线汇总，注意剔除已同步的重复记录。不要将同一批请求的 API 账单和本地会话直接相加。

## 查找 Grok、Cursor、Muse Spark、Hermes 和 OpenClaw

升级后重新扫描，旧年报不会自动补入新记录。在「全年模型排行」搜 **Grok**，点「只看匹配项的趋势」，就能比较不同版本的半月曲线。匹配项缺少 Token 时，按钮会提示按记录数查看。搜 **Muse Spark**，展开「客户端明细」可以核对用过它的工具。想查看各入口有没有读到记录，在「用量分布 → 查看全部客户端」里搜索。

| 想查的名称 | 怎样统计 |
| --- | --- |
| Grok | 各端中的 Grok 模型归 xAI。自动读取 Grok Build 本地用量。网页或 App 的个人记录可导入解压后的 `prod-grok-backend.json` |
| Cursor | 自动查找部分版本的桌面会话库。可以补充用量面板 CSV 或 JSON。同一自然日优先用有计量的面板记录，建议导出完整日期范围。Composer 归 Cursor，其他型号按实际厂商归类 |
| Muse Spark | 在模型排行按 Meta 统计，合并 `muse-spark`、`muse_spark` 等写法，保留不同版本。仅写了 Meta AI 的记录不会推定为 Muse Spark |
| Hermes Agent | 自动读取默认库和多配置库。搜 `Hermess` 也能找到 Hermes。用量按会话开始时间统计 |
| OpenClaw | 自动查找默认目录、多配置目录和重置前的会话归档，按助手用量计入，忽略标记删除的归档 |

Mac 或 Windows 启动时输入 `i`，可以选择一份用量文件与本地记录合并。多个文件可用 `--local` 和多次 `--input`。如果拿到的是 Meta AI 助手消息 JSON，可以单独使用 `python3 scripts/review.py --local --input "messages.json" --as-client "Meta AI" --out meta-year`。没有提供用量时只计记录数。

## 百度搭子、文心 AI 和视频模型

**百度搭子（DuMate）** 会自动查找受支持的本机会话库。只统计带千帆运行标记的助手消息，按实际模型归属厂商。例如通过搭子使用 GLM，会在客户端里显示百度搭子，在厂商里显示智谱。macOS 的目录是候选路径，若版本不同可指定数据库或提供用量表。

**文心 AI** 可导入含时间、角色的消息 JSON 或用量表。文心 AI、文心一言和文小言在客户端下归为「百度文心」。模型保留日志里写明的 ERNIE 或文心版本。工具不登录账号，也不会自动抓取网页聊天。

**视频模型与其他模型共用排行和趋势。** 例如通过 LibTV 调用 Seedance 或 HappyWan，入口是 LibTV，两个型号分别归字节跳动和阿里巴巴。支持方舟、百炼部分任务结果和 LibTV 会话回复。Codex、Claude Code、Pi 和 OpenClaw 的已支持日志中，只有符合格式的结构化工具结果才会自动补入。没有型号时只记入口，没有时间时跳过。只记录真实 Token，积分、时长和生成条数都不换算。

1. 有导出文件时，双击启动器，在填写年份的位置输入 `i`，拖入一份 CSV、JSON 或 JSONL 文件，再按提示合并本机记录。单一来源可指定 `文心AI`、`百度搭子` 或 `LibTV`。混合来源请在「客户端」列分开填写，入口提示处直接回车。可下载 [空白生成记录表](creation-template.csv)。
2. 在「用量分布 → 查看全部客户端」搜索 `DuMate`、`文心AI` 或 `LibTV`，检查本次读到了多少记录。
3. 在「全年模型排行」搜索 `LibTV`。匹配项缺少 Token 时，点击「按记录数查看匹配项的趋势」，可比较对应型号的全年 24 期曲线。曲线按型号汇总全部入口，展开「客户端明细」可核对各入口的用量。

## 找到 DeepSeek Harness、Antigravity 和其他客户端

在「用量分布 → 查看全部客户端」搜索 `dsh` 就能看到 **DeepSeek Harness**。在「全年趋势 → 厂商」选择 DeepSeek，可以合计所有客户端上识别出的 DeepSeek 用量。切换到「模型」可分别查看 V4 Pro、V4 Flash、R1 等日志里出现的型号。`deepseek-chat` 和 `deepseek-reasoner` 仅按原名统计，不能据此确定底层版本。

Harness 自动查找 `~/.dsh/sessions`、`DSH_HOME` 指定目录下的 sessions 及命名目录 `~/.dsh-*/sessions`。支持会话 JSONL、压缩的 .jsonl.zstd 和带用量视图的 SQLite 库。同一会话只读最高版本，跳过分支继承的旧记录。DeepSeek 网页聊天需另行导入。升级后请重新扫描本机，旧汇总无法补回新支持的记录。

打开报告的「用量分布」，在三张图下方展开 **查看全部客户端**。可以搜索 Antigravity、Anti-Gravity、AGY、反重力、千问办公、灵码、悟空、TRAE CLI 等。分布图最多展示十个具名项。只记录了消息的端，切到「全年趋势 → 客户端 → 记录数」查看。没有有效记录的端可以在「查看全部客户端」里查未计入原因。仅导入文件时不会检查其他客户端。模拟年报仅列出示例来源。

用 `--discover` 做本机快速检查。结果中的 `antigravity` 分开显示会话库、文本日志和旧版 .pb 文件数量。要补上旧版没读到的会话，升级后从本机重新生成。重画旧汇总无法恢复新发现的日志。

## 国产办公工具怎样补充

可复制 [中文用量表模板](office-template.csv) 到自己的工作目录。每行只放一条回复或一条用量事件，时间和入口必填。总 Token 数优先，缺少总量时可以填输入和输出两列。未知的数值留空。相同客户端内相同的请求 ID 用于去重，多次调用共用一个请求 ID 时请使用唯一消息 ID 或留空。不要附带聊天内容。

若导出本身已有消息时间、角色、模型和 usage 等字段，可以直接导入。`--as-client` 指定文件对应的入口，不能把任意专有格式变为可识别记录。是否能导出、包含多少信息取决于各软件版本和账户权限。

~~~sh
python3 scripts/review.py --input "我的用量.csv" --local --out merged
python3 scripts/review.py --input "消息.json" --as-client "飞书 Aily" --out feishu
~~~

## 怎样判断具体型号

分享用的 `report.html` 仅包含展示字段。个人核对时请查看 `model-evidence.csv` 或 `summary.json` 的 model_evidence 字段。下面五类内部记录按原始名称和依据分列。

| 识别结果 | 含义 |
| --- | --- |
| 实际型号 | 日志或请求配置直接写出的可识别型号。不能据此独立验证服务器的内部路由 |
| 目录映射 | 本地模型目录或自定义映射给出的显示名。依据过去某次快照推定的版本另标「历史目录推定」 |
| 产品模式 | 例如 Qoder IDE / Auto、QoderWork / Quest。按客户端和模式分开统计 |
| 未解析别名 | 有模型编号或内部键但缺少可靠对应关系，保留各自名称和用量 |
| 缺失 | 没有可用的安全模型标识。仅此类显示「未标明」 |

如果同一内部别名曾经换过型号，按每次使用时已有的最近一份历史目录匹配。不会把最新版本套到全年。没有本机映射时，Qoder 系列的少数已知别名可在网页按 GLM 或 Qwen 等系列归类，系列名称无法证明具体版本。核对表保留原始键与「内置别名」标记。模式、未解析别名和缺失记录仍保留用量，计算具体型号数和主力版本变化时单独处理。页面中的「其他」不作为具体型号或厂商参与榜首变化。

## 分享前检查

填写昵称后，横幅、长图和第 1 张方图在主标题里显示昵称。第 2 至 9 张在左上角显示年份和个人年报标题，单独转发也能看出是谁的年报。九宫格拼图沿用每张方图的名字和截断位置。默认版和经典版采用相同规则。

成功生成报告时默认离线出图。只需报告与数据表时加 `--no-images` 或 `--no-share`。九张图依次为年度总量、每月活跃天数、最佳搭子、常用模型、用量最高的月份、常用客户端、模型厂商、每季最常用的模型、每个活跃日的平均用量。没有已知正 Token 时按记录数出图。图片只引用报告统计，限定可展示的厂商、客户端和型号写法。无法安全展示的名称不列出，相关用量仍计入总量。缺少可展示的最佳搭子时，第 03 张改为入口排行。

横幅、长图、每张方图及九宫格拼版底部都标有 Skill 名称 `ai-year-in-review`、作者署名 `@kkkarry` 和 GitHub 主页 [github.com/kkkarry-dev](https://github.com/kkkarry-dev)。署名来自项目代码，与使用者的账号无关。默认长图与第 01 张方图显示本年首末记录日期。发朋友圈前，先看拼版，再单选横幅、长图或按 01 至 09 依次选九张原图。演示图均标注「模拟数据」。程序不上传或自动发布。

需要 V6 的半月曲线分享图时加 `--image-style classic`，仍使用 `share/long.png`、`share/cards/01.png` 至 `09.png` 及 1080 像素方形拼版。两个版式都保留网页的 24 期半月趋势。

**隐私**　脚本会在本地解析可能含对话的会话文件，不输出对话内容、项目路径或请求 ID。只读查询指定的本机模型目录，未匹配的模型编号保留在本地明细中。模型名、客户端名称和时间仍可能暴露私人信息。需要完全离线时直接运行脚本，避免把统计交给远程 Agent。传播 Skill 只发原始安装包，勿夹带输出目录。分享个人报告前先检查整份内容，包括隐藏曲线与 HTML 中的汇总。

参阅 [来源、模型映射与统计口径](sources.md) 或运行 `python3 scripts/review.py --help`。本项目是本地 Agent Skill，未集成社交平台发布。
