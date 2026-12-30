"""Offline, metadata-only AI usage recap. Run with --help."""
import argparse
import csv
import json
import hashlib
from html import escape
import random
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfoNotFoundError

from adapters import Event, events
from brand_assets import BRAND_LICENSE
from brands import report_brands
from domestic import OFFICE_EXPORTS, CN_NATIVE
from generation import canonical_client, CREATIVE_CLIENTS
from catalogs import ModelCatalog
from sharing import export_share, AUTHOR_HANDLE, GITHUB_PROFILE, SKILL_NAME, year_title, set_nickname
from share import export, record_partner
from replay import load_replay
from metrics import display_summary, public_report, monthly_coverage, coverage, collect, label, localtime, summarize, zone
from sources import inspect_formats, Diagnostics, read_error, IMPORT, DSH, app_hints, discover, needs_export, gravity_inventory


def sample(year,extended=False):
    """Fictional usage patterns for a self-contained demo. No local discovery."""
    rng = random.Random(37)
    lines = [
        ("Claude Code", "claude-sonnet-4", [57,65,71,62,69,47,42,36,29,24,19,14,11,15,12,9,7,5,5,4,6,3,2,2]),
        ("Codex", "gpt-5.4", [0,0,0,6,16,32,51,66,84,78,57,47,35,28,23,26,20,17,16,12,8,5,3,3]),
        ("OpenCode", "qwen3-coder", [0,0,0,0,0,0,6,11,17,29,39,52,64,78,68,56,43,41,35,27,20,19,25,22]),
        ("Kimi Code", "kimi-k2.5", [0,0,0,0,0,0,0,0,0,0,4,8,15,21,39,61,82,74,63,56,49,46,36,31]),
        ("Gemini CLI", "gemini-2.5-pro", [10,14,17,12,14,9,15,13,14,22,17,13,21,17,15,19,17,22,24,18,20,14,11,12]),
        ("Pi", "deepseek-v3", [18,20,13,18,21,26,13,16,14,9,10,13,11,16,8,6,11,12,8,12,9,7,11,6]),
        (("Codex", "gpt-6.1-sol", [0]*16 + [12,28,55,98,125,138,136,153]) if extended else
         ("Codex", "gpt-5.5", [0]*16 + [8,17,37,66,83,93,85,97])),
    ]
    for client, model, counts in lines:
        for i, count in enumerate(counts):
            for _ in range(count):
                day = rng.randint(16, 28) if i % 2 else rng.randint(1, 15)
                ts = f"{year}-{i//2+1:02d}-{day:02d}T{rng.randrange(24):02d}:{rng.randrange(60):02d}:00"
                yield Event(ts, client, model, rng.randint(4000, 14000))
    for month in range(1, 13):
        for day in (6, 11, 17, 24):
            yield Event(f"{year}-{month:02d}-{day:02d}", "ChatGPT", "gpt-5.4", None)
    if not extended:
        return
    # Fictional activity with both versions in the same half-months.
    for client,model,counts in (
        ("Hermes","xai/grok-4.5",[4,6,7,6,8,9,11,10,12,11,10,8,9,7,6,5,6,4,5,3,3,2,2,1]),
        ("Grok Build","grok-4.7",[0]*8+[1,2,3,5,4,5,7,8,7,9,11,10,12,13,11,14])):
        for i,count in enumerate(counts):
            for k in range(count):
                day=1+15*(i%2)+k
                yield Event(f"{year}-{i//2+1:02d}-{day:02d}",client,model,1400+60*(k%5))
    for month in range(1,13):
        yield Event(f"{year}-{month:02d}-23","Cursor","cursor/composer-1.5",14500)
        yield Event(f"{year}-{month:02d}-16","Grok","grok-4.5",None)
        if month>=5:
            yield Event(f"{year}-{month:02d}-04","OpenClaw","meta/muse-spark",13000)
            yield Event(f"{year}-{month:02d}-21","Meta AI","Muse Spark",None)
    for month in range(1,13):
        yield Event(f"{year}-{month:02d}-11","百度搭子","ernie-5.0",11000)
        yield Event(f"{year}-{month:02d}-18","百度文心","ERNIE-4.5",None)
    for model,counts in (
        ("Seedance 2.0",[1,2,2,3,2,3,5,4,6,7,10,8,7,6,5,4,3,2,3,1,2,1,1,1]),
        ("HappyWan Prime",[0]*10+[1,1,3,4,7,6,8,9,7,10,9,12,10,11])):
        for period,count in enumerate(counts):
            for k in range(count):
                yield Event(f"{year}-{period//2+1:02d}-{1+k+15*(period%2):02d}","LibTV",model,None)
    yield Event(f"{year}-06-26","火山方舟","doubao-seedance-2-0",96000)
    for month in range(1,13):
        yield Event(f"{year}-{month:02d}-15",DSH,"deepseek-v4-flash" if month<7 else "deepseek-v4-pro",32000)
    for month in range(9,13):
        for day in (5,14,19,28):
            yield Event(f"{year}-{month:02d}-{day:02d}", "Qoder IDE", "kmodel_latest", 8200,
                        model_source="请求配置")
    yield Event(f"{year}-05-03","Qoder IDE","auto",5200)
    yield Event(f"{year}-04-05","QoderWork","Quest",None,model_source="子会话档位")
    yield Event(f"{year}-10-09","OpenCode","mode-demo-01",7200)
    yield Event(f"{year}-11-10","QwenWorkCN","mode-demo-02",6200)
    yield Event(f"{year}-12-03","Qoder CLI",None,1700)
    for month in range(2,10):
        yield Event(f"{year}-{month:02d}-07","Qoder IDE","GLM-5.1",7000*month,vendor="智谱")
        yield Event(f"{year}-{month:02d}-19","OpenCode","glm-5.1",8200*month,vendor="Z.AI")
    yield Event(f"{year}-09-17","Kimi Code","kimi-k3",5600)
    for i,(client,model) in enumerate([
            ("Antigravity","gemini-3-pro"),("TRAE CLI","doubao-1.5-pro"),("通义灵码","qwen3-coder"),
            ("悟空 Wukong",None),("QwenPaw","qwen3.7"),("WorkBuddy","hunyuan-2"),("CodeBuddy","deepseek-v3"),
            ("ZCode","glm-5.2"),("iFlow CLI","kimi-k3"),("Cherry Studio","minimax-m2.5")]):
        for month in range(7,13):
            yield Event(f"{year}-{month:02d}-{i+1:02d}",client,model,(10-i)*7200)
    for client in ("豆包办公","飞书 Aily","钉钉 AI","WPS AI","腾讯元宝"):
        yield Event(f"{year}-10-20",client,None,None)


