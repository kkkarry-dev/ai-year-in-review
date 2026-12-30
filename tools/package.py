"""Create distribution files from a whitelist. No usage data or test artifacts."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import hashlib
import sys
import build_mac

ROOT = build_mac.ROOT
files = ["README.md","SKILL.md","macOS.command","Windows.cmd","agents/openai.yaml","references/office-template.csv",
         "references/creation-template.csv","references/guide.zh-CN.md","references/guide.en.md",
         "assets/cover.png","assets/annual.png","assets/preview.png","assets/brands.png",
         "references/brand-licenses.txt","scripts/brand_assets.py","scripts/brands.py",
         "references/sources.md","scripts/review.py","scripts/stores.py","scripts/sources.py","scripts/gravity.py","scripts/domestic.py",
         "scripts/adapters.py","scripts/generation.py","scripts/agent_usage.py","scripts/metrics.py","scripts/catalogs.py","scripts/report.html","scripts/start.py",
         "scripts/lettering.py","scripts/name_letters.py","scripts/poster.py","scripts/sharing.py","scripts/share.py","scripts/replay.py"]
if __name__ == "__main__":
    dest = Path(sys.argv[1])
    dest.mkdir(parents=True,exist_ok=True)
    build_mac.build(dest/"AI-Year-Mac.command")
    with ZipFile(dest/"ai-year-in-review.zip","w",compression=ZIP_DEFLATED) as bundle:
        manifest=[]
        for name in files:
            bundle.write(ROOT/name, "ai-year-in-review/"+name)
            manifest.append(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()+"  "+name+"\n")
        bundle.writestr("ai-year-in-review/SHA256SUMS","".join(manifest))
    with ZipFile(dest/"ai-year-in-review.zip") as bundle:
        assert bundle.testzip() is None
        assert all(bundle.read("ai-year-in-review/"+name)==(ROOT/name).read_bytes() for name in files)
    with (dest/"SHA256SUMS").open("w",encoding="utf8",newline="\n") as sums:
        for name in ("AI-Year-Mac.command","ai-year-in-review.zip"):
            sums.write(hashlib.sha256((dest/name).read_bytes()).hexdigest()+"  "+name+"\n")
