"""Build GitHub artwork from the built-in example only. Never inspect user logs."""
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from poster import Poster
from brands import brand_id
from share import Annual, Art, AQUA, COBALT, NAVY, PAPER, SLATE, SUN, WHITE, annual_cover
from sharing import draw_credit


def cover(report):
    if not report.get("demo"):
        raise ValueError("Only the bundled sample can be used as artwork.")
    return annual_cover(Annual(report))


def brand_guide(report):
    """Illustrate real combinations from the demo, never join unrelated rankings."""
    if not report.get("demo"):
        raise ValueError("Only the bundled sample can be used as artwork.")
    examples = [
        ("gpt-6.1-sol","Codex"), ("claude-sonnet-4","Claude Code"), ("gemini-3-pro","Antigravity"),
        ("qwen3-coder","OpenCode"), ("Kimi-K3","Kimi Code"), ("DeepSeek-V4-Pro","DeepSeek Harness"),
        ("GLM-5.1","Qoder IDE"), ("ERNIE-5.0","百度搭子"), ("doubao-1.5-pro","TRAE CLI"),
        ("Grok-4.5","Hermes"), ("Muse Spark","OpenClaw"), ("Composer 1.5","Cursor"),
        ("Seedance 2.0","LibTV"), ("HappyWan Prime","LibTV")
    ]
    makers = {(r["model"],r["client"]):r["vendor"] for r in report["display"]["series"]}
    p=Poster(1680,PAPER)
    art=Art(None,PAPER,p.height,canvas=p)
    p.rect(0,0,1080,240,COBALT)
    art.star(77,61,23,SUN)
    p.text(120,60,str(report["year"])+"  /  AI YEAR IN REVIEW",32,WHITE,3)
    p.text(1026,60,"模拟数据   /   DEMO",28,WHITE,3,"right")
    p.text(52,160,"模型来自哪里？",74,WHITE)
    columns=[(54,357,"模型","MODEL"),(430,246,"厂商","PROVIDER"),(698,328,"客户端","CLIENT")]
    for x,_,name,en in columns:
        w=p.text(x,299,name,34,NAVY)
        p.text(x+w+14,303,en,22,SLATE,3)
    for i,(model,client) in enumerate(examples):
        vendor=makers[model,client]
        y=382+i*86
        p.rect(54,y-43,972,2,"DDE4F4")
        for (x,width,_,_),dim,label in zip(columns,("model","vendor","client"),(model,vendor,client)):
            p.logo(brand_id(dim,label,vendor),x+22,y,44,False)
            p.text(x+58,y,label,32,NAVY,3,limit=width-58)
    p.rect(0,1560,1080,120,NAVY)
    draw_credit(p,1618,WHITE,AQUA)
    if p.missing:
        raise ValueError(p.missing)
    return p


def main():
    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    with TemporaryDirectory() as tmp:
        out = Path(tmp) / "example"
        subprocess.run([sys.executable, "-B", "-S", str(ROOT / "scripts/review.py"),
                        "--demo-extended", "--year", "2026", "--nickname", "Karry",
                        "--tz", "+08:00", "--out", str(out)],
                       check=True, stdout=subprocess.DEVNULL)
        report = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        cover(report).save(out / "cover.png")
        brand_guide(report).save(out / "brands.png")
        for name in ("preview.png", "annual.png"):
            shutil.copyfile(out / "share" / name, assets / name)
        shutil.copyfile(out / "cover.png", assets / "cover.png")
        shutil.copyfile(out / "brands.png", assets / "brands.png")


if __name__ == "__main__":
    main()
