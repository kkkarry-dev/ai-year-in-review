"""Known local session stores. Explicit imports never trigger broad home discovery."""
import csv
import errno
from fnmatch import fnmatchcase
from gravity import gravity_rows
from generation import CREATIVE_CLIENTS, creation_group
from agent_usage import GROK_BUILD, GROK_FILES, CURSOR, cursor_db_path, cursor_bubbles
from domestic import domestic_roots, OFFICE_EXPORTS, paw_rows, wukong_rows, cherry_rows, DUMATE, dumate_rows
from stores import office_messages, orca_handles, QPROJECTS, QTABLES, QCLIENTS, qoder_sql, open_messages, dsh_calls
import gzip
import shutil
import subprocess
from functools import lru_cache
import io
from contextlib import contextmanager
import json
import os
import re
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

CLAUDE = "Claude Code"
CODEX = "Codex"
DSH = "DeepSeek Harness"
DSH_LOG = re.compile(r"session(?:\.v([1-9][0-9]{0,5}))?\.jsonl(?:\.zstd)?")
GEMINI = "Gemini CLI"
QWEN = "Qwen Code"
KIMI = "Kimi CLI"
KIMICODE = "Kimi Code"
COPILOT = "Copilot CLI"
OPEN = "OpenCode"
KILO = "Kilo CLI"
IMPORT = "导入"
IDE = {"saoudrizwan.claude-dev": "Cline", "rooveterinaryinc.roo-cline": "Roo Code",
       "kilocode.kilo-code": "Kilo Code"}
SUFFIXES = {".csv", ".json", ".jsonl", ".ndjson"}
BAD_DATA = (ValueError, TypeError, AttributeError, KeyError, OverflowError, RecursionError)


class Diagnostics(Counter):
    """Backend IDs stay in memory only. The mapping itself contains numeric diagnostics."""
    def __init__(self):
        super().__init__()
        self.backends={}
        self.references={}
        self.forced=None

    def observe(self,client,value,reference=False):
        if isinstance(value,str) and value:
            index=self.references if reference else self.backends
            index.setdefault(client,set()).add(value)

    def orca(self):
        return {client:dict(referenced=len(ids),matched=len(ids & self.backends.get(client,set())))
                for client,ids in self.references.items()}


GRAVITY_APPS=("antigravity","antigravity-cli","antigravity-ide","antigravity-acp")


def gravity_locations(root,prefix=""):
    for sub in ("conversations","implicit"):
        for ext in ("db","pb"):
            yield "Antigravity",root,prefix+sub+"/*."+ext
    yield "Antigravity",root,prefix+"brain/*/.system_generated/logs/transcript*.jsonl"


def gravity_db(path):
    return (path.suffix in (".db",".pb") and
            (path.parent.name in ("conversations","implicit") and
             any(v in path.parts for v in (*GRAVITY_APPS,"agy-sessions")) or
             path.parent.name=="antigravity" and path.suffix==".db" and path.name!="conversation_summaries.db"))


