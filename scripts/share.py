"""Offline port of the approved Mac artwork using the portable vector renderer."""
import calendar
from collections import Counter
from functools import lru_cache
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from metrics import best_partner, VENDORS
from sharing import share_data, public_model, PUBLIC_CLIENTS, SKILL_NAME, draw_credit, year_title, set_nickname, card_heading
from poster import Poster, chart_fonts
from brands import brand_id


# Keep the Mac layout separate from the first-generation theme in a single-file build.
NAVY="101D41"
COBALT="254EEB"
ICE="EFF3FF"
PAPER="FAFBFF"
ORANGE="FF6924"
PEACH="FFE7D6"
SUN="FFB36A"
AQUA="87F0DA"
WHITE="FFFFFF"
SLATE="536584"
SWATCH=[COBALT,ORANGE,"009F8E","9156CA","CB8A10","DC4C83","0892C2","667592","84A042","954139"]
PI=math.pi


def compact(n):
    for divisor,unit in ((10**12,"万亿"),(10**8,"亿"),(10**4,"万")):
        if n>=divisor:
            return f"{n/divisor:.2f}".rstrip("0").rstrip("."),unit
    return f"{n:,.0f}",""


def short(n):
    return "".join(compact(n))


def percent(v):
    return "<0.01%" if 0<v<.00005 else f"{100*v:.2f}%"


def record_partner(view):
    """A record-based fallback is distinct from the annual Token winner."""
    if view["metric"]=="records":
        pair=best_partner(view,"records")
        if (pair and public_model(pair["model"]) and pair["vendor"] in VENDORS
                and pair["client"] in PUBLIC_CLIENTS):
            return pair
    return None


