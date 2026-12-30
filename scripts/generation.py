"""Project exported replies and completed generation tasks onto ordinary model calls."""
import re

from stores import as_map, get_key, model_value, MODEL_KEYS
from domestic import DUMATE

WENXIN="百度文心"
CREATIVE_CLIENTS=("LibTV","即梦","火山方舟","阿里云百炼","通义万相","可灵","海螺 AI","Vidu",
                  "Runway","Pika","PixVerse","Google Flow","Sora","HappyWan","Seedance")
CREATOR_LABELS={WENXIN:("文心","文心AI","文心一言","文小言","百度文心AI","Wenxin","ERNIE"),
                DUMATE:("DuMate","百度DuMate","百度搭子DuMate"),
                "LibTV":("liblib.tv","LibLibTV","LibTV AI"),"即梦":("即梦AI","Jimeng","Dreamina"),
                "可灵":("Kling","Kling AI","可灵AI"),"火山方舟":("Volcengine Ark","Volcengine"),
                "阿里云百炼":("DashScope","阿里百炼","百炼"),"通义万相":("万相","Wan"),
                "海螺 AI":("海螺","Hailuo","Hailuo AI")}


def creator_key(name):
    return re.sub(r"[\s._-]+","",name).casefold() if isinstance(name,str) else ""


CREATOR_LOOKUP={creator_key(alias):client for client in (*CREATIVE_CLIENTS,WENXIN,DUMATE)
                for alias in (client,*CREATOR_LABELS.get(client,()))}
CREATOR_LOOKUP.update({"hermes":"Hermes","hermess":"Hermes","hermesagent":"Hermes",
                       "qoder":"Qoder","qodercli":"Qoder CLI","qoderide":"Qoder IDE",
                       "qoderdesktop":"Qoder Desktop","qoderwork":"QoderWork",
                       "openclaw":"OpenClaw","cursor":"Cursor","grok":"Grok","grok网页":"Grok",
                       "grokbuild":"Grok Build","grokcli":"Grok Build","metaai":"Meta AI"})


def canonical_client(raw):
    return CREATOR_LOOKUP.get(creator_key(raw),raw)


# Strict family boundaries keep words such as "wanted" and "solar" out of the model list.
VIDEO_FAMILIES={
    "字节跳动":r"(?:doubao[-_ ]?)?seed[-_ ]?ance|即梦(?:视频)?|jimeng",
    "阿里巴巴":r"happy[-_ ]?wan|wanx?|通义万相|万相",
    "Google":r"veo","OpenAI":r"sora","快手":r"kling(?:ai)?|可灵",
    "MiniMax":r"(?:minimax[-_ ])?hailuo|海螺(?:视频)?|video-01",
    "腾讯":r"hunyuan[-_ ]?video|混元视频","生数科技":r"vidu",
    "Runway":r"runway(?:ml)?|gen[-_ ]?[34](?=[. _-]|$)","Pika":r"pika(?:labs)?",
    "爱诗科技":r"pixverse","Luma AI":r"luma(?:ai)?|ray[-_ ]?[23](?=[. _-]|$)",
    "xAI":r"grok[-_ ]imagine[-_ ]video","智谱":r"cogvideo[x]?",
}
VIDEO_PATTERNS={maker:rf"(?:{names})(?=$|[0-9 ._:/-])" for maker,names in VIDEO_FAMILIES.items()}
VIDEO_ID=re.compile("^(?:"+"|".join(VIDEO_PATTERNS.values())+")",re.I)


def is_video(name):
    return isinstance(name,str) and bool(VIDEO_ID.match(name.rsplit("/",1)[-1]))


def creator_model(name):
    """Unify spellings while retaining variants, dated releases and version numbers."""
    match=re.fullmatch(r"(?:doubao[ _-]?)?seed[ _-]?ance(?:[ _-]?v?(\d+)(?:[-._](\d{1,2}))?)?((?:[ _-][a-z0-9.]+)*)",name,re.I)
    if match:
        major,minor,tail=match.groups()
        edition=(" "+major+("."+minor if minor else "")) if major else ""
        parts=[s.title() for s in re.split(r"[ _-]+",tail) if s]
        return "Seedance"+edition+(" "+" ".join(parts) if parts else "")
    if re.fullmatch(r"happy[ _-]?wan(?:[ _-](?:prime|pro|fast|lite|turbo|\d+(?:\.\d+)?))*",name,re.I):
        tail=re.sub(r"^happy[ _-]?wan","",name,flags=re.I)
        return "HappyWan"+re.sub(r"[ _-]+"," ",tail).title()
    if re.match(r"^ernie(?:[-_ \d]|$)",name,re.I):
        return "ERNIE"+name[5:]
    return name