def roots(home, env):
    def base(name, default):
        return Path(env.get(name) or home / default).expanduser()

    yield from domestic_roots(home,env)
    grok=base("GROK_HOME",".grok")
    yield GROK_BUILD,grok/"agent-host/sessions","*/usage.json"
    yield GROK_BUILD,grok/"sessions","*/*/updates.jsonl"
    yield GROK_BUILD,grok/"logs","unified.jsonl"
    for root,prefix in ((base("DSH_HOME",".dsh")/"sessions",""),(home,".dsh-*/sessions/")):
        yield DSH,root,prefix+"*/*/session*.jsonl*"
        yield DSH,root,prefix+".segments/sessions.sqlite"
    yield "QwenWorkCN",home/".qwenworkcn/.harness/flash-cli/qwenwork","qwenwork.db"
    for folder in (".qoder",".qoder-cn"):
        root=base("QODER_CONFIG_DIR",folder) if folder==".qoder" else home/folder
        yield "Qoder CLI", root/"logs/sessions", "**/segments/*.jsonl"
    for folder, client in QPROJECTS.items():
        root=base("QODER_CONFIG_DIR",folder) if folder==".qoder" else home/folder
        for base_dir in ("projects","archived_sessions","archive/projects","backups/projects"):
            yield client,root/base_dir,"**/*.jsonl*"
        for pattern in ("**/conversation-history/**/*.json","**/conversation-history/**/*.jsonl*"):
            yield client,root/"cache/projects",pattern
    for name, folder in (("WorkBuddy",".workbuddy"),("WorkBuddy",".workbuddy-ai"),("CodeBuddy",".codebuddy")):
        var={".workbuddy":"WORKBUDDY_CONFIG_DIR",".codebuddy":"CODEBUDDY_CONFIG_DIR"}.get(folder)
        root=base(var,folder) if var else home/folder
        yield name, root/"projects", "**/*.jsonl"
    gemini=base("GEMINI_CLI_HOME",".gemini")
    for agy in GRAVITY_APPS:
        yield from gravity_locations(gemini/agy)
    yield "Antigravity",gemini/"antigravity","*.db"
    yield "Claude Code 日汇总",base("CLAUDE_CONFIG_DIR",".claude"),"stats-cache.json"
    yield CLAUDE, base("CLAUDE_CONFIG_DIR", ".claude") / "projects", "**/*.jsonl"
    for folder in ("sessions", "archived_sessions"):
        for suffix in (".jsonl", ".jsonl.gz", ".jsonl.zst"):
            yield CODEX, base("CODEX_HOME", ".codex") / folder, "**/*" + suffix
    for ext in ("json", "jsonl"):
        yield GEMINI, home / ".gemini/tmp", "*/chats/session-*." + ext
    yield QWEN, base("QWEN_RUNTIME_DIR", ".qwen") / "projects", "*/chats/**/*.jsonl"
    yield KIMI, home / ".kimi/sessions", "**/wire.jsonl"
    yield KIMICODE, base("KIMI_CODE_HOME", ".kimi-code") / "sessions", "**/wire.jsonl"
    yield "Pi", base("PI_CODING_AGENT_DIR", ".pi/agent") / "sessions", "**/*.jsonl"
    for suffix in ("*.jsonl","*.jsonl.reset.*"):
        yield "OpenClaw", base("OPENCLAW_STATE_DIR", ".openclaw") / "agents", "*/sessions/"+suffix
        if not env.get("OPENCLAW_STATE_DIR"):
            yield "OpenClaw",home,".openclaw-*/agents/*/sessions/"+suffix
    yield COPILOT, base("COPILOT_HOME", ".copilot") / "session-state", "*/events.jsonl"
    hermes = base("HERMES_HOME", ".hermes")
    yield "Hermes", hermes, "state.db"
    yield "Hermes", hermes, "profiles/*/state.db"
    data = base("XDG_DATA_HOME", ".local/share")
    for client, folder in ((OPEN, "opencode"), (KILO, "kilo")):
        root = data / folder
        if client == OPEN and env.get("OPENCODE_DATA_DIR"):
            root = Path(env["OPENCODE_DATA_DIR"]).expanduser()
        yield client, root, folder + "*.db"
        yield client, root / "storage/message", "**/*.json"
    for parent in (base("XDG_CONFIG_HOME", ".config"), home / "Library/Application Support",
                   base("APPDATA", "AppData/Roaming")):
        yield CURSOR,parent/"Cursor/User/globalStorage","state.vscdb"
        yield "Orca",parent/"orca","agent-session-domain.db"
        yield from gravity_locations(parent/"orca/agy-sessions","*/")
        yield from gravity_locations(parent/"orca/antigravity-chat/antigravity-acp")
        for office in ("QwenWorkCN","QoderWork"):
            yield office,parent/office/"data","agents*.db"
        for runtime in ("kimi-desktop/daimon-share/daimon/runtime/kimi-code/home",
                        "kimi-code-app","kimi-code-app/home","kimi-code-app/runtime/kimi-code/home"):
            yield KIMICODE,parent/runtime/"sessions","**/wire.jsonl"
        for bundle in ("com.qoder.app.stable","com.qoder.app.cn.stable","com.qoder.cn.app.stable"):
            yield "Qoder Desktop", parent/bundle, "main.sqlite"
        for app in ("Qoder", "qoder", "Qoder CN"):
            shared=parent/app/"SharedClientCache"
            yield "Qoder IDE", shared/"cache/db", "local.db"
            yield "Qoder IDE", shared/"cache/db", "local.db.bak-????????"
            for subdir in ("cli/projects","cli/archived_sessions","cli/archive/projects"):
                yield "Qoder IDE", shared/subdir, "**/*.jsonl*"
            for ext in (".json",".jsonl"):
                yield "Qoder IDE", shared/"cache/projects","**/conversation-history/**/*"+ext
        yield "Claude Desktop", parent / "Claude/local-agent-mode-sessions", "**/projects/**/*.jsonl"
        for app in ("Code", "Code - Insiders", "Cursor", "Windsurf", "VSCodium","Trae","Trae CN","Antigravity","Antigravity IDE"):
            user = parent / app / "User"
            yield from extensions(user / "globalStorage")
            for profile in (user / "profiles").glob("*"):
                yield from extensions(profile / "globalStorage")
    yield from extensions(home / ".vscode-server/data/User/globalStorage")


