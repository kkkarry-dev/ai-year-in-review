"""Reduce each format to usage metadata only. Never store conversation content."""
from __future__ import annotations

from stores import QPROJECTS, QCLIENTS, as_map, model_value, ID_KEYS, MODEL_KEYS, TIME_KEYS, REQUEST_KEYS, SESSION_KEYS, TURN_KEYS
from sources import read_error, gravity_db
from domestic import CN_LOGS, domestic_client, DUMATE
from generation import creator_record, creator_rows, tool_reports, structured_results
from agent_usage import (CURSOR,GROK_BUILD,cursor_export,cursor_rows,grok_export,grok_web_rows,
                         grok_host,grok_updates,grok_unified)
import re
import json
from itertools import chain
import sqlite3
import csv
from dataclasses import dataclass

from sources import (BAD_DATA, CLAUDE, CODEX, COPILOT, DSH, GEMINI, IDE, IMPORT, KILO,
                     KIMI, KIMICODE, OPEN, QWEN, gemini_rows, rows)


@dataclass
class Event:
    timestamp: object
    client: str
    model: str | None
    tokens: int | None
    uid: object = None
    vendor: str | None = None
    links: tuple = ()
    turn: object = None
    summary: bool = False
    session: str | None = None
    origin: str = ""
    model_source: str = ""
    revision: int | None = None


def first(row, *keys):
    for k in keys:
        if k in row and row[k] not in (None, ""):
            return row[k]


def number(n):
    if isinstance(n, str):
        n = n.strip().replace(",", "")
        if n.endswith(".0"):
            n = n[:-2]
        if n.isdecimal() and len(n) <= 18:
            return int(n)
    if type(n) in (int, float) and 0 <= n < 10**18 and n == int(n):
        return int(n)
    raise ValueError("invalid token count")


def total(u, style=""):
    if not isinstance(u, dict):
        return None if u is None else number(u)
    direct = first(u, "total_tokens", "totalTokens", "totalTokenCount", "total", "总token数", "总令牌数",
                   "总token","总tokens","token总量","token总数","总消耗token","总Token数","Token总量")
    if direct is not None:
        return number(direct)
    # In these formats both input and output must be present, even if zero.
    inp = first(u, "input_tokens", "prompt_tokens", "input", "inputTokens", "tokensIn",
                "promptTokenCount", "input_other", "inputOther", "tokens_prompt",
                "prompt_eval_count", "输入token数", "输入tokens","输入token","输入Token","输入令牌数","输入Token数")
    out = first(u, "output_tokens", "completion_tokens", "output", "outputTokens", "tokensOut",
                "candidatesTokenCount", "tokens_completion", "eval_count", "输出token数", "输出tokens","输出token",
                "输出Token","输出令牌数","输出Token数")
    if inp is None or out is None:
        return None
    count = number(inp) + number(out)
    extras = []
    if style == OPEN:
        cache = u.get("cache") or {}
        extras = [cache.get("read"), cache.get("write"), u.get("reasoning")]
    elif style == GEMINI or "promptTokenCount" in u:
        extras = [first(u, "thoughts", "thoughtsTokenCount"), first(u, "tool", "toolUsePromptTokenCount")]
    elif style == KIMI:
        extras = [first(u, "input_cache_read", "inputCacheRead"),
                  first(u, "input_cache_creation", "inputCacheCreation")]
    elif style == "Pi":
        extras = [u.get("cacheRead"), u.get("cacheWrite")]
    elif style == "extension":
        extras = [u.get("cacheReads"), u.get("cacheWrites")]
    elif style in ("agy","cursor_json"):
        extras=[first(u,"cache_read_tokens","cacheReadTokens"),first(u,"cache_write_tokens","cacheWriteTokens")]
    elif style!="buddy" and "input_tokens" in u and "output_tokens" in u:
        # Only Anthropic's separate counters. OpenAI cached_tokens is a subset.
        extras = [u.get("cache_read_input_tokens"), u.get("cache_creation_input_tokens")]
    return count + sum(number(x) for x in extras if x is not None and x != "")


def usage(row, diag, style=""):
    try:
        return total(row, style)
    except (ValueError, TypeError, OverflowError):
        diag["invalid_tokens"] += 1
        return None


def stamp(row):
    return first(row, "timestamp", "created_at", "create_time", "created", "date", "ts",
                 "time", "start_time", "starttime", "时间", "日期","使用时间","请求时间","调用时间","创建时间","createdAt")


