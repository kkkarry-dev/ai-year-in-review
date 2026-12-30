"""Calendar, identity and aggregate rules shared by all clients."""
import re
from itertools import groupby
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from domestic import OFFICE_EXPORTS, DUMATE
from generation import CREATIVE_CLIENTS, VIDEO_PATTERNS, canonical_client, creator_model

UNKNOWN_MODEL = "未标明"
UNKNOWN_VENDOR = "未识别"
VENDORS = {
    "OpenAI": r"(?:gpt|chatgpt|o[134](?:-|$)|codex(?:-|$)|openai/)",
    "Anthropic": r"(?:claude|anthropic/)",
    "Google": r"(?:gemini|gemma|palm|google/)",
    "月之暗面": r"(?:kimi|moonshot|月之暗面)",
    "阿里巴巴": r"(?:qwen|qwq|qvq|tongyi|千问|通义|alibaba/)",
    "DeepSeek": r"(?:deepseek|深度求索)",
    "智谱": r"(?:glm|chatglm|zhipu|zai/|z-ai/|智谱)",
    "字节跳动": r"(?:doubao|豆包|bytedance/|seed-)",
    "MiniMax": r"(?:minimax|abab)",
    "腾讯": r"(?:hunyuan|混元|tencent/)",
    "百度": r"(?:ernie|文心|wenxin|baidu/)",
    "阶跃星辰": r"(?:step[-0-9]|stepfun/|阶跃星辰)",
    "小米": r"(?:mimo|xiaomi/|小米MiMo)",
    "零一万物": r"yi[-0-9]",
    "百川智能": r"(?:baichuan|百川)",
    "科大讯飞": r"(?:spark|讯飞|星火)",
    "Meta": r"(?:llama|meta-llama/|(?:meta[-_ ]+)?muse[-_ ]*spark(?:$|[-_ .\d]))",
    "Cursor": r"(?:cursor[-_ ]+)?composer(?:$|[-_ .\d])",
    "Mistral AI": r"(?:mistral|mixtral|codestral|devstral|ministral|mistralai/)",
    "xAI": r"(?:grok|x-ai/)",
    "Cohere": r"(?:command-r|cohere/)",
    "Amazon": r"(?:amazon[./]|nova-)",
}
for _maker,_pattern in VIDEO_PATTERNS.items():
    VENDORS[_maker]=VENDORS[_maker]+"|"+_pattern if _maker in VENDORS else _pattern
PREFIX = re.compile(r"^(?:openrouter|openai|anthropic|google|qwen|alibaba|deepseek|moonshotai|kimi-code|"
                    r"dashscope|volcengine|volces|ark|bailian|siliconflow|modelscope|aliyun|zhipuai|bigmodel|"
                    r"libtv|liblib\.tv|qianfan|baidu|klingai|kuaishou|wan-ai|runwayml|fal-ai|"
                    r"deepseek-ai|zai-org|thudm|bytedance-seed|minimaxai|stepfun-ai|xiaomimimo|"
                    r"月之暗面|阿里巴巴|深度求索|百度|字节跳动|腾讯|科大讯飞|阶跃星辰|百川智能|"
                    r"z-ai|x-ai|xai|meta|meta-ai|meta-models|meta-llama|cursor|mistralai|bytedance|tencent|baidu|minimax|xiaomi|ollama|stepfun)/", re.I)
LABEL = re.compile(r"[a-zA-Z0-9\u3400-\u9fff][a-zA-Z0-9\u3400-\u9fff_+.:/()（）【】·\[\] -]{0,119}")
SENSITIVE_LABEL = re.compile(
    r"sk-|AIza|gh[pousr]_|github_pat_|://|\.\./|bearer |(?:^|[/ :])(?:AKID|LTAI|AKIA|ASIA|eyJ|xox[baprs]-)[A-Za-z0-9_-]{12,}",
    re.I,
)


def label(value, fallback):
    if isinstance(value, str):
        value = value.strip()
        if LABEL.fullmatch(value) and not SENSITIVE_LABEL.search(value):
            return value
    return fallback


