"""Brand art is local presentation data. Never guess a model from its client."""
import base64
import json
import re
import sys
import unittest
import zlib

import test_review as core
sys.path.insert(0,str(core.CLI.parent))


class BrandTests(unittest.TestCase):
    setUp,put,run_cli,read=core.Review.setUp,core.Review.put,core.Review.run_cli,core.Review.read

    def test_offline_catalog_separates_apps_families_and_makers(self):
        src=self.put("usage.csv","date,model,client,total_tokens",
                     "2025-01-04,claude-sonnet-4-5,Cursor,300",
                     "2025-02-11,gemini-2.5-pro,Cursor,200",
                     "2025-02-14,Auto,Cursor,10",
                     "2025-03-12,qwen3-coder,OpenClaw,80",
                     "2025-03-16,DeepSeek-V3,Hermes,70",
                     "2025-04-02,Seedance 2.0,LibTV,5")
        summary=self.read("--input",src)
        html=(self.out/"report.html").read_text(encoding="utf8")
        data=json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>',html,re.S)[1])
        self.assertNotIn("brands",summary)
        self.assertNotIn("brands",summary["display"])
        self.assertIn("img-src data:",html)
        self.assertIn("Copyright (c) 2023 LobeHub",html)
        self.assertIn("data:image/png;base64,",html)
        b=data["brands"]
        self.assertEqual(b["model"]["Claude Sonnet 4.5"],["claude","Anthropic"])
        self.assertEqual(b["model"]["gemini-2.5-pro"],["gemini","Google"])
        self.assertEqual(b["model"]["qwen3-coder"],["qwen","阿里巴巴"])
        self.assertEqual(b["model"]["Seedance 2.0"],["bytedance","字节跳动"])
        self.assertEqual(b["vendor"]["Anthropic"][0],"anthropic")
        self.assertEqual(b["client"]["Cursor"][0],"cursor")
        self.assertEqual(b["client"]["OpenClaw"][0],"openclaw")
        self.assertEqual(b["client"]["Hermes"][0],"hermesagent")
        self.assertNotIn("其他",b["model"])
        self.assertEqual(b["client"]["LibTV"][0],"libtv")
        self.assertEqual(set(b["png"]),{a[0] for k in ("model","vendor","client") for a in b[k].values()})
        for png in b["png"].values():
            self.assertTrue(base64.b64decode(png,validate=True).startswith(b"\x89PNG\r\n\x1a\n"))

    def test_ambiguous_unknown_and_private_labels(self):
        from brands import brand_id, model_vendors
        self.assertIsNone(brand_id("client","Cursor PRIVATE"))
        self.assertIsNone(brand_id("model","其他","OpenAI"))
        self.assertEqual(brand_id("model","Muse Spark","Meta"),"meta")
        self.assertEqual(brand_id("client","Antigravity"),"antigravity")
        self.assertEqual(brand_id("client","DeepSeek Harness"),"deepseek")
        self.assertEqual(brand_id("client","百度搭子"),"baidu")
        self.assertEqual(brand_id("model","ERNIE-5.0","百度"),"wenxin")
        self.assertEqual(brand_id("model","HappyWan Prime","阿里巴巴"),"alibaba")
        self.assertEqual(brand_id("model","Grok-4.5","xAI"),"grok")
        self.assertEqual(model_vendors([{"model":"v1","vendor":v} for v in ("OpenAI","Google")]),{})

    def test_corpus_and_portable_blending(self):
        from brand_assets import BRAND_DATA, BRAND_SIDE, BRAND_LICENSE
        from brands import CLIENT_MARKS, VENDOR_MARKS, MODEL_MARKS
        from poster import Poster
        from sharing import PUBLIC_CLIENTS
        self.assertEqual(set(CLIENT_MARKS),PUBLIC_CLIENTS-{"API"})
        self.assertEqual(set(BRAND_DATA),set(CLIENT_MARKS.values())|set(VENDOR_MARKS.values())|
                         {key for rules in MODEL_MARKS.values() for _,key in rules})
        self.assertEqual(BRAND_LICENSE,(core.CLI.parents[1]/"references/brand-licenses.txt").read_text(encoding="utf8"))
        for key,src in BRAND_DATA.items():
            raw=zlib.decompress(base64.b64decode(src,validate=True))
            stride=1+BRAND_SIDE*4
            self.assertEqual(len(raw),stride*BRAND_SIDE)
            self.assertFalse(any(raw[::stride]),key)
            self.assertTrue(any(any(raw[i+4:i+stride:4]) for i in range(0,len(raw),stride)),key)
        p=Poster(40,"FFFFFF",60)
        p.frame(30,0,.5)
        p.logo("google",25,28,40,False)
        rows=[bytes(r[1:]) for r in p._rgb_rows()]
        self.assertTrue(all(r[:30*3]==b"\xff"*90 for r in rows))
        self.assertTrue(any(len(set(r))>5 for r in rows))

    def test_two_image_styles_and_grids(self):
        from share import Annual,mac_pages
        from sharing import share_data,render_pages
        d=self.read("--demo-extended","--year","2026")
        for pages,long,partner in [(mac_pages(Annual(d)),"annual.png","moments/03.png"),
                                   (render_pages(share_data(d)),"long.png","cards/03.png")]:
            marks={name:{item[0] for item in p.logos} for name,p in pages}
            for name in (long,partner,"preview.png"):
                self.assertTrue({"openai","codex"}<=marks[name],name)
            self.assertIn("qwen",marks["preview.png"])
            self.assertIn("qwen",marks[long])
            self.assertIn("alibaba",marks["preview.png"])