def model_id(row):
    return first(row, "model", "modelID", "modelId", "model_id", "model_name", "model_slug",
                 "model_permaslug", "modelVersion", "模型", "模型名称","模型版本","型号","模型id","模型ID")


def dsh_sample(data):
    """DSH can store the same usage in the final message and in a packed stream."""
    if isinstance(data.get("usage"),dict) and data["usage"]:
        return data["usage"]
    stream=data.get("stream")
    if isinstance(stream,list):
        for record in reversed(stream):
            if not isinstance(record,dict):
                continue
            chunk=record.get("chunk",record)
            if isinstance(chunk,dict) and chunk.get("type")=="usage" and isinstance(chunk.get("usage"),dict):
                return chunk["usage"]
    return {}


def dsh_total(sample,diag):
    # Native DSH input excludes cache. Reasoning belongs to output. OpenAI-compatible
    # prompt_tokens already includes cache hits and follows the ordinary parser.
    if first(sample,"totalTokens","total_tokens","total","prompt_tokens") is not None:
        return usage(sample,diag)
    keys=("inputTokens","outputTokens","cacheReadTokens","cacheWriteTokens")
    if not all(sample.get(k) is not None for k in keys):
        if sample:
            diag["dsh_incomplete_usage"]+=1
        return None
    try:
        return sum(number(sample[k]) for k in keys)
    except (TypeError,ValueError,OverflowError):
        diag["invalid_tokens"]+=1
        return None


def dsh_events(stream,diag):
    """Read model calls, excluding the inherited prefix of a fork and turn rollups."""
    sid=selected=None
    seed_length=0
    seeded=marked=False
    pending=[]
    for row in stream:
        kind=row.get("type")
        data=row.get("data")
        data=data if isinstance(data,dict) else {}
        if kind=="session":
            sid=row.get("id")
            seeded=row.get("isSeeded") is True
            seed_length=number(row.get("seedLength") or 0)
            continue
        if kind=="session/end-seed" and seeded and data.get("inherited") is True:
            # Multiple markers can occur in a fork of a fork. Only retain metadata
            # since the last tagged marker, never the messages themselves.
            diag["dsh_inherited"]+=len(pending)
            pending.clear()
            marked=True
            continue
        if kind in ("model/selection","request/header","request/context"):
            config=as_map(as_map(data.get("header")).get("config"))
            current=model_id(config) or model_id(data)
            if current is not None:
                selected=model_value(current)
            continue
        if kind not in ("assistant/message","assistant/attempt","compaction/summary"):
            continue
        seq=row.get("seq")
        if seed_length and (type(seq) is not int or seq<seed_length):
            diag["dsh_inherited"]+=1
            continue
        sample=dsh_sample(data)
        if not sample and kind!="assistant/message":
            continue
        message=as_map(data.get("message"))
        source=as_map(message.get("source"))
        model=model_value(model_id(source) or model_id(message) or model_id(data))
        fallback=not model and selected is not None
        session=row.get("session_id") or sid
        uid=(session,seq) if isinstance(session,str) and session and type(seq) is int else None
        event=Event(stamp(row),DSH,model or selected,dsh_total(sample,diag),uid,
                    model_source="请求配置" if fallback else "")
        if seeded:
            pending.append(event)
        else:
            yield event
    if seeded:
        if marked:
            yield from pending
        else:
            diag["dsh_seed_incomplete"]+=1


class CodexCounters:
    def __init__(self, path):
        self.session = path.name
        self.model = None
        self.previous = None
        self.epoch = 0

    def parse(self, row, diag):
        payload = row.get("payload") or {}
        if row.get("type") == "session_meta":
            self.session = payload.get("id") or self.session
            self.model = model_id(payload)
            diag.observe(CODEX,self.session)
        elif row.get("type") == "turn_context":
            self.model = model_id(payload) or (payload.get("collaboration_mode", {}).get("settings") or {}).get("model")
        elif payload.get("type") == "token_count":
            info = payload.get("info") or {}
            if not info:
                return
            last = usage(info.get("last_token_usage"), diag)
            current = usage(info.get("total_token_usage"), diag)
            if last is None and current is None:
                return
            delta = last
            uid = row.get("id")
            if current is not None:
                if self.previous == current:
                    diag["duplicates"] += 1
                    return
                if self.previous is not None and current < self.previous:
                    diag["counter_resets"] += 1
                    self.epoch += 1
                    self.previous = None
                if self.previous is None:
                    # A truncated/resumed file may start with a large historical balance.
                    delta = last if last is not None else current
                    if current != delta:
                        diag["prior_balance"] += 1
                else:
                    delta = current - self.previous
                self.previous = current
                uid = (self.session, self.epoch, current)
            elif self.previous is not None:
                self.previous += last
            if delta:
                yield Event(stamp(row), CODEX, model_id(info) or model_id(payload) or self.model, delta, uid)