PRODUCT_MODES = {
    "auto":"Auto", "自动":"Auto", "自动模式":"Auto", "default":"Default", "quest":"Quest",
    "ultimate":"Ultimate", "performance":"Performance", "efficient":"Efficient", "balanced":"Balanced",
    "lite":"Lite", "premium":"Premium", "expert":"Expert", "basic":"Basic", "fast":"Fast",
    "standard":"Standard", "qoder-auto":"Auto", "qoder_auto":"Auto",
    "qoder-ultimate":"Ultimate", "qoder_ultimate":"Ultimate", "fast-model":"Fast",
    "codebuddy":"CodeBuddy", "workbuddy":"WorkBuddy",
    "cursor-auto":"Auto",
}
NO_MODEL = ("unknown","none","unspecified","null","未指定",UNKNOWN_MODEL)
CONCRETE = {"实际型号","目录映射"}
QODER_HINTS = {
    "gm51model":("智谱","GLM-5.1"),
    "gmodel":("智谱","GLM"), "gmodel_latest":("智谱","GLM"),
    "qmodel":("阿里巴巴","Qwen"), "qmodel_latest":("阿里巴巴","Qwen"),
    "qmodel_preview":("阿里巴巴","Qwen 预览版"), "q35model_preview":("阿里巴巴","Qwen3.5 预览版"),
}


def identity(raw, vendor, client, aliases, mapped, origin):
    """Resolve a single usage label without attributing a product mode to a vendor."""
    if raw.lower() in NO_MODEL:
        return UNKNOWN_MODEL, vendor or UNKNOWN_VENDOR, "缺失", "无可用型号"
    name,source=mapped
    if raw in aliases:
        item=aliases[raw]
        name,vendor,source=item["model"],item["vendor"],"自定义映射"
    if source=="内置别名":
        # Keep the literal keys in local evidence. A family name is not a verified model ID.
        return raw,vendor or UNKNOWN_VENDOR,"未解析别名"," · ".join(filter(None,(source,origin)))
    if not name or name.lower() in NO_MODEL:
        name,source=raw,""
    canonical=PREFIX.sub("",PREFIX.sub("",name)) or name
    detail=" · ".join(filter(None,(source,origin))) or "日志字段"
    mode=PRODUCT_MODES.get(canonical.lower())
    if mode or (origin=="子会话档位" and not source and not any(
            re.match(rx,canonical,re.I) for rx in VENDORS.values())) or re.match(r"^(?:auto\b|自动模式|智能路由)",canonical,re.I):
        return client+" / "+(mode or canonical), UNKNOWN_VENDOR, "产品模式", detail
    maker=vendor
    if not maker:
        for candidate in (canonical,name):
            maker=next((k for k,rx in VENDORS.items() if re.match(rx,candidate,re.I)),None)
            if maker:
                break
    opaque=re.fullmatch(r"mode-[\w-]+|[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}|\d+|[a-z][a-z0-9]{0,7}model(?:[_-].*)?",canonical,re.I)
    if opaque or (not source and not maker):
        return canonical, vendor or UNKNOWN_VENDOR, "未解析别名",detail
    return canonical,maker or UNKNOWN_VENDOR,"目录映射" if source else "实际型号",detail


def evidence_priority(row):
    if row[4]=="缺失":
        return 0
    if "会话偏好推定" in row[5]:
        return 1
    if row[4] in CONCRETE:
        return 4
    return 2 if row[4]=="产品模式" else 3


def zone(name):
    if name == "local":
        return None
    if name in ("Asia/Shanghai", "Asia/Chongqing"):
        return timezone(timedelta(hours=8))
    if name == "UTC":
        return timezone.utc
    match = re.fullmatch(r"([+-])(\d\d):(\d\d)", name)
    if match:
        hours, minutes = map(int, match.groups()[1:])
        if hours >= 24 or minutes >= 60:
            raise ValueError
        return timezone(timedelta(hours=hours, minutes=minutes) * (1 if match[1] == "+" else -1))
    return ZoneInfo(name)


