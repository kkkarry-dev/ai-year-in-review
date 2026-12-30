"""Keep the bilingual entry point useful in both the repository and the skill ZIP."""
import json
import re
import sys
import unittest
from pathlib import Path

import test_review as core
from test_sharing import PROFILE, AUTHOR, assert_credit, png

ROOT=core.CLI.parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import build_showcase
import package


class Readme(unittest.TestCase):
    run_cli=core.Review.run_cli
    setUp=core.Review.setUp

    def test_zip_contains_linked_files_and_both_guides(self):
        readme=(ROOT/"README.md").read_text(encoding="utf-8")
        for title in ("## 中文","## English"):
            self.assertIn(title,readme)
        for name in ("README.md","SKILL.md","references/guide.en.md","references/guide.zh-CN.md"):
            page=ROOT/name
            doc=page.read_text(encoding="utf-8")
            self.assertIn(PROFILE,doc)
            self.assertIn(AUTHOR,doc)
            self.assertNotIn("github.com/kkkarry)",doc)
            self.assertIn(name,package.files)
            for href in re.findall(r'\]\(([^)]+)\)',doc):
                ref=href.partition("#")[0]
                if not ref or ref.startswith("https://"):
                    continue
                asset=(page.parent/ref).resolve()
                self.assertTrue(asset.is_file(),(name,href))
                self.assertIn(asset.relative_to(ROOT).as_posix(),package.files)

    def test_sample_files_and_demo_only_guard(self):
        self.assertEqual(png(ROOT/"assets/cover.png"),(1280,640))
        self.assertEqual(png(ROOT/"assets/preview.png"),(1096,1096))
        self.assertEqual(png(ROOT/"assets/annual.png"),(1080,3240))
        self.assertEqual(png(ROOT/"assets/brands.png"),(1080,1680))
        with self.assertRaises(ValueError):
            build_showcase.cover({"demo":False})
        with self.assertRaises(ValueError):
            build_showcase.brand_guide({"demo":False})

    def test_readme_example_matches_timeline_and_cover(self):
        self.run_cli("--demo-extended","--year","2026","--nickname","Karry")
        report=json.loads((self.out/"summary.json").read_text(encoding="utf-8"))
        self.assertEqual([r["period"] for r in report["display"]["switches"][:2]],[7,12])
        canvas=build_showcase.cover(report)
        self.assertIn("Karry 的 AI 使用年报",canvas.labels)
        assert_credit(self,canvas,"cover.png")
        self.assertTrue(any("DEMO" in label for label in canvas.labels))
        self.assertIn("最佳 AI 搭子",canvas.labels)
        winner=report["display"]["best_partner"]
        for field in ("model","client","vendor"):
            self.assertIn(winner[field],canvas.labels)
        self.assertNotIn("Clients",canvas.labels)
        self.assertNotIn(str(len(report["display"]["clients"])),canvas.labels)
        self.assertEqual({key for key,x,y,_ in canvas.logos if x<450 and y>340},{"openai","codex"})
        canvas.save(self.home/"cover.png")
        self.assertEqual((self.home/"cover.png").read_bytes(),(ROOT/"assets/cover.png").read_bytes())
        self.assertFalse(canvas.missing)
        guide=build_showcase.brand_guide(report)
        assert_credit(self,guide,"brands.png")
        self.assertIn("LibTV",guide.labels)
        self.assertEqual(len(guide.logos),42)
        self.assertFalse(guide.missing)

    def test_english_example_has_one_unmetered_record(self):
        guide=(ROOT/"references/guide.en.md").read_text(encoding="utf-8")
        path=self.home/"usage.csv"
        path.write_text(guide.split("```csv\n",1)[1].split("```",1)[0],encoding="utf-8")
        self.run_cli("--year","2026","--input",path)
        totals=json.loads((self.out/"summary.json").read_text(encoding="utf-8"))["totals"]
        self.assertEqual((totals["records"],totals["metered"],totals["tokens"]),(3,2,3000))