def copilot(stream, diag):
    observed = set()
    for row in stream:
        data = row.get("data") or {}
        if row.get("type") == "session.usage_record":
            model = model_id(data)
            n = usage(data.get("usage") or data, diag)
            if n is not None:
                observed.add(model)
                yield Event(stamp(row), COPILOT, model, n, row.get("id"))
        elif row.get("type") == "session.shutdown":
            for model, item in (data.get("modelMetrics") or {}).items():
                if model not in observed:
                    n = usage(item.get("usage"), diag)
                    uid = (row["id"], model) if row.get("id") else None
                    diag["session_summaries"] += 1
                    yield Event(stamp(row), COPILOT, model, n, uid)
            observed.clear()


def qoder_event(r, client, diag, path, turns=None):
    if path.name=="qwenwork.db":
        if r.get("role")=="assistant":
            amount=usage(r.get("tokens"),diag,OPEN)
            if amount==0:
                amount=None
                diag["placeholder_zero"]+=1
            yield Event(stamp(r),client,model_id(r),amount,r.get("id"),
                        links=((client,"msg",str(r["id"])),) if r.get("id") else (),
                        session=r.get("session_id"),origin="flash")
        return
    if path.parent.name=="segments" or r.get("type") in ("turn.started","turn.finished"):
        data=as_map(r.get("data"))
        tid=first(r,*TURN_KEYS) or first(data,*TURN_KEYS)
        if r.get("type")=="turn.started" and turns is not None:
            turns[tid]=model_value(data.get("model"))
        if r.get("type")!="turn.finished":
            return
        if "input_tokens" not in data or "output_tokens" not in data:
            return
        n=usage(dict(input=data["input_tokens"],output=data["output_tokens"]),diag)
        if not n:
            diag["placeholder_zero"]+=1
            return
        sid=first(r,*SESSION_KEYS) or first(data,*SESSION_KEYS) or path.parent.parent.name
        ts=stamp(r)
        # A turn ID can be reused for several distinct completions.
        signature=(sid,r.get("turn_id"),r.get("seq"),ts,data.get("input_tokens"),
                   data.get("output_tokens"),data.get("cache_read_input_tokens"),
                   data.get("cache_creation_input_tokens"),data.get("duration_ms"),data.get("num_turns"))
        model=model_value(model_id(data) or model_id(r))
        started=turns.get(tid) if turns else None
        yield Event(ts,client,model or started,n,("finish",signature),
                    session=sid,origin="segments",model_source="轮次开始" if started and not model else "")
        return
    msg=as_map(r.get("message"))
    role=msg.get("role") or r.get("role") or r.get("type")
    if role not in ("assistant","model","ai","bot") or r.get("isApiErrorMessage"):
        return
    u=next((as_map(obj[k]) for obj in (msg,r) for k in
            ("usage","usageMetadata","tokenUsage","token_usage","tokens","token_info")
            if as_map(obj.get(k))),{})
    if not u:
        u={k:r[k] for k in ("total_tokens","input_tokens","output_tokens") if k in r}
    ts=first(r,*TIME_KEYS) or first(msg,*TIME_KEYS)
    model=first(msg,*MODEL_KEYS) or first(r,*MODEL_KEYS) or first(u,*MODEL_KEYS)
    model=model_value(model) or model_value(as_map(msg.get("model_info") or r.get("model_info")))
    if model=="<synthetic>":
        return
    amount=r.get("turn_total_tokens")
    n=usage(amount,diag) if amount is not None else None
    if not n:
        inp=first(u,"prompt","promptTokens","inputTokens","prompt_tokens","input_tokens","input")
        out=first(u,"completion","completionTokens","outputTokens","completion_tokens","output_tokens","output")
        # Qoder reports cached input as part of prompt. Never add credits/cache ratios.
        n=usage(dict(total_tokens=first(u,"totalTokens","total_tokens","totalTokenCount","total"),
                     input=inp,output=out),diag)
        if n is None and "promptTokenCount" in u:
            n=usage(u,diag,GEMINI)
    if n==0:
        diag["placeholder_zero"]+=1
        n=None
    anchor=as_map(r.get("requestTokenAnchor"))
    request=first(u,*REQUEST_KEYS) or first(r,*REQUEST_KEYS) or first(msg,*REQUEST_KEYS) or first(anchor,*REQUEST_KEYS)
    mid=first(msg,"id","message_id","messageId") or first(r,"messageId","message_id","id","uuid")
    sid=first(r,*SESSION_KEYS) or first(msg,*SESSION_KEYS)
    if not sid and path.suffix==".jsonl":
        sid=path.stem
    turn=first(r,*TURN_KEYS) or first(msg,*TURN_KEYS)
    scope=client if client in ("QwenWorkCN","QoderWork") else "Qoder"
    source=""
    if client=="Qoder Desktop" and r.get("from_session_model"):
        source="会话偏好推定"
    if client in ("QoderWork","QwenWorkCN") and path.suffix==".db" and r.get("from_sub_chat_level"):
        source="子会话档位"
    if client=="Qoder IDE":
        is_store=path.name=="local.db" or path.name.startswith("local.db.bak-")
        if model and is_store:
            source="消息型号"
        if (not model or (is_store and not r.get("has_model_key"))) and getattr(diag,"catalog",None):
            fallback,method=diag.catalog.hint(sid,request)
            if fallback and (not model or method=="请求配置"):
                model,source=fallback,method
        # One request can produce many messages. Only a message ID is unique here.
        request=None
    links=tuple((scope,kind,str(value)) for kind,value in (("req",request),("msg",mid)) if value)
    if client=="Qoder CLI":
        entry=str(first(r,"entrypoint","entryPoint","clientType") or "").lower()
        if entry in ("desktop","app","qoder-desktop"):
            client="Qoder Desktop"
        elif entry in ("ide","qoder-ide","vscode","jetbrains"):
            client="Qoder IDE"
    yield Event(ts,client,model,n,request or mid,links=links,
                turn=(scope,str(sid or ""),str(turn)) if turn else None,summary=amount is not None,
                session=sid,model_source=source,origin=("primary" if path.name=="local.db" else
                    "backup" if path.name.startswith("local.db.bak-") else "ide") if client=="Qoder IDE" else
                ("db" if path.suffix in (".sqlite",".db") else "project"))


