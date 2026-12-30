# 来源、模型映射与统计口径

## 自动发现

`~` 代表运行脚本的用户主目录。Windows 原生环境通常对应 `%USERPROFILE%`。只按固定模式查找日志，不扫描全盘，不读取浏览器历史、登录凭据或系统钥匙串。应用配置仅查下述模型目录元数据。默认发现可以在本机以及保留目录结构的备份中工作。WSL、容器、SSH 主机及云端有各自的主目录，分别运行后用互不重叠的导出合并。

| 入口 | 查找位置或文件 | 计量说明 |
| --- | --- | --- |
| Codex CLI、桌面及 IDE 共用的会话 | `~/.codex/{sessions,archived_sessions}/**/*.jsonl`，含 .gz、.zst | 从 turn_context 取模型，token_count 的累计值作差。先处理跨年前的基线。重复快照跳过，首次或重置优先用 last_token_usage。若首条只有累计值，该余额计入首条记录时间 |
| Claude Code | `~/.claude/projects/**/*.jsonl`，含子 Agent | assistant 消息按 message.id 或 requestId 保留较大用量。输入、输出、缓存读写相加 |
| Claude Desktop 本地 Agent | 应用数据目录下 `Claude/local-agent-mode-sessions/**/projects/**/*.jsonl` | 同 Claude Code，与 CLI 共用消息 ID 去重。仅覆盖这种落盘结构 |
| Gemini CLI | `~/.gemini/tmp/*/chats/session-*.json` 或 .jsonl | 处理 messages、$set.messages 和同 ID 更新。优先 total，否则输入、输出、thoughts、tool 相加。cached 已在输入中 |
| Qwen Code | `~/.qwen/projects/*/chats/**/*.jsonl` | usageMetadata.totalTokenCount 或 prompt、candidates、thoughts、toolUsePrompt 计数。缓存不重复加 |
| DeepSeek Harness（dsh） | `~/.dsh/sessions/*/*/session[.vN].jsonl[.zstd]` 和 `~/.dsh/sessions/.segments/sessions.sqlite` | 按调用时间和实际模型计入。支持 DSH_HOME 和 `~/.dsh-*/sessions`。同目录只选最高格式版本，跳过分支继承记录 |
| Kimi CLI | `~/.kimi/sessions/**/wire.jsonl` | StatusUpdate 里的 token_usage。老日志若只给用量，保留未知模型 |
| Kimi Code | `~/.kimi-code/sessions/**/wire.jsonl` | usage.record，输入、输出与独立缓存读写。跳过 session、total 范围汇总 |
| OpenCode、Kilo CLI | `~/.local/share/{opencode,kilo}/` 下相应前缀的 .db 或 `storage/message/**/*.json` | SQLite 只读查询 message，缺少该表时再读取 session_message 中的 assistant、model.id 和 tokens，不叠加 session_v2。优先 tokens.total，缺失时按 input、output、reasoning、cache.read/write 相加。迁移前后的相同消息 ID 去重 |
| Pi、OpenClaw | `~/.pi/agent/sessions/**/*.jsonl`、`~/.openclaw/agents/*/sessions/*.jsonl`、`*.jsonl.reset.*`，含 `~/.openclaw-*` 配置 | assistant 的 usage.totalTokens 或 input、output、cacheRead、cacheWrite |
| Copilot CLI | `~/.copilot/session-state/*/events.jsonl` | 优先 session.usage_record，未见单次事件的模型用 session.shutdown 的 modelMetrics。inputTokens 含缓存，旧格式按结束时间记一条模型汇总 |
| Grok Build | `~/.grok/agent-host/sessions/*/usage.json`、`~/.grok/sessions/*/*/updates.jsonl`、`~/.grok/logs/unified.jsonl` | 同会话同一天优先读取逐轮报告，其次为会话更新，最后为推理日志 |
| Cursor | 应用数据目录下的 `Cursor/User/globalStorage/state.vscdb` | 只读查询 cursorDiskKV 中带时间的助手气泡，保留型号和 tokenCount。缺少计数时保留有型号的记录 |
| Hermes | `~/.hermes/state.db` 和 `profiles/*/state.db` | 按会话开始时间，优先 session_model_usage 按模型汇总，回退 sessions。只合计 input_tokens 和 output_tokens。跨期会话可能错位 |
| Cline、Roo Code、Kilo Code | VS Code 系编辑器的 `User/globalStorage/<扩展>/tasks/*/ui_messages.json`，包含 Profiles | 读取 api_req_started 完成后的 tokensIn/Out、cacheReads/Writes。优先使用请求中的型号。本机自动发现的 Cline 任务在缺型号时检查同目录非符号链接的 task_metadata.json，仅在 model_usage 全部提供相同且安全的 model_id 时补入。手动导入单个文件不会旁读此文件 |

编辑器检查 Code、Code - Insiders、Cursor、Windsurf、VSCodium、Trae、Trae CN、Antigravity 和 Antigravity IDE 下的上述扩展。macOS 用 `~/Library/Application Support`，Windows 用 `%APPDATA%`，Linux 用 `~/.config`，同时支持常见 VS Code Server 目录。Cursor 可用面板导出补充。环境覆盖包括 GROK_HOME、 QODER_CONFIG_DIR、WORKBUDDY_CONFIG_DIR、CODEX_HOME、CLAUDE_CONFIG_DIR、QWEN_RUNTIME_DIR、KIMI_CODE_HOME、OPENCLAW_STATE_DIR、PI_CODING_AGENT_DIR、COPILOT_HOME、HERMES_HOME、XDG_DATA_HOME、XDG_CONFIG_HOME、OPENCODE_DATA_DIR。指定 `--home` 时仅用备份内的默认位置。