CREATOR_MODELS=(*MODEL_KEYS,"modelVersion","model_version","modelid","modelname","模型","模型名称","模型版本","型号","模型id","模型ID","生成模型","使用模型")
CREATOR_TIMES=("created_at","createdAt","createdat","create_time","createTime","createtime","submit_time","submitTime","submittime","timestamp","time",
               "created","date","started_at","completed_at","completedAt","end_time","finished_at","updated_at",
               "生成时间","提交时间","创建时间","使用时间","请求时间","调用时间","完成时间","时间","日期")
CREATOR_IDS=("task_id","taskId","taskid","job_id","jobId","generation_id","generationId","video_id","任务id","任务ID","生成id","生成ID","任务编号",
             "id","message_id","messageId","消息id","消息ID","request_id","requestId","请求id","请求ID")
CREATOR_STATES=("task_status","taskStatus","taskstatus","status","state","任务状态","生成状态","状态")
COMPLETED={"success","successful","succeeded","succeed","complete","completed","finished","done","ok","ready",
           "已完成","完成","成功","已成功","生成成功","生成完成","已生成","执行成功"}
CREATOR_COUNTERS=("total_tokens","totalTokens","totalTokenCount","input_tokens","output_tokens","prompt_tokens",
                  "completion_tokens","inputTokens","outputTokens","总token","总tokens","总token数","总Token数",
                  "总Token","总消耗token","token总量","Token总量","输入token","输入token数","输入Token",
                  "输入Token数","输出token","输出token数","输出Token","输出Token数")
CREATOR_SOURCES=("client","agent","platform","客户端","来源","平台","生成平台","工具")
CREATOR_GROUPS=("conversations","messages","tasks","taskList","generations","records","history","items","list","data","results")
PRODUCT_LABELS=("libtv","liblibtv","百度搭子","dumate","文心ai","百度文心")


def source_label(row):
    name=get_key(row,CREATOR_SOURCES)
    if isinstance(name,str) and name.strip():
        return canonical_client(name.strip())
    if str(row.get("projectUrl","")).startswith(("https://www.liblib.tv/","https://liblib.tv/")):
        return "LibTV"


def creation_group(row, assigned=None):
    """Preserve source and model on supported envelopes without inheriting a chat's creation date."""
    source=assigned or source_label(row)
    for key in CREATOR_GROUPS:
        value=row.get(key)
        if not isinstance(value,list):
            continue
        if source in (*CREATIVE_CLIENTS,WENXIN,DUMATE) or key in ("tasks","taskList","generations"):
            return value
        if key!="messages" and any(isinstance(v,dict) and
                (is_video(model_value(get_key(v,CREATOR_MODELS))) or source_label(v) in CREATIVE_CLIENTS) for v in value):
            return value
    data=row.get("data")
    if isinstance(data,dict) and (source in (*CREATIVE_CLIENTS,WENXIN,DUMATE) or
                                 "tasks" in data or "taskList" in data or "generations" in data or is_video(data.get("model"))):
        return [data]


def creator_record(row,assigned=None):
    name=model_value(get_key(row,CREATOR_MODELS))
    return ((assigned or source_label(row)) in (*CREATIVE_CLIENTS,WENXIN,DUMATE)
            or is_video(name) or creator_key(name) in PRODUCT_LABELS or creation_group(row,assigned) is not None)


