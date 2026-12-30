"""Locally rendered, aggregate-only share images. The drawing API receives no raw report."""
import math
import re
import unicodedata
from pathlib import Path
from tempfile import TemporaryDirectory

from metrics import VENDORS, SENSITIVE_LABEL
from brands import brand_id, model_vendors
from poster import Poster, prepare_title_letters

# The credit identifies the project author. Never derive it from the runner's
# Git account, environment, imported rows or a replayed summary.
SKILL_NAME = "ai-year-in-review"
AUTHOR_HANDLE = "@kkkarry"
GITHUB_PROFILE = "github.com/kkkarry-dev"


def public_nickname(value):
    """Only use an explicitly supplied, printable name that can be rendered offline."""
    if not isinstance(value,str) or not value.strip():
        return None
    name=unicodedata.normalize("NFC", value.strip())
    if not re.fullmatch(r"@?[\w .·'’-]+",name) or SENSITIVE_LABEL.search(name):
        return None
    # 8 wide or 14 narrow characters. Count in 56ths to avoid rounding
    # mixed names. Keep the dots outside the allowance, including on replay.
    remaining=56
    for i,char in enumerate(name):
        remaining-=7 if unicodedata.east_asian_width(char) in ("W","F") else 4
        if remaining<0:
            name=name[:i].rstrip(" .")+"..."
            break
    if not any(c.isalnum() for c in name) or not prepare_title_letters(name):
        return None
    return name


def set_nickname(report,value,parser):
    if value is None:
        return
    nickname=public_nickname(value)
    if nickname:
        report["nickname"]=nickname
    elif value.strip():
        parser.error("昵称请使用常用汉字、字母或数字，避免表情、链接和私密信息")
    else:
        report.pop("nickname",None)


def year_title(nickname,short=False):
    owner=nickname or "我"
    space=" " if owner[-1].isascii() else ""
    return owner+space+"的 AI "+("年报" if short else "使用年报")


def card_heading(year,nickname,num,default):
    """The first card already carries the name in its large title."""
    if nickname and num>1:
        return f"{year}  /  {year_title(nickname,short=True)}"
    return default


def draw_credit(p,y,ink,accent):
    """Keep the skill label legible and the author credit secondary."""
    wide=p.width>=1280
    left=(p.width-(1160 if wide else 948))//2
    right=p.width-left
    divider=left+(164 if wide else 132)
    p.text(left,y+1,"Agent Skill",28 if wide else 23,accent,3)
    p.rect(divider,y-13,2,30,accent)
    p.text(divider+(21 if wide else 16),y,SKILL_NAME,39 if wide else 34,ink,3)
    muted="BBCEFF" if ink.upper()=="FFFFFF" else "55627C"
    size=20 if wide else 19
    url_width=p.text(right,y,GITHUB_PROFILE,size,muted,2,"right")
    dot=right-url_width-11
    p.disc(dot,y+1,1.8,muted)
    p.text(dot-11,y,AUTHOR_HANDLE,size,muted,2,"right")


