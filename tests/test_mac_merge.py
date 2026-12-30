"""Reference layout, summary-only playback and observation-based client mapping."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest
import zlib

import test_review as core
from test_sharing import png, assert_credit, PROFILE

sys.path.insert(0,str(core.CLI.parent))


def read_pixel(path,x,y):
    raw=path.read_bytes()
    length=int.from_bytes(raw[33:37],"big")
    data=zlib.decompress(raw[41:41+length])
    i=(int.from_bytes(raw[16:20],"big")*3+1)*y+1+x*3
    return data[i:i+3].hex().upper()


class MacMerge(unittest.TestCase):
    setUp,put=core.Review.setUp,core.Review.put

    def run_v7(self,*args,code=0,dest=None):
        out=dest or self.out
        r=subprocess.run([sys.executable,"-S",str(core.CLI),"--out",str(out),*args],
                         encoding="utf8",capture_output=True,timeout=80)
        self.assertEqual(r.returncode,code,r.stderr[:500])
        if not code:
            return json.loads((out/"summary.json").read_text(encoding="utf8"))
        self.assertNotIn("Traceback",r.stderr)

    def test_mac_demo_default_and_pixels(self):
        d=self.run_v7("--demo","--year","2026","--tz","+08:00")
        self.assertEqual([d["totals"][k] for k in ("tokens","records","days")],[33052780,3708,336])
        self.assertEqual(d["display"]["best_partner"],dict(vendor="阿里巴巴",client="OpenCode",
                                                           model="qwen3-coder",tokens=6104917))
        root=self.out/"share"
        self.assertEqual(png(root/"annual.png"),(1080,3240))
        self.assertEqual(png(root/"preview.png"),(1096,1096))
        self.assertEqual(png(root/"cover.png"),(1280,640))
        self.assertEqual(len(list(root.rglob("*.png"))),12)
        for i,c in enumerate(("254EEB","EFF3FF","FFE7D6","FAFBFF","254EEB","FAFBFF","FFE7D6","EFF3FF","254EEB")):
            image=root/"moments"/f"{i+1:02}.png"
            self.assertEqual(png(image),(1080,1080))
            self.assertEqual(read_pixel(image,12,12),c)
            self.assertEqual(read_pixel(root/"preview.png",368*(i%3)+4,336*(i//3)+4),c)
        self.assertEqual(read_pixel(root/"preview.png",363,100),"FFFFFF")
        self.assertEqual(read_pixel(root/"preview.png",100,332),"FFFFFF")
        self.assertEqual(read_pixel(root/"preview.png",20,1050),"101D41")
        for y,c in [(5,"254EEB"),(690,"FAFBFF"),(1000,"FFE7D6"),(1380,"FAFBFF"),(2150,"254EEB"),(2740,"FAFBFF")]:
            self.assertEqual(read_pixel(root/"annual.png",5,y),c)
        from share import Annual,mac_pages
        a=Annual(d)
        self.assertEqual(a.active,[28]*12)
        self.assertEqual(sum(a.months),33052780)
        self.assertEqual(len(a.quarters),4)
        titles=["我的 AI 年报","我和 AI 的日常","最佳搭子","常用模型","用量最高的月份",
                "常用客户端","模型厂商","每季最常用的模型","平均每个活跃日"]
        for name,canvas in mac_pages(a):
            self.assertFalse(canvas.missing,(name,canvas.missing))
            assert_credit(self,canvas,name)
            self.assertIn("模拟数据",canvas.labels,name)
            if name.startswith('moments/'):
                self.assertIn(titles[int(Path(name).stem)-1],canvas.labels)
            if name in ("moments/03.png","annual.png"):
                self.assertIn("阿里巴巴 · OpenCode",canvas.labels)
                self.assertIn("qwen3-coder",canvas.labels)
            if name=="cover.png":
                self.assertIn("最佳 AI 搭子",canvas.labels)
                self.assertIn("阿里巴巴",canvas.labels)
                self.assertIn("OpenCode",canvas.labels)
                self.assertIn("qwen3-coder",canvas.labels)
                self.assertNotIn("Clients",canvas.labels)
        replay=self.home/"replay"
        d2=self.run_v7("--from-summary",self.out/"summary.json","--no-images",dest=replay)
        self.assertEqual(d["display"],d2["display"])
        self.assertEqual((self.out/"report.html").read_bytes(),(replay/"report.html").read_bytes())
        self.assertIn(PROFILE,(replay/"report.html").read_text(encoding="utf8"))
        self.assertFalse((replay/"share").exists())

    def test_legacy_summary_never_scans_home_or_trusts_computed_partner(self):
        p=self.put("in.csv","date,client,model,total_tokens","2026-03-01,OpenCode,qwen3,300",
                   "2026-03-02,Claude Code,glm-5.1,250","2026-03-03,Codex,gpt-5.4,285",
                   "2026-04-01,Codex,gpt-5.5,200")
        data=self.run_v7("--input",p,"--year","2026","--no-images")
        source={k:data[k] for k in ("year","demo","totals","timezone","series","models","vendors","clients","periods","switches")}
        source["best_partner"]={"model":"PRIVATE"}
        source["paths"]="/Users/PRIVATE"
        source["series"][0]["sentinel"]="PRIVATE"
        summary=self.put("summary-v1.json",source)
        folder=self.home/"v1"
        d=self.run_v7("--from-summary",summary,"--no-share",dest=folder)
        self.assertEqual(d["display"]["best_partner"],data["display"]["best_partner"])
        self.assertEqual(sum(r["tokens"] or 0 for r in d["display"]["series"]),1035)
        self.assertNotIn("PRIVATE",str(d))
        self.assertNotIn("PRIVATE",(folder/"report.html").read_text(encoding="utf8"))
        self.assertFalse((folder/"events.csv").exists())
        for flags in (("--home",str(self.home)),("--input",p),("--demo",),("--events",),("--discover",)):
            self.run_v7("--from-summary",summary,*flags,code=2,dest=self.home/"conflicts")
        self.assertFalse((self.home/"conflicts").exists())
        for bad in ({},{"periods":[]},{"totals":dict(source["totals"],tokens=0)},{"demo":"true"}):
            payload=dict(source,**bad) if bad else bad
            f=self.put("broken.json",payload)
            self.run_v7("--from-summary",f,code=2,dest=self.home/"reject")
        self.assertFalse((self.home/"reject").exists())

    def test_mac_label_privacy_and_missing_tokens(self):
        from share import Annual,mac_pages
        p=self.put("usage.csv","date,client,model,total_tokens","2026-01-01,PRIVATE-client,gpt-PRIVATE-999,",
                   "2026-01-02,PRIVATE-client,gpt-PRIVATE-999,","2026-02-01,Claude VS Code,glm-5.1,",
                   "2026-04-01,Qoder IDE,mode-abcdef1234,")
        d=self.run_v7("--input",p,"--year","2026","--no-images")
        a=Annual(d)
        self.assertEqual(a.total,4)
        self.assertEqual(a.k,"records")
        self.assertEqual(a.quarters[0],("GLM-5.1",1))
        self.assertIsNone(a.pair)
        for name,page in mac_pages(a):
            self.assertFalse(page.missing)
            self.assertNotIn("模拟数据",page.labels)
            assert_credit(self,page,name)
            for bad in ("PRIVATE","mode-","0 Token","/Users/"):
                self.assertNotIn(bad,str(page.labels))
            if name.startswith("moments/"):
                self.assertIn(Path(name).stem+"  /  09",page.labels)
            if name=="moments/03.png":
                self.assertIn("我的 AI 入口",page.labels)
            if name=="cover.png":
                self.assertNotIn("最佳 AI 搭子",page.labels)
                self.assertNotIn("Clients",page.labels)
                self.assertNotIn("TOKEN",str(page.labels))

    def test_cover_handles_unmetered_records_and_gaps(self):
        from share import Annual,annual_cover
        path=self.put("video.csv","date,model,client,total_tokens",
                      "2026-01-10,Seedance 2.0,LibTV,","2026-12-30,Seedance 2.0,LibTV,")
        data=self.run_v7("--input",path,"--year","2026","--no-images")
        page=annual_cover(Annual(data))
        self.assertEqual((page.width,page.height),(1280,640))
        self.assertFalse(page.missing)
        self.assertIn("最佳 AI 搭子",page.labels)
        self.assertTrue({"Seedance 2.0","LibTV","字节跳动"}<=set(page.labels))
        self.assertIn("RECORDS",str(page.labels))
        self.assertNotIn("TOKEN",str(page.labels))
        self.assertNotIn("模拟数据",page.labels)
        self.assertFalse((self.out/"share").exists())
        assert_credit(self,page,"cover.png")

    def test_cover_without_a_public_model_does_not_invent_a_partner(self):
        from share import Annual,annual_cover
        path=self.put("usage.csv","date,model,client,total_tokens","2026-05-12,auto,Cursor,56")
        data=self.run_v7("--input",path,"--year","2026","--no-images")
        page=annual_cover(Annual(data))
        self.assertFalse(page.missing)
        self.assertNotIn("最佳 AI 搭子",page.labels)
        self.assertNotIn("Clients",page.labels)
        self.assertFalse(page.logos)
        self.assertIn("56",page.labels)

    def test_desktop_model_and_correct_ide_metadata_table(self):
        app=self.home/"Library/Application Support"
        local=app/"Qoder/SharedClientCache/cache/db/local.db"
        local.parent.mkdir(parents=True)
        with sqlite3.connect(local) as db:
            db.executescript('''CREATE TABLE chat_message(id,session_id,request_id,gmt_create,token_info,model_info,role,extra);
                CREATE TABLE chat_record(session_id,request_id,extra);
                CREATE TABLE chat_session(session_id,preferred_model_info);
                INSERT INTO chat_message VALUES ('1','s','r','2026-01-02','{"prompt_tokens":30,"completion_tokens":20}','{}','assistant','{"modelConfig":{"key":"wrong"}}'),
                 ('2','s','r','2026-01-02','{"prompt_tokens":10,"completion_tokens":3}','{"model_key":"glm-5.1"}','assistant','{}'),
                 ('3','s','another','2026-01-02','{"prompt_tokens":8,"completion_tokens":2}','{}','assistant','{}');
                INSERT INTO chat_record VALUES ('s','r','{"modelConfig":{"key":"qwen3"}}'),('other','r','{"modelConfig":{"key":"wrong"}}');
                INSERT INTO chat_session VALUES ('s','{"preferred_model":"kimi-k3"}');''')
            backup=sqlite3.connect(str(local)+".bak-20261225")
            db.backup(backup)
            backup.close()
        desk=app/"com.qoder.app.stable/main.sqlite"
        desk.parent.mkdir()
        with sqlite3.connect(desk) as db:
            db.executescript('''CREATE TABLE chat_sessions(session_id,model,content);
                INSERT INTO chat_sessions VALUES ('sd','Deepseek-V3','PRIVATE');
                CREATE TABLE chat_session_messages(message_id,session_id,created_at,role);
                INSERT INTO chat_session_messages VALUES ('d','sd','2026-03-31','assistant');''')
        data=self.run_v7("--home",self.home,"--year","2026","--no-images")
        self.assertEqual(data['totals']['records'],4)
        self.assertEqual({row["model"]:row["tokens"] for row in data["display"]["models"]},
                         {"GLM-5.1":13,"qwen3":50,"Kimi-K3":10,"DeepSeek-V3":None})
        self.assertGreaterEqual(data['diagnostics']['duplicates'],3)
        self.assertNotIn("PRIVATE",str(data))
        self.assertNotIn("wrong",str(data))

    def test_records_compared_only_when_no_positive_tokens(self):
        from share import Annual
        p=self.put("records.csv","date,client,model,total_tokens",
                   "2026-01-01,Claude Code,glm-5.1,","2026-01-02,Claude Code,GLM-5.1,",
                   "2026-01-15,OpenCode,qwen3,","2026-04-18,Claude VS Code,qwen3,",
                   "2026-11-01,OpenCode,qwen3,")
        d=self.run_v7("--input",p,"--year","2026","--no-images")
        a=Annual(d)
        self.assertIsNone(d["display"]["best_partner"])
        self.assertEqual(a.pair,("阿里巴巴","OpenCode","qwen3",2))
        self.assertEqual(d["display"]["record_partner"]["records"],2)
        self.assertEqual(a.quarters,[("GLM-5.1",2),("qwen3",1),(None,0),("qwen3",1)])
        self.assertEqual(a.active,[3,0,0,1,0,0,0,0,0,0,1,0])
        self.assertEqual(a.total,5)
        self.assertFalse((self.out/"share").exists())

    def test_empty_and_invalid_summaries_do_not_make_images(self):
        self.run_v7("--home",self.home,"--year","2026",code=3)
        self.assertFalse((self.out/"share").exists())
        self.assertFalse((self.out/"report.html").exists())
        self.assertTrue((self.out/"diagnostics.json").exists())

    def test_style_never_replaces_an_existing_export(self):
        (self.out/"share").mkdir(parents=True)
        annual=self.out/"share/annual.png"
        annual.write_bytes(b"original")
        self.run_v7("--demo",code=2)
        self.assertEqual(annual.read_bytes(),b"original")
        self.assertFalse((self.out/"report.html").exists())

    def test_versioned_deepseek_alias_and_claude_models(self):
        p=self.put("client.csv","date,client,model,total_tokens",
                   "2026-01-02,Claude Code,Deepseek-V3.2,20",
                   "2026-01-15,OpenCode,deepseek-v3.2,30",
                   "2026-01-17,Claude VS Code,qwen3.7,9",
                   "2026-05-03,Claude Code,glm-5.1,50",
                   "2026-05-05,Claude VS Code,GLM-5.1,10")
        d=self.run_v7("--input",p,"--year","2026","--no-images")
        v=d["display"]
        self.assertEqual({r["model"]:r["tokens"] for r in v["models"]},
                         {"DeepSeek-V3.2":50,"qwen3.7":9,"GLM-5.1":60})
        self.assertEqual({r["vendor"]:r["tokens"] for r in v["vendors"]},
                         {"DeepSeek":50,"阿里巴巴":9,"智谱":60})
        self.assertEqual({r["client"]:r["tokens"] for r in v["clients"]},
                         {"Claude Code":70,"Claude VS Code":19,"OpenCode":30})
        self.assertIn("deepseek-v3.2",str(d["model_evidence"]))
        self.assertEqual(v["best_partner"],dict(vendor="智谱",client="Claude Code",model="GLM-5.1",tokens=50))