def buddy_event(r,client,diag,path):
    msg=as_map(r.get("message"))
    kind=r.get("type")
    if (kind not in ("assistant","message","function_call",None)
            or (msg.get("role") or r.get("role") or kind) not in ("assistant","function_call")
            or (msg.get("status") or r.get("status")) not in (None,"completed","success")):
        return
    provider=as_map(msg.get("providerData") or r.get("providerData"))
    u=as_map(msg.get("usage") or r.get("usage")) or as_map(provider.get("rawUsage"))
    if kind=="function_call" and not u:
        return
    model=model_id(provider) or model_id(msg) or model_id(r)
    if isinstance(model,dict):
        model=model.get("id")
    n=usage(u,diag,"buddy")
    sid=first(r,*SESSION_KEYS) or path.stem
    key=first(provider,"traceId","trace_id") or first(msg,"id","messageId") or first(r,"messageId","id","uuid")
    yield Event(stamp(r) or stamp(msg),client,model,n or None,(sid,key) if key else None)


def trae_events(stream,path,diag):
    if path.name=="traces.jsonl":
        # A call can appear at three tracing levels. Count only one layer.
        layers={name:[] for name in ("model.stream.eino","model.real_call","model.call","model.generate")}
        for r in stream:
            tags=r.get("tags")
            if not isinstance(tags,list):
                continue
            fields={t["key"]:t.get("value") for t in tags if isinstance(t,dict) and isinstance(t.get("key"),str)}
            category=fields.get("span.category")
            if not isinstance(category,str) or category not in layers:
                continue
            counts={k[6:]:v for k,v in fields.items() if k.startswith("usage.")}
            n=usage(counts,diag)
            if not n:
                continue
            if not any(k in counts for k in ("total","total_tokens")):
                try:
                    n+=number(counts.get("cache_read_tokens",0))+number(counts.get("reasoning_tokens",0))
                except ValueError:
                    diag["invalid_tokens"]+=1
                    continue
            sid=path.parent.name
            span=first(r,"spanID","spanId","span_id")
            uid=(sid,span) if isinstance(span,(str,int)) else None
            layers[category].append(Event(r.get("startTime"),"TRAE CLI",fields.get("model.name"),n,uid,
                                           session=sid,origin="trae_trace"))
        alternate=layers.pop("model.generate")
        yield from next((events for events in layers.values() if events),[])
        yield from alternate
        return
    sid=model=None
    for r in stream:
        payload=as_map(r.get("payload"))
        if r.get("type")=="session_meta" and not sid:
            sid=first(payload,"id","session_id")
            model=payload.get("model")
        if r.get("type")!="token_usage_record":
            continue
        # Native usage includes cache and reasoning. UI token_count mirrors are ignored.
        session=first(payload,"thread_id","session_id") or sid or path.stem
        if sid and session!=sid:
            continue
        u=as_map(payload.get("usage"))
        n=usage(u,diag)
        if not n:
            continue
        name=model_value(payload.get("model_identity")) or model_id(payload) or model
        rid=first(payload,"response_id","request_id")
        uid=(str(session),str(rid)) if rid else None
        yield Event(stamp(r) or stamp(payload),"TRAE CLI",name,n,uid,session=str(session),origin="trae_native")


