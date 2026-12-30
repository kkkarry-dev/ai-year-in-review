"""Offline image contract, privacy, and evidence consistency."""
from pathlib import Path
import json
import struct
import subprocess
import sys
import unittest
import zlib
import test_review as core

sys.path.insert(0,str(core.CLI.parent))
PROFILE="github.com/kkkarry-dev"
AUTHOR="@kkkarry"


def assert_credit(test,canvas,name):
    """Only a fixed public source may appear, even on a grid of nine cards."""
    test.assertIn("Agent Skill",canvas.labels,name)
    test.assertIn("ai-year-in-review",canvas.labels,name)
    test.assertEqual([s for s in canvas.labels if s.startswith("@")],[AUTHOR],name)
    test.assertEqual([s for s in canvas.labels if "github" in s.casefold()],[PROFILE],name)


def png(path):
    raw=path.read_bytes()
    assert raw[:8]==b"\x89PNG\r\n\x1a\n"
    i=8
    chunks=[]
    while i<len(raw):
        n=struct.unpack(">I",raw[i:i+4])[0]
        key=raw[i+4:i+8]
        data=raw[i+8:i+8+n]
        assert key in (b'IHDR',b'IDAT',b'IEND')  # no metadata or text
        assert struct.unpack(">I",raw[i+8+n:i+12+n])[0]==zlib.crc32(key+data)
        if key==b'IHDR':
            w,h,bits,color,*_=struct.unpack(">IIBBBBB",data)
            assert (bits,color)==(8,2)
        if key==b'IDAT':
            chunks.append(data)
        i+=n+12
    assert key==b'IEND' and i==len(raw)
    assert len(zlib.decompress(b''.join(chunks)))==(1+3*w)*h
    return w,h