def extensions(root):
    for folder, client in IDE.items():
        yield client, root / folder / "tasks", "*/ui_messages.json"


def supported(p):
    return (cursor_db_path(p) or (".jsonl.reset." in p.name and any(k==".openclaw" or k.startswith(".openclaw-") for k in p.parts))
            or gravity_db(p) or (p.name=="sessions.sqlite" and p.parent.name==".segments")
            or p.name in ("wukong.db","qwenwork.db") or p.name.startswith("local.db.bak-") or p.name == "agent-session-domain.db" or (p.name.startswith("agents") and p.suffix==".db"
              and p.parent.parent.name in ("QwenWorkCN","QoderWork")) or p.name in QTABLES or p.name == "state.db" or p.name.endswith((".jsonl.gz", ".jsonl.zst", ".jsonl.zstd"))
            or p.suffix.lower() in SUFFIXES or (p.suffix == ".db" and p.name.startswith(("opencode", "kilo"))))


def read_error(diag,client,exc):
    denied = isinstance(exc,PermissionError) or getattr(exc,"errno",None) in (errno.EACCES,errno.EPERM)
    diag["unreadable"]+=1
    diag[("permission/" if denied else "failed/")+client]+=1


def matched(root,pattern,client,diag):
    # pathlib.glob hides EPERM on some Python versions. Scope failures to a single subtree.
    head,_,tail=pattern.partition("/")
    try:
        with os.scandir(root) as entries:
            for entry in entries:
                try:
                    if entry.is_symlink():
                        continue
                    if head=="**":
                        if entry.is_dir(follow_symlinks=False):
                            yield from matched(entry.path,pattern,client,diag)
                        part,_,rest=tail.partition("/")
                    else:
                        part,rest=head,tail
                    if not fnmatchcase(entry.name,part):
                        continue
                    if rest and entry.is_dir(follow_symlinks=False):
                        yield from matched(entry.path,rest,client,diag)
                    elif not rest and entry.is_file(follow_symlinks=False):
                        yield Path(entry.path)
                except OSError as exc:
                    read_error(diag,client,exc)
    except (FileNotFoundError,NotADirectoryError):
        return
    except OSError as exc:
        read_error(diag,client,exc)