PUBLIC_CLIENTS = frozenset((
    "Codex","OpenCode","Pi","Claude Code","Claude VS Code","Claude Desktop","Claude Code 日汇总",
    "Qoder","Qoder CLI","Qoder Desktop","Qoder IDE","QoderWork","Kimi CLI","Kimi Code","Qwen Code",
    "千问办公","Claude Code 插件","Claude Code (VS Code)",
    "QwenWorkCN","WorkBuddy","CodeBuddy","Antigravity","Gemini CLI","Copilot CLI","Kilo CLI",
    "OpenClaw","Hermes","Roo Code","Kilo Code","Cline","ChatGPT","Claude.ai","Gemini 网页",
    "DeepSeek Harness","DeepSeek 网页","通义千问","豆包办公","Cherry Studio","Trae","Cursor","OpenRouter","Ollama","API",
    "Grok","Grok Build","Meta AI",
    "TRAE CLI","iFlow CLI","ZCode","悟空 Wukong","通义灵码","QwenPaw","钉钉 AI","钉钉","飞书","飞书 Aily",
    "百度搭子","LibTV","即梦","火山方舟","阿里云百炼","通义万相","可灵","海螺 AI","Vidu","Runway",
    "Pika","PixVerse","Google Flow","Sora","HappyWan","Seedance",
    "腾讯元宝","腾讯文档","WPS AI","智谱清言","豆包","扣子","扣子空间","Kimi","Kimi Work","百度文心","讯飞星火"
))
# A vendor-like prefix alone cannot make arbitrary labels safe for sharing.
MODEL_HEAD = re.compile(
    r"(?:gpt|chatgpt|o[134]|codex|claude|gemini|gemma|kimi|moonshot|qwen|qwq|qvq|千问|通义千问|"
    r"deepseek|glm|chatglm|doubao|豆包|seed|minimax|hunyuan|混元|ernie|文心|step|mimo|yi|baichuan|muse|composer|"
    r"seedance|happywan|wan|wanx|通义万相|万相|即梦|jimeng|veo|sora|kling|可灵|hailuo|海螺|"
    r"vidu|runway|gen|pika|pixverse|luma|ray|cogvideo|cogvideox|hunyuanvideo|混元视频|wenxin|"
    r"spark|深度求索|百川|讯飞星火|星火|阶跃星辰|小米mimo|llama|mistral|mixtral|codestral|devstral|ministral|grok|nova|command)(?:[0-9]{1,2}[a-z]?)?")
MODEL_PART = re.compile(
    r"(?:[a-z]?[0-9]{1,3}[obtkx]?|20[12][0-9][01][0-9][0-3][0-9]|sol|astra|mini|nano|pro|plus|"
    r"max|turbo|ultra|lite|base|small|medium|large|fast|flash|instant|thinking|reasoner|reasoning|"
    r"chat|instruct|code|coder|coding|codex|sonnet|opus|haiku|air|vision|preview|vl|omni|exp|alpha|"
    r"video|generate|imagine|t2v|i2v|v2v|r2v|a2v|seedance|hailuo|gen|std|master|[2-3]\d[01]\d[0-3]\d|"
    r"expert|next|prime|high|low|v|r|t|math|distill|s|latest|seed|spark|open|composer|non|beta)")


def public_model(name):
    if not name or len(name)>44:
        return None
    if name in ("Qwen 预览版","Qwen3.5 预览版"):
        return name
    parts=re.split(r"[-._ ]",name.lower())
    if MODEL_HEAD.fullmatch(parts[0]) and all(MODEL_PART.fullmatch(s) for s in parts[1:]):
        return name
    return None


def share_data(report):
    """Whitelist only names, integers, month indices and flags used in images."""
    display=report["display"]
    totals=report["totals"]
    metric=display["metric"]
    view=dict(year=int(report["year"]),demo=bool(report["demo"]),metric=metric,
              nickname=public_nickname(report.get("nickname")),
              total=totals[metric],days=totals["days"],records=totals["records"],
              metered=totals["metered"],partner=None)
    trusted={"model":public_model,"vendor":VENDORS.__contains__,"client":PUBLIC_CLIENTS.__contains__}
    for dim,allowed in trusted.items():
        rows=display[dim+"s"]
        view[dim+"s"]=[(r[dim],r[metric]) for r in rows if allowed(r[dim]) and r[metric]]
        view[dim+"_count"]=sum(1 for r in rows if allowed(r[dim]))
    view["model_vendors"]={m:v for m,v in model_vendors(display["series"]).items() if public_model(m)}
    combo=display["best_partner"]
    if combo and all(allow(combo[k]) for k,allow in trusted.items()):
        view["partner"]={key:combo[key] for key in ("vendor","client","model","tokens")}
    periods=display["periods"]
    view["curve"]=[r[metric] if r["records"] else None for r in periods]
    # Keep a gap where the whole period is missing or this model only has
    # unmetered messages. Absence in an otherwise observed period is zero.
    traces={name:{} for name,_ in view["models"][:5]}
    for row in display["series"]:
        points=traces.get(row["model"])
        if points is None:
            continue
        i=row["period"]-1
        if row[metric] is None:
            points.setdefault(i,None)
        else:
            points[i]=(points.get(i) or 0)+row[metric]
    view["traces"]={name:[points.get(i,0 if n is not None else None) for i,n in enumerate(view["curve"])]
                    for name,points in traces.items()}
    view["months"]=[a["records"]+b["records"] for a,b in zip(periods[::2],periods[1::2])]
    view["client_days"]={r["client"]:r["days"] for r in display["clients"]
                         if r["client"] in PUBLIC_CLIENTS and r.get("days") is not None}
    view["leaders"]=[public_model(r["leader"]) for r in periods]
    view["switches"]=[(r["period"]-1,r["current"]) for r in display["switches"]
                      if public_model(r["previous"]) and public_model(r["current"])]
    return view