def cursor_event(row,source,diag):
    u=row["usage"]
    n=usage(u,diag,source)
    if n is None and source=="cursor_csv":
        keys=("input_(w/_cache_write)","input_(w/o_cache_write)","cache_read","output_tokens")
        if all(u.get(k) not in (None,"") for k in keys):
            n=sum(number(u[k]) for k in keys)
    if source=="cursor_db" and n==0:
        n=None
        diag["placeholder_zero"]+=1
    return Event(row["timestamp"],CURSOR,row["model"],n,row["id"],origin=source)


def parse(r, client, codex, diag, path, turns):
    if client==CURSOR and path.suffix==".vscdb":
        yield cursor_event(r,"cursor_db",diag)
        return
    if client==IMPORT and diag.forced in (None,CURSOR) and (source:=cursor_export(r,diag.forced)):
        for item in cursor_rows(r,source,diag):
            try:
                yield cursor_event(item,source,diag)
            except BAD_DATA:
                diag["malformed"]+=1
        return
    if client==IMPORT and diag.forced in (None,"Grok") and grok_export(r):
        for item in grok_web_rows(r):
            yield Event(stamp(item),"Grok",item["model"],usage(item["usage"],diag),item["id"],"xAI")
        return
    if client==IMPORT and creator_record(r,diag.forced):
        for ts,source,model,counters,uid,vendor in creator_rows(r,diag,diag.forced):
            yield Event(ts,source,model,usage(counters,diag),uid,vendor)
        return
    if client in (CODEX,CLAUDE,"Claude Desktop","OpenClaw","Pi"):
        for output in tool_reports(r,client):
            for job in structured_results(output):
                for ts,source,model,counters,uid,vendor in creator_rows(job,diag,tool=True):
                    yield Event(ts,source,model,usage(counters,diag),uid,vendor)
    if client==DUMATE:
        u=as_map(r.get("tokens"))
        # Qianfan includes reasoning in output, with cache in separate buckets.
        n=usage(dict(u,reasoning=0),diag,OPEN)
        if n==0:
            diag["placeholder_zero"]+=1
            n=None
        yield Event(stamp(r),client,model_id(r),n,r.get("id"),revision=number(r.get("updated") or 0))
        return
    if client==IMPORT and "角色" in r:
        role=str(r["角色"] or "").strip().lower()
        if role and role not in ("assistant","bot","ai","model","助手","机器人","智能助手","ai助手"):
            return
        if role:
            r=dict(r,role="assistant")
    if client in CN_LOGS:
        msg=as_map(r.get("message"))
        if (r.get("isMeta") or r.get("isCompactSummary") or r.get("isApiErrorMessage") or
                r.get("type") in ("user","system","tool") or
                (r.get("role") or msg.get("role") or r.get("type")) not in ("assistant","model","ai")):
            return
        u=next((as_map(obj[k]) for obj in (msg,r) for k in
                ("usage","usageMetadata","token_usage","tokenUsage","tokens") if as_map(obj.get(k))),None)
        if not u:
            u={k:r[k] for k in ("total_tokens","input_tokens","output_tokens","prompt_tokens","completion_tokens") if k in r}
        uid=first(msg,*ID_KEYS) or first(r,*ID_KEYS) or first(r,*REQUEST_KEYS)
        yield Event(first(r,*TIME_KEYS) or first(msg,*TIME_KEYS),client,
                    model_value(model_id(msg) or model_id(r) or model_id(u)),usage(u,diag),uid)
        return
    if client=="QwenPaw" and path.suffix==".json":
        u=as_map(r.get("usage"))
        n=usage(u,diag)
        if n and u.get("cache_eligible_input_tokens") is not None and "total_tokens" not in u:
            n=max(number(u["prompt_tokens"]),number(u["cache_eligible_input_tokens"]))+number(u["completion_tokens"])
        if n:
            diag["qwenpaw_rollups"]+=1
            yield Event(stamp(r),client,model_id(r),n,r.get("id"))
        return
    if client=="悟空 Wukong" and path.suffix==".db":
        diag["wukong_tasks"]+=1
        yield Event(stamp(r),client,model_id(r),usage(r,diag),r["id"])
        return
    if (client==IMPORT and diag.forced=="Antigravity" and
            (path.name.startswith("transcript") or str(r.get("type","")).isupper())):
        client="Antigravity"
    if client==IMPORT and diag.forced and path.suffix not in (".db",".sqlite"):
        assigned=diag.forced
        role=first(r,"role","sender","sender_type","author_type") or as_map(r.get("message")).get("role")
        if role and str(role).lower() not in ("assistant","bot","ai","model","助手","机器人"):
            return
        if r.get("type") in ("user","system","tool","human"):
            return
        if assigned in QCLIENTS and (role or r.get("type") in ("assistant","turn.started","turn.finished")):
            yield from qoder_event(r,assigned,diag,path,turns)
            return
        if not (role or r.get("type") in ("assistant","bot") or r.get("usage") or model_id(r)
                or first(r,"total_tokens","input_tokens","总token数","输入token","token总量","总token") is not None):
            return
        message=as_map(r.get("message"))
        u=as_map(message.get("usage")) or as_map(r.get("usage")) or as_map(r.get("usageMetadata")) or as_map(r.get("token_usage")) or r
        n=usage(u,diag)
        if not n and assigned in QCLIENTS:
            n=None
        yield Event(first(r,*TIME_KEYS) or first(message,*TIME_KEYS) or stamp(r), assigned,
                    model_value(model_id(message) or model_id(r)), n,
                    first(message,*ID_KEYS) or first(r,*ID_KEYS) or first(r,*REQUEST_KEYS,"请求id","请求ID","消息id"),
                    first(r,"vendor","厂商","模型厂商"))
        return
    if client=="Claude Code 日汇总":
        for day in r.get("dailyModelTokens") or []:
            date=day.get("date")
            for name,amount in as_map(day.get("tokensByModel")).items():
                n=usage(amount,diag)
                if n and isinstance(date,str):
                    yield Event(date,client,name,n,(date,name.casefold()))
        return
    if client in QCLIENTS:
        yield from qoder_event(r,client,diag,path,turns)
        return
    if client in ("WorkBuddy","CodeBuddy"):
        yield from buddy_event(r,client,diag,path)
        return
    if client=="Antigravity":
        if path.suffix==".db":
            yield Event(r["timestamp"],client,r["model"],r["total_tokens"],("db",path.stem,r["id"]),
                        session=path.stem,origin="agy_db")
        elif r.get("type")=="PLANNER_RESPONSE":
            default_sid=path.parents[2].name if path.parent.name=="logs" and len(path.parents)>2 else str(path.parent)
            sid=str(first(r,"conversation_id","conversationId","session_id","sessionId") or default_sid)
            diag.observe(client,sid)
            idx=first(r,"step_index","stepIndex","id","idx")
            ts=first(r,"created_at","created_time","createdAt","creation_time","timestamp","ts","time")
            u=as_map(r.get("usage")) or as_map(r.get("token_usage")) or as_map(r.get("usageMetadata")) or r
            n=usage(u,diag,"agy")
            yield Event(ts,client,model_value(model_id(r) or model_id(u)),n,
                        ("log",sid,idx if idx is not None else ts),session=sid,origin="agy_log")
        return
    kind = r.get("type")
    ts = stamp(r)
    model = model_id(r)
    uid = first(r, "request_id", "requestId", "id", "uuid","请求id","请求ID","消息id")
    msg = r.get("message")
    msg = msg if isinstance(msg, dict) else {}
    role = r.get("role") or msg.get("role")
    if kind in ("session_meta", "turn_context", "event_msg") and client in (CODEX, IMPORT):
        yield from codex.parse(r, diag)
        return
    if role in ("user", "system", "tool") or kind in (
        "user", "system", "tool", "human", "model_change", "model.change", "session.start",
        "session_metadata", "session", "config", "settings", "init", "model_selected"
    ):
        return
    if client == "Hermes":
        yield Event(ts, client, model, usage(r, diag), uid)
        return
    if kind == "usage.record":
        if r.get("usageScope", "turn") != "turn":
            return
        n=usage(r.get("usage"),diag,KIMI)
        if not uid and "agents" in path.parts and len(path.parts)>3:
            uid=(path.parents[2].name,path.parent.name,ts,model,n)
        yield Event(ts,KIMICODE,model,n,uid,"月之暗面" if re.fullmatch(r"k[0-9][a-z0-9.]*-agent",str(model)) else None)
    elif msg.get("type") == "StatusUpdate":
        payload = msg.get("payload") or {}
        if payload.get("token_usage"):
            yield Event(ts, KIMI, model_id(payload) or model, usage(payload["token_usage"], diag, KIMI),
                        payload.get("message_id") or uid)
    elif kind == "say" and r.get("say") == "api_req_started":
        details = json.loads(r["text"])
        if any(k in details for k in ("tokensIn", "tokensOut", "totalTokens")):
            source = client if client in IDE.values() else "IDE 扩展"
            yield Event(ts, source, model_id(details) or model, usage(details, diag, "extension"), uid)
    elif kind == "gemini":
        yield Event(ts, GEMINI, model, usage(r.get("tokens"), diag, GEMINI), uid)
    elif client == QWEN or "usageMetadata" in r:
        if kind in ("assistant", "model", "ai") or r.get("usageMetadata"):
            yield Event(ts, QWEN if client == QWEN else (r.get("client") or "API"),
                        model or model_id(msg), usage(r.get("usageMetadata") or msg.get("usageMetadata"), diag, GEMINI),
                        r.get("uuid") or uid)
    elif client in (OPEN, KILO) or ("modelID" in r and "tokens" in r):
        if role == "assistant":
            timestamp = ts.get("created") if isinstance(ts, dict) else ts
            yield Event(timestamp, KILO if client == KILO else OPEN, model, usage(r.get("tokens"), diag, OPEN), uid)
    elif kind == "message" and msg.get("role") == "assistant":
        if msg.get("model") not in ("delivery-mirror", "gateway-injected"):
            yield Event(ts or stamp(msg), client if client != IMPORT else "Pi / OpenClaw",
                        model_id(msg) or model, usage(msg.get("usage"), diag, "Pi"),
                        msg.get("id") or uid)
    elif kind == "assistant" and msg:
        model = model_id(msg) or model
        if model != "<synthetic>" and not r.get("isApiErrorMessage"):
            source="Claude VS Code" if r.get("entrypoint")=="claude-vscode" else (
                client if client=="Claude Desktop" else CLAUDE)
            if source==CLAUDE and client==IMPORT and ".claude" not in path.parts:
                source=first(r,"client","agent","客户端","来源") or "其他客户端"
            yield Event(ts, source, model, usage(msg.get("usage"), diag),
                        msg.get("id") or uid)
    elif client == IMPORT and (model or "usage" in r or "total_tokens" in r or "模型" in r or
                               (role in ("assistant","bot","ai") and first(r,"client","agent","客户端","来源")) or
                               first(r,"总token数","总token","token总量","输入token","总Token数") is not None):
        client = first(r, "client", "agent", "客户端", "来源") or ("Ollama" if "eval_count" in r else "API")
        u = r.get("usage")
        if not isinstance(u, dict):
            u = r
        n = usage(u, diag)
        yield Event(ts, client, model_value(model), n, uid, first(r, "vendor", "厂商","模型厂商"))


