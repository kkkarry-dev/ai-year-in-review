"""The shareable report uses the public ranking; evidence stays in local files."""
import json
import re
import unittest

import test_review as core


class Display(unittest.TestCase):
    setUp, put = core.Review.setUp, core.Review.put
    run_cli, read = core.Review.run_cli, core.Review.read

    def public(self, d):
        html=(self.out/"report.html").read_text(encoding="utf8")
        payload=json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>',html,re.S)[1])
        for item in ("推定","model_evidence","model_source","model_kind","目录映射","产品模式",
                     "未解析别名","模型识别依据","会话偏好","catalog_missing_zstd","日志字段"):
            self.assertFalse(item in html, item)
        self.assertEqual(d["display"]["models"],payload["models"])
        self.assertEqual(d["display"]["vendors"],payload["vendors"])
        for group in ("models","vendors","clients","series","periods"):
            self.assertEqual(sum(r["tokens"] or 0 for r in payload[group]), d["totals"]["tokens"] or 0)
            self.assertEqual(sum(r["records"] for r in payload[group]), d["totals"]["records"])
        return payload

    def test_names_merged_before_ranking_and_period_comparison(self):
        p=self.put("export.csv","timestamp,client,vendor,model,total_tokens",
            "2025-01-01,Cli,智谱AI,glm-5.1,70",
            "2025-01-01,Editor,Z.AI,GLM-5.1（历史目录推定）,40",
            "2025-01-02,Desktop,智谱（推定）,GLM-5.1,10",
            "2025-01-04,Shell,Moonshot AI,Kimi K3,90",
            "2025-01-17,Cli,Zhipu AI,GLM-5.1,110",
            "2025-01-18,Editor,月之暗面,kimi-k3,80",
            "2025-01-18,Shell,Moonshot,Kimi-K3,80",
            "2025-01-22,Desktop,月之暗面,Kimi-K3.1-Pro,1",
            "2025-02-01,Desktop,,Kimi-K3 / Kimi-K3,5")
        d=self.read("--input",p)
        pub=self.public(d)
        self.assertEqual({r["vendor"]:r["tokens"] for r in pub["vendors"]},{"智谱":230,"月之暗面":256})
        self.assertEqual({r["model"]:r["tokens"] for r in pub["models"]},
                         {"Kimi-K3":255,"Kimi-K3.1-Pro":1,"GLM-5.1":230})
        self.assertEqual(pub["models"][0]["days"],3)
        self.assertEqual(pub["models"][0]["first"],"2025-01-04")
        self.assertEqual(pub["models"][0]["last"],"2025-02-01")
        self.assertEqual(pub["switches"],[dict(period=2,previous="GLM-5.1",current="Kimi-K3")])
        self.assertEqual(pub["periods"][1]["new_models"],["Kimi-K3.1-Pro"])
        self.assertIn("Zhipu AI",[r["vendor"] for r in d["model_evidence"]])

    def test_other_keeps_all_ambiguous_usage_and_no_internal_text(self):
        p=self.put("export.csv","date,client,vendor,model,total_tokens",
            "2025-05-01,OpenCode,仅有代号,mode-123,1",
            "2025-05-02,Qoder IDE,自动选模,auto,2",
            "2025-05-03,QoderWork,产品档位,Quest,3",
            "2025-05-04,ChatGPT,OpenAI,ChatGPT,4",
            "2025-05-04,Bot,仅有产品名称,Kimi,5",
            "2025-05-05,Shell,路由,private-route,6",
            "2025-05-06,VS Code,自定义配置,custom-pool,7",
            "2025-05-07,ChatGPT,OpenAI,,8",
            "2025-05-07,IDE,缺少型号,,9",
            "2025-05-08,CLI,智谱,GLM-5.1,4")
        d=self.read("--input",p)
        pub=self.public(d)
        self.assertEqual({r["vendor"]:r["tokens"] for r in pub["vendors"]},{"其他":45,"智谱":4})
        self.assertEqual({r["model"]:r["tokens"] for r in pub["models"]},{"其他":45,"GLM-5.1":4})
        self.assertNotIn("private-route",str(pub))
        self.assertNotIn("mode-123",str(pub))
        self.assertIsNone(pub["periods"][8]["leader"])
        self.assertEqual(len(pub["switches"]),0)
        self.assertIn("mode-123",str(d["model_evidence"]))

    def test_demo_evidence_retained_internally(self):
        d=self.read("--demo-extended")
        pub=self.public(d)
        self.assertIn("历史目录推定",str(d["series"]))
        self.assertIn("历史目录推定",(self.out/"model-evidence.csv").read_text(encoding="utf-8-sig"))
        self.assertIn("Kimi-K3",[m["model"] for m in pub["models"]])
        self.assertIn("GLM-5.1",[m["model"] for m in pub["models"]])
        self.assertEqual(len([m for m in pub["vendors"] if m["vendor"]=="智谱"]),1)

    def test_token_distribution_uses_ten_named_slices_and_one_tail(self):
        rows=["date,client,model,total_tokens"]
        models=["gpt-5.4","gemini-3","claude-4","kimi-k3","glm-5.1","qwen3.7","doubao-2",
                "hunyuan-v2","deepseek-v3","minimax-m2","mimo-2","step-3"]
        for i,model in enumerate(models):
            rows.append(f"2025-04-01,Client{i},{model},{12-i}")
        rows.extend(["2025-04-03,其他,auto,900","2025-04-04,其他,mode-99,400",
                     "2025-04-04,Logs,glm-5.1,","2025-04-04,Zero,gpt-5.5,0"])
        d=self.read("--input",self.put("mixed.csv",*rows))
        for g in ("model","client","vendor"):
            dist=d["display"]["distribution"][g]
            self.assertEqual([r["tokens"] for r in dist],list(range(12,2,-1))+[1303])
            self.assertEqual([r["name"] for r in dist].count("其他"),1)
            self.assertEqual(sum(r["tokens"] for r in dist),d["totals"]["tokens"])
            self.assertEqual(dist[-1]["name"],"其他")

    def test_no_token_distribution_uses_no_record_counts(self):
        d=self.read("--input",self.put("without.csv","date,model,client","2025-05-04,qwen3,CLI"))
        self.assertEqual(d["display"]["distribution"],{"model":[],"vendor":[],"client":[]})