INK="101933"
BLUE="2449ED"
MILK="F3F5FE"
WHITE="FFFFFF"
LIME="D8FB65"
MINT="53E6CA"
CORAL="FF7957"
MUTED="546280"
FAINT="CED6EC"
DIM="B6C3DF"
NIGHT_RULE="39476C"
SKY="92C4FF"
CARD_COLORS=(BLUE,MILK,INK,MILK,BLUE,"DCF8F2",INK,MILK,LIME)
DONUT_COLORS=(LIME,MINT,SKY,WHITE,CORAL,"132FA3")
RANK_COLORS=(BLUE,"566FF2","7892FB","2EBCA5","89DBCC",FAINT)
DIGIT_ROWS=(
    (14,17,19,21,25,17,14),(4,12,4,4,4,4,14),(14,17,1,2,4,8,31),
    (30,1,1,14,1,1,30),(2,6,10,18,31,2,2),(31,16,16,30,1,1,30),
    (14,16,16,30,17,17,14),(31,1,2,4,8,8,8),(14,17,17,14,17,17,14),(14,17,17,15,1,1,14),
)


def short_num(n):
    for divisor,suffix in ((10**12,"万亿"),(10**8,"亿"),(10**4,"万")):
        if n>=divisor:
            return f"{n/divisor:.2f}".rstrip("0").rstrip(".")+suffix
    return f"{n:,}"


def percentage(value,total):
    pct=value*100/total
    if 0<pct<.05:
        return "<0.1%"
    if value<total and pct>=99.95:
        return ">99.9%"
    return f"{pct:.1f}%"


def period_name(i):
    return f"{i//2+1}月"+("下半月" if i%2 else "上半月")


def measure(view):
    return "Token" if view["metric"]=="tokens" else "条记录"


def spark(p,x,y,r,color,n=12):
    for i in range(n):
        a=i*math.pi/n
        u,v=math.sin(a)*r,math.cos(a)*r
        p.line(x-u,y-v,x+u,y+v,r*.105,color)


def glint(p,x,y,r,color):
    p.poly([(x+r*math.sin(i*math.pi/40)**3,y-r*math.cos(i*math.pi/40)**3) for i in range(80)],color)


def year_grid(p,year,y):
    pitch=41
    for index,digit in enumerate(str(year)):
        for j,bits in enumerate(DIGIT_ROWS[int(digit)]):
            for i in range(5):
                on=bits&(1<<(4-i))
                color=(LIME if index>=2 else WHITE) if on else "4365EF"
                p.disc(89+(index*6+i)*pitch,y+pitch*j,17.7 if on else 4,color)


def banner(p,v,num,bg,thumbnail):
    dark=bg in (BLUE,INK)
    ink=WHITE if dark else INK
    accent=LIME if dark else BLUE
    rule=("6981F5" if bg==BLUE else NIGHT_RULE) if dark else ("9AB652" if bg==LIME else "C3D1DE")
    spark(p,87,68,26,accent,9)
    heading=card_heading(v["year"],v.get("nickname"),num,f"{v['year']}   /   MY AI YEAR")
    width=p.text(133,67,heading,30,ink,limit=570 if v["demo"] else 730,track=30)
    if v["demo"]:
        p.text(845,67,"模拟数据",24,ink,False,"right")
    p.text(1014,67,f"{num:02d} / 09",29,ink,True,"right")
    p.rect(66,118,948,2,rule)
    if 133+width<=495:
        for i in range(9):
            p.disc(519+i*23,67,8 if i+1==num else 4,accent if i+1==num else rule)
    if not thumbnail:
        p.rect(66,972,948,2,rule)
        draw_credit(p,1023,ink,accent)


