"""Bundle the existing skill and report template into one inspectable macOS command."""
from pathlib import Path
import ast
import sys

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"

SHELL = r'''#!/bin/zsh -f
# Local, read-only input. Creates reports in ~/AI-Year-in-Review only.
# --inventory uses only zsh and does not open the logs.
emulate -L zsh
umask 077
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
count_candidates() {
    local client="$1"
    shift
    print -r -- "$client   $#"
}
inventory() {
    local folder="$HOME/AI-Year-in-Review"
    local apps="$HOME/Library/Application Support"
    local codex="${CODEX_HOME:-$HOME/.codex}"
    local opencode="${OPENCODE_DATA_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/opencode}"
    local hermes="${HERMES_HOME:-$HOME/.hermes}"
    local grok="${GROK_HOME:-$HOME/.grok}"
    local dsh_home="${DSH_HOME:-$HOME/.dsh}"
    /bin/mkdir -p "$folder" || return 1
    local result="$folder/coverage-$(/bin/date +%Y%m%d-%H%M%S)-$$.txt"
    {
        print "AI 年报 · Mac 快速检查（仅候选文件数，不代表使用次数）"
        count_candidates "Codex" "$codex"/{sessions,archived_sessions}/**/*.jsonl{,.gz,.zst}(N.)
        count_candidates "DeepSeek Harness (dsh)" "$dsh_home"/sessions/{*/*/session{,.v<->}.jsonl{,.zstd},.segments/sessions.sqlite}(N.) "$HOME"/.dsh-*/sessions/{*/*/session{,.v<->}.jsonl{,.zstd},.segments/sessions.sqlite}(N.)
        count_candidates "Qoder 完成事件" "$HOME"/{.qoder,.qoder-cn}/logs/sessions/**/segments/*.jsonl(N.)
        count_candidates "Qoder CLI" "$HOME"/{.qoder,.qoder-cn,.qoder-cli}/{projects,archived_sessions,archive/projects,backups/projects}/**/*.jsonl{,.gz,.zst,.bak}(N.)
        count_candidates "Qoder Desktop" "$apps"/com.qoder.app.stable/main.sqlite(N.)
        count_candidates "Qoder IDE" "$apps"/Qoder/SharedClientCache/{cache/db/local.db,cache/db/local.db.bak-????????,cli/projects/**/*.jsonl,cli/archived_sessions/**/*.jsonl}(N.)
        count_candidates "QoderWork" "$HOME"/.qoderwork/projects/**/*.jsonl(N.)
        count_candidates "QwenWorkCN" "$HOME"/.qwenworkcn/projects/**/*.jsonl(N.)
        count_candidates "千问办公数据库" "$apps"/QwenWorkCN/data/agents*.db(N.) "$HOME"/.qwenworkcn/.harness/flash-cli/qwenwork/qwenwork.db(N.)
        count_candidates "QoderWork 数据库" "$apps"/QoderWork/data/agents*.db(N.)
        count_candidates "WorkBuddy" "$HOME"/{.workbuddy,.workbuddy-ai}/projects/**/*.jsonl(N.)
        count_candidates "CodeBuddy" "$HOME"/.codebuddy/projects/**/*.jsonl(N.)
        count_candidates "百度搭子 (DuMate)" "$apps"/{qianfan-desktop-app,DuMate,Dumate}/qianfan_desk_xdg/{,*/}data/opencode/opencode.db(N.)
        count_candidates "Kimi Code 桌面" "$apps"/kimi-desktop/daimon-share/daimon/runtime/kimi-code/home/sessions/**/wire.jsonl(N.)
        count_candidates "Orca（仅入口）" "$apps"/orca/agent-session-domain.db(N.)
        local gemini_home="${GEMINI_CLI_HOME:-$HOME/.gemini}"
        count_candidates "Antigravity 日志" "$gemini_home"/antigravity{,-cli,-ide,-acp}/brain/*/.system_generated/logs/transcript*.jsonl(N.) "$apps"/orca/{agy-sessions/*,antigravity-chat/antigravity-acp}/brain/*/.system_generated/logs/transcript*.jsonl(N.)
        count_candidates "Antigravity 会话库" "$gemini_home"/antigravity{,-cli,-ide,-acp}/{conversations,implicit}/*.db(N.) "$gemini_home"/antigravity/*.db(N.) "$apps"/orca/{agy-sessions/*,antigravity-chat/antigravity-acp}/{conversations,implicit}/*.db(N.)
        count_candidates "Antigravity 旧格式（仅提示）" "$gemini_home"/antigravity{,-cli,-ide,-acp}/{conversations,implicit}/*.pb(N.) "$apps"/orca/{agy-sessions/*,antigravity-chat/antigravity-acp}/{conversations,implicit}/*.pb(N.)
        count_candidates "TRAE CLI" "$HOME"/.trae/cli/{sessions,archived_sessions}/**/rollout-*.jsonl(N.) "$HOME"/Library/Caches/trae-cli/sessions/*/traces.jsonl(N.)
        count_candidates "通义灵码" "$HOME"/.lingma/{projects,transcripts}/**/*.jsonl(N.) "$HOME"/.lingma/cache/projects/*/conversation-history/**/*.jsonl(N.)
        count_candidates "悟空 Wukong" "$HOME"/.wukong/data/wukong.db(N.)
        count_candidates "QwenPaw / CoPaw" "$HOME"/{.qwenpaw,.copaw}/token_usage.json(N.)
        count_candidates "iFlow CLI" "$HOME"/.iflow/projects/**/session-*.jsonl(N.)
        count_candidates "ZCode" "$HOME"/.zcode/projects/**/*.jsonl(N.)
        count_candidates "Claude Code" "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/projects"/**/*.jsonl(N.)
        count_candidates "Claude Code 日汇总" "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/stats-cache.json(N.)
        count_candidates "Claude Desktop" "$apps/Claude/local-agent-mode-sessions"/**/projects/**/*.jsonl(N.)
        count_candidates "Gemini CLI" "$HOME/.gemini/tmp"/*/chats/session-*.json{,l}(N.)
        count_candidates "Qwen Code" "${QWEN_RUNTIME_DIR:-$HOME/.qwen}/projects"/*/chats/**/*.jsonl(N.)
        count_candidates "Kimi CLI" "$HOME/.kimi/sessions"/**/wire.jsonl(N.)
        count_candidates "Kimi Code" "${KIMI_CODE_HOME:-$HOME/.kimi-code}/sessions"/**/wire.jsonl(N.)
        count_candidates "OpenCode" "$opencode"/opencode*.db(N.) "$opencode"/storage/message/**/*.json(N.)
        count_candidates "Kilo CLI" "$HOME/.local/share/kilo"/kilo*.db(N.) "$HOME/.local/share/kilo"/storage/message/**/*.json(N.)
        count_candidates "Copilot CLI" "${COPILOT_HOME:-$HOME/.copilot}/session-state"/*/events.jsonl(N.)
        count_candidates "Pi" "${PI_CODING_AGENT_DIR:-$HOME/.pi/agent}/sessions"/**/*.jsonl(N.)
        local clawhomes=("${OPENCLAW_STATE_DIR:-$HOME/.openclaw}")
        if [[ -z "$OPENCLAW_STATE_DIR" ]]; then
            clawhomes+=("$HOME"/.openclaw-*(N/))
        fi
        count_candidates "OpenClaw" "${^clawhomes[@]}"/agents/*/sessions/*.jsonl{,.reset.*}(N.)
        count_candidates "Cursor" "$apps"/Cursor/User/globalStorage/state.vscdb(N.)
        count_candidates "Grok Build" "$grok"/{sessions/*/*/updates.jsonl,agent-host/sessions/*/usage.json,logs/unified.jsonl}(N.)
        count_candidates "Hermes" "$hermes"/state.db(N.) "$hermes"/profiles/*/state.db(N.)
        local ext
        for ext in saoudrizwan.claude-dev rooveterinaryinc.roo-cline kilocode.kilo-code; do
            count_candidates "$ext" "$apps"/{Code,"Code - Insiders",Cursor,Windsurf,VSCodium,Trae,"Trae CN",Antigravity,"Antigravity IDE"}/User/{,profiles/*/}globalStorage/"$ext"/tasks/*/ui_messages.json(N.)
        done
        print "应用目录提示（不代表有用量记录）"
        local app
        for app in Grok "Grok Build" "Meta AI" "Hermes Agent" Cursor Windsurf ChatGPT Claude Codex Kimi "Kimi Work" "Cherry Studio" Trae "Trae CN" Kiro Zed Gemini Antigravity "Antigravity IDE" "Google Antigravity" Ollama "LM Studio" Chatbox ChatWise 豆包 豆包办公 千问 QwenWorkCN Qoder QoderWork 钉钉 DingTalk 飞书 Feishu "WPS Office" 腾讯元宝 Yuanbao ZCode 悟空 Wukong QwenPaw CoPaw WorkBuddy CodeBuddy OpenCode OpenClaw DeepSeek "DeepSeek Harness" DSH "DSH Desktop" "Visual Studio Code" 百度搭子 DuMate Dumate qianfan-desktop-app 文心 文心AI "文心 AI" 文小言 文心一言 LibTV LibLibTV 即梦 即梦AI 可灵 通义万相; do
            if [[ -d "/Applications/$app.app" || -d "$HOME/Applications/$app.app" || -d "$apps/$app" ]]; then
                print -r -- "$app"
            fi
        done
    } > "$result" || return 1
    /bin/cat "$result"
    print -r -- "本地清单已保存到 $result"
}
if [[ "$1" == "--inventory" ]]; then
    inventory
    exit $?
fi
if ! command -v python3 >/dev/null ||
   { [[ "$OSTYPE" = darwin* && "${commands[python3]}" = /usr/bin/python3 ]] && ! /usr/bin/xcode-select -p >/dev/null 2>&1; } ||
   ! python3 -I -c 'import sys; sys.exit(sys.version_info < (3,9))' >/dev/null 2>&1; then
    print "未找到 Python 3.9+，仅检查可用入口，不读取会话内容。"
    inventory
    exit $?
fi
# Keep the terminal input stream separate from the bundled source below.
python3 -I -X utf8 - "$@" 3<&0 <<'AI_YEAR_LOCAL_PY'
from __future__ import annotations
import os
import sys
sys.stdin = os.fdopen(3, "r", encoding="utf8")
'''