def discover(home, local, inputs, diag, diagnose=False):
    files = {}
    candidates = Counter()
    generations = {}

    def add(client, path):
        forced=getattr(diag,"forced",None)
        if client==IMPORT and path.name=="state.vscdb" and (forced==CURSOR or cursor_db_path(path)):
            client=CURSOR
        if client==IMPORT and path.name in GROK_FILES and (forced==GROK_BUILD or ".grok" in path.parts):
            client=GROK_BUILD
        if (path.name=="opencode.db" and client in (IMPORT,OPEN) and
                (forced==DUMATE or "qianfan_desk_xdg" in path.parts)):
            client=DUMATE
        log=DSH_LOG.fullmatch(path.name)
        if client==IMPORT and forced in (None,DSH):
            if path.name=="sessions.sqlite" and (forced==DSH or path.parent.name==".segments"):
                client=DSH
            elif log and (forced==DSH or log[1] or path.suffix==".zstd" or
                          any(part==".dsh" or part.startswith(".dsh-") for part in path.parts)):
                client=DSH
        if client==DSH and not log and path.name!="sessions.sqlite":
            return
        if client==IMPORT and (gravity_db(path) or (getattr(diag,"forced",None)=="Antigravity"
                                                   and path.suffix in (".db",".pb"))):
            client="Antigravity"
        if client=="Antigravity" and path.name=="conversation_summaries.db":
            return
        if client in QCLIENTS and ".jsonl" in path.name and not path.name.endswith((".jsonl",".jsonl.gz",".jsonl.zst",".jsonl.bak")):
            return
        if path.is_symlink() or not path.is_file():
            return
        path = path.resolve()
        if client==DSH and log and path not in files:
            # Published predecessors survive migrations. Select by numeric version, never by mtime.
            rank=(int(log[1] or 0),path.suffix==".zstd")
            previous=generations.get(path.parent)
            if previous:
                diag["dsh_older_generations"]+=1
                if previous[0]>=rank:
                    return
                del files[previous[1]]
                candidates[DSH]-=1
            generations[path.parent]=(rank,path)
        if path not in files:
            files[path] = client
            candidates[client] += 1

    if local:
        for client, root, pattern in roots(home or Path.home(), {} if home else os.environ):
            candidates[client] += 0
            try:
                for p in matched(root,pattern,client,diag):
                    add(client, p)
            except OSError as exc:
                read_error(diag,client,exc)
    def accepted(file):
        return (supported(file) or (diagnose and file.suffix in (".db",".sqlite")) or
                (getattr(diag,"forced",None)==CURSOR and file.name=="state.vscdb") or
                (getattr(diag,"forced",None)=="OpenClaw" and ".jsonl.reset." in file.name) or
                (getattr(diag,"forced",None)==DSH and file.name=="sessions.sqlite") or
                (getattr(diag,"forced",None)=="Antigravity" and file.suffix in (".db",".pb")))

    for p in inputs:
        try:
            if p.is_dir():
                for file in matched(p,"**/*",IMPORT,diag):
                    if accepted(file):
                        add(IMPORT, file)
            elif p.is_file() and accepted(p):
                add(IMPORT, p)
            else:
                diag["missing_input"] += 1
        except OSError as exc:
            read_error(diag,IMPORT,exc)
    # A flat backup may also contain the unversioned predecessor of a versioned
    # DSH file. A lone generic session.jsonl still goes through header detection.
    for folder,(_,current) in generations.items():
        old=folder/"session.jsonl"
        if old!=current and files.get(old)==IMPORT:
            del files[old]
            candidates[IMPORT]-=1
            diag["dsh_older_generations"]+=1
    return files, candidates


def gravity_inventory(files):
    totals=dict(databases=0,transcripts=0,legacy=0)
    for path,client in files.items():
        if client=="Antigravity":
            totals[{".db":"databases",".pb":"legacy"}.get(path.suffix,"transcripts")]+=1
    return totals


@lru_cache(maxsize=1)
def system_decoder():
    # Existing local tools only. Pass log bytes over stdin, never via command lines.
    for exe in ("zstd","python3.14","python3.15","node"):
        path=shutil.which(exe)
        if not path or not os.path.isabs(path):
            continue
        if exe=="zstd":
            return [path,"-d","-q","-c"]
        if exe=="node":
            script=("const z=require('node:zlib'); if(!z.createZstdDecompress) process.exit(2);"
                    "require('node:stream').pipeline(process.stdin,z.createZstdDecompress(),"
                    "process.stdout,e=>{if(e)process.exitCode=1})")
            check=[path,"-e","process.exit(require('node:zlib').createZstdDecompress?0:2)"]
            cmd=[path,"-e",script]
        else:
            check=[path,"-I","-c","from compression import zstd"]
            cmd=[path,"-I","-c","from compression import zstd;import shutil,sys;"
                 "shutil.copyfileobj(zstd.open(sys.stdin.buffer,'rb'),sys.stdout.buffer)"]
        try:
            if subprocess.run(check,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                              timeout=6,env=decoder_env()).returncode==0:
                return cmd
        except (OSError,subprocess.TimeoutExpired):
            continue