def headline(p,title,subtitle,fg=INK,muted=MUTED):
    p.text(64,212,title,70,fg,limit=954)
    p.text(68,298,subtitle,32,muted,False,limit=946)


def hero(p,v,long=False):
    p.text(65,213,year_title(v.get("nickname")),72,WHITE,limit=785)
    glint(p,935,220,53,LIME)
    glint(p,993,178,20,MINT)
    year_grid(p,v["year"],315 if long else 348)
    y=697 if long else 754
    size=115 if long else 122
    w=p.text(62,y,short_num(v["total"]),size,LIME,limit=685,track=-22)
    p.text(88+w,y+24,measure(v),53,WHITE)
    if not long:
        p.text(66,898,f"活跃 {v['days']} 天    /    {v['model_count']} 个已识别型号    /    {v['client_count']} 个已知入口",35,WHITE,False,limit=945)


def calendar_card(p,v):
    p.text(65,210,"和 AI 一起的日子",68,INK)
    w=p.text(58,410,str(v["days"]),210,BLUE,track=-40)
    p.text(85+w,452,"天",73,INK)
    p.text(1012,405,"全年使用记录",31,MUTED,False,"right")
    p.text(1012,468,f"{v['records']:,} 条",48,INK,True,"right",limit=430)
    vals=v["months"]
    peak=max(vals)
    p.rect(68,829,944,2,FAINT)
    for i,n in enumerate(vals):
        x=104+79*i
        h=200*n/peak
        color=BLUE if n==peak else "9DB2FF"
        if n:
            p.rect(x-25,830-h,50,h,color)
            p.text(x,800-h,short_num(n),24,INK,True,"center",limit=75)
        else:
            p.disc(x,818,4,MUTED)
        p.text(x,877,str(i+1),26,MUTED,False,"center")
    p.text(65,927,"每月记录数",26,INK)
    p.text(1012,927,"1 月至 12 月",26,MUTED,False,"right")


def orbit(p,x,y,scale=1,partner=None):
    # Two inclined orbits and their crossing point.
    for s,color in ((1,BLUE),(-1,MINT)):
        for j in range(5):
            pts=[]
            for k in range(121):
                a=k*math.pi/60
                u=(310-j*11)*math.cos(a)
                w=(108-j*10)*math.sin(a)
                pts.append((x+scale*(u*.933-w*s*.36),y+scale*(u*s*.36+w*.933)))
            for a,b in zip(pts,pts[1:]):
                p.line(*a,*b,scale*5.2,color)
    marks=[] if not partner else list(dict.fromkeys(filter(None,(
        brand_id("vendor",partner["vendor"]),brand_id("client",partner["client"])))))
    if marks:
        for i,key in enumerate(marks):
            p.logo(key,x+(i-(len(marks)-1)/2)*scale*110,y,scale*96)
    else:
        glint(p,x,y,scale*83,LIME)
    glint(p,x+256*scale,y-126*scale,scale*25,WHITE)
    glint(p,x-227*scale,y+127*scale,scale*20,WHITE)


def partner_card(p,v):
    partner=v["partner"]
    p.text(540,217,"最佳搭子" if partner else "我的使用记录",68,WHITE,True,"center")
    orbit(p,540,462,partner=partner)
    if partner:
        p.text(540,700,partner["vendor"]+" · "+partner["client"],43,WHITE,True,"center",935)
        p.text(540,806,partner["model"],94,LIME,True,"center",940)
        p.text(540,915,"组合用量   /   "+short_num(partner["tokens"])+" Token",32,DIM,False,"center")
    else:
        p.text(540,715,"有记录的月份",40,WHITE,False,"center")
        p.text(540,815,f"{sum(bool(n) for n in v['months'])} 个月",100,LIME,True,"center")
        p.text(540,920,f"共 {v['records']:,} 条记录",33,DIM,False,"center")


def breakdown(v,group,limit=5):
    rows=v[group][:limit]
    other=v["total"]-sum(n for _,n in rows)
    return rows+([("其他",other)] if other else [])


def share_basis(v):
    return "全年已知 Token" if v["metric"]=="tokens" else "全年使用记录"


