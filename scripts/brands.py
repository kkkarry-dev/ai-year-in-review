"""Resolve trusted offline artwork from the report's existing display identities."""
from base64 import b64decode, b64encode
from functools import lru_cache
import re
import struct
import zlib

from brand_assets import BRAND_DATA, BRAND_SIDE
from metrics import VENDORS

VENDOR_MARKS = {
    "OpenAI":"openai", "Anthropic":"anthropic", "Google":"google", "月之暗面":"moonshot",
    "阿里巴巴":"alibaba", "DeepSeek":"deepseek", "智谱":"zhipu", "字节跳动":"bytedance",
    "MiniMax":"minimax", "腾讯":"tencent", "百度":"baidu", "阶跃星辰":"stepfun",
    "小米":"xiaomi", "零一万物":"zeroone", "百川智能":"baichuan", "科大讯飞":"iflytekcloud",
    "Meta":"meta", "Cursor":"cursor", "Mistral AI":"mistral", "xAI":"xai", "Cohere":"cohere",
    "Amazon":"amazon", "快手":"kuaishou", "Runway":"runway", "Pika":"pika", "Luma AI":"luma",
}

# Exact client names. A family or parent mark identifies related clients when
# there is no distinct app logo in the collection. Never infer model use here.
CLIENT_MARKS = {name:mark for mark,aliases in {
    "openai":"ChatGPT", "codex":"Codex", "opencode":"OpenCode", "pi":"Pi",
    "claude":"Claude Desktop|Claude.ai", "claudecode":"Claude Code|Claude VS Code|Claude Code 日汇总|Claude Code 插件|Claude Code (VS Code)",
    "qoder":"Qoder|Qoder CLI|Qoder Desktop|Qoder IDE|QoderWork", "qwen":"Qwen Code|千问办公|QwenWorkCN|通义千问|QwenPaw",
    "kimi":"Kimi|Kimi CLI|Kimi Code|Kimi Work", "workbuddy":"WorkBuddy", "codebuddy":"CodeBuddy",
    "antigravity":"Antigravity", "geminicli":"Gemini CLI", "gemini":"Gemini 网页", "google":"Google Flow",
    "githubcopilot":"Copilot CLI", "kilocode":"Kilo CLI|Kilo Code", "openclaw":"OpenClaw",
    "hermesagent":"Hermes", "roocode":"Roo Code", "cline":"Cline", "deepseek":"DeepSeek Harness|DeepSeek 网页",
    "cherrystudio":"Cherry Studio", "trae":"Trae|TRAE CLI", "cursor":"Cursor", "openrouter":"OpenRouter",
    "ollama":"Ollama", "grok":"Grok|Grok Build", "metaai":"Meta AI", "zhipu":"ZCode",
    "alibaba":"通义灵码|通义万相|HappyWan", "dingtalk":"钉钉|钉钉 AI|悟空 Wukong", "lark":"飞书|飞书 Aily",
    "baidu":"百度搭子", "wenxin":"百度文心", "jimeng":"即梦", "volcengine":"火山方舟", "bailian":"阿里云百炼",
    "kling":"可灵", "hailuo":"海螺 AI", "vidu":"Vidu", "runway":"Runway", "pika":"Pika",
    "pixverse":"PixVerse", "sora":"Sora", "bytedance":"Seedance", "yuanbao":"腾讯元宝",
    "tencentdocs":"腾讯文档", "qingyan":"智谱清言", "doubao":"豆包|豆包办公", "coze":"扣子|扣子空间",
    "libtv":"LibTV", "wps":"WPS AI", "iflow":"iFlow CLI",
    "spark":"讯飞星火",
}.items() for name in aliases.split("|")}