`--discover` 只检查候选文件和一组固定应用目录。needs_export 列出这些应用中自身用量需要通过导出补充的入口。app_hints 中可能出现尚未支持原生日志的客户端，不能当成使用记录。启动器另存的 coverage 清单也采用这个口径。无使用日志的桌面聊天、账号历史、被清理或加密的会话以及其他版本的存储格式都可能缺失。没有自动登录或联网补历史。

## 多入口与历史数据

下表中的应用数据目录对应 macOS 的 `~/Library/Application Support`、Windows 的 `%APPDATA%` 和 Linux 的 `~/.config`。这些路径会自动检查，具体版本的目录结构需在实际设备上核实。程序按事件时间筛选整年，包含 1 月 1 日。未发现的月份不能推断为零。

| 入口 | 读取位置和计量规则 |
| --- | --- |
| Qoder CLI | `~/.qoder/logs/sessions/**/segments/*.jsonl` 及 `~/.qoder-cn` 同构目录。只接受含正用量的 turn.finished，按 ts 归期。按输入加输出，不另加缓存、fork.agent.completed、积分或代码行数。同一 turn_id 可以多次完成，按会话、时间、序号、用量等字段去重。优先使用同一会话同月的完成事件，早期月份保留项目历史 |
| Qoder 家族旧记录 | 递归检查 `~/.qoder`、`~/.qoder-cn`、`~/.qoder-cli`、`~/.qoderwork` 和 `~/.qwenworkcn` 下的 projects、archived_sessions、archive/projects、backups/projects 和 cache/projects 下的 conversation-history。兼容 role/parts、type/message.usage 两种形态及部分备份。空或全零的用量占位只记为消息。忽略 ai-stats 与 ai_tracker。入口不明时按目录归类 |
| Qoder Desktop | 应用目录下 `com.qoder.app.stable/main.sqlite` 的 chat_session_messages 助手消息。消息未列型号时按 session_id 补查 chat_sessions.model 并标为会话偏好推定。缺少父会话时仍保留消息。turn_total_tokens 为空时可保留记录，已有同会话同月项目记录时以项目为先，避免重复 |
| Qoder IDE | 应用目录下 `Qoder/SharedClientCache/cache/db/local.db`、`local.db.bak-YYYYMMDD`、`cli/projects` 以及部分归档和缓存目录。对 chat_message 按助手角色流式查询 id、session_id、request_id、gmt_create、token_info、model_info，不联接可能已清理的 chat_session。使用 prompt_tokens 加 completion_tokens，不加 cached_tokens 或 max_input_tokens。按消息 ID 合并，主库有用量时优先，request_id 可重复。ultimate 等自动路由不推断厂商，少数已知别名的展示规则见下文 |
| 千问办公 QwenWorkCN | 优先 `~/.qwenworkcn/.harness/flash-cli/qwenwork/qwenwork.db` 的 message 表，按 time_created、modelID 和 tokens.total 计入千问办公。总量已含缓存，只有分项时沿用 OpenCode 规则。缺 total 且各项全零留空。已有明细的同一天或同一会话不再叠加业务消息 |
| 千问办公、QoderWork | 同名应用目录中 `data/agents*.db` 的 messages 表。只读取助手角色、消息 ID、时间、metadata 和子会话关联字段，按同产品的消息 ID 合并。缺模型、Token 时均留空，不根据产品推测 |
| Claude Code、Claude VS Code | entrypoint 为 claude-vscode 时标记插件，其余按来源保留 Claude Code 或 Desktop。按 message.model 识别真实厂商。同日同模型没有明细时使用 `~/.claude/stats-cache.json` 的 dailyModelTokens，一行表示一个模型一天的合计。忽略 dailyActivity 与 modelUsage，无法从日汇总确定是哪种入口 |
| Kimi Code 桌面 | 在应用目录 `kimi-desktop/daimon-share/daimon/runtime/kimi-code/home/sessions` 和部分 kimi-code-app 目录检查 wire.jsonl。读取 usage.record，跳过 session 汇总。桌面版目录变化需实机核对 |
| WorkBuddy、CodeBuddy | 递归查 `~/.workbuddy/projects`、`~/.workbuddy-ai/projects` 和 `~/.codebuddy/projects`，按会话和 traceId 或消息 ID 合并助手和工具调用的完成记录。读取 usage 或 providerData.rawUsage，输入已包含缓存。不使用水位、积分或代码行数 |
| Antigravity | 从 `~/.gemini` 或 GEMINI_CLI_HOME 下的 antigravity、antigravity-ide、antigravity-cli、antigravity-acp 和 Orca 会话目录查找。读取受支持的 gen_metadata 用量和 PLANNER_RESPONSE 回复。旧 .pb 只数文件，详见下节 |
| TRAE CLI | `~/.trae/cli/{sessions,archived_sessions}/**/rollout-*.jsonl`，支持 TRAE_HOME、TRAECLI_HOME。只读 token_usage_record 的 payload.usage，输入含缓存、输出含推理，忽略界面镜像。相同线程和 response_id 去重，忽略其他线程的回放。旧版见下文 |
| iFlow CLI、ZCode、通义灵码 | `~/.iflow/projects/**/session-*.jsonl`、`~/.zcode/projects/**/*.jsonl`、`~/.lingma/{projects,transcripts}/**/*.jsonl` 和 `~/.lingma/cache/projects/*/conversation-history/**/*.jsonl`。只计带时间的助手消息，取消息内明确的模型、usage、token_usage 或 usageMetadata。没有计量时只计记录 |
| 悟空 Wukong | `~/.wukong/data/wukong.db` 或 WUKONG_DB_PATH。按任务时间统计 todos.actual_tokens。未覆盖父会话时可读 fork_agent_tasks.tokens_used。只取有总量的任务，不累计步骤、并行工具、积分或提示内容。缺少明确版本时不猜模型 |
| QwenPaw / CoPaw | `~/.copaw/token_usage.json` 或 `~/.qwenpaw/token_usage.json`，只选一份避免迁移重复。支持 QWENPAW_WORKING_DIR、COPAW_WORKING_DIR 与 QWENPAW_TOKEN_USAGE_FILE。按本地日期和账本条目统计，优先总量，分项按完整输入与输出相加，cache_eligible_input_tokens 可补全输入。无法还原具体调用次数或时刻 |
| Orca | 在应用目录 `orca/agent-session-domain.db` 中提取关联句柄，与 Codex、OpenCode、Antigravity 的本机标识在内存中匹配。只输出匹配数和引用数，覆盖全部被扫描的会话。未匹配时不猜用量，Orca 日汇总不另计 |