def model_trace(p,points,y,peak,height):
    x0=136
    dx=878/23
    p.rect(x0,y,878,1.5,FAINT)
    previous=None
    for i,n in enumerate(points):
        if n is None:
            previous=None
            continue
        x=x0+i*dx
        top=y-height*n/peak
        if previous:
            a,b=previous
            p.poly([(a,y),(a,b),(x,top),(x,y)],"D7DFFF")
            p.line(a,b,x,top,3.8,BLUE)
        elif n and (i+1==len(points) or points[i+1] is None):
            p.rect(x-3,top,6,y-top,"9FAFFB")
        previous=(x,top)
    for i,n in enumerate(points):
        if n is not None:
            p.disc(x0+i*dx,y-height*n/peak,4 if n else 2.25,BLUE)


def model_trends(p,v,y,step):
    rows=v["models"][:5]
    if not rows:
        spark(p,540,y+step*1.25,80,BLUE,14)
        p.text(540,y+step*2.6,"暂无可展示的具体型号",46,INK,True,"center")
        p.text(540,y+step*3.3,"汇总数字保留全部可用记录",30,MUTED,False,"center")
        return
    peak=max(n or 0 for points in v["traces"].values() for n in points)
    spacing=step*5/len(rows)
    height=39+(spacing-step)*.58
    for i,(model,n) in enumerate(rows):
        j=y+spacing*i
        p.text(65,j,f"{i+1:02d}",32,BLUE)
        maker=v["model_vendors"].get(model)
        key=brand_id("model",model,maker)
        p.logo(key,156,j,42,False)
        left=193 if key else 136
        tag=p.text(694,j,maker,26,MUTED,False,"right",137) if maker else 0
        p.text(left,j,model,40,INK,limit=677-left-tag)
        p.text(1013,j,percentage(n,v["total"]),41,BLUE,True,"right")
        p.text(847,j+1,short_num(n),26,MUTED,False,"right",limit=133)
        model_trace(p,v["traces"][model],j+height+29,peak,height)
    if len(rows)==1:
        for i in range(12):
            p.text(154+i*76.35,y+height+78,str(i+1),25,MUTED,False,"center")


def vendor_card(p,v):
    headline(p,"模型来自哪里",f"各厂商占{share_basis(v)}的比例",WHITE,"D8E2FF")
    rows=breakdown(v,"vendors")
    start=0
    for i,(_,n) in enumerate(rows):
        angle=math.tau*n/v["total"]
        gap=min(.012,angle/5) if len(rows)>1 else 0
        p.arc(320,640,195,91,start+gap,start+angle-gap,DONUT_COLORS[i])
        start+=angle
    p.text(320,605,v["vendor_count"],107,WHITE,True,"center")
    p.text(320,700,"已知厂商",32,WHITE,False,"center")
    for i,(name,n) in enumerate(rows):
        y=636+(i-(len(rows)-1)/2)*81
        p.disc(600,y,10,DONUT_COLORS[i])
        p.logo(brand_id("vendor",name),647,y,47)
        p.text(684,y,name,34,WHITE,True,limit=181)
        p.text(1016,y,percentage(n,v["total"]),34,WHITE,True,"right",141)


def strip(p,rows,total,x,y,width,height):
    left=x
    for i,(_,n) in enumerate(rows):
        w=width*n/total
        p.rect(left,y,max(0,w-min(3,w/3)),height,RANK_COLORS[i])
        left+=w


def client_card(p,v):
    headline(p,"常用客户端",f"各入口占{share_basis(v)}的比例")
    rows=breakdown(v,"clients")
    strip(p,rows,v["total"],66,374,950,101)
    for i,(name,value) in enumerate(rows):
        base=539+i*min(125,360/max(1,len(rows)-1))
        p.rect(68,base-11,22,22,RANK_COLORS[i])
        p.logo(brand_id("client",name),135,base,46)
        p.text(176,base,name,36,INK,limit=430)
        p.text(809,base,short_num(value),31,MUTED,False,"right",176)
        p.text(1014,base,percentage(value,v["total"]),36,INK,True,"right")
        if len(rows)<=4 and name in v["client_days"]:
            p.text(176,base+49,f"活跃 {v['client_days'][name]} 天",26,MUTED,False)
    if len(rows)<=2:
        p.rect(66,800,948,2,"B6DAD1")
        p.text(66,868,"有 Token 计量的记录",32,MUTED,False)
        p.text(1015,868,f"{v['metered']:,} / {v['records']:,}",48,INK,True,"right",524)