def module(name):
    source = (SCRIPTS / (name+".py")).read_text(encoding="utf8")
    lines = source.splitlines(keepends=True)
    for node in ast.parse(source).body:
        if (isinstance(node, ast.ImportFrom) and node.module in {"__future__", "gravity", "domestic", "generation", "agent_usage", "stores", "adapters", "metrics", "sources", "catalogs", "brand_assets", "brands", "poster", "sharing", "name_letters", "lettering", "share", "replay"}
                or isinstance(node, ast.Import) and node.names[0].name == "review"
                or name in {"review","share"} and isinstance(node, ast.If)):
            lines[node.lineno-1:node.end_lineno] = [""] * (node.end_lineno-node.lineno+1)
    return "".join(lines)


def build(out):
    template = (SCRIPTS/"report.html").read_text(encoding="utf8")
    script = "\n".join(module(m) for m in ("gravity","stores","domestic","generation","agent_usage","sources","adapters","metrics","catalogs",
                                          "lettering","name_letters","brand_assets","brands","poster","sharing","share","replay","review","start"))
    script = script.replace('Path(__file__).with_name("report.html").read_text(encoding="utf8")',
                            'REPORT_HTML').replace("review.main(", "main(")
    assert '"""' not in template
    text = SHELL + 'REPORT_HTML = r"""' + template + '"""\n' + script
    assert "\nAI_YEAR_LOCAL_PY\n" not in text
    out.write_text(text + "\nAI_YEAR_LOCAL_PY\nexit $?\n", encoding="utf8")
    out.chmod(0o755)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
