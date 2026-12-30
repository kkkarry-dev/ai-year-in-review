import gzip
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import unittest

import test_review as core


class Platforms(unittest.TestCase):
    setUp, put = core.Review.setUp, core.Review.put
    run_cli, read = core.Review.run_cli, core.Review.read

    def test_mac_and_windows_profiles_and_desktop(self):
        for i, parent in enumerate(("Library/Application Support", "AppData/Roaming")):
            self.put(parent+"/Claude/local-agent-mode-sessions/account/中文 用户/projects/one/session.jsonl",
                     dict(timestamp=core.T, type="assistant", message=dict(id=str(i),model="claude-4",
                          usage=dict(input_tokens=15, output_tokens=2+i))))
            self.put(parent+"/Code/User/profiles/a b/globalStorage/saoudrizwan.claude-dev/tasks/a/ui_messages.json",
                     [dict(type="say",say="api_req_started",ts=core.S,text=json.dumps(dict(
                           tokensIn=4, tokensOut=3+i, modelId="qwen3")))])
        d = self.read()
        self.assertEqual(d["totals"]["tokens"], 50)
        self.assertEqual(d["files"]["Claude Desktop"], 2)
        self.assertEqual(d["files"]["Cline"], 2)

    def test_utf8_bom_timestamp_and_redirected_roaming(self):
        custom = self.home/"云盘 账户"
        self.put("云盘 账户/Code/User/globalStorage/kilocode.kilo-code/tasks/id/ui_messages.json",
                 [dict(type="say",say="api_req_started",ts=core.S,text=json.dumps(
                      dict(tokensIn=6, tokensOut=4, modelId="qwen3")))])
        self.put(".codex/sessions/a.jsonl",dict(type="turn_context",payload=dict(model="gpt-5")),
                 dict(type="event_msg",timestamp="2025-01-15T16:00:00.123456789Z",
                      payload=dict(type="token_count",info={"last_token_usage":{"total_tokens":7}})))
        env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home), APPDATA=str(custom),
                   CODEX_HOME=str(self.home/".codex"))
        r = subprocess.run([sys.executable,str(core.CLI),"--year","2025","--tz","+08:00","--out",str(self.out)],
                           cwd=self.home,env=env,capture_output=True,encoding="utf8")
        self.assertEqual(r.returncode,0,r.stderr)
        d = json.loads((self.out/"summary.json").read_text(encoding="utf8"))
        self.assertEqual(d["periods"][1]["tokens"],17)

    def test_gzip_archives(self):
        path = self.home / ".codex/archived_sessions/group/1.jsonl.gz"
        path.parent.mkdir(parents=True)
        payload = dict(type="token_count",info={"last_token_usage":{"total_tokens":35}})
        with gzip.open(path,"wt",encoding="utf8") as f:
            f.write(json.dumps(dict(type="event_msg",timestamp=core.T,payload=payload)))
        self.assertEqual(self.read()["totals"]["tokens"],35)

    @unittest.skipUnless(importlib.util.find_spec("zstandard"), "Optional zstandard fixture")
    def test_zstd_archives(self):
        import zstandard
        path = self.home / ".codex/sessions/group/1.jsonl.zst"
        path.parent.mkdir(parents=True)
        payload = dict(type="token_count",info={"last_token_usage":{"total_tokens":40}})
        raw = json.dumps(dict(type="event_msg",timestamp=core.T,payload=payload))
        path.write_bytes(zstandard.compress(raw.encode()))
        self.assertEqual(self.read()["totals"]["tokens"],40)

    @unittest.skipUnless(shutil.which("zsh"), "zsh unavailable")
    def test_launcher_with_spaces_in_home_and_in_project(self):
        self.put(".claude/projects/test/1.jsonl", dict(type="assistant",timestamp=core.T,
                 message=dict(model="claude-4",usage=dict(input_tokens=5,output_tokens=3))))
        folder = self.home / "下载 1" / "ai-year-in-review"
        shutil.copytree(core.CLI.parent,folder/"scripts")
        shutil.copy(core.CLI.parents[1]/"macOS.command",folder)
        env = dict(os.environ,HOME=str(self.home),CLAUDE_CONFIG_DIR=str(self.home/".claude"))
        r = subprocess.run(["zsh",str(folder/"macOS.command")],env=env,input="2025\nn\n\n",
                           cwd=self.home,capture_output=True,encoding="utf8",timeout=20)
        self.assertEqual(r.returncode,0,r.stderr+r.stdout)
        reports=list((self.home/"AI-Year-in-Review").glob("*/summary.json"))
        self.assertEqual(len(reports),1)
        self.assertEqual(json.loads(reports[0].read_text(encoding="utf8"))["totals"]["tokens"],8)

    def test_inventory_only_reports_known_names_never_paths_or_prompts(self):
        self.put("Applications/Cursor.app/Contents/Info.plist","DO_NOT_READ")
        self.put("Applications/Private Client.app/Contents/Info.plist","DO_NOT_READ")
        self.put("AppData/Roaming/CherryStudio/other.txt","DO_NOT_READ")
        self.put(".claude/projects/private/session.jsonl","NOT VALID JSON")
        output=self.run_cli("--home", str(self.home), "--discover")
        self.assertEqual(set(json.loads(output)["app_hints"]),{"Cursor","Cherry Studio"})
        self.assertNotIn(str(self.home),output)
        self.assertNotIn("malformed",output)
        self.assertNotIn("DO_NOT_READ",output)
        self.assertEqual(set(json.loads(output)["needs_export"]),{"Cursor","Cherry Studio"})

    def test_candidate_and_associated_app_detection_without_guessing_usage(self):
        self.put("Applications/Qoder.app/Info.plist","DO_NOT_READ")
        self.put("Applications/Orca.app/Info.plist","DO_NOT_READ")
        self.put("Applications/Trae.app/Info.plist","DO_NOT_READ")
        self.put("Applications/Visual Studio Code.app/Info.plist","DO_NOT_READ")
        self.put(".qoder/projects/p/january.jsonl","NOT JSON")
        self.put("Library/Application Support/orca/agent-session-domain.db","NOT SQLITE")
        output=json.loads(self.run_cli("--home",str(self.home),"--discover"))
        self.assertEqual(output["needs_export"],["Trae"])
        self.assertEqual(output["files"]["Qoder CLI"],1)
        self.assertEqual(output["files"]["Orca"],1)
        self.assertEqual(output["diagnostics"],{})

    def test_windows_and_linux_qoder_history(self):
        for parent,uid in (("AppData/Roaming","a"),(".config","b")):
            self.put(parent+"/Qoder/SharedClientCache/cli/archived_sessions/x/old.jsonl",
                     dict(role="assistant",id=uid,model="qwen3",created_at=core.S,parts=[]))
        d=self.read()
        self.assertEqual(d["coverage"]["Qoder IDE"]["records"],2)
        self.assertIsNone(d["totals"]["tokens"])