def decoder_env():
    return {k:v for k,v in os.environ.items() if k in ("PATH","SystemRoot","SYSTEMROOT","LANG")}


@contextmanager
def system_zstd(path,diag):
    command=system_decoder()
    if not command:
        diag["missing_zstd"]+=1
        if path.suffix==".zstd" and DSH_LOG.fullmatch(path.name):
            diag["dsh_missing_zstd"]+=1
        yield ()
        return
    with path.open("rb") as raw, subprocess.Popen(command,stdin=raw,stdout=subprocess.PIPE,
                 stderr=subprocess.DEVNULL,env=decoder_env()) as process:
        diag["external_zstd"]+=1
        try:
            yield process.stdout
        finally:
            process.stdout.close()
        if process.wait()!=0:
            raise ValueError("zstd failed")


@contextmanager
def open_log(path, diag):
    if path.suffix == ".gz":
        with gzip.open(path, "rb") as stream:
            yield stream
    elif path.suffix in (".zst",".zstd"):
        try:
            from compression import zstd
        except ImportError:
            try:
                import zstandard
            except ImportError:
                with system_zstd(path,diag) as stream:
                    yield stream
                return
            try:
                with path.open("rb") as raw, zstandard.ZstdDecompressor().stream_reader(raw,read_across_frames=True) as reader:
                    with io.BufferedReader(reader) as stream:
                        yield stream
            except zstandard.ZstdError as exc:
                raise ValueError("invalid zstd archive") from exc
        else:
            try:
                with zstd.open(path, "rb") as stream:
                    yield stream
            except zstd.ZstdError as exc:
                raise ValueError("invalid zstd archive") from exc
    else:
        with path.open("rb") as stream:
            yield stream


def jsonlines(path, diag):
    with open_log(path, diag) as f:
        for line in f:
            if line.strip():
                try:
                    row = json.loads(line)
                    if not isinstance(row, dict):
                        raise ValueError
                    yield row
                except BAD_DATA:
                    diag["malformed"] += 1


def objects(obj, client, forced=None):
    if isinstance(obj, list):
        for item in obj:
            if isinstance(item, dict):
                yield from objects(item, client, forced)
    elif isinstance(obj, dict):
        if client==IMPORT and forced=="Meta AI" and "sender_name" in obj:
            if str(obj.get("sender_name")).casefold()=="meta ai":
                yield dict(obj,role="assistant")
        elif client==IMPORT and creation_group(obj,forced) is not None:
            yield obj
        elif client=="QwenPaw":
            yield from paw_rows(obj)
        elif client==IMPORT and isinstance(obj.get("indexedDB"),dict):
            yield from cherry_rows(obj["indexedDB"])
        elif obj.get("header") in ("Gemini Apps", "Gemini 应用", "Gemini 应用活动", "Gemini 應用程式"):
            if str(obj.get("title", "")).startswith(("Prompted", "提问", "詢問", "发送了提示", "提示")):
                yield {"timestamp": obj.get("time"), "model": obj.get("model"), "client": "Gemini 网页",
                       "vendor": "Google", "usage": {}}
        elif isinstance(obj.get("mapping"), dict):
            for key, node in obj["mapping"].items():
                msg = node.get("message") if isinstance(node, dict) else None
                if not isinstance(msg, dict):
                    continue
                if (msg.get("author") or {}).get("role") == "assistant":
                    meta = msg.get("metadata") or {}
                    if meta.get("is_visually_hidden_from_conversation") or msg.get("recipient", "all") != "all":
                        continue
                    yield {"timestamp": msg.get("create_time"), "model": meta.get("model_slug"),
                           "client": "ChatGPT", "vendor": "OpenAI", "id": msg.get("id") or key, "usage": meta.get("usage") or {}}
                elif any(x.get("type") == "RESPONSE" for x in msg.get("fragments", []) if isinstance(x, dict)):
                    yield {"timestamp": msg.get("inserted_at"), "model": msg.get("model"),
                           "client": "DeepSeek 网页", "vendor": "DeepSeek", "id": (str(obj.get("id")) + "/" + str(key)) if obj.get("id") else None,
                           "usage": msg.get("usage") or {}}
        elif isinstance(obj.get("chat_messages"), list):
            for msg in obj["chat_messages"]:
                if msg.get("sender") == "assistant":
                    yield {"timestamp": msg.get("created_at"), "model": msg.get("model") or obj.get("model"),
                           "client": "Claude.ai", "vendor": "Anthropic", "id": msg.get("uuid"), "usage": msg.get("usage") or {}}
        elif isinstance(obj.get("messages"), list) and not any(k in obj for k in ("usage", "total_tokens")):
            yield from objects(obj["messages"], client,forced)
        elif isinstance(obj.get("data"), list):
            yield from objects(obj["data"], client,forced)
        elif isinstance(obj.get("results"), list):
            for item in obj["results"]:
                if isinstance(item, dict):
                    yield dict(item, timestamp=obj.get("start_time"), client="API 汇总")
        else:
            yield obj