def peak_period(v):
    vals=v["curve"]
    n=max(n or 0 for n in vals)
    peak=vals.index(n)
    return period_name(peak),short_num(n)+" "+measure(v)


def trend_plot(p,v,y,height):
    vals=v["curve"]
    peak=max(n or 0 for n in vals)
    for j in range(5):
        p.rect(66,y-j*height/4,948,2,NIGHT_RULE)
    for i,n in enumerate(vals):
        x=85.5+39.5*i
        if n is None:
            p.disc(x,y-8,4,DIM)
        else:
            h=max(2,n/peak*height)
            color=LIME if n==peak else (MINT if not i%2 else "5291FF")
            p.rect(x-13.5,y-h,27,h,color)
        if i%2:
            p.text(x-19.75,y+43,str(1+i//2),27,DIM,False,"center")


def trend_key(p,y):
    for x,c,label in ((68,MINT,"上半月"),(265,"5291FF","下半月"),(470,LIME,"峰值")):
        p.rect(x,y-9,18,18,c)
        p.text(x+32,y,label,27,DIM,False)
    p.disc(779,y,4,DIM)
    p.text(800,y,"缺少数据",27,DIM,False)


def trend_card(p,v):
    name,amount=peak_period(v)
    p.text(67,210,"我的全年趋势",69,WHITE)
    p.text(69,315,"峰值出现在 "+name,35,DIM,False)
    p.text(63,413,amount,94,LIME,limit=944)
    trend_plot(p,v,804,271)
    trend_key(p,920)


def leaders_card(p,v):
    first=next(((i,name) for i,name in enumerate(v["leaders"]) if name),None)
    unit="Token" if v["metric"]=="tokens" else "记录数"
    if not first:
        headline(p,"半月回顾","有记录的半月才计入覆盖")
        hits=sum(n is not None for n in v["curve"])
        p.text(62,536,f"{hits} / 24",157,BLUE)
        p.text(69,692,"有"+("用量" if unit=="Token" else "记录")+"的半月",43,INK)
        for i,n in enumerate(v["curve"]):
            p.rect(68+i*39.5,790,29,90,FAINT if n is None else BLUE)
        return
    changes=v["switches"]
    headline(p,"主力模型的变化",f"按半月{unit}排名，观察到 {len(changes)} 次主力更替")
    items=[first]+changes[-4:]
    for i,(idx,model) in enumerate(items):
        y=422+i*101
        p.text(66,y,period_name(idx),34,MUTED,False)
        p.disc(310,y,16,BLUE)
        p.disc(310,y,6,WHITE)
        p.logo(brand_id("model",model,v["model_vendors"].get(model)),385,y,48,False)
        p.text(427,y,model,42,INK,limit=586)
    if len(items)<=3:
        p.text(66,730,"蓝色表示有明确榜首的半月",29,MUTED,False)
        for i,name in enumerate(v["leaders"]):
            p.rect(68+i*39.5,777,29,45,BLUE if name else FAINT)
            if i%2:
                p.text(63+i*39.5,855,i//2+1,23,MUTED,False,"center")
    note="首个可展示的榜首及最近四次更替" if len(changes)>4 else "仅计相邻两期都有明确榜首的变化"
    p.text(66,923,note,27,MUTED,False)


def finale_card(p,v):
    p.text(66,227,"这一年，和 AI",74,INK)
    p.text(66,330,"一起走过",74,INK)
    spark(p,849,309,149,BLUE,20)
    p.disc(849,309,67,BLUE)
    glint(p,849,309,54,LIME)
    for i,(n,caption) in enumerate(((v["days"],"天有使用记录"),(v["records"],"条使用记录"),
                                     (v["model_count"],"个已识别型号"),(v["client_count"],"个已知入口"))):
        x=66+490*(i%2)
        y=520+(i//2)*227
        p.rect(x,y,448,2,"A3BF50")
        p.text(x,y+86,f"{n:,}",101,INK,limit=442,track=-24)
        p.text(x,y+169,caption,32,INK,False)


def draw_card(p,v,num,thumbnail=False):
    bg=CARD_COLORS[num-1]
    p.rect(0,0,1080,984 if thumbnail else 1080,bg)
    banner(p,v,num,bg,thumbnail)
    if num==4:
        headline(p,"我最常用的模型",share_basis(v)+"占比   /   1 至 12 月，每半月一点")
        model_trends(p,v,385,116)
    else:
        {1:hero,2:calendar_card,3:partner_card,5:vendor_card,6:client_card,7:trend_card,
         8:leaders_card,9:finale_card}[num](p,v)


def long_page(p,v):
    p.rect(0,0,1080,815,BLUE)
    spark(p,90,71,26,LIME,9)
    p.text(136,69,"AI YEAR IN REVIEW",30,WHITE,track=50)
    p.text(1013,69,"模拟数据" if v["demo"] else str(v["year"]),29,WHITE,True,"right")
    p.rect(66,120,948,2,"6981F5")
    hero(p,v,long=True)
    p.rect(0,815,1080,873,INK)
    partner=v["partner"]
    if partner:
        p.text(67,892,"最佳搭子",33,LIME)
        p.text(67,965,partner["vendor"]+" · "+partner["client"],42,WHITE,True,limit=623)
        p.text(64,1051,partner["model"],72,WHITE,True,limit=633)
        orbit(p,859,977,.49,partner)
    else:
        p.text(67,916,"有记录的月份",40,DIM)
        p.text(63,1032,f"{sum(bool(n) for n in v['months'])} 个月",107,LIME)
        orbit(p,799,976,.65)
    p.rect(66,1140,948,2,NIGHT_RULE)
    peak,amount=peak_period(v)
    p.text(65,1226,"全年趋势",54,WHITE)
    p.text(1012,1230,f"峰值   {peak}   /   {amount}",30,LIME,True,"right",650)
    trend_plot(p,v,1514,198)
    trend_key(p,1626)

    p.text(65,1788,"常用模型",54,INK)
    p.text(1013,1793,share_basis(v)+"占比   /   每半月一点",31,MUTED,False,"right")
    model_trends(p,v,1893,110)
    p.rect(66,2434,948,2,FAINT)
    for i,(group,title) in enumerate((("vendors","模型厂商"),("clients","客户端"))):
        x=66+i*493
        rows=breakdown(v,group,4)
        p.text(x,2510,title,45,INK)
        strip(p,rows,v["total"],x,2575,453,33)
        for j,(label,n) in enumerate(rows):
            y=2667+j*65
            p.rect(x,y-9,18,18,RANK_COLORS[j])
            p.logo(brand_id(group[:-1],label),x+54,y,36,False)
            p.text(x+86,y,label,31,INK,True,limit=222)
            p.text(x+450,y,percentage(n,v["total"]),31,BLUE,True,"right",131)
    p.rect(0,3018,1080,222,LIME)
    p.text(66,3088,f"活跃 {v['days']} 天    /    {v['records']:,} 条记录    /    {v['model_count']} 个已识别型号",40,INK,limit=937)
    draw_credit(p,3178,INK,BLUE)


def render_pages(v):
    page=Poster(3240,MILK)
    long_page(page,v)
    yield "long.png",page
    del page
    sheet=Poster(background=INK)
    for num in range(1,10):
        card=Poster(background=CARD_COLORS[num-1])
        draw_card(card,v,num)
        yield f"cards/{num:02d}.png",card
        col=(num-1)%3
        row=(num-1)//3
        sheet.frame(32+342*col,22+313*row,328/1080)
        draw_card(sheet,v,num,thumbnail=True)
    sheet.frame()
    draw_credit(sheet,1012,WHITE,LIME)
    yield "preview.png",sheet


def export_share(out,report):
    """Only publish the folder after every image is ready."""
    with TemporaryDirectory(dir=out) as staging:
        folder=Path(staging)/"share"
        (folder/"cards").mkdir(parents=True)
        for name,canvas in render_pages(share_data(report)):
            canvas.save(folder/name)
        target=out/"share"
        if target.exists() or target.is_symlink():
            raise FileExistsError
        folder.rename(target)
