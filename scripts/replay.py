"""Rebuild report presentation from an annual summary without rediscovering any data."""
from collections import Counter, defaultdict
from datetime import date
import json
import re

from metrics import OTHER, best_partner, label, report_names, token_distribution
from sharing import public_nickname


def _checked(value):
    if not value:
        raise ValueError("inconsistent summary")


def _count(value):
    _checked(type(value) is int and 0<=value<10**30)
    return value


def _date(value,year):
    if value is not None:
        d=date.fromisoformat(value)
        _checked(d.year==year and d.isoformat()==value)
    return value


def _stats(row,year):
    tokens=row["tokens"]
    n=_count(row["records"])
    m=_count(row["metered"])
    days=_count(row.get("days",0))
    if tokens is not None:
        _count(tokens)
    _checked(m<=n and days<=min(366,n) and (m==0)==(tokens is None))
    first=_date(row.get("first"),year)
    last=_date(row.get("last"),year)
    _checked((not n and first is None and last is None) or (n and first and last and first<=last))
    start=_date(row.get("first_metered",first if n==m else None),year)
    if start:
        _checked(m and first<=start<=last)
    return dict(tokens=tokens,records=n,metered=m,unknown_model=_count(row.get("unknown_model",0)),
                days=days,first_metered=start,first=first,last=last)


def _combine(rows):
    """Only disjoint totals are additive. Never sum overlapping active days."""
    rows=list(rows)
    merged={}
    for k in ("tokens","records","metered","unknown_model"):
        merged[k]=sum(r[k] or 0 for r in rows)
    if not merged["metered"]:
        merged["tokens"]=None
    merged["days"]=rows[0]["days"] if len(rows)==1 else None
    for k in ("first_metered","first","last"):
        merged[k]=(max if k=="last" else min)((r[k] for r in rows if r[k]),default=None)
    return merged


def _counts_match(rows,expected):
    _checked(all(sum(r[k] or 0 for r in rows)==(expected[k] or 0)
                 for k in ("records","metered","tokens")))


def _display_replay(raw,year,totals):
    src=raw.get("display") or raw
    periods=src["periods"]
    _checked(len(periods)==24)
    metric="tokens" if totals["tokens"] else "records"
    dims=("model","vendor","client")
    groups={k:defaultdict(list) for k in dims}
    by_period=[[] for _ in range(24)]
    series=[]
    # Older Mac summaries keep the three dimensions directly at the root.
    # Preserve a validated presentation row, not arbitrary fields from the file.
    for row in src["series"]:
        i=_count(row["period"])
        _checked(1<=i<=24)
        client=label(row["client"],"其他客户端")
        vendor=label(row.get("vendor"),OTHER)
        model=label(row.get("model"),OTHER)
        if "display" not in raw:
            vendor,model=report_names(vendor,model,row.get("model_kind","实际型号"))
        r=dict(period=i,client=client,vendor=vendor,model=model,**_stats(row,year))
        _checked(r["records"]>0)
        for key in ("first","last"):
            stamp=date.fromisoformat(r[key])
            _checked(2*stamp.month-(stamp.day<=15)==i)
        series.append(r)
        by_period[i-1].append(r)
        for key in dims:
            groups[key][r[key]].append(r)
    _counts_match(series,totals)
    result={}
    for key in dims:
        ranks=[]
        # A source rank provides a distinct-day count that cannot be inferred from aggregate rows.
        source_ranks={r[key]:r for r in src.get(key+"s",[])}
        for name,rows in groups[key].items():
            stats=_combine(rows)
            original=source_ranks.get(name)
            if original and all(original.get(k)==stats[k] for k in ("records","metered","tokens")):
                stats=_stats(original,year)
            elif stats["days"] is None:
                stats.pop("days")
            ranks.append({key:name,**stats})
        result[key+"s"]=sorted(ranks,key=lambda r:(-(r[metric] or 0),-r["records"],r[key]))
    result["series"]=series
    rebuilt=[]
    switches=[]
    seen=set()
    last=None
    for i,p in enumerate(periods):
        _checked(p["period"]==i+1)
        stats=_stats(p,year)
        _counts_match(by_period[i],stats)
        _checked(stats["days"]<=16)
        scores=Counter()
        for row in by_period[i]:
            scores[row["model"]]+=row[metric] or 0
        order=scores.most_common(2)
        leader=None
        if order and order[0][1] and order[0][0]!=OTHER and (len(order)==1 or order[0][1]>order[1][1]):
            leader=order[0][0]
        if leader and last and last!=leader:
            switches.append(dict(period=i+1,previous=last,current=leader))
        last=leader
        new=sorted(set(scores)-seen-{OTHER})
        seen.update(scores)
        rebuilt.append(dict(period=i+1,label=f"{i//2+1}月{'下' if i%2 else '上'}",
                            **stats,leader=leader,new_models=new))
    _checked(sum(p["days"] for p in rebuilt)==totals["days"])
    result.update(periods=rebuilt,switches=switches,metric=metric)
    result["distribution"]={k:token_distribution(result[k+"s"],k) for k in dims}
    result["best_partner"]=best_partner(result)
    return result


def load_replay(path):
    raw=json.loads(path.read_text(encoding="utf-8-sig"))
    year=_count(raw["year"])
    _checked(1900<=year<=9999 and type(raw["demo"]) is bool)
    tz=raw.get("timezone","local")
    _checked(re.fullmatch(r"(?:[A-Za-z0-9_+-]{1,32}(?:/[A-Za-z0-9_+-]{1,32}){0,2}|[+-]\d\d:\d\d)",tz))
    totals=_stats(raw["totals"],year)
    _checked(totals["records"] and totals["days"])
    view=_display_replay(raw,year,totals)
    clients={r["client"] for r in view["clients"]}
    coverage={}
    monthly={}
    for name,row in (raw.get("coverage") or {}).items():
        if not label(name,None):
            continue
        coverage[name]={"status":label(row["status"],"待核验")}
        for k in ("files","records","metered","tokens","denied","merged","failed"):
            value=row.get(k)
            coverage[name][k]=None if k=="tokens" and value is None else _count(value or 0)
        months=(raw.get("monthly") or {}).get(name,[])
        if len(months)==12:
            monthly[name]=[dict(month=i+1,status=label(r.get("status"),"待核验"),**_stats(r,year))
                           for i,r in enumerate(months)]
    # Keep only quantitative source metadata in the replay. No new events or invented dates.
    files={k:_count(v) for k,v in raw.get("files",{}).items() if k in clients or k in coverage}
    diagnostics={k:_count(v) for k,v in raw.get("diagnostics",{}).items()
                 if re.fullmatch(r"[a-z_]{1,45}",k) and type(v) is int}
    orca={name:{key:_count(row[key]) for key in ("referenced","matched") if key in row}
          for name,row in (raw.get("orca") or {}).items() if name in ("OpenCode","Antigravity","Codex")}
    result=dict(schema=2,year=year,timezone=tz,demo=raw["demo"],totals=totals,files=files,orca=orca,
                coverage=coverage or None,monthly=monthly or None,diagnostics=diagnostics,display=view,
                replay=True)
    nickname=public_nickname(raw.get("nickname"))
    if nickname:
        result["nickname"]=nickname
    return result