class Sharing(unittest.TestCase):
    setUp,put=core.Review.setUp,core.Review.put

    def run_cli(self,*args,code=0):
        result=subprocess.run([sys.executable,'-S',str(core.CLI),'--year','2026','--tz','+08:00',
                         '--out',str(self.out),'--image-style','classic',*args],capture_output=True,text=True,timeout=80)
        self.assertEqual(result.returncode,code,result.stderr[:400])

    def test_default_share_pack_no_extra_packages(self):
        self.run_cli('--demo-extended')
        self.assertTrue((self.out/'report.html').exists())
        pack=self.out/'share'
        self.assertEqual(png(pack/'long.png'),(1080,3240))
        cards=sorted((pack/'cards').glob('*'))
        self.assertEqual([p.name for p in cards],[f'{i:02}.png' for i in range(1,10)])
        self.assertEqual(len({p.read_bytes() for p in cards}),9)
        for p in cards:
            self.assertEqual(png(p),(1080,1080))
        self.assertEqual(png(pack/'preview.png'),(1080,1080))
        self.assertEqual(len([p for p in pack.rglob('*') if p.is_file()]),11)
        d=json.loads((self.out/'summary.json').read_text(encoding="utf8"))
        from sharing import share_data, render_pages
        view=share_data(d)
        self.assertEqual(view['partner'],d['display']['best_partner'])
        for name,canvas in render_pages(view):
            assert_credit(self,canvas,name)
            self.assertIn("模拟数据",canvas.labels,name)
            if name in ('long.png','cards/03.png'):
                self.assertIn("OpenAI · Codex",canvas.labels)
                self.assertIn("gpt-6.1-sol",canvas.labels)
            self.assertNotIn('?',canvas.missing)
            self.assertFalse(canvas.missing,(name,canvas.missing))

    def test_drawn_strings_do_not_include_private_or_raw_values(self):
        path=self.put("usage.csv","date,model,client,vendor,total_tokens,request_id",
                      "2026-01-01,gpt-PRIVATE-prod,PRIVATE-client,OpenAI,120,PRIVATE-1",
                      "2026-02-02,mode-123456789,API,PRIVATE-vendor,300,PRIVATE-2",
                      "2026-03-04,gpt-6.1-sol,Codex,OpenAI,70,PRIVATE-3",
                      "2026-05-04,custom/PRIVATE-team,QoderWork,Google,65,PRIVATE-4",
                      "2026-06-01,gmodel,Qoder IDE,,60,PRIVATE-5")
        self.run_cli("--input",path,"--no-share")
        self.assertFalse((self.out/"share").exists())
        d=json.loads((self.out/'summary.json').read_text(encoding="utf8"))
        from sharing import share_data, render_pages
        view=share_data(d)
        self.assertIsNone(view["partner"]) # never replace a redacted partner with a different winner
        for forbidden in ("PRIVATE","mode-","gmodel","2026-01-01","session","history","request_id","/Users/"):
            self.assertNotIn(forbidden,str(view))
        for name,canvas in render_pages(view):
            assert_credit(self,canvas,name)
            self.assertNotIn("模拟数据",canvas.labels)
            for bad in ("PRIVATE","mode-","gmodel","2026-01-01","/Users/"):
                self.assertNotIn(bad,str(canvas.labels))

    def test_no_token_data_uses_record_labels_without_inventing_a_pair(self):
        path=self.put("a.csv","date,model,client,total_tokens","2026-01-03,glm-5.1,Qoder IDE,")
        self.run_cli("--input",path)
        d=json.loads((self.out/'summary.json').read_text(encoding="utf8"))
        from sharing import share_data, render_pages
        view=share_data(d)
        self.assertIsNone(view['partner'])
        self.assertEqual(view['metric'],'records')
        self.assertEqual(png(self.out/'share/long.png'),(1080,3240))
        for name,canvas in render_pages(view):
            assert_credit(self,canvas,name)
            self.assertFalse(canvas.missing)
            self.assertNotIn("0 Token",str(canvas.labels))
            if name=='cards/03.png':
                self.assertNotIn("最佳搭子",canvas.labels)

    def test_share_collision_detected_before_any_write(self):
        (self.out/'share').mkdir(parents=True)
        p=self.out/'share/long.png'
        p.write_bytes(b"existing")
        self.run_cli("--demo",code=2)
        self.assertEqual(p.read_bytes(),b"existing")
        self.assertFalse((self.out/'report.html').exists())

    def test_half_month_traces_add_clients_and_keep_unknown_gaps(self):
        path=self.put("usage.csv","date,model,client,total_tokens",
                      "2026-01-01,GPT 6.3 Astra,Codex,23",
                      "2026-01-02,GPT 6.3 Astra,OpenCode,7",
                      "2026-01-16,GPT 6.3 Astra,Codex,",
                      "2026-01-17,qwen3.7,Qwen Code,50",
                      "2026-02-01,qwen3.7,Qwen Code,80",
                      "2026-03-01,kimi-k3,Kimi Code,25",
                      "2026-03-03,gemma-5.4,API,15",
                      "2026-03-20,GPT 6.3 Astra,API,70",
                      "2026-04-12,gpt-secret-department,API,40")
        self.run_cli("--input",path,"--no-share")
        d=json.loads((self.out/'summary.json').read_text(encoding="utf8"))
        from sharing import share_data
        view=share_data(d)
        self.assertEqual(view['traces']['GPT 6.3 Astra'][:7],[30,None,0,None,0,70,0])
        self.assertEqual(view['traces']['qwen3.7'][:5],[0,50,80,None,0])
        self.assertNotIn('secret',str(view))
        for label,points in view["traces"].items():
            self.assertEqual(len(points),24)
            self.assertEqual(sum(n or 0 for n in points),dict(view["models"])[label])

    def test_public_vocabulary_and_no_private_labels(self):
        from sharing import PUBLIC_CLIENTS, VENDORS, public_model
        from poster import chart_fonts
        for face in chart_fonts():
            self.assertFalse(set("".join(list(PUBLIC_CLIENTS)+list(VENDORS)))-set(face))
        for s in ["GPT 6.2 Astra","kimi-k3","Kimi-K3.1-Pro","DeepSeek-V3.2","Gemma 5.4",
                  "千问 3.7","claude-3-5-sonnet-20241022","qwen3-coder","GLM-5.1"]:
            self.assertEqual(public_model(s),s)
        for s in ["gpt-202681638623", "kimi-PRIVATE", "custom/GLM-5.1", "mode-123456",
                  "gpt-project-42","custom","gpt-alias","gmodel","qwen3.7-prod"]:
            self.assertIsNone(public_model(s))