def localtime(ts, tz):
    if isinstance(ts, (int, float)) or (isinstance(ts, str) and re.fullmatch(r"\d{9,19}(?:\.\d+)?", ts)):
        epoch = float(ts)
        while abs(epoch) >= 1e11:
            if abs(epoch) >= 1e21:
                raise ValueError
            epoch /= 1000
        return datetime.fromtimestamp(epoch, timezone.utc).astimezone(tz)
    value = ts.strip().replace("Z", "+00:00")
    try:
        # Python 3.9/3.10 require three or six fractional digits.
        value = re.sub(r"(?<=:)([0-9]{2})[.]([0-9]+)", lambda m: m[1]+"."+(m[2]+"000000")[:6], value)
        dt = datetime.fromisoformat(value)
    except ValueError:
        for fmt in ("%Y/%m/%d %H:%M:%S", "%Y/%m/%d", "%m/%d/%Y %H:%M:%S", "%m/%d/%Y"):
            try:
                dt = datetime.strptime(value, fmt)
                break
            except ValueError:
                continue
        else:
            raise ValueError
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz)
    return dt.astimezone(tz)


def reconcile_sources(stream,tz,year,diag):
    # Resolve overlap within one client, session and calendar month.
    pending=[]
    groups=defaultdict(set)
    flash_days=set()
    flash_sessions=set()
    dumate={}
    layers={"cursor_json":3,"cursor_csv":2,"cursor_db":1,
            "grok_host":3,"grok_turn":2,"grok_delta":2,"grok_unified":1}
    preferred={}
    candidates=[]
    for event in stream:
        if event.client==DUMATE and event.revision is not None and event.uid:
            # A reinstall may have copied a stale counter, including a larger one.
            previous=dumate.get(event.uid)
            if previous:
                diag["duplicates"]+=1
                if (previous.revision,previous.tokens or 0)>=(event.revision,event.tokens or 0):
                    continue
            dumate[event.uid]=event
            continue
        if not event.origin:
            yield event
            continue
        try:
            local=localtime(event.timestamp,tz)
            if local.year!=year:
                diag["outside_year"]+=1
                continue
        except (TypeError,OverflowError,ValueError,AttributeError,OSError):
            diag["invalid_time"]+=1
            continue
        if event.origin in layers:
            # Cursor local and dashboard IDs differ. Grok has one usage stream per
            # session. Limit precedence to a local calendar day, not the whole year.
            scope=(event.client,event.session,local.date())
            quality=layers[event.origin]
            if event.tokens is not None:
                preferred[scope]=max(preferred.get(scope,0),quality)
            candidates.append((scope,quality,event))
            continue
        family=event.client if event.client in ("QoderWork","QwenWorkCN","Antigravity","TRAE CLI") else "Qoder"
        if not isinstance(event.session,str):
            event.session=None
        scope=(family,local.month,event.session if isinstance(event.session,str) and event.session else len(pending))
        groups[scope].add(event.origin)
        if event.tokens:
            groups[scope].add(event.origin+"_metered")
        if event.origin=="flash":
            flash_days.add(local.date())
            if event.session:
                flash_sessions.add(event.session)
        pending.append((scope,event,local.date()))
    yield from dumate.values()
    for scope,quality,event in candidates:
        if preferred.get(scope,0)>quality:
            diag["cursor_overlap" if event.client=="Cursor" else "grok_overlap"]+=1
        else:
            yield event
    order={"primary":0,"flash":0,"backup":1,"segments":2,"db":4}
    pending.sort(key=lambda item:order.get(item[1].origin,3))
    for scope,event,day in pending:
        origins=groups[scope]
        omit=("segments" in origins and event.origin!="segments")
        if event.origin=="agy_log" and "agy_db" in origins:
            omit=True
            diag["agy_overlapping_logs"]+=1
        if event.origin=="trae_trace" and "trae_native" in origins:
            omit=True
        if event.client=="QwenWorkCN" and event.origin!="flash":
            omit=day in flash_days or event.session in flash_sessions
        if scope[0]=="Qoder" and "segments" not in origins:
            if event.origin=="db" and "project" in origins:
                omit="project_metered" in origins or not event.tokens
            if event.origin=="project" and "db_metered" in origins and "project_metered" not in origins:
                omit=True
        if omit:
            diag["merged/"+event.client]+=1
        else:
            yield event