def array_items(f):
    """Decode long top-level arrays one conversation at a time, including multiline JSON."""
    decoder = json.JSONDecoder()
    buf = ""
    need_comma = False
    while True:
        buf = buf.lstrip()
        if not buf:
            buf = f.read(131072)
            if not buf:
                raise ValueError("truncated array")
            continue
        if buf.startswith("]"):
            if buf[1:].strip() or f.read().strip():
                raise ValueError("trailing data")
            return
        if need_comma:
            if not buf.startswith(","):
                raise ValueError("expected comma")
            buf, need_comma = buf[1:], False
            continue
        try:
            item, end = decoder.raw_decode(buf)
        except json.JSONDecodeError:
            extra = f.read(max(len(buf), 131072))
            if not extra:
                raise
            buf += extra
        else:
            yield item
            buf, need_comma = buf[end:], True


def hermes(db, diag):
    columns = {r[1] for r in db.execute("pragma table_info(session_model_usage)")}
    by_model = {"session_id", "model", "input_tokens", "output_tokens"} <= columns
    query = "SELECT id, started_at, model, input_tokens, output_tokens FROM sessions"
    if by_model:
        query += """ s WHERE NOT EXISTS (SELECT 1 FROM session_model_usage u WHERE u.session_id = s.id)
                    UNION ALL SELECT s.id, s.started_at, u.model, SUM(u.input_tokens), SUM(u.output_tokens)
                    FROM session_model_usage u JOIN sessions s ON s.id = u.session_id GROUP BY s.id,u.model"""
    for uid, when, model, inp, out in db.execute(query):
        if inp or out:
            diag["hermes_summaries"] += 1
            yield dict(id=(uid, model), timestamp=when, model=model, input_tokens=inp, output_tokens=out)


def rows(path, client, diag):
    ext = path.suffix.lower()
    if client=="Antigravity" and ext in (".db",".pb"):
        yield from gravity_rows(path,diag)
        return
    if ext in (".db",".sqlite",".vscdb") or path.name.startswith("local.db.bak-"):
        # SQLite otherwise folds some macOS permission failures into CANTOPEN.
        with path.open("rb"):
            pass
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            if client==CURSOR:
                yield from cursor_bubbles(db,diag)
                return
            if client==DUMATE:
                yield from dumate_rows(db,diag)
                return
            if client==DSH:
                yield from dsh_calls(db,diag)
                return
            if client=="悟空 Wukong":
                yield from wukong_rows(db)
                return
            if client == "Hermes":
                yield from hermes(db, diag)
                return
            if client=="Orca":
                orca_handles(db,diag)
                return
            if path.name=="qwenwork.db":
                yield from open_messages(db,diag,client)
                return
            if client in ("QoderWork","QwenWorkCN"):
                yield from office_messages(db,client)
                return
            if client in QCLIENTS:
                yield from qoder_sql(db,QTABLES.get(path.name,"chat_message"))
                return
            yield from open_messages(db,diag,client)
    elif ext == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                yield {key.strip().lower().replace(" ", "" if any("\u3400"<=c<="\u9fff" for c in key) else "_"): v
                       for key, v in row.items() if key}
    elif ext == ".json":
        with path.open(encoding="utf-8-sig") as f:
            char = f.read(1)
            while char.isspace():
                char = f.read(1)
            if char == "[":
                for item in array_items(f):
                    yield from objects(item, client,getattr(diag,"forced",None))
            else:
                f.seek(0)
                yield from objects(json.load(f), client,getattr(diag,"forced",None))
    else:
        yield from jsonlines(path, diag)