def events(path, client, diag):
    try:
        if client == IMPORT and diag.forced and path.suffix in (".db",".sqlite",".pb"):
            client=diag.forced
        if client == IMPORT and not diag.forced:
            if domestic_client(path):
                client=domestic_client(path)
            elif path.name=="stats-cache.json":
                client="Claude Code 日汇总"
            elif path.name=="qwenwork.db":
                client="QwenWorkCN"
            elif path.name=="agent-session-domain.db":
                client="Orca"
            elif path.name.startswith("agents") and path.suffix==".db" and path.parent.parent.name in ("QwenWorkCN","QoderWork"):
                client=path.parent.parent.name
            elif ".workbuddy" in path.parts or ".workbuddy-ai" in path.parts:
                client="WorkBuddy"
            elif ".codebuddy" in path.parts:
                client="CodeBuddy"
            elif gravity_db(path) or path.name in ("transcript.jsonl","transcript_full.jsonl"):
                client="Antigravity"
            elif path.name=="main.sqlite":
                client="Qoder Desktop"
            elif path.name=="local.db" or path.name.startswith("local.db.bak-") or "SharedClientCache" in path.parts:
                client="Qoder IDE"
            elif any(part in QPROJECTS for part in path.parts):
                client=next(QPROJECTS[part] for part in path.parts if part in QPROJECTS)
            elif path.name == "state.db":
                client = "Hermes"
            elif path.suffix.lower() == ".db":
                client = KILO if path.name.startswith("kilo") else OPEN
            elif path.name == "events.jsonl" and ("session-state" in path.parts or ".copilot" in path.parts):
                client = COPILOT
            elif ".qwen" in path.parts:
                client = QWEN
            elif any(k==".openclaw" or k.startswith(".openclaw-") for k in path.parts):
                client = "OpenClaw"
            elif ".pi" in path.parts:
                client = "Pi"
        if client==IMPORT and diag.forced=="QwenPaw" and path.name=="token_usage.json":
            client="QwenPaw"
        if client==IMPORT and diag.forced=="TRAE CLI" and (path.name=="traces.jsonl" or path.name.startswith("rollout-")):
            client="TRAE CLI"
        stream = rows(path, client, diag)
        if client==GROK_BUILD:
            if path.name=="usage.json":
                calls=(c for doc in stream for c in grok_host(doc,path.parent.name,diag))
            elif path.name=="unified.jsonl":
                calls=grok_unified(stream)
            else:
                calls=grok_updates(stream,path.parent.name,diag)
            for item in calls:
                n=usage(item["usage"],diag)
                if n is not None and isinstance(item["session"],str):
                    yield Event(item["timestamp"],client,item["model"],n,item["id"],
                                session=item["session"],origin=item["level"])
            return
        if client==IMPORT and diag.forced=="OpenClaw" and (path.suffix==".jsonl" or ".jsonl.reset." in path.name):
            head=next(stream,{})
            if head.get("type") in ("session","message","model_change"):
                client="OpenClaw"
            stream=chain([head],stream)
        if client=="TRAE CLI":
            yield from trae_events(stream,path,diag)
            return
        if client == IMPORT and diag.forced in (None,DSH) and path.suffix in (".jsonl",".zstd",".ndjson"):
            head = next(stream, {})
            if (head.get("type")=="session" and "version" in head and "id" in head and
                    (diag.forced==DSH or "isSeeded" in head or "seedLength" in head or path.name=="session.jsonl")):
                client=DSH
            elif diag.forced==DSH and head.get("type") in ("assistant/message","request/context","model/selection"):
                client=DSH
            elif not diag.forced and head.get("type") in ("session.start", "session.shutdown", "session.usage_record"):
                client = COPILOT
            elif not diag.forced and (head.get("type") in ("gemini", "session_metadata") or "$set" in head
                  or ("sessionId" in head and "projectHash" in head and not head.get("type"))):
                client = GEMINI
            stream = chain([head], stream)
        if client==DSH:
            yield from dsh_events(stream,diag)
            return
        if client == COPILOT:
            yield from copilot(stream, diag)
            return
        if client == GEMINI and path.suffix == ".jsonl":
            stream = gemini_rows(stream)
        codex = CodexCounters(path)
        turns = {}
        for r in stream:
            try:
                for event in parse(r, client, codex, diag, path, turns):
                    # Do not let a malformed field in one integration abort the full inventory.
                    if event.uid is not None:
                        hash(event.uid)
                    yield event
            except BAD_DATA:
                diag["malformed"] += 1
    except (OSError, EOFError, sqlite3.Error) as exc:
        read_error(diag,client,exc)
    except BAD_DATA + (csv.Error,):
        diag["malformed"] += 1