def collect(stream, tz, year, aliases, diag):
    keyed = {}
    unkeyed = []
    stream=reconcile_sources(stream,tz,year,diag)
    identities = {}
    links = {}
    per_turn = defaultdict(set)
    rollups = {}
    authoritative=set()
    cache_days={}
    detailed_days=set()
    for event in stream:
        try:
            dt = localtime(event.timestamp, tz)
        except (TypeError, OverflowError, ValueError, AttributeError, OSError):
            diag["invalid_time"] += 1
            continue
        if dt.year != year:
            diag["outside_year"] += 1
            continue
        client = label(canonical_client(event.client), "其他客户端")
        raw = label(str(event.model) if type(event.model) is int else event.model, UNKNOWN_MODEL)
        supplied = label(event.vendor,None)
        catalog = getattr(diag,"catalog",None)
        mapped = catalog.lookup(client,raw,dt) if catalog else (None,"")
        key = (raw,supplied,client,mapped,event.model_source)
        if key not in identities:
            identities[key] = identity(raw,supplied,client,aliases,mapped,event.model_source)
        model, vendor, kind, source = identities[key]
        row = (dt.isoformat(timespec="seconds"), client, vendor, model, kind, source, event.tokens)
        if client in ("Claude Code","Claude VS Code","Claude Desktop","Claude Code 日汇总"):
            day_key=(row[0][:10],model.casefold())
            if client=="Claude Code 日汇总":
                if day_key not in cache_days or cache_days[day_key][-1]<event.tokens:
                    cache_days[day_key]=row
                else:
                    diag["duplicates"]+=1
                continue
            detailed_days.add(day_key)
        # A normalized CSV can repeat a native message. Limit aliases to its own product.
        if event.uid and not event.origin and not event.links and client in (
                "Qoder CLI","Qoder Desktop","Qoder IDE","QoderWork","QwenWorkCN"):
            scope = client if client in ("QoderWork","QwenWorkCN") else "Qoder"
            kinds = ("msg",) if client == "Qoder IDE" else ("msg","req")
            event.links = tuple((scope,kind,str(event.uid)) for kind in kinds)
        if event.links or event.turn:
            matching = [links[key] for key in event.links if key in links]
            uid = matching[0] if matching else ("shared", len(keyed))
            if event.turn and event.summary:
                uid = rollups.setdefault(event.turn,uid)
            elif event.turn:
                per_turn[event.turn].add(uid)
            for alias in event.links:
                links[alias]=uid
        elif event.uid:
            uid = ("Claude Code" if client in ("Claude Desktop","Claude VS Code") else client, str(event.uid))
        else:
            uid = None
        if uid is not None:
            old = keyed.get(uid)
            if old is not None:
                diag["duplicates"] += 1
                if old[1]!=client:
                    diag["merged/"+(client if (old[-1] or 0)>=(event.tokens or 0) else old[1])]+=1
                if client=="Claude VS Code" or old[1]=="Claude VS Code":
                    client="Claude VS Code"
                    old=(old[0],client,*old[2:])
                    keyed[uid]=old
                # Token precedence is independent of model evidence. A duplicate may
                # supply a missing name, without adding its counters a second time.
                strongest = row if evidence_priority(row)>evidence_priority(old) else old
                prefer_native = event.origin in ("primary","backup","flash") and event.tokens
                retain_amount = (uid in authoritative or
                    (not prefer_native and old[-1] is not None and (event.tokens is None or event.tokens<=old[-1])))
                winner = old if retain_amount else row
                row = (old[0],client if client=="Claude VS Code" else winner[1],*strongest[2:6],winner[-1])
                if retain_amount:
                    keyed[uid]=row
                    continue
            keyed[uid] = row
            if event.origin in ("primary","backup","flash") and event.tokens:
                authoritative.add(uid)
        else:
            unkeyed.append(row)
    for turn, uid in rollups.items():
        details=per_turn[turn]-{uid}
        if details and uid in keyed:
            if any(keyed[key][-1] for key in details if key in keyed):
                diag["merged/"+keyed.pop(uid)[1]]+=1
            else:
                for key in details:
                    if key in keyed:
                        diag["merged/"+keyed.pop(key)[1]]+=1
    for key,row in cache_days.items():
        if key in detailed_days:
            diag["merged/Claude Code 日汇总"]+=1
        else:
            unkeyed.append(row)
            diag["daily_fallback"]+=1
    unkeyed.extend(keyed.values())
    unkeyed.sort(key=lambda x: x[0])
    # Equal second/model/amount across clients is a clue, not proof of duplication.
    for _, same_second in groupby(unkeyed, key=lambda item: item[0]):
        positions = {}
        for _, client, vendor, model, _, _, tokens in same_second:
            if not tokens or model == UNKNOWN_MODEL:
                continue
            existing = positions.setdefault((vendor, model, tokens), client)
            if existing != client:
                diag["possible_overlap"] += 1
    return unkeyed