def creator_rows(row,diag,assigned=None,*,tool=False,default_model=None,depth=0):
    if depth>5:
        return
    source=assigned or source_label(row)
    model=model_value(get_key(row,CREATOR_MODELS)) or default_model
    children=creation_group(row,source)
    if children is not None:
        for item in children:
            if isinstance(item,dict):
                yield from creator_rows(item,diag,source,tool=tool,default_model=model,depth=depth+1)
        return
    message=as_map(row.get("message"))
    role=get_key(row,("role","角色","sender_type","author_type","sender")) or message.get("role")
    if role and str(role).strip().lower() not in ("assistant","model","bot","ai","助手","机器人","智能助手","ai助手"):
        return
    if row.get("type") in ("user","system","human","tool","config","model_selected"):
        return
    out=row.get("output")
    out=out if isinstance(out,dict) else {}
    model=model_value(get_key(out,CREATOR_MODELS) or get_key(message,CREATOR_MODELS)) or model
    status=get_key(out,CREATOR_STATES)
    if status is None:
        status=get_key(row,CREATOR_STATES)
    uid=get_key(out,CREATOR_IDS) or get_key(row,CREATOR_IDS)
    # Only a structured, identifiable model result can be discovered in a tool log.
    lib_reply=source=="LibTV" and role=="assistant" and uid
    if tool and not (lib_reply or is_video(model) and uid and status):
        return
    if ((status is not None and str(status).strip().casefold() not in COMPLETED) or row.get("error") or
            row.get("error_code") not in (None,0,"0","") or row.get("success") is False):
        diag["generation_skipped"]+=1
        return
    if not source and "task_id" in out and "task_status" in out:
        source="阿里云百炼"
    if not source and str(row.get("id","")).startswith("cgt-") and status:
        source="火山方舟"
    if not source and row.get("object")=="video" and str(model).lower().startswith("sora"):
        source="Sora"
    if not source and str(model).lower().startswith(("libtv/","liblib.tv/")):
        source="LibTV"
    if not source:
        source="API"
    product_only=creator_key(model) in PRODUCT_LABELS
    if product_only:
        if source=="API":
            source=canonical_client(model)
        model=None
    counter=as_map(row.get("usage")) or as_map(out.get("usage")) or as_map(message.get("usage")) or as_map(row.get("token_usage"))
    counters={k:obj[k] for obj in (row,out,counter) for k in CREATOR_COUNTERS if k in obj and obj[k] not in ("",None)}
    for key in ("totaltokens","inputtokens","outputtokens"):
        if key in row and row[key] not in (None,""):
            counters.setdefault(key.replace("tokens","_tokens"),row[key])
    if not (model or role or counters or product_only or (uid and status)):
        return
    ts=get_key(out,CREATOR_TIMES) or get_key(row,CREATOR_TIMES) or get_key(message,CREATOR_TIMES)
    if ts is None:
        diag["generation_missing_time"]+=1
        return
    if tool:
        diag["generation_tool_results"]+=1
    yield ts,source,model,counters,uid,get_key(row,("vendor","厂商","模型厂商"))


def tool_reports(row,client):
    """Only tool-return envelopes. Never treat a prompt, chat example or command argument as a job."""
    message=row.get("message")
    if client=="Codex" and row.get("type")=="response_item":
        item=row.get("payload")
        if isinstance(item,dict) and item.get("type") in ("function_call_output","custom_tool_call_output"):
            yield item.get("output")
    elif isinstance(message,dict) and message.get("role")=="user" and row.get("type")=="user":
        content=message.get("content")
        if isinstance(content,list):
            for block in content:
                if isinstance(block,dict) and block.get("type")=="tool_result" and not block.get("is_error"):
                    yield block.get("content")
    elif isinstance(message,dict) and message.get("role")=="toolResult" and not message.get("isError"):
        yield message.get("content")


def structured_results(output,depth=0):
    if depth>3:
        return
    if isinstance(output,list):
        for block in output:
            if isinstance(block,dict) and block.get("type") in ("text","output_text"):
                yield from structured_results(block.get("text"),depth+1)
        return
    if isinstance(output,str):
        value=output.strip()
        if value.startswith("Chunk ID:") and "\nOutput:\n" in value:
            value=value.partition("\nOutput:\n")[2].strip()
        if not value.startswith("{") or len(value)>2000000 or not any(
                k in value for k in ('"status"','"task_status"','"taskStatus"','"output"','"projectUrl"')):
            return
        output=as_map(value)
    if not isinstance(output,dict):
        return
    if isinstance(output.get("output"),str) and not get_key(output,CREATOR_STATES):
        yield from structured_results(output["output"],depth+1)
    else:
        yield output