应用内真实版本、旧缓存和迁移路径可能不同。若只剩索引、无权限或没有可读日志，可以用授权的导出补充。启动时选择 `d` 或用 `--diagnose` 检查格式。此操作在本地抽样每个文件的前 64 条解析结果，仅记录白名单字段及类型数量。SQLite 只查白名单表和列，未识别结构可能为空。输入 `--diagnose --input "文件"` 可单独诊断未知数据库或导出。不会输出聊天内容、会话标识、数据库样本值或文件路径。

## Grok、Cursor、Muse Spark、Hermes 和 OpenClaw

- Grok Build 按会话和报告时区的自然日选择有用量的最高优先级来源。逐轮报告有完整的 `modelUsage` 时使用分型号计数，避免重复累加轮次总计。旧版更新日志优先取 `turn_completed` 的实际用量，只对有基线的累计快照计算增量。缓存和推理明细不重复加。不同日志只覆盖一天中一部分时可能少计，查看 `grok_overlap`。
- Grok 账号导出只取 `conversations[].responses[].response` 中的助手回复，有时间但没有型号时留作未知。Grok 模型可在其他 Agent 中出现。`xai/` 和 `x-ai/` 前缀都能识别。
- Cursor 桌面库只查询 `bubbleId:*:*` 中 `type=2` 的助手记录，跳过报错、取消和思考项。只取键、时间、模型和计数字段。数据库缺表、结构变更、缺少 SQLite JSON 支持时可能无法读取。CLI 和云端历史未必保存在此。可用 `--input state.vscdb --as-client Cursor` 单独读取已复制的文件。
- Cursor 面板和本地库使用不同的标识。同一个自然日有可计量数据时，优先级为面板 JSON、面板 CSV、本地库。其他日期保留。查看 `cursor_overlap`。避免让不完整的导出替换整天，不要重复导入没有事件 ID 的相交报表。Composer 版本归 Cursor，在 Cursor 里用 Claude 则归 Anthropic。Auto 保持选模模式。
- Muse Spark 在模型和厂商统计中归 Meta，保留 Open 等版本差异，和讯飞星火分开。Meta AI 只支持用户提供的用量表或指定 `--as-client "Meta AI"` 的助手消息 JSON。支持 `messages[].sender_name` 为 Meta AI 且带 `timestamp_ms` 的记录。不会把所有 Meta AI 会话都当成 Muse Spark。
- Hermes Agent 的多配置库和 OpenClaw 的多配置目录分别查找。有 `OPENCLAW_STATE_DIR` 时按指定目录扫描，默认扫描不含 `.jsonl.deleted.*`。OpenClaw 的重置归档和活动日志按已有记录 ID 去重。`Hermess` 和 `Open Claw` 是别名。

## 百度搭子和文心 AI

百度搭子检查应用数据目录下的 `qianfan-desktop-app/qianfan_desk_xdg/<安装标识>/data/opencode/opencode.db`，也检查无安装标识的层级及 DuMate、Dumate 目录名。Windows 以 `%APPDATA%` 为根，macOS 尝试 `~/Library/Application Support`，Linux 尝试 XDG 配置目录。按公开 Windows 路径和样例实现，macOS 同结构路径未经实机确认。也可用 `--input "/备份/opencode.db" --as-client DuMate`。不要上传原始会话库。