def gemini_rows(stream):
    # Rewrites and compactions replace previously recorded messages.
    index = {}
    for row in stream:
        changes = row.get("$set") or {}
        if isinstance(changes, dict) and isinstance(changes.get("messages"), list):
            index.clear()
            updates = changes["messages"]
        else:
            updates = (row,)
        for msg in updates:
            if not isinstance(msg, dict):
                continue
            key = msg.get("id") or len(index)
            if msg.get("type") == "gemini":
                index[key] = {k: msg.get(k) for k in ("id", "type", "timestamp", "model", "tokens")}
            elif key in index and msg.get("type") == "message_update":
                index[key].update({k: msg[k] for k in ("tokens", "model") if k in msg})
    yield from index.values()


def app_hints(home=None):
    """Only check a fixed list of app folders. A match is not evidence of usage."""
    apps = {
        "Qoder":["Qoder","com.qoder.app.stable"], "QoderWork":["QoderWork"], "QwenWorkCN":["QwenWorkCN"],
        "Orca":["orca","Orca"],"豆包办公":["Doubao Browser","豆包办公","豆包工作"],
        "Cursor": ["Cursor"], "Windsurf": ["Windsurf"], "ChatGPT": ["ChatGPT", "com.openai.chat"],
        "Grok":["Grok","Grok AI"],GROK_BUILD:["Grok Build"],"Meta AI":["Meta AI","MetaAI"],
        "Hermes":["Hermes Agent","HermesAgent"],
        "Claude": ["Claude"], "Codex": ["Codex"], "Kimi": ["Kimi", "Kimi Code", "Kimi Work"],
        "Cherry Studio": ["CherryStudio", "Cherry Studio"], "Trae": ["Trae", "Trae CN", "TraeCN"],
        "CodeBuddy": ["CodeBuddy", "CodeBuddy CN"], "Kiro": ["Kiro"], "Zed": ["Zed"],
        "Gemini": ["Gemini"], "Antigravity": ["Antigravity","Antigravity IDE","Google Antigravity","Antigravity 2.0"], "Ollama": ["Ollama"],
        "LM Studio": ["LM Studio"], "Chatbox": ["Chatbox"], "ChatWise": ["ChatWise"],
        "豆包": ["豆包", "Doubao"], "千问": ["千问", "Qwen"], "WorkBuddy": ["WorkBuddy"],
        "OpenCode": ["OpenCode"], "OpenClaw": ["OpenClaw"], "DeepSeek": ["DeepSeek"],
        DSH:["DeepSeek Harness","DSH","DSH Desktop"],
        "VS Code": ["Code", "Visual Studio Code"], "iFlow": ["iFlow"],
        "飞书":["Feishu","飞书","Lark"],"钉钉":["DingTalk","DingTalkApp","钉钉"],
        "WPS AI":["wpsoffice","WPS Office","WPSOffice","WPS"],
        "腾讯元宝":["Tencent Yuanbao","Yuanbao","腾讯元宝"],"腾讯文档":["腾讯文档","Tencent Docs"],
        "扣子":["Coze","扣子"],"扣子空间":["Coze Space","扣子空间"],"智谱清言":["智谱清言","ChatGLM"],
        "夸克":["Quark","夸克"],"ima":["ima","ima.copilot"],"百度文心":["文心一言","文心","Wenxin","文心AI","文心 AI","文小言","ERNIE"],
        DUMATE:["DuMate","Dumate","dumate","百度搭子","qianfan-desktop-app"],
        "LibTV":["LibTV","LibLibTV","LibLib.tv","libtv"],"即梦":["即梦","即梦AI","Jimeng"],
        "可灵":["可灵","可灵AI","Kling","Kling AI"],"通义万相":["通义万相","万相","Wan"],
        "通义灵码":["通义灵码","Lingma"],"悟空 Wukong":["悟空","Wukong","WuKong"],
        "ZCode":["ZCode","Zcode"],"QwenPaw":["QwenPaw","CoPaw"],"Kimi Work":["Kimi Work"],
    }
    root = home or Path.home()
    bundles = [root / "Applications"] if home else [Path("/Applications"), root / "Applications"]
    settings = [root / "Library/Application Support", root / "AppData/Roaming", root / "AppData/Local/Programs"]
    if not home and os.getenv("APPDATA"):
        settings.append(Path(os.environ["APPDATA"]))
    found = []
    for app, names in apps.items():
        try:
            if (any((base / (name+".app")).is_dir() for base in bundles for name in names)
                    or any((base / name).is_dir() for base in settings for name in names)):
                found.append(app)
        except OSError:
            continue
    return sorted(found)


