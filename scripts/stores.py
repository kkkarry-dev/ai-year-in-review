"""Read-only, metadata-only SQLite projections. Never select text or credential columns."""
import json
import sqlite3

QPROJECTS = {".qoder-cli":"Qoder CLI",".qoder": "Qoder CLI", ".qoder-cn": "Qoder CLI", ".qoderwork": "QoderWork",
             ".qwenworkcn": "QwenWorkCN"}
QCLIENTS = set(QPROJECTS.values()) | {"Qoder IDE", "Qoder Desktop"}
QTABLES = {"main.sqlite": "chat_session_messages", "local.db": "chat_message"}
TIME_KEYS = ("date","timestamp","created_at","createdAt","create_time","createTime","gmt_create",
             "created","ts","time_created","created_time","created_at_ms","timestamp_ms","time",
             "inserted_at","updated_at","updatedAt","gmt_modified")
MODEL_KEYS = ("model","model_id","modelId","modelID","model_name","modelName","model_key","modelKey")
ID_KEYS = ("message_id","messageId","msg_id","uuid","id")
REQUEST_KEYS = ("request_id","requestId","request_uuid")
ROLE_KEYS = ("role","sender_role","message_role","sender","author_role","message_type","type")
SESSION_KEYS = ("session_id","sessionId","chat_session_id","conversation_id")
TURN_KEYS = ("turn_id","turnId")
Q_KEYS = (TIME_KEYS+MODEL_KEYS+ID_KEYS+REQUEST_KEYS+ROLE_KEYS+SESSION_KEYS+TURN_KEYS+
          ("model_info","token_info","turn_total_tokens","total_tokens","usage","input_tokens","output_tokens"))


def as_map(value):
    if isinstance(value,dict):
        return value
    if isinstance(value,(str,bytes)):
        try:
            decoded=json.loads(value)
            return decoded if isinstance(decoded,dict) else {}
        except (ValueError,RecursionError):
            pass
    return {}


def get_key(record, keys):
    return next((record[k] for k in keys if record.get(k) not in (None,"")),None)


def model_value(value):
    """Accept numbered model keys as well as nested model descriptors."""
    if isinstance(value,(bytes,str)) and value.lstrip().startswith(b"{" if isinstance(value,bytes) else "{"):
        value=as_map(value)
    if isinstance(value,dict):
        value=get_key(value,("model_key","modelKey","key",*MODEL_KEYS,"id","name","displayName","label"))
    return str(value) if type(value) is int else value


def metadata_rows(db, table, fields):
    # Table names and fields must be application constants, never arbitrary schema names.
    columns = {c[1] for c in db.execute(f'PRAGMA table_info("{table}")')}
    keys = [k for k in fields if k in columns]
    if not keys:
        raise sqlite3.DatabaseError("unsupported metadata columns")
    sql = "SELECT "+",".join('"'+k+'"' for k in keys)+f' FROM "{table}"'
    for row in db.execute(sql):
        yield dict(zip(keys,row))