def cline_task_model(path):
    """Only fill a missing label if the whole Cline task names a single model."""
    meta=path.with_name("task_metadata.json")
    try:
        if path.name!="ui_messages.json" or meta.is_symlink() or not meta.is_file():
            return None
        items=json.loads(meta.read_text(encoding="utf-8-sig"))["model_usage"]
        if not isinstance(items,list) or not items:
            return None
        ids={entry["model_id"] for entry in items}
        if len(ids)!=1:
            return None
        name=label(ids.pop(),None)
        if not name or not re.fullmatch(r"(?:[a-zA-Z0-9._-]+/){0,2}[^/:]+",name):
            return None
        return label(name.rsplit("/",1)[-1],None)
    except (OSError,KeyError,TypeError,ValueError,RecursionError):
        return None


def imports(files, diag):
    sizes = Counter()
    candidates = {}
    for path, client in files.items():
        try:
            key = (path.suffix, path.stat().st_size)
            sizes[key] += 1
            candidates[path] = key
        except OSError as exc:
            read_error(diag,client,exc)
    seen = {}
    for path, key in candidates.items():
        client = files[path]
        if client=="Codex":
            match=re.search(r"([0-9a-fA-F-]{36})[.]jsonl",path.name)
            if match:
                diag.observe(client,match[1])
        if sizes[key]>1 and key[0] in (".json",".jsonl",".ndjson",".gz",".zst",".zstd",".csv") and key[1]:
            try:
                digest = hashlib.sha256()
                with path.open("rb") as f:
                    for part in iter(lambda: f.read(1024*1024), b""):
                        digest.update(part)
                if digest.digest() in seen and client in (IMPORT, seen[digest.digest()]):
                    diag["duplicate_files"] += 1
                    continue
                seen[digest.digest()] = client
            except OSError as exc:
                read_error(diag,client,exc)
                continue
        start = diag["unreadable"] + diag["malformed"]
        found = False
        cline=cline_task_model(path) if client=="Cline" else None
        for item in events(path, client, diag):
            found = True
            if cline and not item.model:
                item.model=cline
                item.model_source="Cline 任务型号"
            yield item
        index_only=client=="Antigravity" and path.suffix in (".db",".pb")
        if client!="Orca" and not index_only and not found and start == diag["unreadable"] + diag["malformed"]:
            diag["no_events"] += 1
            diag["no_events/"+client] += 1


