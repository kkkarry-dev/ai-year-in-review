"""Best partner is selected from positive, co-occurring, annual usage only."""
import json
import re
import unittest
import test_review as core


class Partner(unittest.TestCase):
    setUp,put=core.Review.setUp,core.Review.put
    run_cli,read=core.Review.run_cli,core.Review.read

    def result(self,*rows):
        path=self.put("partner.csv","date,client,vendor,model,total_tokens",*rows)
        d=self.read("--input",path)
        view=d["display"]
        html=(self.out/"report.html").read_text(encoding="utf8")
        payload=json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>',html,re.S)[1])
        self.assertEqual(payload["best_partner"],view["best_partner"])
        return view

    def test_joint_leaders_win_even_when_another_pair_has_more_of_the_top_model(self):
        v=self.result("2025-01-01,Codex,OpenAI,gpt-6.1-sol,6",
                      "2025-06-01,IDE,OpenAI,gpt-6.1-sol,90",
                      "2025-10-01,Codex,OpenAI,gpt-5.4,75",
                      "2025-11-01,Codex,OpenAI,gpt-5.5,65")
        self.assertEqual(v["best_partner"],dict(model="gpt-6.1-sol",vendor="OpenAI",client="Codex",tokens=6))

    def test_mismatched_leaders_lock_model_and_rank_annual_joint_pairs(self):
        # For atlas-1 alone, Anthropic leads by vendor and Pi by client.
        # Their intersection has only 34. The strongest pair spans two half-months.
        v=self.result("2025-01-01,Codex,OpenAI,gpt-5.4,75",
                      "2025-05-02,Codex,OpenAI,gpt-5.5,75",
                      "2025-02-01,IDE,Anthropic,atlas-1,38",
                      "2025-03-01,Pi,Anthropic,atlas-1,34",
                      "2025-04-01,Pi,Google,atlas-1,23",
                      "2025-12-28,Pi,Google,atlas-1,22")
        self.assertEqual([v[k+"s"][0][k] for k in ("vendor","client","model")],
                         ["OpenAI","Codex","atlas-1"])
        self.assertEqual(v["best_partner"],dict(model="atlas-1",vendor="Google",client="Pi",tokens=45))

    def test_empty_or_zero_joint_record_cannot_justify_a_combination(self):
        v=self.result("2025-01-01,Codex,OpenAI,gpt-6.1-sol,",
                      "2025-02-02,Codex,OpenAI,gpt-6.1-sol,0",
                      "2025-05-12,OpenCode,OpenAI,gpt-6.1-sol,80",
                      "2025-01-11,Codex,OpenAI,gpt-5.4,65",
                      "2025-03-11,Codex,OpenAI,gpt-5.5,64")
        self.assertEqual(v["best_partner"],dict(model="gpt-6.1-sol",vendor="OpenAI",client="OpenCode",tokens=80))

    def test_other_is_excluded_and_model_spelling_is_merged(self):
        v=self.result("2025-01-05,其他,,auto,900",
                      "2025-02-06,其他客户端,智谱,GLM-5.1,120",
                      "2025-02-07,Qoder IDE,Z.AI,glm-5.1,20",
                      "2025-08-08,Qoder IDE,智谱AI,GLM-5.1,34",
                      "2025-12-09,OpenCode,智谱,GLM-5.1,40")
        self.assertEqual(v["best_partner"],dict(model="GLM-5.1",vendor="智谱",client="Qoder IDE",tokens=54))

    def test_no_positive_usage(self):
        v=self.result("2025-01-01,Codex,OpenAI,gpt-6.1-sol,0",
                      "2025-02-02,CLI,Google,gemini-3,")
        self.assertIsNone(v["best_partner"])

    def test_no_named_pair_does_not_replace_first_model(self):
        v=self.result("2025-01-01,其他,OpenAI,gpt-6.1-sol,300",
                      "2025-03-02,OpenCode,智谱,GLM-5.1,55")
        self.assertIsNone(v["best_partner"])
