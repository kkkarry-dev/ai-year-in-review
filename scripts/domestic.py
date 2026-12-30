"""Local agent file layouts and narrow projections for Chinese clients."""
from pathlib import Path
import re

from stores import get_key, MODEL_KEYS, model_value, metadata_rows

CN_LOGS={"通义灵码","ZCode","iFlow CLI"}
DUMATE="百度搭子"
OFFICE_EXPORTS=("飞书","飞书 Aily","飞书妙记","钉钉","钉钉 AI","WPS AI","腾讯元宝","腾讯文档",
                "智谱清言","豆包","扣子","扣子空间","Kimi","Kimi Work","百度文心","百度网盘 AI",
                "ima","夸克","纳米 AI","秘塔 AI 搜索","小艺","讯飞星火")
CN_NATIVE=tuple(sorted(CN_LOGS))+("QwenPaw","悟空 Wukong","TRAE CLI",DUMATE)


def domestic_roots(home,env):
    def at(key,fallback):
        return Path(env.get(key) or fallback).expanduser()

    for parent in (home/"Library/Application Support",at("APPDATA",home/"AppData/Roaming"),
                   at("XDG_CONFIG_HOME",home/".config")):
        for app in ("qianfan-desktop-app","DuMate","Dumate"):
            root=parent/app/"qianfan_desk_xdg"
            for prefix in ("","*/"):
                yield DUMATE,root,prefix+"data/opencode/opencode.db"
    yield "iFlow CLI",home/".iflow/projects","**/session-*.jsonl"
    yield "ZCode",home/".zcode/projects","**/*.jsonl"
    for sub in ("projects","transcripts"):
        yield "通义灵码",home/".lingma"/sub,"**/*.jsonl"
    yield "通义灵码",home/".lingma/cache/projects","*/conversation-history/**/*.jsonl"
    wk=at("WUKONG_DB_PATH",home/".wukong/data/wukong.db")
    if wk.is_absolute() and wk.suffix==".db" and not set("*?[").intersection(wk.name):
        yield "悟空 Wukong",wk.parent,wk.name

    # A migrated copy of the daily ledger is not a second source of usage.
    old=home/".copaw"
    base=at("QWENPAW_WORKING_DIR",at("COPAW_WORKING_DIR",old if (old/"token_usage.json").is_file() else home/".qwenpaw"))
    ledger=base/at("QWENPAW_TOKEN_USAGE_FILE","token_usage.json")
    if ledger.is_absolute() and ledger.suffix==".json" and not set("*?[").intersection(ledger.name):
        yield "QwenPaw",ledger.parent,ledger.name

    root=at("TRAECLI_HOME",at("TRAE_HOME",home/".trae")/"cli")
    for sub in ("sessions","archived_sessions"):
        yield "TRAE CLI",root/sub,"**/rollout-*.jsonl"
    for legacy in (home/"Library/Caches/trae-cli/sessions",at("LOCALAPPDATA",home/"AppData/Local")/"trae-cli/cache/sessions",
                   at("XDG_CACHE_HOME",home/".cache")/"trae-cli/sessions"):
        yield "TRAE CLI",legacy,"*/traces.jsonl"


def domestic_client(path):
    if path.name=="opencode.db" and "qianfan_desk_xdg" in path.parts:
        return DUMATE
    if path.name=="wukong.db":
        return "悟空 Wukong"
    if path.name=="token_usage.json" and (".copaw" in path.parts or ".qwenpaw" in path.parts):
        return "QwenPaw"
    if path.suffix==".jsonl":
        for directory,name in ((".trae","TRAE CLI"),("trae-cli","TRAE CLI"),(".lingma","通义灵码"),
                               (".iflow","iFlow CLI"),(".zcode","ZCode")):
            if directory in path.parts:
                return name


def dumate_rows(db,diag):
    """Restrict the embedded OpenCode store to DuMate's own Qianfan runtime."""
    tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    table="message" if "message" in tables else "session_message"
    columns={c[1] for c in db.execute("PRAGMA table_info("+table+")")}
    if not {"id","time_created","data"}<=columns:
        diag["dumate_unknown_db"]+=1
        return
    revision="time_updated" if "time_updated" in columns else "time_created"
    session="session_id" if "session_id" in columns else "json_extract(data,'$.sessionID')"
    role="type" if table=="session_message" and "type" in columns else "json_extract(data,'$.role')"
    query=f"""SELECT id,{session},time_created,{revision},
              coalesce(json_extract(data,'$.providerID'),json_extract(data,'$.model.providerID')),
              coalesce(json_extract(data,'$.modelID'),json_extract(data,'$.model.id')),
              json_extract(data,'$.tokens') FROM {table}
              WHERE CASE WHEN json_valid(data) THEN {role}='assistant' ELSE 0 END"""
    for uid,sid,ts,updated,provider,model,tokens in db.execute(query):
        if str(provider).casefold()!="qianfanpersonalquota":
            diag["dumate_unverified"]+=1
            continue
        yield dict(id=(sid,uid) if uid else None,timestamp=ts,updated=updated,model=model,tokens=tokens)


def paw_rows(data):
    """Daily, already aggregated counters. No prompts or agent names leave the reader."""
    for day,items in data.items():
        if not re.fullmatch(r"\d{4}-\d\d-\d\d",day) or not isinstance(items,dict):
            continue
        for key,row in items.items():
            if not isinstance(row,dict):
                continue
            model=row.get("model_name")
            if not model:
                if "\x1f" in key:
                    model=key.rsplit("\x1f",1)[-1]
                elif ":" in key:
                    model=key.split(":",1)[1]
            yield dict(timestamp=day,model=model,usage=row,id=(day,key))


def cherry_rows(index):
    for topic in index.get("topics") or ():
        if not isinstance(topic,dict) or not isinstance(topic.get("messages"),list):
            continue
        for msg in topic["messages"]:
            if not isinstance(msg,dict) or msg.get("role")!="assistant" or msg.get("status") in ("error","failed","pending"):
                continue
            yield dict(client="Cherry Studio",timestamp=msg.get("createdAt") or msg.get("created_at"),id=msg.get("id"),
                       model=msg.get("modelId") or model_value(msg.get("model")),usage=msg.get("usage") or {})


def wukong_rows(db):
    """Prefer a parent task's actual total. Do not add child totals on top of it."""
    covered=set()
    for table,session,total in (("todos","session_id","actual_tokens"),("fork_agent_tasks","parent_session_id","tokens_used")):
        schema=db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone()
        if not schema or not re.match(r'^\s*create\s+table\b',schema[0] or '',re.I):
            continue
        columns={c[1] for c in db.execute('PRAGMA table_xinfo("'+table+'")') if c[6]==0}
        dates=("completed_at","updated_at","created_at","started_at")
        if not {"id",session,total}<=columns or not set(dates).intersection(columns):
            continue
        fields=("id",session,total,"status",*MODEL_KEYS,*dates)
        for row in metadata_rows(db,table,tuple(k for k in fields if k in columns)):
            ts=get_key(row,dates)
            n=row.get(total)
            if not ts or type(n) is not int or n<=0 or n>=10**18 or row.get("status") in ("failed","cancelled"):
                continue
            if table=="todos":
                if row[session]:
                    covered.add(row[session])
            elif row[session] in covered:
                continue
            yield dict(timestamp=ts,model=model_value(get_key(row,MODEL_KEYS)),total_tokens=n,id=(table,row["id"]))