def csv_write(path, fields, rows):
    with path.open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(fields)
        writer.writerows(rows)


def write_json(out,name,data):
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (out/name).open("x",encoding="utf8") as f:
        json.dump(data,f,ensure_ascii=False,indent=2)


def write_report(out, d, data, detail, share=True, image_style="mac"):
    fallback=record_partner(d["display"])
    if fallback:
        d["display"]["record_partner"]=fallback
    page = Path(__file__).with_name("report.html").read_text(encoding="utf8")
    page = (page.replace("__SKILL_NAME__",SKILL_NAME).replace("__AUTHOR_HANDLE__",AUTHOR_HANDLE)
            .replace("__GITHUB_PROFILE__",GITHUB_PROFILE).replace("__BRAND_LICENSE__",escape(BRAND_LICENSE)))
    view=public_report(d)
    view["brands"]=report_brands(view)
    payload = json.dumps(view, ensure_ascii=False, separators=(",", ":"))
    html = page.replace("__REPORT_DATA__", payload.replace("<", "\\u003c").replace(">", "\\u003e"))
    html=html.replace("__YEAR_TITLE__",escape(year_title(d.get("nickname"))),2)
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    if share and ((out/"share").exists() or (out/"share").is_symlink()):
        raise FileExistsError
    for name in ("report.html", "summary.json", "half-month.csv", "events.csv","monthly-coverage.csv",
                 "diagnostics.json","model-evidence.csv"):
        if (out / name).exists() or (out / name).is_symlink():
            raise FileExistsError
    if not d.get("replay"):
        write_local_tables(out,d,data,detail)
    for name, text in (("report.html", html), ("summary.json", json.dumps(d, ensure_ascii=False, indent=2))):
        with (out / name).open("x", encoding="utf8") as f:
            f.write(text)
    if share:
        if image_style=="classic":
            export_share(out,d)
        else:
            export(d,out)


def write_local_tables(out,d,data,detail):
    fields = ["period", "client", "vendor", "model", "tokens", "records", "metered", "first", "last", "model_kind", "model_source"]
    csv_write(out / "half-month.csv", fields, ([r[k] for k in fields] for r in d["series"]))
    fields = ["client","vendor","model","model_kind","model_source","tokens","records","metered","first","last"]
    csv_write(out / "model-evidence.csv", fields, ([r[k] for k in fields] for r in d["model_evidence"]))
    if "monthly" in d:
        write_months(out,d["monthly"])
        write_json(out,"diagnostics.json",{k:d[k] for k in ("year","timezone","coverage","orca","diagnostics","model_kinds")})
    if detail:
        csv_write(out / "events.csv", ["timestamp", "client", "vendor", "model", "model_kind", "model_source", "total_tokens"], data)


def write_months(out,monthly):
    fields=["month","status","tokens","records","metered","first","first_metered","last"]
    csv_write(out/"monthly-coverage.csv",["client",*fields],
              ([client]+[r[k] for k in fields] for client,months in monthly.items() for r in months))