class Bucket:
    def __init__(self):
        self.records = self.metered = self.tokens = self.unknown_model = 0
        self.days = set()
        self.first_metered = None

    def add(self, date, tokens, model):
        self.days.add(date)
        self.records += 1
        if model == UNKNOWN_MODEL:
            self.unknown_model += 1
        if tokens is not None:
            self.first_metered = min(date,self.first_metered or date)
            self.metered += 1
            self.tokens += tokens

    def summary(self):
        return dict(tokens=self.tokens if self.metered else None, records=self.records, metered=self.metered,
                    unknown_model=self.unknown_model, days=len(self.days),
                    first_metered=self.first_metered, first=min(self.days, default=None), last=max(self.days, default=None))


def ranking(buckets, field, metric):
    result = [{field: k, **b.summary()} for k, b in buckets.items()]
    return sorted(result, key=lambda r: (-(r[metric] or 0), -r["records"], r[field]))


def summarize(data, year, tz, demo, diag, files):
    all_data = Bucket()
    slices = [Bucket() for _ in range(24)]
    scores = [defaultdict(Bucket) for _ in range(24)]
    models, vendors, clients, series = (defaultdict(Bucket) for _ in range(4))
    evidence = defaultdict(Bucket)
    annual_evidence = defaultdict(Bucket)
    model_kinds = defaultdict(set)
    model_sources = defaultdict(set)
    for stamp, client, vendor, model, kind, source, tokens in data:
        model_kinds[model].add(kind)
        model_sources[model].add(source)
        date = stamp[:10]
        i = (int(date[5:7]) - 1) * 2 + int(int(date[8:10]) > 15)
        for b in (all_data, slices[i], models[model], vendors[vendor], clients[client], scores[i][model],
                  evidence[kind], annual_evidence[(client,vendor,model,kind,source)],
                  series[(i+1, client, vendor, model,kind,source)]):
            b.add(date, tokens, model)
    metric = "tokens" if all_data.tokens else "records"
    periods, switches, seen = [], [], set()
    last = None
    for i, bucket in enumerate(slices):
        order = ranking(scores[i], "model", metric)
        leader = None
        if order and order[0][metric] and (len(order) == 1 or order[0][metric] != order[1][metric]):
            if model_kinds[order[0]["model"]] & CONCRETE:
                leader = order[0]["model"]
        if last and leader and last != leader:
            switches.append(dict(period=i+1, previous=last, current=leader))
        last = leader
        periods.append(dict(period=i+1, label=f"{i//2+1}月{'下' if i%2 else '上'}", **bucket.summary(),
                            leader=leader, new_models=sorted(k for k in set(scores[i])-seen if model_kinds[k] & CONCRETE)))
        seen.update(scores[i])
    ranked_models=ranking(models,"model",metric)
    for item in ranked_models:
        item["kinds"]=sorted(model_kinds[item["model"]])
        item["sources"]=sorted(model_sources[item["model"]])
    return dict(schema=2, year=year, timezone=tz, demo=demo, totals=all_data.summary(),
                models=ranked_models, model_kinds=ranking(evidence,"model_kind",metric), vendors=ranking(vendors, "vendor", metric),
                clients=ranking(clients, "client", metric), metric=metric, periods=periods, switches=switches,
                diagnostics=dict(diag), files=dict(files),
                model_evidence=[dict(client=c,vendor=v,model=m,model_kind=k,model_source=s,**b.summary())
                                for (c,v,m,k,s), b in sorted(annual_evidence.items())],
                series=[dict(period=i, client=c, vendor=v, model=m, model_kind=k, model_source=s, **b.summary())
                        for (i,c,v,m,k,s), b in sorted(series.items())])