def dsh_calls(db, diag):
    """Read the public call view. Forks replay all of their parent's earlier calls."""
    names={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE name IN ('session_summary','session_llm_calls','sessions')")}
    if "session_llm_calls" not in names or not names.intersection(("session_summary","sessions")):
        diag["dsh_missing_view"]+=1
        return
    sessions="session_summary" if "session_summary" in names else "sessions"
    query=f"""SELECT c.session_id,c.seq,c.time,c.model,c.input_tokens,c.output_tokens,
                    c.cache_read_tokens,c.cache_write_tokens
             FROM session_llm_calls AS c JOIN {sessions} AS s ON c.session_id=s.session_id
             WHERE c.seq>=s.inherited_count"""
    for sid,seq,ts,model,inp,out,read,write in db.execute(query):
        counters=dict(inputTokens=inp,outputTokens=out,cacheReadTokens=read,cacheWriteTokens=write)
        yield dict(type="assistant/message",session_id=sid,seq=seq,time=ts,
                   data=dict(model=model,usage=counters))


def qoder_sql(db, table):
    if table=="chat_message":
        columns={x[1] for x in db.execute("PRAGMA table_info(chat_message)")}
        if {"id","session_id","request_id","gmt_create","token_info","model_info","role"} <= columns:
            # Do not join chat_session: it can be pruned before the messages.
            cursor=db.execute("""SELECT id,session_id,request_id,gmt_create,token_info,model_info
                                 FROM chat_message WHERE role='assistant'""")
            for mid,sid,request,created,raw,info in cursor:
                token=as_map(raw)
                model_info=as_map(info)
                yield dict(type="assistant",timestamp=created,id=mid,session_id=sid,request_id=request,
                           model=model_value(model_info),
                           has_model_key=get_key(model_info,("model_key","modelKey")) is not None,
                           usage={"prompt_tokens":token.get("prompt_tokens"),
                                  "completion_tokens":token.get("completion_tokens")})
            return
    # Some desktop versions keep the only model label on the parent session.
    # Retain messages after the parent is pruned and never project session text.
    defaults={}
    if table=="chat_session_messages":
        columns={c[1] for c in db.execute("PRAGMA table_info(chat_sessions)")}
        if {"session_id","model"} <= columns:
            defaults={sid:model_value(value) for sid,value in db.execute(
                "SELECT session_id,model FROM chat_sessions WHERE model IS NOT NULL AND session_id IS NOT NULL")}
    for row in metadata_rows(db,table,Q_KEYS):
        role=str(get_key(row,ROLE_KEYS) or "").lower()
        if role in ("user","human","system","tool","request","question","prompt"):
            continue
        u=as_map(row.get("token_info")) or as_map(row.get("usage"))
        if not u:
            u={k:row[k] for k in ("input_tokens","output_tokens","total_tokens") if k in row}
        amount=row.get("turn_total_tokens")
        if not (u or amount or role in ("assistant","ai","bot","model","response","answer")):
            continue
        model_info=as_map(row.get("model_info"))
        model=model_value(model_info) or get_key(row,MODEL_KEYS)
        session_model=defaults.get(get_key(row,SESSION_KEYS)) if not model else None
        yield dict(type="assistant",timestamp=get_key(row,TIME_KEYS),model=model or session_model,
                   from_session_model=bool(session_model),
                   has_model_key=get_key(model_info,("model_key","modelKey")) is not None,
                   request_id=get_key(row,REQUEST_KEYS),id=get_key(row,ID_KEYS),
                   turn_id=get_key(row,TURN_KEYS),session_id=get_key(row,SESSION_KEYS),
                   usage=u,turn_total_tokens=amount)


def open_messages(db, diag, client):
    old=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='message'").fetchone()
    if old:
        columns={x[1] for x in db.execute("PRAGMA table_info(message)")}
        session="session_id" if "session_id" in columns else "NULL"
        try:
            cursor=db.execute(f"""SELECT id, time_created, {session}, json_extract(data,'$.modelID'),
                             json_extract(data,'$.tokens') FROM message
                             WHERE CASE WHEN json_valid(data) THEN json_extract(data,'$.role')='assistant' ELSE 0 END""")
        except sqlite3.OperationalError as exc:
            if "no such function" not in str(exc):
                raise
            for uid,created,sid,raw in db.execute(f"SELECT id,time_created,{session},data FROM message"):
                msg=as_map(raw)
                if msg.get("role")=="assistant":
                    diag.observe(client,sid)
                    yield dict(msg,id=uid,timestamp=created,session_id=sid)
        else:
            for uid,created,sid,model,token_json in cursor:
                diag.observe(client,sid)
                yield dict(id=uid,timestamp=created,session_id=sid,role="assistant",
                           modelID=model,tokens=as_map(token_json))
        return
    # New schema. session_v2 contains cumulative totals, never add them.
    has_sid=any(x[1]=="session_id" for x in db.execute("PRAGMA table_info(session_message)"))
    session="session_id" if has_sid else "NULL"
    sql=f"""SELECT id,time_created,{session},json_extract(data,'$.model.id'),json_extract(data,'$.tokens')
           FROM session_message WHERE type='assistant' AND json_valid(data)"""
    try:
        cursor=db.execute(sql)
    except sqlite3.OperationalError as exc:
        if "no such function" not in str(exc):
            raise
        for uid,created,sid,raw in db.execute(f"SELECT id,time_created,{session},data FROM session_message WHERE type='assistant'"):
            msg=as_map(raw)
            diag.observe(client,sid)
            yield dict(id=uid,timestamp=created,session_id=sid,role="assistant",modelID=as_map(msg.get('model')).get('id'),
                       tokens=as_map(msg.get("tokens")))
    else:
        for uid,created,sid,model,token_json in cursor:
            diag.observe(client,sid)
            yield dict(id=uid,timestamp=created,session_id=sid,role="assistant",modelID=model,tokens=as_map(token_json))


def office_messages(db,client):
    columns=("message_id","role","created_at","metadata","sub_chat_id")
    levels={}
    if client in ("QoderWork","QwenWorkCN") and {"id","model_level"} <= {c[1] for c in db.execute("PRAGMA table_info(sub_chats)")}:
        levels={sid:model_value(level) for sid,level in db.execute("SELECT id,model_level FROM sub_chats")
                if sid is not None and level is not None}
    for row in metadata_rows(db,"messages",columns):
        if row.get("role")!="assistant":
            continue
        meta=as_map(row.get("metadata"))
        model=model_value(get_key(meta,MODEL_KEYS))
        level=levels.get(row.get("sub_chat_id"))
        yield dict(type="assistant",timestamp=row.get("created_at"),id=row.get("message_id"),
                   session_id=get_key(meta,SESSION_KEYS),model=model or level,
                   from_sub_chat_level=bool(level and not model),
                   usage=as_map(meta.get("usage")))


def orca_handles(db,diag):
    for row in metadata_rows(db,"agent_session_records",("record_json",)):
        meta=as_map(row["record_json"])
        chain=meta.get("providerHandleChain")
        if not isinstance(chain,list):
            continue
        for item in chain:
            handle=as_map(as_map(item).get("handle"))
            agent=handle.get("agent") or meta.get("provider")
            if not isinstance(agent,str):
                continue
            client={"codex":"Codex","opencode":"OpenCode","antigravity":"Antigravity",
                    "agy":"Antigravity","antigravity-cli":"Antigravity"}.get(agent.lower())
            if client:
                for field in ("nativeId","threadId"):
                    diag.observe(client,handle.get(field),reference=True)