def main(argv=None):
    parser = argparse.ArgumentParser(description="AI 年度使用报告 · 全程离线，Python 3.9+")
    parser.add_argument("--year", type=int, help="公历年份，默认当前年")
    parser.add_argument("--nickname","--name",help="年报、分享图和汇总中的公开昵称，最多 8 个汉字或 14 个英文字母，超长加 ...，传空字符串可移除")
    parser.add_argument("--tz", default="local", help="local（默认）、+08:00、UTC 或 IANA 时区")
    parser.add_argument("--out", type=Path, help="报告目录，默认 ai-review-年份")
    parser.add_argument("--diagnose",action="store_true",help="仅生成白名单字段类型统计 formats.json")
    parser.add_argument("--as-client",type=canonical_client,choices=["Qoder CLI","Qoder Desktop","Qoder IDE","QoderWork",
        "QwenWorkCN","WorkBuddy","CodeBuddy","豆包办公","ChatGPT","Kimi Code","Antigravity","OpenCode",
        "Cherry Studio","Trae","通义千问",DSH,"DeepSeek 网页","Cursor","Gemini 网页",
        "Grok","Grok Build","Meta AI","Hermes","OpenClaw",*CN_NATIVE,*OFFICE_EXPORTS,*CREATIVE_CLIENTS,"其他客户端"],
        help="为指定的通用导出文件标注入口")
    parser.add_argument("--discover", action="store_true", help="列出候选客户端和文件数量，不解析内容")
    parser.add_argument("--input", type=Path, action="append", default=[], help="导入文件或专用目录，可重复")
    parser.add_argument("--local", action="store_true", help="导入的同时也扫描本机；无导入时自动扫描")
    parser.add_argument("--home", type=Path, help="以给定备份目录代替用户主目录，忽略环境变量")
    parser.add_argument("--aliases", type=Path, help="模型名与厂商映射 JSON，见 references/sources.md")
    parser.add_argument("--events", action="store_true", help="额外写出本地使用时间明细，分享时请勿附上")
    parser.add_argument("--no-images","--no-share",dest="no_share",action="store_true",help="跳过分享图片")
    parser.add_argument("--image-style",choices=["mac","classic"],default="mac",help="默认采用 Mac 版海报，classic 保留旧版")
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--demo",action="store_true",help="使用 Mac 版模拟数据")
    mode.add_argument("--demo-extended",action="store_true",help="使用包含目录映射和产品模式的扩展模拟数据")
    mode.add_argument("--from-summary",type=Path,help="按已有年度汇总重画报告，不读取会话")
    args = parser.parse_args(argv)
    args.demo=args.demo or args.demo_extended
    if args.from_summary:
        if (args.input or args.home or args.local or args.discover or args.aliases or args.diagnose or
                args.as_client or args.events or args.year is not None or args.tz!="local"):
            parser.error("--from-summary 使用原汇总的年份和时区，不能同时指定其他来源、时间或逐条明细")
        try:
            d=load_replay(args.from_summary.expanduser())
        except (OSError,ValueError,KeyError,TypeError,OverflowError,IndexError,AttributeError,RecursionError):
            parser.error("无法读取有效年度汇总，请检查年份、24 期数据、记录数和 Token 合计")
        out=(args.out or Path(f"ai-review-{d['year']}-replay")).expanduser()
        return finish(parser,args,out,d,None)
    if args.as_client and not args.input:
        parser.error("--as-client 仅用于 --input 指定的文件")
    if args.demo and (args.diagnose or args.input or args.home or args.local or args.discover or args.aliases):
        parser.error("--demo 与真实来源选项互斥")
    try:
        tz = zone(args.tz)
    except (ValueError, ZoneInfoNotFoundError):
        parser.error("时区无效或本机缺少时区数据库，可用 +08:00")
    year = args.year if args.year is not None else datetime.now(tz).year
    if not 1900 <= year <= 9999:
        parser.error("年份应为四位数且不小于 1900")
    aliases = {}
    if args.aliases:
        try:
            aliases = json.loads(args.aliases.expanduser().read_text(encoding="utf-8-sig"))
            for k, v in aliases.items():
                if not all(label(n, None) for n in (k, v["model"], v["vendor"])):
                    raise ValueError
        except (ValueError, AttributeError, OSError, KeyError, TypeError):
            parser.error("映射表无效，参见 references/sources.md")
    out = (args.out or Path(f"ai-review-{year}" + ("-demo" if args.demo else ""))).expanduser()
    diag = Diagnostics()
    diag.forced=args.as_client
    if args.demo:
        diag.catalog=ModelCatalog()
        diag.catalog.history["kmodel_latest"]=(
            [localtime(f"{year}-{date}",tz).timestamp() for date in ("09-01","10-26")],
            ["Kimi-K3","Kimi-K3.1-Pro"])
        diag.catalog.orca["mode-demo-02"]="Qwen3-Coder-Plus"
        stream, found = sample(year,args.demo_extended), {}
    else:
        files, found = discover(args.home.expanduser() if args.home else None,
                                args.local or not args.input or args.home is not None,
                                [p.expanduser() for p in args.input], diag, args.diagnose)
        if args.diagnose:
            safe=dict(files=found,formats=inspect_formats(files,diag),diagnostics=dict(diag))
            try:
                write_json(out,"formats.json",safe)
            except OSError:
                parser.error("诊断文件写入失败，检查权限或更换输出目录")
            print("已生成 formats.json，仅包含固定字段类型、计数及诊断。")
            return 0
        if args.discover:
            inventory = dict(files=found, diagnostics=diag,antigravity=gravity_inventory(files))
            if args.local or not args.input or args.home:
                inventory["app_hints"] = app_hints(args.home.expanduser() if args.home else None)
                inventory["needs_export"] = needs_export(inventory["app_hints"],found)
            print(json.dumps(inventory, ensure_ascii=False, indent=2))
            return 0
        diag.catalog=ModelCatalog().load(files, args.home.expanduser() if args.home else None,
            args.local or not args.input or args.home is not None, tz, diag)
        stream = imports(files, diag)
    data = collect(stream, tz, year, aliases, diag)
    if diag["dsh_missing_zstd"]:
        print(f"DeepSeek Harness 有 {diag['dsh_missing_zstd']} 份压缩日志缺少 Zstandard 解码器，已跳过。"
              "可用本机支持 Zstandard 的 Python 或导入未压缩日志。", file=sys.stderr)
    if diag["generation_missing_time"]:
        print(f"有 {diag['generation_missing_time']} 条回复或生成记录缺少时间，已跳过。请在导入表中补充实际日期。",file=sys.stderr)
    if any(key.startswith("permission/") for key in diag):
        print("部分目录或日志缺权限（Operation not permitted）。请检查来源覆盖，或在获准环境中使用导出。",file=sys.stderr)
    if not data:
        check=dict(year=year,files=found,diagnostics=diag,orca=diag.orca(),coverage=coverage(found,[],diag))
        try:
            if (out/"monthly-coverage.csv").exists():
                raise FileExistsError
            write_json(out,"diagnostics.json",check)
            write_months(out,monthly_coverage([],check["coverage"]))
        except OSError:
            parser.error("诊断文件写入失败，检查权限或更换输出目录")
        print(json.dumps(check, ensure_ascii=False, indent=2))
        print("未找到该年可用记录。请检查时区、主目录、访问权限或导入文件。未生成报告。", file=sys.stderr)
        return 3
    d = summarize(data, year, args.tz, args.demo, diag, found)
    d["display"]=display_summary(data,d)
    d["orca"]=diag.orca()
    d["coverage"]=coverage(found,d["clients"],diag)
    if args.demo:
        d["coverage"]={k:v for k,v in d["coverage"].items() if v["records"]}
    d["monthly"]=monthly_coverage(data,d["coverage"])
    return finish(parser,args,out,d,data)


def finish(parser,args,out,d,data):
    set_nickname(d,args.nickname,parser)
    try:
        write_report(out, d, data, args.events, not args.no_share, args.image_style)
    except FileExistsError:
        parser.error("报告文件已存在，请用 --out 指定新目录，原报告未覆盖")
    except OSError as e:
        parser.error(f"报告写入失败（{type(e).__name__}），请检查模板和目标目录")
    result = dict(year=d["year"], demo=d["demo"], totals=d["totals"], diagnostics=d["diagnostics"],
                  report=str(out.resolve() / "report.html"))
    if d.get("coverage") and "Antigravity" in d["coverage"]:
        result["antigravity"]=d["coverage"]["Antigravity"]
    if d.get("coverage") and DSH in d["coverage"]:
        result["dsh"]=d["coverage"][DSH]
    if not args.no_share:
        folder=out.resolve()/"share"
        long_image,cards=("long.png","cards") if args.image_style=="classic" else ("annual.png","moments")
        result.update(share=str(folder),annual=str(folder/long_image),moments=str(folder/cards),
                      preview=str(folder/"preview.png"))
        if args.image_style=="mac":
            result["cover"]=str(folder/"cover.png")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
