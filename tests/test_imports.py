import json
import unittest
from pathlib import Path

import test_review as core


class Imports(unittest.TestCase):
    setUp, put = core.Review.setUp, core.Review.put
    run_cli, read = core.Review.run_cli, core.Review.read

    def test_same_export_twice_different_paths_keeps_internal_repeats(self):
        log = "timestamp,model,total_tokens\n2025-03-01,GPT 6.3 Astra,85\n2025-03-01,GPT 6.3 Astra,85"
        a = self.put("a.csv", log)
        b = self.put("backup/b.csv", log)
        d = self.read("--input", a, "--input", b)
        self.assertEqual(d["totals"]["tokens"], 170)
        self.assertEqual(d["diagnostics"]["duplicate_files"], 1)

    def test_chat_product_known_without_model_and_no_filename_in_report(self):
        chat = self.put("private-chat.json", [dict(mapping={
            "id": dict(message=dict(author=dict(role="assistant"), create_time=core.S/1000))})])
        claude = self.put("private-claude.json", [dict(chat_messages=[dict(sender="assistant", created_at=core.T)])])
        d = self.read("--input", chat, "--input", claude)
        self.assertEqual({r["vendor"] for r in d["vendors"]}, {"OpenAI", "Anthropic"})
        self.assertEqual(d["totals"]["unknown_model"], 2)
        self.assertNotIn("private-", json.dumps(d))

    def test_gateway_alias_and_built_in_vendors(self):
        names = ["openrouter/moonshotai/kimi-k3", "qwen3.7", "deepseek/deepseek-chat",
                 "google/gemma-5.4", "custom-prod", "字节", "claude-sonnet-4", "other/model"]
        path = self.put("input.json", [dict(timestamp=core.T, model=x, total_tokens=10) for x in names])
        amap = self.put("alias.json", {"custom-prod":{"model":"GPT 6.2 Astra","vendor":"OpenAI"},
                                        "字节":{"model":"doubao-1","vendor":"字节跳动"}})
        d = self.read("--input", path, "--aliases", amap)
        self.assertEqual({r["vendor"] for r in d["vendors"]},
                         {"OpenAI", "Anthropic", "Google", "月之暗面", "阿里巴巴", "DeepSeek", "字节跳动", "未识别"})
        self.assertIn("GPT 6.2 Astra", [r["model"] for r in d["models"]])

    def test_codex_compacted_resets_no_overcount(self):
        def token(t, current, last):
            return dict(type="event_msg", timestamp=t, payload=dict(type="token_count", info=dict(
                total_token_usage=dict(input_tokens=current-3, output_tokens=3),
                last_token_usage=dict(input_tokens=last-3, cached_input_tokens=3, output_tokens=3,
                                      reasoning_output_tokens=2))))
        self.put(".codex/archived_sessions/rollout-b.jsonl",
                 dict(type="turn_context", payload=dict(model="gpt-5")),
                 token("2025-05-01", 10000, 20), token("2025-05-02", 10000, 20),
                 token("2025-05-03", 30, 30), token("2025-05-04", 40, 10))
        d = self.read()
        self.assertEqual(d["totals"]["tokens"], 60)
        self.assertEqual(d["diagnostics"]["counter_resets"], 1)

    def test_copilot_uses_individual_calls_if_available(self):
        self.put(".copilot/session-state/1/events.jsonl",
                 dict(type="session.usage_record", timestamp="2025-01-15",
                      data=dict(model="claude-4", inputTokens=12, outputTokens=3, cacheReadTokens=3)),
                 dict(type="session.shutdown", timestamp="2025-01-16",
                      data=dict(modelMetrics={"claude-4":dict(usage=dict(inputTokens=12, outputTokens=3))})))
        d = self.read()
        self.assertEqual(d["totals"]["tokens"], 15)
        self.assertEqual(d["periods"][0]["tokens"], 15)

    def test_mixed_import_does_not_drop_non_gemini_sessions(self):
        p = self.put("session-cli.jsonl", dict(timestamp=core.T, model="glm-4", total_tokens=12))
        d = self.read("--input", p)
        self.assertEqual(d["totals"]["tokens"], 12)

    def test_api_exports_cost_ignored_zero_and_missing_distinct(self):
        p = self.put("openrouter.csv", "created_at,model_permaslug,prompt_tokens,completion_tokens,usage",
                     "2025-01-16,openai/gpt-6.3,88,12,0.01")
        o = self.put("api.jsonl",dict(model="llama3", created_at=core.T, eval_count=3, prompt_eval_count=1),
                     dict(model="claude-4",type="message",role="assistant",timestamp=core.T,
                          usage=dict(input_tokens=1, cache_creation_input_tokens=2, output_tokens=3)),
                     dict(model="gpt-5",timestamp=core.T,usage=dict(input_tokens=15)),
                     dict(model="gpt-5",timestamp=core.T,usage=dict(total_tokens=0)))
        d = self.read("--input", p, "--input", o)
        self.assertEqual(d["totals"]["tokens"], 110)
        self.assertEqual(d["totals"]["metered"], 4)

    def test_large_chat_export(self):
        msg = lambda i: dict(mapping={str(i): dict(message=dict(author={"role":"assistant"}, create_time=core.S/1000,
                                                     metadata={"model_slug":"gpt-5.4"},content="不应出现在报告"*5000))})
        p = self.put("conversations.json", json.dumps([msg(i) for i in range(8)], ensure_ascii=False,
                                                       indent=2))
        d = self.read("--input", p)
        self.assertEqual(d["totals"]["records"], 8)
        self.assertNotIn("不应出现在报告", str(d))

    def test_report_not_overwritten(self):
        p = self.put("demo.json", dict(model="gpt-5",timestamp=core.T, total_tokens=42))
        self.read("--input", p)
        initial = (self.out / "summary.json").read_bytes()
        self.run_cli("--demo", code=2)
        self.assertEqual(initial, (self.out / "summary.json").read_bytes())

    def test_overlapping_imports_warn_and_no_automated_read_of_secrets(self):
        self.put(".qwen/settings.json", dict(model="fake", timestamp=core.T, total_tokens=800))
        self.put(".pi/agent/sessions/s.jsonl",dict(type="message", timestamp=core.T,
                  message=dict(model="glm-5",role="assistant",usage=dict(input=6, output=8))))
        p = self.put("api.json", dict(model="glm-5",timestamp=core.T, total_tokens=14))
        d = self.read("--input", p, "--local")
        self.assertEqual(d["totals"]["tokens"], 28)
        self.assertEqual(d["diagnostics"]["possible_overlap"], 1)

    def test_google_activity_does_not_infer_specific_model(self):
        p = self.put("MyActivity.json", [dict(header="Gemini Apps", time=core.T, title="Prompted confidential"),
                                        dict(header="Maps", time=core.T, title="other private event")])
        d = self.read("--input", p)
        self.assertEqual(d["totals"]["records"], 1)
        self.assertEqual(d["totals"]["unknown_model"], 1)
        self.assertEqual(d["vendors"][0]["vendor"], "Google")
        self.assertNotIn("confidential", json.dumps(d))

    def test_hermes_profile_model_detail_replaces_session_sum(self):
        import sqlite3
        db = self.home / ".hermes/profiles/work/state.db"
        db.parent.mkdir(parents=True)
        conn = sqlite3.connect(db)
        conn.executescript("""
            CREATE TABLE sessions(id,started_at,model,input_tokens,output_tokens);
            CREATE TABLE session_model_usage(session_id,model,input_tokens,output_tokens);
            INSERT INTO sessions VALUES ('a','2025-01-02','glm-4',120,35), ('b','2025-01-18','qwen3',6,3);
            INSERT INTO session_model_usage VALUES ('a','kimi-k2',100,30),('a','glm-4',20,5);
        """)
        conn.close()
        d = self.read()
        self.assertEqual(d["totals"]["tokens"], 164)
        self.assertEqual(d["models"][0]["model"], "kimi-k2")
        self.assertEqual(d["periods"][1]["tokens"], 9)

    def test_imported_generic_events_only_with_explicit_usage_or_model(self):
        p = self.put("response.jsonl",dict(model="qwen3",timestamp=core.T,role="user",usage={}),
                     dict(model="qwen3",timestamp=core.T,type="model_change"),
                     dict(model="qwen3",timestamp=core.T,role="assistant",usage={"total_tokens":32}))
        self.assertEqual(self.read("--input",p)["totals"]["records"],1)

    def test_openai_organization_export_aggregates(self):
        p = self.put("activity.json", dict(data=[dict(start_time=core.S/1000,
                     results=[dict(input_tokens=125, output_tokens=50, input_cached_tokens=25,
                                   num_model_requests=7, model="gpt-5.4")])]))
        d = self.read("--input", p)
        self.assertEqual(d["totals"]["tokens"], 175)
        self.assertEqual(d["totals"]["records"], 1)
        self.assertEqual(d["clients"][0]["client"], "API 汇总")
