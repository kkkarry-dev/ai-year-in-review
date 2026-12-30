import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which("zsh"), "zsh unavailable")
class MacSingle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "中文 测试"
        self.home.mkdir()
        self.command = self.home / "AI-Year-Mac.command"
        self.assertTrue((ROOT/"tools/build_mac.py").is_file(), "Standalone build tool required")
        subprocess.run([sys.executable, str(ROOT/"tools/build_mac.py"), str(self.command)], check=True)
        self.report = self.home / "AI-Year-in-Review"
        self.log = self.home / ".claude/projects/secret-name/session.jsonl"
        self.log.parent.mkdir(parents=True)
        self.log.write_text(json.dumps(dict(type="assistant",timestamp="2026-05-06",message={
            "id":"private-id","model":"qwen3-coder","usage":{"input_tokens":11,"output_tokens":6},
            "content":"SECRET_PROMPT"})))

    def launch(self, *args, answer=""):
        env = dict(HOME=str(self.home), PATH=os.environ["PATH"], LANG="en_US.UTF-8")
        result = subprocess.run(["zsh",str(self.command), *args],cwd=self.home,env=env,
                                input=answer,encoding="utf8",capture_output=True,timeout=60)
        self.assertEqual(result.returncode,0,result.stderr+result.stdout)
        for f in self.report.rglob("*"):
            if f.is_file():
                for private in ("SECRET_PROMPT","secret-name","private-id"):
                    self.assertNotIn(private.encode(),f.read_bytes())
        self.assertNotIn("SECRET_PROMPT",result.stdout)

    def test_interactive_report(self):
        self.launch(answer="2026 Karry\nn\n")
        d=json.loads(next(self.report.glob("*/summary.json")).read_text(encoding="utf8"))
        self.assertEqual(d["nickname"],"Karry")
        self.assertEqual(d["totals"]["tokens"],17)
        self.assertEqual(d["vendors"][0]["vendor"],"阿里巴巴")
        self.assertIn("qwen3-coder",next(self.report.glob("*/report.html")).read_text(encoding="utf8"))
        self.assertTrue(list(self.report.glob("*/share/moments/09.png")))
        self.assertTrue(list(self.report.glob("coverage-*.json")))

    def test_native_zsh_only_inventory(self):
        self.log.write_text("malformed-private-data")
        self.launch("--inventory")
        inventory=next(self.report.glob("coverage-*.txt")).read_text(encoding="utf8")
        self.assertIn("Claude Code",inventory)
        self.assertIn("1",inventory)
        self.assertNotIn("malformed-private-data",inventory)
        self.assertFalse(list(self.report.glob("*/report.html")))

    def test_inventory_exit(self):
        self.launch(answer="q\n")
        self.assertTrue(list(self.report.glob("coverage-*.json")))
        self.assertFalse(list(self.report.glob("*/report.html")))

    def test_mixed_web_import(self):
        p=self.home/"项目 导出.csv"
        p.write_text("生成时间,平台,模型名称,任务状态,任务ID\n2026-05-01,LibTV,HappyWan Prime,已完成,PRIVATE-job\n",encoding="utf8")
        self.launch(answer=f"i\n'{p}'\n\n2026\nn\n")
        d=json.loads(next(self.report.glob("*/summary.json")).read_text(encoding="utf8"))
        self.assertEqual(d["coverage"]["LibTV"]["records"],1)
        self.assertEqual(d["totals"]["tokens"],17)
        self.assertEqual(d["totals"]["records"],2)
        self.assertNotIn("PRIVATE-job",str(d))

    def test_launcher_structural_scan(self):
        self.launch(answer="d\n")
        files=list(self.report.glob("*/formats.json"))
        self.assertEqual(len(files),1)
        self.assertNotIn("qwen3-coder",files[0].read_text(encoding="utf8"))

    def test_cli_flags_allow_local_import(self):
        self.launch("--input",str(self.log),"--year","2026","--out",str(self.report))
        self.assertTrue((self.report/"report.html").is_file())
