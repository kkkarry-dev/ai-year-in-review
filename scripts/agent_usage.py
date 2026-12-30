"""Metadata readers for Cursor, Grok Build and Grok account exports."""
from stores import as_map, get_key, model_value, MODEL_KEYS, TIME_KEYS

GROK_BUILD="Grok Build"
CURSOR="Cursor"
GROK_FILES=("updates.jsonl","unified.jsonl","usage.json")


def cursor_db_path(p):
    return (p.name=="state.vscdb" and p.parent.name=="globalStorage" and
            p.parent.parent.name=="User" and p.parent.parent.parent.name=="Cursor")


def cursor_bubbles(db,diag):
    """Only assistant bubbles. Never project the database's unrelated application values."""
    table=db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='cursorDiskKV'").fetchone()
    if (not table or not (table[0] or "").lstrip().upper().startswith("CREATE TABLE") or
            not {"key","value"}<={r[1] for r in db.execute("PRAGMA table_xinfo(cursorDiskKV)") if r[6]==0}):
        diag["cursor_unknown_db"]+=1
        return
    query="""SELECT key, json_extract(value,'$.createdAt'),
             coalesce(json_extract(value,'$.modelInfo.modelName'),json_extract(value,'$.modelInfo.modelId'),
                      json_extract(value,'$.modelName'),json_extract(value,'$.modelId')),
             json_extract(value,'$.tokenCount')
             FROM cursorDiskKV WHERE key GLOB 'bubbleId:*:*' AND
             CASE WHEN json_valid(value) THEN json_extract(value,'$.type')=2
               AND NOT coalesce(json_extract(value,'$.isError'),0)
               AND NOT coalesce(json_extract(value,'$.isCanceled'),0)
               AND NOT coalesce(json_extract(value,'$.isThought'),0)
               ELSE 0 END"""
    for uid,when,model,counters in db.execute(query):
        counts=as_map(counters)
        if not when:
            diag["cursor_missing_time"]+=1
            continue
        if model or counts:
            yield dict(id=uid,timestamp=when,model=model,usage=counts)


def cursor_export(row,forced=None):
    if (("cache_read" in row and ("kind" in row or "input_(w/_cache_write)" in row))
            or (forced==CURSOR and {"date","model","total_tokens"}<=row.keys())):
        return "cursor_csv"
    if isinstance(row.get("usageEventsDisplay"),list):
        return "cursor_json"


def cursor_rows(row,source,diag):
    entries=row["usageEventsDisplay"] if source=="cursor_json" else [row]
    for item in entries:
        if not isinstance(item,dict):
            continue
        kind=str(item.get("kind") or item.get("status") or "").strip().lower()
        if kind.endswith(("errored","failed","error","canceled","cancelled")) or item.get("isErrored"):
            diag["cursor_failed"]+=1
            continue
        # A conversation can contain many distinct billed events. Never dedup by conversation ID.
        uid=get_key(item,("requestId","request_id","eventId","event_id","usageEventId","id"))
        ts=get_key(item,TIME_KEYS)
        data=as_map(item.get("tokenUsage")) if source=="cursor_json" else item
        model=model_value(get_key(item,MODEL_KEYS))
        if ts is not None and (model or data):
            yield dict(timestamp=ts,model=model,usage=data,id=uid)


def grok_time(raw):
    if isinstance(raw,dict):
        raw=raw.get("$date",raw)
    return raw.get("$numberLong") if isinstance(raw,dict) else raw


def grok_web_rows(doc):
    conversations=doc.get("conversations") or doc.get("chat_conversations") or [doc]
    for conversation in conversations:
        if not isinstance(conversation,dict):
            continue
        for wrapper in conversation.get("responses") or []:
            if not isinstance(wrapper,dict):
                continue
            msg=wrapper.get("response",wrapper)
            if not isinstance(msg,dict) or str(msg.get("sender","")).strip().casefold() not in ("assistant","grok","ai"):
                continue
            if msg.get("is_partial") or msg.get("is_error"):
                continue
            uid=get_key(msg,("_id","response_id","responseId","id"))
            if isinstance(uid,dict):
                uid=uid.get("$oid")
            model=get_key(msg,MODEL_KEYS) or get_key(as_map(msg.get("metadata")),MODEL_KEYS)
            yield dict(timestamp=grok_time(get_key(msg,TIME_KEYS)),model=model_value(model),
                       usage=as_map(msg.get("usage")) or as_map(msg.get("token_usage")),id=uid)


