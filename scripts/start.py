"""Local launcher shared by Finder and Windows Explorer."""
import sys
import json
import shlex
import os
from datetime import datetime
from pathlib import Path

if sys.version_info < (3, 9):
    sys.exit("需要 Python 3.9 或更高版本。请从 python.org 安装新版 Python。")

import review
from collections import Counter
from sources import app_hints, discover, needs_export, gravity_inventory


def start():
    print("\n我的 AI 使用年报  /  本地离线版\n")
    diag = Counter()
    print("正在检查常用客户端的会话目录，只显示候选文件数量……")
    files, counts = discover(None, True, [], diag)
    for client, count in counts.items():
        if count:
            print(f"  {client:<20} {count:,} 个文件")
    print("未找到文件的入口", "、".join(c for c, n in counts.items() if not n) or "无")
    hints = app_hints()
    ag=gravity_inventory(files)
    print(f"  Antigravity  会话库 {ag['databases']}，文本日志 {ag['transcripts']}，旧格式 {ag['legacy']}")
    if hints:
        print("检测到以下应用目录（不代表已计入报告）", "、".join(hints))
    exports = needs_export(hints,counts)
    if exports:
        print("这些应用自身的用量需单独导入，编辑器扩展另计", "、".join(exports))
    inventory_dir = Path.home() / "AI-Year-in-Review"
    inventory_dir.mkdir(mode=0o700, exist_ok=True)
    inventory_path = inventory_dir / datetime.now().strftime("coverage-%Y%m%d-%H%M%S-%f.json")
    with inventory_path.open("x", encoding="utf8") as f:
        json.dump(dict(files=counts, app_hints=hints, needs_export=exports, diagnostics=diag,antigravity=ag), f, ensure_ascii=False, indent=2)
    print(f"仅含应用名、候选文件数与检查诊断的清单已保存到 {inventory_path}")
    if any(key.startswith("permission/") for key in diag):
        print("部分位置缺权限（Operation not permitted），已跳过。可以使用获准的本地导出补充。")
    if not files:
        print("没找到可识别的会话文件。选择年份仍会生成覆盖清单。网页聊天和 Cursor 用量可用 --input 导入。")
    now = datetime.now()
    print(f"可在年份后加公开昵称，例如 {now.year} Karry。只填年份时，标题用「我的」。")
    print("昵称最多显示 8 个汉字或 14 个英文字母，超出部分用 ... 代替。")
    choice = input(f"\n要统计哪一年？回车选择 {now.year}，输入 i 合并导出文件，d 仅做格式诊断，q 退出  ").strip()
    extra=[]
    if choice.lower()=="i":
        raw=input("请粘贴一份用量表或导出文件的路径，也可拖入文件后回车  ").strip()
        try:
            path=Path(raw.strip('"')).expanduser()
            if os.name!="nt" and not path.is_file():
                parts=shlex.split(raw)
                if len(parts)==1:
                    path=Path(parts[0]).expanduser()
            if not path.is_file() or path.is_symlink():
                print("没有找到可读的普通文件，请检查路径。")
                return 2
        except (OSError,ValueError):
            print("文件路径无法读取，请检查路径。")
            return 2
        extra=["--local","--input",str(path)]
        tag=input("文件中有客户端或混合多个来源时直接回车。单一来源可输入 Cursor、Grok、Meta AI、文心AI、LibTV 或 百度搭子  ").strip()
        if tag:
            extra.extend(("--as-client",tag))
        choice=input(f"统计年份，可在年份后加公开昵称，例如 {now.year} Karry，回车选择 {now.year}  ").strip()
    if choice.lower() == "q":
        return 0
    if choice.lower() == "d":
        out = inventory_dir / now.strftime("formats-%Y%m%d-%H%M%S-%f")
        result = review.main(["--diagnose", "--out", str(out)])
        if result == 0:
            print("本地诊断已保存到", out / "formats.json")
        return result
    year,*nickname=(choice or str(now.year)).split(maxsplit=1)
    if nickname:
        extra.append("--nickname="+nickname[0])
    if len(year) != 4 or not year.isascii() or not year.isdigit():
        print("请输入四位年份。")
        return 2
    out = inventory_dir / (year + now.strftime("-%Y%m%d-%H%M%S-%f"))
    print("正在本地生成，记录多时可能需要几分钟……", flush=True)
    result = review.main(["--year", year, "--out", str(out),*extra])
    if result in (0,3):
        summary=json.loads((out/"diagnostics.json").read_text(encoding="utf8"))
        harness=summary["coverage"].get("DeepSeek Harness")
        if harness and (harness["files"] or harness["records"]):
            value=f"{harness['tokens']:,} Token" if harness['tokens'] is not None else "Token 未知"
            print(f"\nDeepSeek Harness (dsh) · {harness['status']} · {harness['records']} 条记录 · {value}")
        item=summary["coverage"].get("Antigravity")
        if item:
            value=f"{item['tokens']:,} Token" if item['tokens'] is not None else "Token 未知"
            print(f"\nAntigravity · {item['status']} · {item['records']} 条记录 · {value}")
            if ag["legacy"]:
                print("旧版 .pb 仅作文件提示。如果有可用的用量导出，可以补充导入。")
            if not item["records"] and ag["databases"]:
                print("本年度没有可计入的会话库记录。请核对年份、权限和数据库格式。")
    if result == 3:
        print("逐月覆盖清单已保存在", out / "monthly-coverage.csv")
    if result == 0:
        report = out / "report.html"
        print(f"\n报告已保存在 {report}")
        print("在「用量分布」下方打开「查看全部客户端」，可查找 Antigravity 等入口的统计情况。")
        print("年报横幅、手机长图、九张独立方图和拼版预览已保存在",out/"share")
        print("网页和未保存在本机的用量需另行导入。分享前请核对日期、模型别名与来源。")
        if input("用默认浏览器打开报告？回车打开，输入 n 跳过  ").strip().lower() in ("", "y", "yes"):
            import webbrowser
            webbrowser.open(report.as_uri())
    return result


if __name__ == "__main__":
    try:
        sys.exit(review.main(sys.argv[1:]) if len(sys.argv) > 1 else start())
    except (EOFError, KeyboardInterrupt):
        print("\n已退出。")