只读取 message 或 session_message 表的助手记录。providerID 或 model.providerID 需为 QianfanPersonalQuota。不同安装里的同会话同消息以 time_updated 较新的副本为准。优先 tokens.total，缺失时按输入、输出与独立缓存读写相加。推理包含在输出中。零占位只计记录。dumate_unverified 表示未确认来自千帆的记录，可能包括自定义渠道和其他软件导入的历史。dumate_unknown_db 表示未识别表结构。实现参考 [DuMate 公开格式说明](https://github.com/xiufengsun/TokenTracker/blob/HEAD/docs/dumate.md)。

文心 AI 支持通用表和带角色的 JSON，例如 `conversations[].messages[]` 或 `messages[]`。指定 `--as-client 文心AI` 时只保留有时间的助手消息或用量条目。角色可用 role，时间可用 createdAt，型号可用 model，用量可用 usage.total_tokens。缺型号时不会把产品名推断成具体版本。无法读取账号侧未导出的历史。

## 生成任务和普通模型共用统计

支持导入 CSV、JSON、JSONL，建议用 [生成记录表](creation-template.csv) 每行填写一次实际调用。使用时间填真实日期或带时区的时间，客户端填使用入口，模型名称填日志中的型号。未知 Token 留空。任务 ID 可用于对同一入口内的重试查询去重。无 ID 时无法可靠识别重复轮询，请只保留最终结果。状态列留空表示已整理好的有效记录。有状态时仅接受成功或已完成等明确状态。

| 来源 | 可识别的内容 |
| --- | --- |
| 火山方舟 | Seedance 等结果的 id、model、status、created_at、usage.total_tokens。cgt- 前缀配合状态可识别方舟入口。保留具体版本、Fast、Pro 和日期后缀 |
| 阿里云百炼 | HappyWan、Wan 等任务的 model、output.task_id、task_status 和 submit_time，缺提交时间可用 end_time。duration、video_count、费用、积分和时长都不折成 Token |
| LibTV | 指定 `--as-client LibTV`，或识别带 LibLib.tv 画布地址的 messages。只计带时间的助手回复或任务。部分接口只返回消息 ID 和正文，不能确定年度时跳过，请用带日期的导出或表格补足 |
| 本地 Agent | 从 Codex 的 function_call_output 或 custom_tool_call_output、Claude Code 的 tool_result、Pi 和 OpenClaw 的 toolResult 中识别部分结构化结果。要求有明确视频模型、任务 ID、成功状态和时间，或带 ID 和时间的 LibTV 助手回复。只提及模型或发送生成请求不计入。不会打开媒体、下载结果或读取浏览器记录 |

generation_skipped 是未确认成功的任务或回复，generation_missing_time 表示缺少时间。generation_tool_results 是去重和年度筛选前的工具结果数。工具返回的历史查询或复制数据可能与另一入口的导出重叠，只有同一入口下相同的任务 ID 能可靠合并。原始工具调用的语言模型用量和另外完成的视频任务都可计入，只有各自明确给出的 Token 才进入总量。LibTV 搜索匹配相关型号在所有入口的汇总，单独统计时按 display.series 的 client 与 model 同时筛选。

参考 [LibTV 官方会话技能](https://github.com/libtv-labs/libtv-skills)、[阿里云 HappyWan](https://github.com/AlibabaCloud-Official/HappyWan)、[HappyWan 返回样例](https://github.com/cnblogs/dashscope-sdk/blob/HEAD/docs/bailian/happywan-video-generation-api-reference.md) 和 [Seedance 任务样例](https://github.com/openakita/openakita/blob/HEAD/skills/seedance-video/视频生成教程.md)。

## DeepSeek Harness 的覆盖与限制

在 Mac 和 Windows 的用户目录下检查上表中的文件。设置 `DSH_HOME` 会替换默认的 `~/.dsh`。也可以用 `--input "/备份/sessions"`，或使用 `--input "sessions.sqlite" --as-client "DeepSeek Harness"` 读取独立复制的会话库。`--home` 不使用机器上的环境变量。快速清单只数候选文件，单文件启动器的 `--inventory` 可能列出同一会话的多个版本。

- **客户端和模型分开统计**。优先使用 `data.message.source.model`，其次取消息、事件中的型号，缺少时参考请求配置和模型选择。根据型号判断厂商。保留 `deepseek-chat`、`deepseek-reasoner` 等别名，不据此推测具体版本。在其他客户端调用的 DeepSeek 也会进入厂商汇总。DeepSeek 网页导出单列。
- **每次调用只取一次计数**。JSONL 以 `time` 为准，读取 `assistant/message`，以及有用量的 `assistant/attempt` 和 `compaction/summary`。优先使用事件内的 usage，缺失时取流里最后一条 usage。重试通知和整轮汇总不再累加。原生计数优先 totalTokens，否则需要 inputTokens、outputTokens、cacheReadTokens 和 cacheWriteTokens 四项齐全。reasoningTokens 已在输出中。兼容接口的 prompt_tokens 已含缓存命中。只有回复而没有完整用量时保留记录。
- **去重**。同一目录按格式版本号从大到小选择一份日志。旧版跳过 seedLength 指定的前缀，新版分支只保留最后一个标注 inherited 的 session/end-seed 之后的记录。缺失该边界时跳过分支。SQLite 仅查 session_llm_calls 的计量字段，用 inherited_count 排除共享历史。有明确会话 ID 和 seq 时可合并日志与库中的同一调用。SQLite 视图只含已生成索引的模型调用，覆盖可能少于完整日志。
- **核对缺失**。dsh_missing_zstd 表示没有可用的解压器，dsh_missing_view 表示缺用量视图，dsh_incomplete_usage 表示计数不全，dsh_seed_incomplete 表示缺少继承边界。dsh_older_generations 和 dsh_inherited 分别统计跳过的旧版本文件和继承记录。不要用旧汇总推算新入口的用量。

参考官方实现的 [JSONL 存储](https://github.com/deepseek-ai/deepseek-harness/blob/c66d0951286d8351e85186dc50d660ae2703ba4c/packages/session/session-persistence-jsonl/README.md)、[SQLite 查询](https://github.com/deepseek-ai/deepseek-harness/blob/c66d0951286d8351e85186dc50d660ae2703ba4c/packages/session/session-persistence-sqlite/README.md) 和 [Token 计数](https://github.com/deepseek-ai/deepseek-harness/blob/c66d0951286d8351e85186dc50d660ae2703ba4c/packages/llm/token-meter/src/turn-usage.ts)。

## Google Antigravity 的覆盖与限制

每个根目录检查 `conversations` 和 `implicit` 的 .db 文件、`brain/*/.system_generated/logs/transcript*.jsonl`，以及 antigravity 根目录的会话 .db。排除 conversation_summaries.db。Orca 会检查应用数据目录内 `orca/agy-sessions/*` 和 `orca/antigravity-chat/antigravity-acp`。应用目录只提示可能安装，不能证实使用。

- SQLite 以只读方式查询普通表 gen_metadata 的 idx 和 data。仅识别已知 Protobuf 布局，跳过未知字段。按每次生成的输入、缓存读、缓存写和输出合计。输出包含推理，缺少合计才把推理和可见输出相加。模型优先取显示名，再看明确的模型 ID。数字枚举和路由占位符不会转换为具体版本。
- 时间使用生成记录内的 seconds/nanos。缺失时才按步骤标识和可用的 bot 标识关联 steps.metadata。时间冲突、无可靠时间、格式异常或过大的记录不计入，详见 agy_missing_time、agy_invalid_rows、agy_unrecognized_db。文件修改时间无法代表会话内的使用时间。
- 同一会话按响应 ID 或行号合并副本。文本日志按会话和步骤去重。相同会话同月有可识别的数据库记录时，不再叠加文本日志，对应 agy_overlapping_logs。数据库只覆盖部分记录时可能少计。旧版 .pb 不解析，记录 agy_legacy_files。没有调用运行中客户端、读取登录信息或获取远程用量。
- 旧版含日志的 TRAE CLI 另检查 Mac 的 `~/Library/Caches/trae-cli/sessions/*/traces.jsonl`、Windows 的 `%LOCALAPPDATA%/trae-cli/cache/sessions/*/traces.jsonl` 及 Linux 对应缓存。按会话从 model.stream.eino、model.real_call、model.call 选择一层，加上独立 model.generate。相同会话月份优先使用新版记录。TRAE 编辑器自身聊天需要另行导入。

## 导入与扩展

`--input` 可接一个 UTF-8 文件或一个仅放目标数据的目录。可重复传入，支持 .csv、.json、.jsonl、.ndjson、.jsonl.gz、.jsonl.zst、.jsonl.zstd 和指定名称的本地数据库。ZIP 先解压。只读导入时优先选具体文件，避免目录内含多份导出、旧报告或配置。SQLite 备份需保持一致，运行中的 WAL 数据库建议直接在本机读取。

| 来源 | 建议导入的文件 | 限制 |
| --- | --- | --- |
| ChatGPT | 数据导出中的 conversations.json 或同结构分片 | mapping 内可见的 assistant 消息，model_slug 缺失时只知道产品。可能包含重生成分支 |
| Claude.ai | 含 chat_messages 的会话 JSON | 统计 assistant 及其时间。缺失版本和用量不猜测 |
| DeepSeek 网页 | 含 mapping 的 conversations.json 或 chat_sessions 下单个 JSON | 带 RESPONSE 的消息，按 inserted_at 计时 |
| Gemini 网页 | Google Takeout 中的 Gemini Apps 活动 MyActivity.json | 支持 header 和 time 齐全、标题为 Prompted 等已识别前缀的活动。只计提示活动，语言变体可能漏记。未解析 HTML |
| Cursor | 面板 CSV 或含 usageEventsDisplay 的 JSON | Date、Model、Total Tokens、Cache Read、Kind 等或 tokenUsage。跳过 Errored。auto 无法还原实际模型 |
| Grok | 解压后的 prod-grok-backend.json | 读取助手回复及明确给出的型号和用量，支持嵌套日期 |
| Meta AI | 手动指定来源的消息 JSON 或通用表格 | 只使用可识别的助手消息或用量行，缺少的型号和 Token 不猜测 |
| Cherry Studio | 本地选择解压后的 JSON，支持 indexedDB.topics[].messages | 仅按有时间的助手消息统计，不叠加 message_blocks。备份可能包含账号、配置和聊天，务必保留在本地 |
| 豆包办公、钉钉 AI、飞书 Aily、WPS AI、腾讯元宝、扣子等 | 用 `--as-client "豆包办公" --input "导出.json"` 指定通用导出 | 支持 messages 中的 assistant 或 bot、createdAt、model、usage 等常见字段，缺少用量只记记录。原生存储格式待实机验证 |
| 其他模型或网关 | 下方通用文件、含时间与模型的 API 返回、OpenAI 用量 data/results、Ollama 计数等 | 不推断 API 费用。聚合行按原记录时间记为一条，不能从月总量还原半月趋势 |

可直接复制 [空白中文 CSV 模板](office-template.csv)。支持使用时间、客户端、模型、厂商、输入 Token、输出 Token、总 Token 数、请求 ID 和可选的角色列。通用 CSV 每行一条记录，时间必填。优先填原始 model ID，保留版本号。总量可留空，若能提供输入和输出两列可替换为 `input_tokens,output_tokens`。client 表示入口，vendor 表示模型厂商。数字、时间、ID 均为示例。

```csv
timestamp,client,vendor,model,total_tokens,request_id
2026-02-15T18:20:00+08:00,My IDE,月之暗面,kimi-k2.5,1320,req-1
2026-02-16T09:30:00+08:00,OpenRouter,,qwen/qwen3-coder,2740,req-2
2026-02-16T10:30:00+08:00,ChatGPT,OpenAI,gpt-5.4,,reply-3
```

通用 JSON 数组或 JSONL 也可以用 `{"timestamp":"2026-02-16T11:30:00+08:00","client":"API","model":"deepseek-chat","usage":{"prompt_tokens":38,"completion_tokens":16}}`。优先使用 total_tokens，其次是成对输入和输出。只有一侧时视为用量缺失。时间支持 ISO 8601、Unix 秒/毫秒等。没有时区时按目标时区处理，默认运行电脑本地时区。Windows 缺 IANA 数据库可用 `--tz +08:00`。无时间记录不以文件修改日期替代。

## 具体模型与证据

用量来自原有会话记录，查表只补名称或产品模式，不增加 Token。指定 `--home` 时只查该主目录下的目录数据。只传 `--input` 时不会访问本机其他目录。使用 `--discover` 或 `--diagnose` 不加载模型目录。

1. Qoder IDE 首选 `chat_message.model_info.model_key`。缺失时按 session_id 与 request_id 同时匹配，投影 `chat_record.extra.modelConfig.key`，同一请求可有多条消息。若还缺模型，保留其他可用的模型字段或编号，最后看主库和备份 `chat_session.preferred_model_info.preferred_model`，标为会话偏好推定。有 session_type 时仅接受 quest 类型。没有会话表时仍保留消息。偏好表示配置线索，不能证实某次调用的底层模型。
2. Qoder CLI 完成事件本身缺模型时，在同一个 segments 文件内查找同一 turn_id 最近一次 turn.started 的 data.model。不会把一个文件中的模型带到另一个文件。QoderWork 和千问办公先用消息型号，缺失时通过 messages.sub_chat_id 关联 sub_chats.id，取 model_level，并标注子会话档位。
3. Qoder 读取应用目录中 `Qoder/User/globalStorage/state.vscdb` 的 ItemTable。查询只在 key 匹配 `aicoding.modelMap.enterprise.cache.%` 的记录上展开 JSON 数组，向解析器返回 key 和 displayName 两项。不会导出账户后缀、缓存原文或其他设置。
4. Qoder 历史目录来自 `Qoder/logs/**/1-Qoder.log` 中的 name 和 displayName 对。时间取日志行或所在日期目录。每个别名选取不晚于用量事件的最近快照并标注「历史目录推定」。早于该别名首份历史快照、同一时间有冲突时保留别名。没有历史记录的键才使用无时间的当前目录。配置改变时间与快照时间可能有偏差，旧日志清理后无法确定历史版本。
5. OpenCode 和千问办公查 `orca/agent-model-catalog.db` 的 rows.value。只解析 z1: 前缀的 Base64 压缩数据，使用本机 Zstandard 解码器，递归配对同一对象的 id 与 label，并去掉完整重复的 ID/ID 和 名 / 名。有效映射按显示名归类。未解析 mode 编号、gmodel 等内部键各自保留。应用模式按客户端和模式分别显示，不猜厂商。
6. 千问办公优先查 Orca 目录，未收录的键再查 Qoder 目录。没有目录记录且未提供手动映射时，Qoder 家族和千问办公的少数已知键使用内置展示名。gm51model 显示 GLM-5.1，gmodel 和 gmodel_latest 显示 GLM，qmodel 与 qmodel_latest 显示 Qwen，qmodel_preview 和 q35model_preview 分别为 Qwen 预览版和 Qwen3.5 预览版。系列名称不能证实调用的版本。私有核对表保留原始键及其来源。存在目录冲突或历史快照晚于记录时不套用上述提示。

`summary.json` 的 schema 2 新增 model_kinds 和 model_evidence。前者按类型统计，后者和 `model-evidence.csv` 一样按客户端、厂商、型号、类型及来源汇总。模型行的 kinds 与 sources 列出名称依据。`half-month.csv` 和可选的 `events.csv` 新增 model_kind 与 model_source。各表是同一批用量的不同汇总，不可相加。unknown_model 只统计缺失安全标识的记录。实际型号指日志中直接声明的可识别型号，目录映射包含本机显示名和手动映射。产品模式、未解析别名及缺失单列，均不作为主力型号切换的依据。缺少数据库 JSON 函数、权限或 Zstandard 解码器可能影响型号回填，见 diagnostics。

## 自定义版本和厂商

可识别 deepseek-ai、zai-org、MiniMaxAI、ByteDance-Seed 等前缀和部分中文型号。dashscope、volcengine 等平台前缀会从型号中去掉。识别 OpenAI、Anthropic、Google、月之暗面、阿里巴巴、DeepSeek、智谱、字节跳动、MiniMax、腾讯、百度、阶跃星辰、小米、Meta、Mistral AI、xAI 等常见命名。先去除已知路由前缀，再按模型 ID 推断厂商。保留版本、日期和变体。不同大小写和拼写可能分列。自动路由和别名无法准确反推出模型。通过 `--aliases aliases.json` 做显式映射，优先于自动目录，键必须匹配日志原名。示例只说明格式，按自己的真实配置替换。

```json
{
  "work-chat": {"model": "qwen3-coder", "vendor": "阿里巴巴"},
  "my-local-endpoint": {"model": "deepseek-v3", "vendor": "DeepSeek"}
}
```

不要对一整年曾切换后端的别名做单一映射。标签只接受常用英文、数字、汉字、空格和部分模型标点，最长 120 字符。疑似密钥、网址、绝对路径、脚本或公式等标签会被隐藏。仍应人工检查自定义标签的隐私。

## 展示名称和内部依据

`summary.json` 的 `display` 字段与 HTML 页面使用同一套数据，包括 models、vendors、clients、best_partner、distribution、series、periods、switches 和 metric。厂商仅显示厂商名称。智谱、智谱 AI、Zhipu AI、Z.AI 等统一归入智谱，Kimi-K3 同名合并，版本不同的 Kimi-K3.1-Pro 仍单列。汇总时先处理名称再按事件累计，因此同日活跃天数、首次日期、半月占比和主力变化均与展示排行一致。

`display.best_partner` 保留 vendor、client、model 与该组合全年累计的 tokens。计算时按全年榜单的 Token 顺序排除「其他」、未知名称及汇总项。只有模型、厂商和客户端三个榜首在同一条正用量记录中出现时，才直接采用三者。否则锁定首位具体型号，将其所有正用量记录按厂商与客户端配对后跨半月累计，选择总量最高的一组。榜单同量时沿用排行的记录数和名称顺序，候选组合同量时按厂商及客户端名称排序。缺少正用量或首位具体型号没有有效搭配时返回 null。切换图表维度、选择记录数或隐藏曲线都不会影响这项年度结果。

非具体型号按「其他」汇总。没有明确厂商的用量计入厂商「其他」。有正 Token 时各维度的饼图使用全年已知 Token 总量，取前十个具名项，其余与已有「其他」合并。占比以未四舍五入的整数计算，显示百分比可能存在舍入误差。曲线保留原始半月点并使用单调三次插值，图表的点选、占比和排行均以原值计算，缺失区间保持断开。全年无正 Token 时，网页按记录数绘制分布，JSON 的 distribution 仍是空的 Token 分布。

原始汇总与识别依据保留在根层的 models、vendors、series、model_kinds、model_evidence 及本地 CSV。HTML 不嵌入这些内部明细。展示汇总和内部汇总来自同一批用量，不能相加。

## 分享图口径

公开昵称来自 `--nickname`、启动器年份后的名字或重画时汇总里的 `nickname`。空白或未指定时，标题用「我的」。每个宽字符占 1/8，英文字母、数字及普通空格各占 1/14，按顺序保留能放下的前缀，超长后附加三个英文点 `...`。仅保存显示名，重画不重复加点。昵称与固定的作者署名分开处理。中文字形内置在 `scripts/name_letters.py`，不需要系统字体。

默认版式采用汇总数字、允许展示的名称和首末记录日期。日期精确到日，只在第 01 张方图和长图标明。厂商和入口按固定名称筛选，型号还要符合已知产品系列与版本格式。内部键、未知别名、对话内容、路径、会话和请求标识都不用于制图。PNG 只写图像头、像素和结束块。只在本地生成，不上传。

默认横幅左下角采用与年报相同的最佳搭子。组合缺失或含不可公开的名称时显示活跃天数。右侧按半月绘制用量最高的五个可展示型号，图例按峰值出现的时间排列，缺少数据的区间断开。没有可展示的型号时只画全年总量的半月趋势。

每年有 24 期，月用量与活跃天数分别将当月上下半月相加，季度榜首按每六期各型号用量合并。平均每个活跃日使用量等于全年已知总量除以有记录的天数。全年无正 Token 时，图片按记录数排名。此时网页与默认版式使用单列的 display.record_partner，沿用实际组合规则。隐藏的组合不另选替代项。第 03 张回退为入口排行，长图回退为记录总数。经典版在没有正 Token 时保留记录概览。

第 04、06 张按全年排名显示最多五项，第 07 张厂商环图取前十家并将余项合并为一项「其他」。第 08 张按季度展示最常用的具名型号，空白季度显示横线。长图取前五个型号和前四个厂商及客户端。图片隐藏标签时，分母仍为全年总量。网页保留 24 个半月的可交互曲线。经典版另有五个型号的半月小曲线和主力变化方图。

运行时无需联网、系统字体或第三方绘图库。内置字形轮廓源自 Noto Sans CJK SC 与 Liberation Sans，许可与版权说明见 `scripts/lettering.py`。两套样式的长图、独立方图、拼版和 HTML 页脚均显示 Skill 名称 `ai-year-in-review`、作者署名 `@kkkarry` 和 GitHub 主页 `github.com/kkkarry-dev`。不会从使用者的 Git 配置、环境变量或对话记录获取署名。不同字体及图形采样方式可能导致字宽与边缘细节不同。

## 用旧汇总重画

`--from-summary` 接受带有 series、periods、totals 的旧版汇总，或含 display 的主版汇总。先检查年份、日期范围和 24 期合计，按三个维度的共同记录重新计算排行、主力更替、占比和最佳搭子。不会直接采用文件中已有的组合或加入本机其他数据。沿用原始模拟标记。输出 `report.html`、仅供展示的 `summary.json` 及默认分享图片。旧汇总未提供的来源诊断、首笔计量日期和逐条记录无法完全恢复。保留原文件供核对。

## 读懂结果

- `summary.json` 中 totals、models、vendors、clients 提供 tokens、records、metered、unknown_model、days、first、first_metered、last。series 按期和三个维度交叉汇总。periods 的 period 为 1–24，两期组成一个自然月。new_models 是本年首次看见的版本。switches 仅含相邻且唯一榜首变化，metric 标明依据。排行榜和曲线默认只以有计量的 Token 比较，全部无正用量时改用记录数。
- `half-month.csv` 只输出有记录的组合。没有记录不等于没有使用。网页趋势图上，某型号在一期内未出现或缺少当前指标时，该型号在这期断线。已记录的零值保留，分母为零时不画占比。点击「记录数」可查看无用量记录。汇总数值可能与厂商计费口径不同。
- 同来源内容完全相同的普通文件跳过副本。相同客户端和稳定消息 ID 保留较完整的用量，Claude 两端共享去重；同源中无 ID 的相同行可能是真实多次调用，所以保留。跨端同秒、同模型、同已知 Token 的记录仅提示核对。导入可能与本机日志重叠，建议将网关账单单独出报表。
- 网页月度表按客户端累计每两期的用量，以万 Token 表示，先加总再取整。小于 5000 的正用量显示为「<1」，零、没有记录的横线和仅有消息的「有记录」分别展示。月、半年与年度都能点选核对未取整的数据。
- `monthly-coverage.csv` 每端 12 行。已计入表示至少一条有用量，另看 metered / records。仅有记录表示有日期但 Token 未知。缺权限是该端存在读取受限的路径，无法断言这些文件属于哪个月份。待核验表示存在候选文件但没有该年有效数据。已合并、入口关联、仅有索引均不额外计量。
- 检查 diagnostics 中的 missing_input、unreadable、malformed、invalid_time、invalid_tokens、missing_zstd、no_events、outside_year、duplicates、duplicate_files、possible_overlap、counter_resets、prior_balance、session_summaries、hermes_summaries。诊断按所扫描文件统计，部分项目含年度外数据。格式未知、压缩归档、日志保留期限、Codex 子会话重放、时区和同一别名切换后端都会影响精度。无法判断跨端重复时不宣称全量精确。
- 普通数据无需第三方包。Zstandard 压缩归档优先用 Python 3.14+ 自带的 compression.zstd，也支持现有的 zstandard 模块、zstd 命令、本机 Python 3.14 或 3.15 和带 Zstandard 的 Node.js。没有解码器时记录 missing_zstd。脚本不会联网下载安装依赖。脚本返回 0 表示成功，2 表示参数或输出问题，3 表示指定年份无有效数据。

## 格式核对资料

[Codex 累计用量](https://github.com/openai/symphony/blob/main/elixir/docs/token_accounting.md) · [Claude Code 重复快照](https://github.com/anthropics/claude-code/issues/91775) · [Claude Desktop Agent 日志](https://tokenuse.app/docs/development/tools/claude-code/) · [Gemini CLI 的 JSONL 更新](https://github.com/farion1231/cc-switch/issues/7384) · [Kimi Code 会话](https://moonshotai.github.io/kimi-code/en/guides/sessions.html) · [Qwen Code 会话格式](https://github.com/QwenLM/qwen-code/discussions/10579) · [OpenCode 存储](https://opencode.ai/docs/cli/providers) · [Hermes 存储](https://github.com/NousResearch/hermes-agent/blob/main/apps/docs/content/en/developer-guide/session-storage.md) · [VS Code 用户目录](https://code.visualstudio.com/docs/configure/profiles) · [Google 导出](https://support.google.com/gemini/answer/16920332) · [Copilot CLI 用量](https://tokenuse.app/docs/development/tools/copilot/) · [多客户端字段示例](https://github.com/ben-vargas/ai-tokscale)

[Qoder 会话位置](https://docs.qoder.com/zh/cli/sessions) · [Qoder IDE 数据字段](https://github.com/dgjin/qoder-token-usage) · [Qoder 占位计数讨论](https://github.com/Javis603/token-monitor/issues/733) · [Kimi 桌面日志](https://github.com/chattymin/PokeTokenBar/issues/386) · [WorkBuddy 本地数据](https://github.com/owent/llm-usage/blob/main/docs/validation/desktop-usage/m4-buddy-local.md) · [Antigravity 格式](https://github.com/tether-org-ai/tether-ai/blob/main/docs/formats/antigravity.md) · [Node.js Zstandard](https://nodejs.org/api/zlib.html#zlibcreatezstddecompressoptions)


## 新增格式的核对资料

[Antigravity SQLite 表与时间](https://github.com/steipete/CodexBar/blob/main/docs/antigravity.md) · [Antigravity 用量字段](https://github.com/getagentseal/codeburn/blob/main/docs/providers/antigravity.md) · [TRAE CLI](https://github.com/vibe-cafe/vibe-usage/blob/main/src/parsers/trae-cli.js) · [ZCode](https://github.com/junhoyeo/tokscale/blob/main/crates/tokscale-core/src/sessions/zcode.rs) · [iFlow](https://github.com/kenn-io/agentsview/tree/main/internal/parser/iflow) · [QwenPaw 账本](https://github.com/agentscope-ai/QwenPaw/blob/main/src/qwenpaw/token_usage/manager.py) · [通义灵码与悟空样例](https://github.com/MapleEve/company-aitrack/blob/main/e2e/local_usage_matrix.py) · [Cherry Studio 备份结构](https://github.com/Chevey339/kelivo/blob/main/lib/core/services/backup/cherry_importer.dart)

上述结构包含社区维护的公开样例。适配已用合成数据验证，实际产品升级可能改变路径、字段和计量口径。

### 本地会话格式与模型名称

[Grok Build](https://github.com/junhoyeo/tokscale/blob/HEAD/crates/tokscale-core/src/sessions/grok.rs) · [Grok 导出结构](https://github.com/moeru-ai/airi/blob/HEAD/packages/chat-importers/src/sources/grok.ts) · [Cursor 本机格式](https://github.com/wakatime/wakatime-cli/blob/HEAD/pkg/ai/cursor.go) · [Cursor 用量](https://github.com/junhoyeo/tokscale/blob/HEAD/crates/tokscale-core/src/sessions/cursor.rs) · [Muse Spark 型号](https://github.com/huggingface/transformers/blob/HEAD/docs/source/en/model_doc/muse_spark.md) · [Hermes 表结构](https://github.com/NousResearch/hermes-agent/blob/HEAD/persistence/sqlite/_schema.py)

这些资料用于核对字段，覆盖范围取决于本机版本和保留的记录。脚本在离线环境运行。