def needs_export(hints,files=None):
    """Apps with no default parser for their own usage. Editor extensions are separate."""
    return sorted(set(hints) & {
        "ChatGPT", "Grok", "Meta AI", "Windsurf", "豆包办公", "豆包", "千问", "DeepSeek",
        *(() if files and files.get(CURSOR) else (CURSOR,)),
        "Cherry Studio", "Trae", "Kiro", "Zed", "Ollama", "LM Studio", "Chatbox",
        "ChatWise", *OFFICE_EXPORTS, *CREATIVE_CLIENTS,
    })


FORMAT_FIELDS = set("""type role session_id sessionId created_at createdAt gmt_create timestamp ts time
id uuid request_id message_id requestSetId turn_id seq model modelID modelId model_key model_info
message messages metadata usage usageMetadata tokens token_info turn_total_tokens total_tokens totalTokens
input_tokens output_tokens prompt_tokens completion_tokens cache_read_input_tokens cache_creation_input_tokens
input output total cache credits inputOther outputTokens inputCacheRead inputCacheCreation
parts providerData step_index providerHandleChain provider traceId inputTokens promptTokenCount
sub_chat_id model_level preferred_model_info preferred_model modelConfig token_usage model_identity
cacheReadTokens cacheWriteTokens idx metadata actual_tokens tokens_used completed_at
version isSeeded seedLength inherited source stream reasoningTokens cache_read_tokens cache_write_tokens inherited_count
candidatesTokenCount totalTokenCount data mapping chat_messages author create_time model_slug""".split())
FORMAT_TABLES = set("""chat_message chat_session_messages messages session_message message
agent_session_records session_usage gen_metadata sessions session_model_usage chat_record
chat_session sub_chats steps todos fork_agent_tasks llm_calls cursorDiskKV""".split())


def record_shape(row, seen, prefix="", depth=0):
    if depth>3 or not isinstance(row,dict):
        return
    for key in FORMAT_FIELDS.intersection(row):
        value=row[key]
        field=prefix+key
        kind={int:"number",float:"number",str:"string",list:"array",dict:"object",bool:"bool",
              type(None):"null"}.get(type(value),"other")
        seen[field+"."+kind]+=1
        if isinstance(value,dict):
            record_shape(value,seen,field+".",depth+1)


def inspect_formats(files,diag):
    """Count only fixed, known structural fields. No raw strings, paths, IDs or schema names."""
    formats={}
    for path,client in files.items():
        seen=formats.setdefault(client,Counter())
        try:
            if path.suffix==".pb":
                seen["legacy_binary"]+=1
                continue
            if path.suffix in (".db",".sqlite",".vscdb") or path.name.startswith("local.db.bak-"):
                with path.open("rb"):
                    pass
                with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=1)) as db:
                    db.execute("PRAGMA query_only=ON")
                    db.execute("PRAGMA trusted_schema=OFF")
                    names={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                    for table in sorted(FORMAT_TABLES.intersection(names)):
                        seen["table."+table]+=1
                        for row in db.execute(f'PRAGMA table_info("{table}")'):
                            if row[1] in FORMAT_FIELDS:
                                seen["column."+table+"."+row[1]]+=1
            else:
                stream=rows(path,client,diag)
                with closing(stream):
                    for i,row in enumerate(stream):
                        seen["sampled_rows"]+=1
                        record_shape(row,seen)
                        if i>=63:
                            break
        except (OSError,EOFError,sqlite3.Error) as exc:
            read_error(diag,client,exc)
        except BAD_DATA+(csv.Error,):
            diag["malformed"]+=1
    return formats