# A family icon must belong to the reported vendor. Other known families
# (e.g. GPT or Seedance) use the maker's own mark.
MODEL_MARKS = {
    "OpenAI":[("sora","sora"),("codex","codex")],
    "Anthropic":[("claude","claude")],
    "Google":[("gemini","gemini"),("gemma","gemma")],
    "月之暗面":[("kimi","kimi")],
    "阿里巴巴":[("qwen|qwq|qvq|千问|通义千问","qwen")],
    "智谱":[("cogvideox?","cogvideo"),("glm|chatglm","chatglm")],
    "字节跳动":[("doubao|豆包","doubao"),("jimeng|即梦","jimeng")],
    "腾讯":[("hunyuan|混元","hunyuan")], "百度":[("wenxin|文心|ernie","wenxin")],
    "小米":[("mimo|小米mimo","xiaomimimo")], "零一万物":[("yi","yi")],
    "科大讯飞":[("讯飞星火|星火|spark","spark")], "xAI":[("grok","grok")],
    "快手":[("kling|可灵","kling")], "MiniMax":[("(?:minimax[-_ ])?hailuo|海螺","hailuo")],
    "生数科技":[("vidu","vidu")], "爱诗科技":[("pixverse","pixverse")],
}


def model_vendors(series):
    """A model label may be ambiguous after aggregation across providers."""
    seen={}
    for row in series:
        seen.setdefault(row["model"],set()).add(row["vendor"])
    return {name:maker for name,makers in seen.items() if name!="其他" and len(makers)==1
            for maker in makers if maker in VENDORS}


def brand_id(dim,name,maker=None):
    if dim=="client":
        return CLIENT_MARKS.get(name)
    if dim=="vendor":
        return VENDOR_MARKS.get(name)
    if dim!="model" or not name or name=="其他" or not maker:
        return None
    for pattern,key in MODEL_MARKS.get(maker,()):
        if re.match(pattern,name,re.I):
            return key
    return VENDOR_MARKS.get(maker)


def png_chunk(key,content):
    return struct.pack(">I",len(content))+key+content+struct.pack(">I",zlib.crc32(key+content))


@lru_cache(maxsize=128)
def brand_png(key):
    """Reuse the compiled RGBA data as-is for a self-contained HTML report."""
    header=struct.pack(">IIBBBBB",BRAND_SIDE,BRAND_SIDE,8,6,0,0,0)
    data=(b"\x89PNG\r\n\x1a\n"+png_chunk(b"IHDR",header)
          +png_chunk(b"IDAT",b64decode(BRAND_DATA[key]))+png_chunk(b"IEND",b""))
    return b64encode(data).decode("ascii")


def report_brands(view):
    makers=model_vendors(view["series"])
    catalog={"png":{}}
    for dim in ("client","model","vendor"):
        labels=dict.fromkeys(r[dim] for r in view[dim+"s"])
        if dim=="client":
            labels.update(dict.fromkeys(view.get("coverage") or {}))
        catalog[dim]={}
        for name in labels:
            maker=makers.get(name) if dim=="model" else None
            key=brand_id(dim,name,maker)
            if key:
                catalog[dim][name]=[key,maker or name]
                catalog["png"][key]=brand_png(key)
    return catalog


@lru_cache(maxsize=256)
def brand_pixels(key,side):
    """Downsample in premultiplied alpha so fine coloured edges stay clean."""
    raw=zlib.decompress(b64decode(BRAND_DATA[key]))
    stride=1+4*BRAND_SIDE
    # Integer overlap weights for a box filter, including fractional edge pixels.
    spans=[]
    for i in range(side):
        start,end=i*BRAND_SIDE,(i+1)*BRAND_SIDE
        spans.append([(j,min(end,(j+1)*side)-max(start,j*side))
                      for j in range(start//side,(end-1)//side+1)])
    out=bytearray()
    area=BRAND_SIDE**2
    for ys in spans:
        for xs in spans:
            r=g=b=a=0
            for y,wy in ys:
                for x,wx in xs:
                    pos=1+stride*y+4*x
                    weight=raw[pos+3]*wx*wy
                    r+=raw[pos]*weight
                    g+=raw[pos+1]*weight
                    b+=raw[pos+2]*weight
                    a+=weight
            if a:
                out.extend(((r+a//2)//a,(g+a//2)//a,(b+a//2)//a,(a+area//2)//area))
            else:
                out.extend(b"\0\0\0\0")
    return bytes(out)