def grok_export(row):
    # Account exports can also be split into one conversation per array item.
    return (isinstance(row.get("chat_conversations"),list) or
            isinstance(row.get("responses"),list) and "conversation" in row or
            isinstance(row.get("conversations"),list) and any(
                isinstance(c,dict) and isinstance(c.get("responses"),list) for c in row["conversations"]))


def grok_counters(u):
    """Reported inputs already include cache. Reasoning is a subset of output."""
    if not isinstance(u,dict):
        return {}
    return dict(total_tokens=get_key(u,("totalTokens","total_tokens")),
                input_tokens=get_key(u,("inputTokens","input_tokens","promptTokens","prompt_tokens")),
                output_tokens=get_key(u,("outputTokens","output_tokens","completionTokens","completion_tokens")))


def grok_call(sid,when,turn,model,usage,level):
    return dict(timestamp=when,model=model_value(model),usage=grok_counters(usage),
                id=(sid,level,turn,model_value(model)),session=sid,level=level)


def grok_turn(sid,ts,tid,model,usage,level):
    by_model=usage.get("modelUsage")
    if isinstance(by_model,dict) and by_model:
        # Prefer a complete model split to the aggregate. Never add the two together.
        parts=[(key,value) for key,value in by_model.items() if isinstance(value,dict)
               and (get_key(value,("totalTokens","total_tokens")) is not None or
                    all(n is not None for n in (grok_counters(value)["input_tokens"],grok_counters(value)["output_tokens"])))]
        if parts and len(parts)==len(by_model):
            for key,part in parts:
                yield grok_call(sid,ts,tid,key,part,level)
            return
    yield grok_call(sid,ts,tid,usage.get("primaryModelId") or model,usage,level)


def grok_host(doc,folder,diag):
    sid=doc.get("sessionId") or folder
    for i,turn in enumerate(doc.get("turns") or []):
        if not isinstance(turn,dict):
            continue
        ts=get_key(turn,("endedAt","startedAt","timestamp","createdAt"))
        if not ts:
            diag["grok_missing_time"]+=1
            continue
        tid=turn.get("turnId") or turn.get("turnNumber") or i
        yield from grok_turn(sid,ts,tid,get_key(turn,MODEL_KEYS),turn,"grok_host")


def grok_unified(stream):
    models={}
    for row in stream:
        sid=row.get("sid")
        if not isinstance(sid,str) or not sid:
            continue
        ctx=as_map(row.get("ctx"))
        if row.get("msg")=="model changed":
            models[sid]=get_key(ctx,MODEL_KEYS)
        if row.get("msg")!="shell.turn.inference_done":
            continue
        if ctx.get("prompt_tokens") is None or ctx.get("completion_tokens") is None:
            continue
        ts=row.get("ts")
        tid=ctx.get("request_id") or (ts,ctx.get("loop_index"),ctx["prompt_tokens"],ctx["completion_tokens"])
        yield grok_call(sid,ts,tid,get_key(ctx,MODEL_KEYS) or models.get(sid),ctx,"grok_unified")


def grok_updates(stream,folder,diag):
    """Group successive snapshots by turn. A complete per-turn report supersedes its deltas."""
    sid=folder
    previous=model=when=None
    turn=delta=0
    active=False
    for row in stream:
        if row.get("method")!="session/update":
            continue
        params=as_map(row.get("params"))
        change=as_map(params.get("update"))
        meta=as_map(params.get("_meta"))
        extra=as_map(change.get("_meta"))
        kind=change.get("sessionUpdate")
        if kind=="user_message_chunk":
            if delta:
                yield grok_call(sid,when,turn,model,dict(totalTokens=delta),"grok_delta")
            turn+=1
            delta=0
            active=True
        sid=params.get("sessionId") or sid
        model=(get_key(extra,MODEL_KEYS) or get_key(change,MODEL_KEYS) or get_key(meta,MODEL_KEYS) or model)
        ts=meta.get("agentTimestampMs") or extra.get("agentTimestampMs") or get_key(row,TIME_KEYS)
        current=meta.get("totalTokens")
        if type(current) is int and current>=0:
            if previous is not None and current<previous:
                diag["counter_resets"]+=1
            if active and previous is not None and current>previous:
                delta+=current-previous
                when=ts
            previous=current
        if kind=="turn_completed":
            usage=as_map(change.get("usage"))
            if usage:
                tid=change.get("turnId") or extra.get("turnId") or meta.get("eventId") or (turn,ts)
                yield from grok_turn(sid,ts,tid,model,usage,"grok_turn")
            elif delta:
                yield grok_call(sid,when,turn,model,dict(totalTokens=delta),"grok_delta")
            delta=0
            active=False
    if delta:
        yield grok_call(sid,when,turn,model,dict(totalTokens=delta),"grok_delta")