IMPORT_ONLY = ("ChatGPT","Cursor","Grok","Meta AI","豆包办公","Orca","Claude.ai","DeepSeek 网页","Gemini 网页",
               "Cherry Studio","Trae","通义千问",*OFFICE_EXPORTS,*CREATIVE_CLIENTS)


def coverage(files,clients,diag):
    stats={r["client"]:r for r in clients}
    report={}
    for name in sorted(set(files)|set(stats)|set(IMPORT_ONLY)|{"Claude VS Code"}):
        if name=="导入" and name not in stats and stats and not (
                diag.get("permission/导入") or diag.get("failed/导入") or diag.get("no_events/导入")):
            continue
        row=stats.get(name,{})
        denied=diag.get("permission/"+name,0)
        merged=diag.get("merged/"+name,0)
        count=files.get(name,0)
        if row.get("metered"):
            status="已计入"
        elif row.get("records"):
            status="仅有记录"
        elif denied:
            status="缺权限"
        elif merged:
            status="已合并"
        elif name=="Orca" and getattr(diag,"references",{}):
            status="入口关联"
        elif name=="Antigravity" and (diag.get("agy_legacy_files") or diag.get("metadata_databases")) and not diag.get("agy_valid_rows"):
            status="仅有索引"
        elif count:
            status="待核验"
        elif name in IMPORT_ONLY:
            status="需导入"
        else:
            status="未发现"
        report[name]=dict(status=status,files=count,records=row.get("records",0),
                          metered=row.get("metered",0),tokens=row.get("tokens"),
                          denied=denied,merged=merged,failed=diag.get("failed/"+name,0))
    return report


def monthly_coverage(data, sources):
    buckets=defaultdict(Bucket)
    for stamp,client,vendor,model,kind,source,tokens in data:
        buckets[client,int(stamp[5:7])].add(stamp[:10],tokens,model)
    result={}
    for name,source in sources.items():
        months=result[name]=[]
        for month in range(1,13):
            b=buckets[name,month]
            if b.metered:
                status="已计入"
            elif b.records:
                status="仅有记录"
            elif source["denied"]:
                status="缺权限"
            elif source["status"] in ("需导入","入口关联","仅有索引","待核验","已合并"):
                status=source["status"]
            else:
                status="没有发现"
            months.append(dict(month=month,status=status,**b.summary()))
    return result


# Canonical names for the shareable report. Detailed local evidence is not rewritten.
OTHER = "其他"
MAKER_NAMES = {key.casefold():key for key in VENDORS}
MAKER_NAMES.update({
    "智谱ai":"智谱", "智谱清言":"智谱", "智谱华章":"智谱", "zhipu":"智谱",
    "zhipuai":"智谱", "zai":"智谱", "智谱zhipuai":"智谱",
    "moonshot":"月之暗面", "moonshotai":"月之暗面", "月之暗面moonshotai":"月之暗面",
    "阿里":"阿里巴巴","alibaba":"阿里巴巴","阿里云":"阿里巴巴","aliyun":"阿里巴巴",
    "谷歌":"Google", "googledeepmind":"Google", "深度求索":"DeepSeek",
    "bytedance":"字节跳动","tencent":"腾讯","baidu":"百度","xiaomi":"小米",
    "stepfun":"阶跃星辰", "mistral":"Mistral AI", "mistralai":"Mistral AI",
    "xai":"xAI", "aws":"Amazon", "科大讯飞":"科大讯飞",
    "kuaishou":"快手","klingai":"快手","shengshu":"生数科技","pixverse":"爱诗科技",
})
PRODUCT_ONLY = {s.casefold() for s in (
    "其他","ChatGPT","ChatGPT Plus","Codex","OpenAI","Anthropic","Google","Google Gemini",
    "深度求索","讯飞星火","百川","星火","月之暗面","阶跃星辰","小米MiMo","通义灵码",
    "Kimi","Kimi Code","Kimi CLI","Claude","Claude Code","Claude Desktop","Gemini","GLM",
    "Qwen","Qwen Code","通义千问","千问","千问办公","QwenWorkCN","Qoder","QoderWork","Qoder IDE",
    "DeepSeek","DeepSeek Harness","豆包","Doubao","智谱","Grok","OpenRouter","Ollama","Cursor","Copilot","CodeBuddy",
    "WorkBuddy","Moonshot","模型路由","路由","自定义配置","自动选模","仅有产品名称","产品档位",
    "仅有代号","缺少型号","未标明","未识别","Auto","Default","Quest","Ultimate",
    "百度搭子","DuMate","百度文心","文心AI","文心 AI","文心一言","文小言","LibTV","LibLib.tv",
    "Grok Build","Meta AI","Hermes","Hermes Agent","OpenClaw",
)}
ANNOTATION = re.compile(
    r"\s*(?:[（(\[【]\s*[^()（）\[\]【】]*(?:推定|目录映射|自动识别|日志字段|模型识别|请求配置|"
    r"历史目录|会话偏好|实际型号|自定义映射)[^()（）\[\]【】]*[）)\]】]|"
    r"(?:[·|/]\s*|\s+)(?:历史目录推定|会话偏好推定|推定|目录映射|请求配置|实际型号))\s*$", re.I)


