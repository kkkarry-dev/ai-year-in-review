"""Integration fixtures are synthetic. Only Python's standard library is required."""
import csv
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "scripts" / "review.py"
T = "2025-01-15T16:00:00Z"
S = 1736956800000


class Review(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.out = self.home / "report"

    def put(self, path, *rows):
        p = self.home / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(r if isinstance(r, str) else json.dumps(r) for r in rows), encoding="utf8")
        return str(p)

    def run_cli(self, *args, code=0):
        result = subprocess.run([sys.executable, str(CLI), "--no-share", "--year", "2025",
                                 "--tz", "+08:00", "--out", str(self.out), *args],
                                capture_output=True, encoding="utf8", cwd=self.home)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        return result.stdout

    def read(self, *args):
        if not args or "--local" in args:
            args = ("--home", str(self.home), *args)
        self.run_cli(*args)
        return json.loads((self.out / "summary.json").read_text(encoding="utf8"))

    def test_codex_delta_across_year_repeated_snapshot_and_model_switch(self):
        def count(t, total, last=None):
            info = {"total_token_usage": {"total_tokens": total}}
            if last:
                info["last_token_usage"] = {"total_tokens": last}
            return dict(type="event_msg", timestamp=t, payload=dict(type="token_count", info=info))
        self.put(".codex/sessions/2024/rollout-a.jsonl",
                 dict(type="session_meta", payload={"id": "aa"}),
                 dict(type="turn_context", payload={"model": "gpt-5.4"}),
                 count("2024-12-31T15:59:59Z", 120), count(T, 200),
                 count("2025-01-17", 200, 80), dict(type="turn_context", payload={"model": "gpt-6.3-astra"}),
                 count("2025-12-31T15:59:59Z", 220, 20), count("2025-12-31T16:00:00Z", 240))
        d = self.read()
        self.assertEqual(d["totals"]["tokens"], 100)
        self.assertEqual(d["totals"]["records"], 2)
        self.assertEqual(len(d["periods"]), 24)
        self.assertIsNone(d["periods"][0]["tokens"])
        self.assertEqual(d["periods"][1]["tokens"], 80)
        self.assertEqual(d["periods"][23]["leader"], "gpt-6.3-astra")
        self.assertEqual(d["switches"], [])  # Never infer a transition across a gap

    def test_claude_stream_cache_archives_and_no_prompt_leaks(self):
        def msg(n):
            return dict(timestamp=T, type="assistant", requestId="secret-id",
                        message=dict(id="msg1", role="assistant", model="claude-opus-4",
                                     content="secret-prompt", usage=dict(input_tokens=30,
                                     cache_read_input_tokens=20, cache_creation_input_tokens=5, output_tokens=n)))
        self.put(".claude/projects/a/session.jsonl", msg(2), msg(8), "{broken", msg(2))
        self.put(".claude/projects/b/subagents/agent-1.jsonl", msg(8))
        d = self.read("--local", "--events")
        self.assertEqual((d["totals"]["tokens"], d["totals"]["records"]), (63, 1))
        self.assertEqual(d["diagnostics"]["malformed"], 1)
        self.assertTrue((self.out / "events.csv").exists())
        for f in self.out.iterdir():
            data = f.read_text(encoding="utf8")
            self.assertNotIn("secret-", data)
            self.assertNotIn(str(self.home), data)

    def test_gemini_snapshot_and_qwen_cache_not_additive(self):
        g = dict(id="g", type="gemini", timestamp=T, model="gemma-5.4",
                 tokens=dict(input=40, cached=20, output=9, thoughts=5, tool=1))
        self.put(".gemini/tmp/p/chats/session-a.jsonl", g, {"$set": {"messages": [g]}}, g)
        self.put(".gemini/tmp/p/chats/session-b.json", dict(messages=[dict(g, id="h")]))
        self.put(".qwen/projects/p/chats/archive/b.jsonl",
                 dict(type="assistant", timestamp=T, model="qwen3.7",
                      usageMetadata=dict(promptTokenCount=20, cachedContentTokenCount=10,
                                         candidatesTokenCount=6, thoughtsTokenCount=1)))
        d = self.read()
        self.assertEqual({r["vendor"]: r["tokens"] for r in d["vendors"]}, {"Google": 110, "阿里巴巴": 27})

    def test_kimi_and_pi_and_openclaw(self):
        self.put(".kimi/sessions/p/b/wire.jsonl", dict(timestamp=S / 1000,
                 message=dict(type="StatusUpdate", payload=dict(message_id="x", token_usage=dict(
                     input_other=2, input_cache_read=5, input_cache_creation=1, output=7)))))
        self.put(".kimi-code/sessions/p/b/agents/a/wire.jsonl",
                 dict(type="usage.record", usageScope="turn", time=S, model="kimi-code/kimi-k3",
                      usage=dict(inputOther=4, inputCacheRead=1, inputCacheCreation=0, output=3)))
        for p in (".pi/agent/sessions/p/a.jsonl", ".openclaw/agents/main/sessions/b.jsonl"):
            self.put(p, dict(type="message", timestamp=T, message=dict(role="assistant", provider="openrouter",
                 model="deepseek/deepseek-v3", usage=dict(input=4, output=1, cacheRead=3, cacheWrite=2))))
        d = self.read()
        self.assertEqual(d["totals"]["tokens"], 43)
        self.assertEqual(len(d["clients"]), 4)
        self.assertIn("DeepSeek", [v["vendor"] for v in d["vendors"]])
        self.assertEqual(d["totals"]["unknown_model"], 1)

    def test_opencode_db_json_migration(self):
        msg = dict(role="assistant", modelID="qwen3-coder", providerID="openrouter",
                   tokens=dict(input=10, output=5, reasoning=2, cache={"read": 11, "write": 1}))
        base = ".local/share/opencode/"
        self.put(base+"storage/message/m/msg_1.json", dict(msg, id="msg_1", time=dict(created=S)))
        db = self.home / base / "opencode.db"
        cx = sqlite3.connect(db)
        cx.execute("create table message(id, time_created, data)")
        cx.execute("insert into message values ('msg_1', ?, ?)", (S, json.dumps(msg)))
        cx.commit()
        cx.close()
        before = db.read_bytes()
        self.assertEqual(self.read()["totals"]["tokens"], 29)
        self.assertEqual(db.read_bytes(), before)

    def test_ide_extensions_and_copilot(self):
        for name in ("rooveterinaryinc.roo-cline", "saoudrizwan.claude-dev", "kilocode.kilo-code"):
            self.put(".config/Code/User/globalStorage/"+name+"/tasks/9/ui_messages.json",
                     [dict(type="say", say="api_req_started", ts=S, text=json.dumps(
                         dict(tokensIn=6, tokensOut=3, cacheReads=5, cacheWrites=1, modelId="glm-4.5")))])
        self.put(".copilot/session-state/id/events.jsonl", dict(type="session.shutdown", timestamp=T,
                 data=dict(modelMetrics={"gpt-5": dict(usage=dict(inputTokens=22, outputTokens=1,
                                                                   cacheReadTokens=10))})))
        d = self.read()
        self.assertEqual(len(d["clients"]), 4)
        self.assertEqual(d["totals"]["tokens"], 68)

    def test_chat_exports_missing_tokens(self):
        chat = self.put("chat.json", [dict(mapping={
            "a": dict(message=dict(author=dict(role="assistant"), create_time=S/1000,
                                   metadata={"model_slug": "gpt-5.4"}, content="do-not-publish")),
            "b": dict(message=dict(author=dict(role="user"), create_time=S/1000))})])
        claude = self.put("claude.json", [dict(chat_messages=[dict(sender="assistant", created_at=T)])])
        deep = self.put("deep.json", [dict(mapping={"c": dict(message=dict(
            inserted_at=T, model="deepseek-chat", fragments=[dict(type="RESPONSE")]))})])
        d = self.read("--input", chat, "--input", claude, "--input", deep)
        self.assertEqual((d["totals"]["metered"], d["totals"]["records"]), (0, 3))
        self.assertIsNone(d["totals"]["tokens"])
        self.assertIsNone(d["periods"][1]["leader"])  # tied
        self.assertNotIn("do-not-publish", (self.out/"report.html").read_text(encoding="utf8"))

    def test_imports_and_switches(self):
        self.put(".claude/projects/ignore.jsonl", dict(type="assistant", timestamp=T,
                 message={"model":"glm-4","usage":{"total_tokens": 999}}))
        cursor = self.put("cursor.csv", "Date,Kind,Model,Input (w/ Cache Write),Cache Read,Output Tokens,Total Tokens",
                          "2025-01-15,Included,gpt-6.2-astra,3,1,4,8")
        api = self.put("api.jsonl", dict(model="qwen/qwen3.7", timestamp=T,
                      usage=dict(prompt_tokens=12, completion_tokens=7, total_tokens=19)),
                      dict(model="gpt-6.2-astra", timestamp=T, usage=dict(total_tokens=2)),
                      dict(model="openai/gpt-6.2-astra", timestamp="2025-01-30", usage=dict(total_tokens=0)))
        other = self.put("usage.csv","timestamp,client,model,total_tokens",
                         "2025-02-01,IDE,deepseek-r1,", "2025-02-20,IDE,kimi-k3,0")
        d = self.read("--input", cursor, "--input", api, "--input", other, "--input", other)
        self.assertEqual(d["totals"]["tokens"], 29)
        self.assertEqual(d["totals"]["records"], 6)
        self.assertIsNone(d["periods"][2]["tokens"])
        self.assertEqual(d["periods"][3]["tokens"], 0)
        self.assertEqual(d["switches"], [dict(period=2, previous="gpt-6.2-astra", current="qwen3.7")])
        self.assertEqual(d["periods"][1]["new_models"], ["qwen3.7"])
        with (self.out/"half-month.csv").open(encoding="utf-8-sig") as f:
            self.assertEqual(sum(int(x["tokens"] or 0) for x in csv.DictReader(f)), 29)

    def test_invalid_time_malformed_and_label_injection(self):
        p = self.put("x.jsonl", "broken", dict(model="m", timestamp="not-a-date", total_tokens=6),
                     dict(model="</script><script>alert(7)</script>", timestamp=T, total_tokens=2),
                     dict(model="=BAD()", timestamp=T, total_tokens=-7, prompt="not-for-export"))
        d = self.read("--input", p, "--events")
        self.assertEqual(d["totals"]["tokens"], 2)
        self.assertEqual(d["diagnostics"]["invalid_time"], 1)
        self.assertEqual(d["diagnostics"]["malformed"], 1)
        for f in self.out.iterdir():
            self.assertNotIn("<script>alert", f.read_text(encoding="utf8"))
            self.assertNotIn("=BAD", f.read_text(encoding="utf8"))

    def test_no_data_and_discover(self):
        self.put("somewhere/random.json", dict(timestamp=T, model="gpt-x", total_tokens=500))
        self.run_cli("--home", str(self.home), "--discover")
        self.assertFalse(self.out.exists())
        self.run_cli("--home", str(self.home), code=3)
        self.assertFalse((self.out / "report.html").exists())

    def test_demo(self):
        d = self.read("--demo-extended")
        self.assertTrue(d["demo"])
        self.assertGreaterEqual(len(d["vendors"]), 6)
        self.assertGreaterEqual(len(d["switches"]), 3)
        self.assertEqual({r["model_kind"] for r in d["model_kinds"]},
                         {"实际型号","目录映射","未解析别名","产品模式","缺失"})
        self.assertIn("Kimi-K3.1-Pro",[r["model"] for r in d["models"]])
        self.assertNotIn("Qoder IDE / Auto",[s["current"] for s in d["switches"]])
        self.assertTrue(all(p["tokens"] for p in d["periods"]))
        page = (self.out / "report.html").read_text(encoding="utf8")
        self.assertIn("模拟数据",page)
        self.assertIn("github.com/kkkarry-dev",page)
        self.assertIn("@kkkarry",page)
        self.assertNotIn("__AUTHOR_HANDLE__",page)
        self.assertIn("ai-year-in-review",page)
        self.assertNotIn("__GITHUB_PROFILE__",page)


if __name__ == "__main__":
    unittest.main()