class Annual:
    """Only vetted labels and calendar aggregates reach the drawing functions."""
    def __init__(self,d):
        v=share_data(d)
        self.year=v["year"]
        self.nickname=v["nickname"]
        self.demo=v["demo"]
        self.k=v["metric"]
        self.unit="Token" if self.k=="tokens" else "条记录"
        self.total=v["total"]
        self.days=v["days"]
        self.records=v["records"]
        self.avg=self.total/max(1,self.days)
        display=d["display"]
        partner=v["partner"] or record_partner(display)
        self.pair=tuple(partner[k] for k in ("vendor","client","model",self.k)) if partner else None
        self.months=[sum(n or 0 for n in v["curve"][i:i+2]) for i in range(0,24,2)]
        self.active=[sum(p["days"] for p in display["periods"][i:i+2]) for i in range(0,24,2)]
        self.peak=self.months.index(max(self.months))
        self.dates="  /  ".join(d["totals"][k].replace("-",".") for k in ("first","last"))
        self.ranks={dim:v[dim+"s"] for dim in ("model","vendor","client")}
        self.makers=v["model_vendors"]
        self.traces=v["traces"]
        self.curve=v["curve"]
        by_quarter=[Counter() for _ in range(4)]
        for row in display["series"]:
            if row[self.k] and public_model(row["model"]):
                by_quarter[(row["period"]-1)//6][row["model"]]+=row[self.k]
        self.quarters=[(min(q,key=lambda m:(-q[m],m),default=None),max(q.values(),default=0))
                       for q in by_quarter]


@lru_cache(maxsize=1024)
def ink_top(face,char):
    glyphs=chart_fonts()[face]
    paths=glyphs.get(char,glyphs["?"])[1]
    return max((y for contour in paths for _,y in contour),default=0)


class Art:
    """The reference uses top-aligned type and 1080-point design coordinates."""
    def __init__(self,a,bg,h=1080,canvas=None):
        self.a=a
        self.h=h
        self.bg=bg
        self.im=canvas or Poster(h,bg)
        if canvas:
            canvas.rect(0,0,1080,h,bg)
        self.fg=WHITE if bg==COBALT else NAVY
        self.dim="D3DFFF" if bg==COBALT else SLATE

    def text(self,x,y,s,size,color=None,face="c",limit=950,align="left"):
        s=str(s)
        if not s:
            return 0
        if not s.isascii() and face in ("e","n"):
            face="c"
        index={"r":0,"c":1,"e":2,"n":3}[face]
        font=chart_fonts()[index]
        def width(value):
            return sum(font.get(ch,font["?"])[0] for ch in value)
        units=width(s)
        if units*size>limit*1000:
            size=max(22,int(1000*limit/units))
            if units*size>limit*1000:
                while s and width(s+"…")*size>limit*1000:
                    s=s[:-1]
                s+="…"
        top=max(ink_top(index,c) for c in s)
        return self.im.text(x,y+size*(top/1000-.37),s,size,color or self.fg,index,align,limit)

    def rect(self,x,y,w,h,col,r=0):
        r=min(r,w/2,h/2)
        if not r:
            self.im.rect(x,y,w,h,col)
            return
        self.im.rect(x+r,y,w-2*r,h,col)
        self.im.rect(x,y+r,w,h-2*r,col)
        for u in (x+r,x+w-r):
            for v in (y+r,y+h-r):
                self.dot(u,v,r,col)

    def line(self,pts,c,w=2):
        for a,b in zip(pts,pts[1:]):
            self.im.line(*a,*b,w,c)

    def dot(self,x,y,r,c):
        self.im.disc(x,y,r,c)

    def star(self,x,y,r,c):
        for i in range(12):
            u,v=math.cos(i*PI/6),math.sin(i*PI/6)
            self.line([(x+u*r*.32,y+v*r*.32),(x+u*r,y+v*r)],c,r*.22)

    def head(self,title,n):
        self.star(90,78,26,SUN if self.bg==COBALT else COBALT)
        heading=card_heading(self.a.year,self.a.nickname,n,f"{self.a.year}  /  AI YEAR IN REVIEW")
        self.text(140,61,heading,34,face="e",limit=700)
        self.text(1014,60,"模拟数据" if self.a.demo else f"{n:02d}  /  09",34,face="e",align="right")
        self.text(64,165,title,78)

    def sign(self):
        y=self.h-119
        self.line([(64,y),(1016,y)],"718DFF" if self.bg==COBALT else "B9C7E1",2)
        draw_credit(self.im,y+52,self.fg,AQUA if self.bg==COBALT else COBALT)

    def number(self,x,y,n,unit="",size=184,c=None):
        value,u=compact(n)
        label=(u+" "+unit).strip()
        width=self.text(x,y,value,size,c,"n",604 if self.h>1080 else 720 if len(label)<=2 else 610)
        self.text(x+width+24,y+size*.73-59,label,60,c,"c" if not label.isascii() else "n",
                  max(80,1014-x-width-24))

    def waves(self,mid):
        for i in range(60):
            u=i/59
            pts=[]
            for j in range(161):
                x=j/160
                v=mid+110*math.cos(6.7*x+u*2.5)+68*math.sin(8*x-u*3.5)+48*u
                pts.append((1080*x,v))
            self.line(pts,("8DB4FF" if i<30 else AQUA) if i!=40 else SUN,1.6 if i!=40 else 6)

    def rings(self,cx,cy,scale=1):
        for i in range(84):
            q=i/84*2*PI
            x=cx+scale*262*math.cos(q)
            y=cy+scale*64*math.sin(2*q)
            w=scale*(80+35*math.sin(q))
            h=scale*(114+25*math.cos(q))
            self.im.ellipse_ring(x,y,w,h,3,COBALT if math.cos(q)<0 else ORANGE)

    def activity(self,y):
        a=self.a
        for i,n in enumerate(a.active):
            x=90+i*81.5
            color=ORANGE if n==max(a.active) else COBALT
            self.text(x,y,str(n) if n else "·",33,color if n else SLATE,"n",60,"center")
            for j in range(calendar.monthrange(a.year,i+1)[1]):
                self.dot(x+((j%4)-1.5)*15.5,y+70+(7-j//4)*28,6.7,color if j<n else "D6DFF4")
            self.text(x,y+309,str(i+1)+"月",26,SLATE,"c",76,"center")

    def ranking(self,key,y,gap=114,num=5,x=66,width=948):
        a=self.a
        items=a.ranks[key][:num] or [("其他",a.total)]
        for i,(name,v) in enumerate(items):
            yy=y+i*gap
            c=SWATCH[i]
            self.text(x,yy+5,f"{i+1:02d}",34,c,"n",55)
            maker=a.makers.get(name) if key=="model" else None
            mark=brand_id(key,name,maker)
            self.im.logo(mark,x+97,yy+17,45,False)
            left=134 if mark else 74
            tag=self.text(x+width-222,yy+6,maker,29,SLATE,"e",158,"right") if maker else 0
            self.text(x+left,yy,name,43,NAVY,"n",width-left-242-tag)
            self.text(x+width,yy,percent(v/a.total),43,NAVY,"n",215,"right")
            self.rect(x+74,yy+60,width-74,12,"DDE4F4",6)
            self.rect(x+74,yy+60,max(6,(width-74)*v/items[0][1]),12,c,6)

    def chart(self,base,h):
        a=self.a
        best=max(a.months)
        for i in range(1,5):
            self.line([(66,base-h*i/4),(1014,base-h*i/4)],"5074F5",1)
        for i,v in enumerate(a.months):
            x=94+i*81
            bar=h*v/best
            if v:
                self.rect(x-24,base-max(4,bar),48,max(4,bar),SUN if v==best else AQUA,min(15,bar/2))
                self.dot(x,base-bar-17,5,SUN if v==best else WHITE)
            self.text(x,base+27,str(i+1)+"月",26,WHITE,"c",74,"center")
        self.line([(64,base),(1016,base)],"8AA6FF",2)

    def donut(self,x,y,r,dim):
        items=self.a.ranks[dim][:10]
        rest=self.a.total-sum(v for n,v in items)
        if rest:
            items=items+[("其他",rest)]
        start=0
        for i,(name,v) in enumerate(items):
            c=SWATCH[i] if name!="其他" else "A3AEC8"
            end=start+math.tau*v/self.a.total
            self.im.arc(x,y,r*.845,r*.31,start,end,c)
            start=end
            step=min(80,512/max(1,len(items)-1))
            ly=y-(len(items)-1)*step/2+i*step
            self.dot(545,ly,11,c)
            self.im.logo(brand_id(dim,name),593,ly,45)
            self.text(628,ly-17,name,36,NAVY,"n",204)
            self.text(1014,ly-18,percent(v/self.a.total),38,NAVY,"n",172,"right")
        self.text(x,y-48,percent(items[0][1]/self.a.total),57,NAVY,"n",254,"center")
        self.text(x,y+24,items[0][0],33,SLATE,"e",225,"center")


def cover_number(value):
    for unit,suffix in ((10**12,"T"),(10**9,"B"),(10**6,"M"),(10**3,"K")):
        if value>=unit:
            return f"{value/unit:.2f}".rstrip("0").rstrip(".")+suffix
    return str(value)


def cover_partner(p,art,a):
    p.rect(80,333,334,2,"D8E0F4")
    if not a.pair:
        # Private or incomplete combinations must never be replaced by a runner-up.
        p.text(80,381,"活跃天数   /   ACTIVE DAYS",23,SLATE,3)
        p.text(76,456,f"{a.days} 天",67,NAVY,3)
        return
    vendor,client,model,_=a.pair
    art.star(94,370,14,ORANGE)
    w=p.text(119,368,"最佳 AI 搭子",26,COBALT,3)
    p.text(132+w,369,"/   TOP PAIR",21,SLATE,3)
    p.text(78,424,model,53,NAVY,3,limit=337,track=-20)

    # Keep each logo next to its own name even if the client uses another vendor.
    keys=(brand_id("vendor",vendor),brand_id("client",client))
    face=chart_fonts()[3]
    units=sum(face[c][0] for c in vendor+client)
    size=min(29,(334-30-40*sum(bool(k) for k in keys))*1000/units)
    left=80
    for i,(key,label) in enumerate(zip(keys,(vendor,client))):
        if i:
            p.disc(left+15,485,3.1,SLATE)
            left+=30
        if key:
            p.logo(key,left+16,485,32,False)
            left+=40
        left+=p.text(left,484,label,size,NAVY,3)


def cover_trend(p,a):
    tokens=a.k=="tokens"
    title="模型趋势   /   "+("TOKENS" if tokens else "RECORDS")+" BY MODEL"
    traces=a.traces
    if not traces:
        traces={"全年用量" if tokens else "全年使用记录":a.curve}
        title="全年趋势   /   "+("TOKENS" if tokens else "RECORDS")
    p.text(494,204,title,23,NAVY,3,limit=359)
    if a.pair:
        p.text(989 if a.demo else 1106,204,f"活跃 {a.days} 天",19,SLATE,3,"right")
        p.rect(1007 if a.demo else 1124,193,2,24,"D8E0F4")
    if a.demo:
        p.text(1028,204,"模拟数据",20,SLATE,3)
        p.text(1202,204,"/  DEMO",20,SLATE,3,"right")
    else:
        p.text(1202,204,str(a.year),23,SLATE,3,"right")

    # Fit the axis to this year's values. Counts below four use unit ticks.
    peak=max(v or 0 for trace in traces.values() for v in trace)
    base=10**max(0,math.floor(math.log10(max(peak,1)/3)))
    step=next(base*k for k in (1,2,5,10) if base*k*4>=peak)
    ticks=max(2,math.ceil(peak/step))
    left,right,bottom,height=557,1195,390,147
    def position(i,value):
        return left+(right-left)*i/23,bottom-height*value/(ticks*step)
    for i in range(ticks+1):
        n=i*step
        _,y=position(0,n)
        p.rect(left,y,right-left,1.5,"D9E0F0")
        p.text(543,y,cover_number(n),19,SLATE,2,"right",53)
    for i,month in [(1,"Jan"),(3,"Mar"),(5,"May"),(7,"Jul"),(9,"Sep"),(11,"Nov"),(12,"Dec")]:
        p.text(position((i-1)*2+.5,0)[0],420,month,19,SLATE,2,"center")
    # Order the legend by the date of each peak. Do not bridge missing half-months.
    def peak_index(name):
        values=traces[name]
        return max(range(24),key=lambda i:values[i] or 0)
    names=sorted(traces,key=peak_index)
    colors=("3756EA","C14C17","00806C","9142CB","D12B74")
    font=chart_fonts()[3]
    wrap=sum(56+sum(font[c][0] for c in name)*.017 for name in names)>738
    columns=3 if wrap else len(names)
    x=492
    for j,(name,color) in enumerate(zip(names,colors)):
        values=traces[name]
        start=next(i for i,v in enumerate(values) if v)
        previous=None
        for i in range(start,24):
            if values[i] is None:
                previous=None
                continue
            point=position(i,values[i])
            if previous:
                p.line(*previous,*point,4.5,color)
            p.disc(*point,3.8,color)
            previous=point
        highest=peak_index(name)
        u,v=position(highest,values[highest])
        p.disc(u,v,8.5,color)
        p.disc(u,v,4,PAPER)
        if j%columns==0:
            x=492
        y=460+(j//columns)*39 if wrap else 479
        mark=brand_id("model",name,a.makers.get(name))
        p.disc(x+5,y,5,color)
        p.logo(mark,x+26,y,22,False)
        offset=42 if mark else 18
        limit=(738/columns-offset-14) if wrap else None
        x+=offset+p.text(x+offset,y-1,name,17,NAVY,3,limit=limit)+14


def annual_cover(a):
    """The personal landscape banner and the README use the same public data policy."""
    p=Poster(640,COBALT,1280)
    art=Art(a,COBALT,p.height,canvas=p)
    art.star(83,76,32,SUN)
    # Size the English heading to the space left by the actual name, with
    # a 54 px gutter even for very wide names such as fourteen capital Ws.
    title_width=p.text(1221,77,year_title(a.nickname),46,WHITE,1,"right",608)
    p.text(143,74,"AI Year in Review",64,WHITE,3,limit=1221-143-54-title_width,track=-22)
    art.rect(38,146,1204,389,PAPER,27)
    p.rect(452,184,2,313,"D8E0F4")
    p.text(80,204,"全年用量   /   TOKENS" if a.k=="tokens" else "全年记录   /   RECORDS",25,SLATE,3)
    p.text(75,272,cover_number(a.total),91,COBALT,3,limit=342,track=-26)
    cover_partner(p,art,a)
    cover_trend(p,a)
    draw_credit(p,584,WHITE,AQUA)
    return p


def square(a,i,canvas=None):
    title,bg=[
        (year_title(a.nickname,short=True),COBALT),("我和 AI 的日常",ICE),("最佳搭子" if a.pair else "我的 AI 入口",PEACH),
        ("常用模型",PAPER),("用量最高的月份",COBALT),("常用客户端",PAPER),
        ("模型厂商",PEACH),("每季最常用的模型",ICE),("平均每个活跃日",COBALT)
    ][i-1]
    p=Art(a,bg,h=984 if canvas is not None else 1080,canvas=canvas)
    p.head(title,i)
    if i==1:
        p.number(61,313,a.total,size=204)
        p.text(68,505,"全年 "+a.unit+" 用量" if a.k=="tokens" else "全年使用记录",44,WHITE)
        p.waves(722)
        p.text(68,889,a.dates,33,WHITE,"e")
    elif i==2:
        p.number(64,308,a.days,"天",198,COBALT)
        p.text(68,508,"每月活跃天数",40)
        p.activity(578)
    elif i==3:
        if a.pair:
            v,c,m,n=a.pair
            offset=p.im.partner_logos(v,c,66,329,67)
            p.text(66+offset,306,v+" · "+c,58,NAVY,"n",945-offset)
            p.text(62,398,m,108,COBALT,"n",948)
            p.text(66,536,short(n)+" "+a.unit+"，占全年 "+percent(n/a.total),42)
            p.rings(540,768,.81)
        else:
            p.ranking("client",338)
    elif i in (4,6):
        p.text(67,289,"占全年 "+a.unit+" 的比例" if a.k=="tokens" else "占全年使用记录的比例",37,SLATE,"r")
        p.ranking("model" if i==4 else "client",378,115)
    elif i==5:
        p.text(64,307,str(a.peak+1)+" 月",126,SUN)
        p.text(1014,347,short(max(a.months))+" "+a.unit,60,WHITE,"n",540,"right")
        p.chart(842,334)
    elif i==7:
        p.text(67,292,"全年 "+a.unit+" 占比" if a.k=="tokens" else "全年使用记录占比",39,SLATE,"r")
        p.donut(282,635,218,"vendor")
    elif i==8:
        p.text(68,289,"按各季度的 "+("Token 用量" if a.k=="tokens" else "使用记录数")+" 排名",36,SLATE,"r")
        for j,(m,n) in enumerate(a.quarters):
            y=389+j*136
            p.text(66,y,"Q"+str(j+1),52,COBALT,"n")
            mark=brand_id("model",m,a.makers.get(m))
            p.im.logo(mark,218,y+27,56,False)
            left=263 if mark else 189
            p.text(left,y+4,m or "—",50,NAVY,"n",1012-left)
            if n:
                p.text(left,y+69,short(n)+" "+a.unit,33,SLATE,"e")
    elif i==9:
        p.number(64,312,a.avg,size=175,c=AQUA)
        p.text(67,486,a.unit,48)
        for j in range(18):
            p.star(903,605,226-9*j,COBALT if j%2 else SUN)
        p.text(68,747,"你的最佳搭子是谁？",54,WHITE,limit=890)
        p.text(69,844,f"用 {SKILL_NAME} 生成你的 AI 年报",39,WHITE)
    if canvas is None:
        p.sign()
    return p.im


def poster(a):
    p=Art(a,PAPER,3240)
    p.rect(0,0,1080,685,COBALT)
    p.star(92,81,26,SUN)
    p.text(140,62,str(a.year)+"  /  AI YEAR IN REVIEW",34,WHITE,"e")
    p.text(1014,64,"模拟数据" if a.demo else SKILL_NAME,34,WHITE,"e",align="right")
    p.text(62,163,year_title(a.nickname,short=True),92,WHITE,limit=950)
    p.text(66,318,"全年 Token 用量" if a.k=="tokens" else "全年使用记录",39,WHITE)
    p.number(62,404,a.total,size=174,c=WHITE)
    p.text(68,595,a.dates,34,"D3DFFF","e")
    for j in range(16):
        p.star(949,468,173-j*9,COBALT if j%2 else AQUA)
    p.text(64,753,"活跃天数",39,SLATE)
    p.text(64,834,f"{a.days} 天",78,COBALT)
    p.text(526,753,"活跃日均用量",39,SLATE)
    p.text(526,834,short(a.avg)+" "+a.unit,72,NAVY,"n",490)
    p.rect(0,984,1080,387,PEACH)
    if a.pair:
        v,c,m,n=a.pair
        p.text(65,1040,"最佳搭子",46,NAVY)
        offset=p.im.partner_logos(v,c,65,1150,54)
        p.text(65+offset,1130,v+" · "+c,50,NAVY,"n",610-offset)
        p.text(62,1214,m,80,COBALT,"n",637)
        p.rings(859,1182,.44)
    else:
        p.text(65,1060,"使用记录",48,NAVY)
        p.text(65,1180,f"{a.records:,} 条",76,COBALT)
        p.rings(835,1182,.46)
    p.text(64,1442,"常用模型",58)
    p.text(1014,1463,"全年 "+a.unit+" 占比" if a.k=="tokens" else "全年使用记录占比",34,SLATE,align="right")
    p.ranking("model",1559,96)
    p.rect(0,2070,1080,580,COBALT)
    p.text(64,2135,"全年趋势",58,WHITE)
    p.text(1014,2152,str(a.peak+1)+" 月最高，"+short(max(a.months))+" "+a.unit,37,WHITE,limit=602,align="right")
    p.chart(2522,235)
    for dim,x,title in [("vendor",65,"模型厂商"),("client",578,"客户端")]:
        p.text(x,2719,title,49)
        for j,(name,v) in enumerate(a.ranks[dim][:4] or [("其他",a.total)]):
            y=2821+j*68
            p.im.logo(brand_id(dim,name),x+19,y+15,39,False)
            p.text(x+52,y,name,35,NAVY,"n",213)
            p.text(x+430,y,percent(v/a.total),35,COBALT,"n",153,"right")
    p.sign()
    return p.im


def mac_pages(a):
    yield "cover.png",annual_cover(a)
    preview=Poster(1096,WHITE,1096)
    for i in range(9):
        yield f"moments/{i+1:02d}.png",square(a,i+1)
        # Keep the 8 px gutters, replacing nine tiny credits with one readable line.
        preview.frame(368*(i%3),336*(i//3),1/3)
        square(a,i+1,canvas=preview)
    preview.frame()
    preview.rect(0,1008,1096,88,NAVY)
    draw_credit(preview,1050,WHITE,AQUA)
    yield "preview.png",preview
    yield "annual.png",poster(a)


def export(data,out):
    out=Path(out)
    out.mkdir(parents=True,exist_ok=True,mode=0o700)
    target=out/"share"
    if target.exists() or target.is_symlink():
        raise FileExistsError
    a=Annual(data)
    with TemporaryDirectory(dir=out) as temp:
        dest=Path(temp)/"share"
        (dest/"moments").mkdir(parents=True)
        for name,canvas in mac_pages(a):
            if canvas.missing:
                raise ValueError("missing chart glyphs")
            canvas.save(dest/name)
        if target.exists() or target.is_symlink():
            raise FileExistsError
        dest.rename(target)


if __name__=="__main__":
    import argparse
    from replay import load_replay
    cli=argparse.ArgumentParser(description="从已有年度汇总生成分享图片")
    cli.add_argument("summary",type=Path)
    cli.add_argument("out",type=Path)
    cli.add_argument("--nickname","--name",help="公开昵称，最多 8 个汉字或 14 个英文字母，超长加 ...，传空字符串可移除")
    options=cli.parse_args()
    try:
        report=load_replay(options.summary.expanduser())
        set_nickname(report,options.nickname,cli)
        export(report,options.out.expanduser())
    except (OSError,ValueError,KeyError,TypeError,IndexError,AttributeError,OverflowError,RecursionError):
        cli.error("请检查年度汇总文件并使用全新的分享目录")