def display_label(raw):
    name=raw.strip()
    while True:
        clean=ANNOTATION.sub("",name).strip()
        if clean==name:
            break
        name=clean
    repeated=re.fullmatch(r"(.+?)\s*/\s*\1",name,re.I)
    if repeated:
        name=repeated[1].strip()
    return name


def report_names(vendor, model, kind):
    """Classify for display only. Avoid guessing a provider from an app or gateway."""
    name=creator_model(display_label(model))
    if kind not in CONCRETE or not name or name.casefold() in PRODUCT_ONLY:
        return OTHER,OTHER
    name=re.sub(r"^(?:zhipu(?:ai)?|z[.-]?ai|moonshot(?:ai)?|智谱|月之暗面)\s*[/·:]\s*", "",name,flags=re.I)
    if not name or name.casefold() in PRODUCT_ONLY or "推定" in name:
        return OTHER,OTHER
    # Fold typography and case without collapsing distinct versions or editions.
    if re.match(r"^(?:meta[-_ ]+)?muse[-_ ]*spark(?:$|[-_ .\d])",name,re.I):
        tail=re.sub(r"^(?:meta[-_ ]+)?muse[-_ ]*spark","",name,flags=re.I)
        pieces=[s.upper() if re.fullmatch(r"[a-z]?\d+[a-z]",s,re.I) else s.title()
                for s in re.split(r"[-_ ]+",tail) if s]
        name=" ".join(["Muse Spark",*pieces])
    elif re.match(r"^(?:cursor[-_ ]+)?composer[-_ ]*\d",name,re.I):
        name="Composer "+re.sub(r"^(?:cursor[-_ ]+)?composer[-_ ]*","",name,flags=re.I)
    elif re.match(r"^grok[-_ ]\d",name,re.I):
        name=re.sub(r"^grok[-_ ]","Grok-",name,flags=re.I)
    elif re.fullmatch(r"kimi[\s_-]*k[\s_-]*3",name,re.I):
        name="Kimi-K3"
    elif re.fullmatch(r"kimi[\s_-]*k[\s_-]*3\.1[\s_-]*pro",name,re.I):
        name="Kimi-K3.1-Pro"
    elif re.fullmatch(r"glm[\s_-]*5\.1",name,re.I):
        name="GLM-5.1"
    elif re.fullmatch(r"glm[\s_-]*5",name,re.I):
        name="GLM-5"
    elif re.fullmatch(r"claude[\s_-]sonnet[\s_-]4[.-]5",name,re.I):
        name="Claude Sonnet 4.5"
    elif re.match(r"^deepseek[-_ ][vr]\d",name,re.I):
        name=re.sub(r"^deepseek[-_ ]([vr])",lambda m:"DeepSeek-"+m[1].upper(),name,flags=re.I)
        name=re.sub(r"[-_ ](pro|flash)$",lambda m:"-"+m[1].title(),name,flags=re.I)
    maker_key=re.sub(r"[\s./_()（）-]+","",display_label(vendor).casefold())
    maker=MAKER_NAMES.get(maker_key)
    family=next((v for v,rx in VENDORS.items() if re.match(rx,name,re.I)),None)
    if family in ("智谱","月之暗面") or not maker:
        maker=family
    if not maker and (kind=="实际型号" or re.search(r"(?:自定义|路由|自动选模|产品档位)",name)):
        return OTHER,OTHER
    if re.fullmatch(r"(?:mode[-_].+|custom(?:[-_ ].*)?|route(?:r)?(?:[-_ ].*)?|auto(?:[-_ ].*)?)",name,re.I):
        return OTHER,OTHER
    return maker or OTHER,name


def token_distribution(rows, group):
    """Ten named positive totals. One final slice includes all unranked and other usage."""
    top=[]
    rest=0
    for row in sorted(rows,key=lambda r: (-(r["tokens"] or 0),r[group])):
        tokens=row["tokens"]
        if not tokens:
            continue
        if row[group]==OTHER or len(top)==10:
            rest+=tokens
        else:
            top.append(dict(name=row[group],tokens=tokens))
    if rest:
        top.append(dict(name=OTHER,tokens=rest))
    return top


PARTNER_AGGREGATES = frozenset(value.casefold() for value in (
    OTHER, "其他客户端", "其他模型", "其他厂商", UNKNOWN_MODEL, UNKNOWN_VENDOR,
    "未知", "未指定", "汇总", "合计", "总计", "API 汇总", "unknown", "other", "others", "total",
))


def best_partner(view,metric="tokens"):
    """Return a positive observed combination, keeping the annual model leader fixed."""
    def concrete(value):
        return bool(value) and value.strip().casefold() not in PARTNER_AGGREGATES

    def leader(group):
        # Use the same annual order (including tie breaks) as the displayed ranking.
        return next((r[group] for r in view[group+"s"]
                     if (r[metric] or 0)>0 and concrete(r[group])),None)

    model=leader("model")
    if not model:
        return None
    # The series is grouped by all three dimensions together. A positive bucket
    # guarantees at least one positive usage record for this exact combination.
    pairs=defaultdict(int)
    for row in view["series"]:
        if row["model"]!=model or (row[metric] or 0)<=0:
            continue
        pair=row["vendor"],row["client"]
        if all(concrete(v) for v in pair):
            pairs[pair]+=row[metric]
    if not pairs:
        return None
    top=leader("vendor"),leader("client")
    if top not in pairs:
        top=min(pairs,key=lambda pair:(-pairs[pair],pair))
    return {"vendor":top[0],"client":top[1],"model":model,metric:pairs[top]}


def display_summary(data,report):
    """Reaggregate events so days, ties, switches and half-month shares agree after merging."""
    cache={}
    def normalized():
        for dt,client,vendor,model,kind,source,tokens in data:
            hinted=source.startswith("内置别名") and model in QODER_HINTS
            key=vendor,model,kind,hinted
            if key not in cache:
                cache[key]=QODER_HINTS[model] if hinted else report_names(vendor,model,kind)
            maker,name=cache[key]
            yield dt,client,maker,name,"缺失" if name==OTHER else "实际型号","",tokens

    view=summarize(normalized(),report["year"],report["timezone"],report["demo"],{}, {})
    for field in ("model_evidence","model_kinds"):
        view.pop(field)
    for row in view["models"]:
        row.pop("kinds")
        row.pop("sources")
    for row in view["series"]:
        row.pop("model_source")
        row.pop("model_kind")
    view["distribution"]={g:token_distribution(view[g+"s"],g) for g in ("model","vendor","client")}
    view["best_partner"]=best_partner(view)
    return {k:view[k] for k in ("models","vendors","clients","series","periods","switches","metric",
                               "distribution","best_partner")}


def public_report(report):
    """Only include data needed for presentation. Never embed local mapping evidence."""
    view={k:report[k] for k in ("year","timezone","demo","totals","files","orca","coverage","monthly")}
    view.update(report["display"])
    view["diagnostics"]={k:v for k,v in report["diagnostics"].items()
                         if "/" not in k and "catalog" not in k}
    return view
