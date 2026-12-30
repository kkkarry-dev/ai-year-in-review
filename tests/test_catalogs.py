"""End-to-end tests using only temporary synthetic catalogs and sessions."""
from collections import Counter
from pathlib import Path
import base64
import csv
import json
import shutil
import sqlite3
import subprocess
import sys
import unittest
import test_review as core

APP = "Library/Application Support/"
IDE = APP + "Qoder/SharedClientCache/cache/db/"
STATE = APP + "Qoder/User/globalStorage/state.vscdb"
TS = "2026-04-20T09:30:00+08:00"
MODE = "mode-" + "8a" * 16

class CatalogTests(unittest.TestCase):
    setUp, put = core.Review.setUp, core.Review.put

    def db(self, rel):
        p = self.home / rel
        p.parent.mkdir(parents=True,exist_ok=True)
        db = sqlite3.connect(p)
        self.addCleanup(db.close)
        return db

    def review(self, *args, cmd=None, include_local=True):
        command = cmd or [sys.executable, str(core.CLI)]
        home = ["--home",str(self.home)] if include_local else []
        r = subprocess.run([*command, *home, "--no-share", "--year", "2026", "--tz", "+08:00",
                            "--out", str(self.out), *args], text=True, capture_output=True)
        self.assertEqual(r.returncode,0,(r.stderr+r.stdout)[:480])
        for path in self.out.iterdir():
            self.assertNotIn("PRIVATE_",path.read_text(encoding="utf8"))
        d = json.loads((self.out/"summary.json").read_text(encoding="utf8"))
        self.assertEqual(sum(s["tokens"] or 0 for s in d["series"]),d["totals"]["tokens"] or 0)
        self.assertEqual(sum(s["records"] for s in d["model_kinds"]),d["totals"]["records"])
        return d

    def state(self,pairs):
        db = self.db(STATE)
        db.execute("CREATE TABLE ItemTable(key,value)")
        db.executemany("INSERT INTO ItemTable VALUES(?,?)",[
            ("aicoding.modelMap.enterprise.cache.PRIVATE_account",json.dumps(
            [dict(key=k,displayName=v,apiKey="PRIVATE_credential") for k,v in pairs])),
            ("unrelated.credentials",json.dumps([dict(key="gmodel",displayName="PRIVATE_unrelated")])),
            ("aicoding.modelMap.enterprise.cache.malformed","not json")])
        db.commit()

    def ide(self,models):
        db = self.db(IDE+"local.db")
        db.execute("CREATE TABLE chat_message(id,session_id,request_id,gmt_create,token_info,model_info,role,content)")
        db.executemany("INSERT INTO chat_message VALUES(?,?,?,?,?,?,?,?)",
            [(str(i),"PRIVATE_"+sid,rid,1775088000000,'{"prompt_tokens":50,"completion_tokens":5}',
              json.dumps(info),"assistant","PRIVATE_content") for i,(sid,rid,info) in enumerate(models)])
        db.commit()
        return db

    def test_request_map_and_backup_preferences_no_join_or_duplicate(self):
        self.state([("gmodel","Gemini-3-Pro"),("q35model_preview","Qwen3.5-Plus"),("x","Auto")])
        db = self.ide([("a","same",dict(model_key="gmodel",model="wrong")),
                       ("a","same",{}),("a","same",{}),("b","same",{}),("c","r",{}),
                       ("d","r",{}),("e","r",dict(model_key="x")),("e","w",dict(model_key="sk-secret"))])
        db.execute("CREATE TABLE chat_record(session_id,request_id,extra,body)")
        db.executemany("INSERT INTO chat_record VALUES(?,?,?,?)",
             [("PRIVATE_"+s,"same",json.dumps(dict(modelConfig={"key":key},token="PRIVATE_key")),"PRIVATE_text")
              for s,key in [("a","q35model_preview"),("b","deepseek-v3")]])
        db.commit()
        bak = self.db(IDE+"local.db.bak-20260801")
        bak.executescript("""CREATE TABLE chat_session(id,preferred_model_info);
            INSERT INTO chat_session VALUES ('PRIVATE_c','{"preferred_model":"Quest"}'),
                ('PRIVATE_e','{"preferred_model":"Quest"}');
            CREATE TABLE chat_message(id,session_id,request_id,gmt_create,token_info,model_info,role);
            INSERT INTO chat_message VALUES ('0','PRIVATE_a','same',1775088000000,
              '{"prompt_tokens":905,"completion_tokens":5}','{"model_key":"old"}','assistant');""")
        d=self.review("--events")
        by={s["model"]:s for s in d["models"]}
        self.assertEqual(d["totals"]["tokens"],440)
        self.assertEqual(by["Gemini-3-Pro"]["tokens"],55)
        self.assertEqual(by["Qwen3.5-Plus"]["tokens"],110)
        self.assertEqual(by["deepseek-v3"]["tokens"],55)
        self.assertEqual(by["Qoder IDE / Quest"]["tokens"],55)
        self.assertEqual(by["Qoder IDE / Auto"]["tokens"],55)
        self.assertEqual(d["totals"]["unknown_model"],2)
        self.assertEqual({r["model_kind"] for r in d["series"]},{"实际型号","目录映射","产品模式","缺失"})
        with (self.out/"half-month.csv").open(encoding="utf-8-sig") as f:
            rows=list(csv.DictReader(f))
        self.assertTrue(any("请求配置" in r["model_source"] for r in rows))
        self.assertTrue(any("会话偏好推定" in r["model_source"] for r in rows))

    def history(self):
        self.state([("kmodel_latest","Kimi-K3.1-Pro")])
        self.put(APP+"Qoder/logs/20260902T010100/a/1-Qoder.log",
          '2026-09-01 09:00:00.100 [info] [{"name":"kmodel_latest","token":"PRIVATE_token","displayName":"Kimi-K3"}]')
        self.put(APP+"Qoder/logs/20261026T083000/b/1-Qoder.log",
          '[info] {"displayName":"Kimi-K3.1-Pro","name":"kmodel_latest"}')
        self.put(".qoder/projects/x/y.jsonl", *[
             dict(type="assistant",timestamp=t, message=dict(id=str(i),model="kmodel_latest",usage={"total_tokens":n}))
             for i,(t,n) in enumerate([("2026-01-01",11),("2026-09-01T12:00:00+08:00",21),
                        ("2026-10-26T08:29:00+08:00",32),("2026-10-26T08:31:00+08:00",42)])])

    def test_date_correct_history_not_current_for_whole_year(self):
        self.history()
        d=self.review()
        self.assertEqual({r["model"]:r["tokens"] for r in d["models"]},
                         {"Kimi-K3":53,"Kimi-K3.1-Pro":42,"kmodel_latest":11})
        self.assertEqual(sum(r["tokens"] for r in d["series"] if "历史目录推定" in r["model_source"]),95)
        self.assertEqual(d["totals"]["unknown_model"],0)

    @unittest.skipUnless(shutil.which("zsh"),"zsh required")
    def test_history_in_standalone_package(self):
        self.history()
        mac=self.home/"Mac.command"
        subprocess.run([sys.executable,str(core.CLI.parents[1]/"tools/build_mac.py"),str(mac)],check=True)
        d=self.review(cmd=["zsh",str(mac)])
        self.assertIn("Kimi-K3",[r["model"] for r in d["models"]])

    def orca(self):
        db=self.db(APP+"orca/agent-model-catalog.db")
        db.execute('CREATE TABLE "rows"(value)')
        doc=json.dumps({"nested":[{"children":[dict(id=MODE+"/"+MODE,label="GLM-5 / GLM-5",
           auth="PRIVATE_token"),dict(id="mode-2",label="Auto / Auto"),
           dict(id="not-used",label="PRIVATE_unused")]}]}).encode()
        compressed=subprocess.check_output(["zstd","-cq"],input=doc)
        db.executemany('INSERT INTO "rows" VALUES(?)',[("z1:"+base64.b64encode(compressed).decode(),),
              ("z1:ab",),("ignored",)])
        db.commit()

    @unittest.skipUnless(shutil.which("zstd"),"zstd fixture required")
    def test_recursive_compressed_orca_catalog_across_clients(self):
        self.orca()
        for p in [".local/share/opencode/opencode.db",".qwenworkcn/.harness/flash-cli/qwenwork/qwenwork.db"]:
            db=self.db(p)
            db.execute("CREATE TABLE message(id,time_created,data)")
            for i,mid in enumerate((MODE,"mode-2","mode-"+"1"*32,"mode-"+"2"*32)):
                db.execute("INSERT INTO message VALUES(?,?,?)",(str(i),1775088000000,
                     json.dumps(dict(role="assistant",modelID=mid,tokens={"total":10}))))
            db.commit()
        d=self.review()
        names={r["model"]:r["tokens"] for r in d["models"]}
        self.assertEqual(names["GLM-5"],20)
        self.assertEqual(names["OpenCode / Auto"],10)
        self.assertEqual(names["QwenWorkCN / Auto"],10)
        self.assertEqual(d["totals"]["unknown_model"],0)
        self.assertEqual(len({r["model"] for r in d["series"] if r["model_kind"]=="未解析别名"}),2)
        self.assertIn("智谱",[r["vendor"] for r in d["vendors"]])

    def test_segment_matching_and_office_mode(self):
        def start(i,m):
            return dict(type="turn.started",ts=TS,turn_id=i,data=dict(model=m))
        def end(i,n):
            return dict(type="turn.finished",ts=TS,turn_id=i,data=dict(input_tokens=n,output_tokens=2))
        base=".qoder/logs/sessions/p/session/segments/"
        self.put(base+"1.jsonl",start("a","glm-4"),start("b","qwen3"),end("a",9),end("b",2),
                 start("a","deepseek-v3"),end("a",18),end("a",18))
        self.put(base+"2.jsonl",end("b",5))
        db=self.db(APP+"QoderWork/data/agents.db")
        db.executescript("""CREATE TABLE sub_chats(id,model_level,credential);
            INSERT INTO sub_chats VALUES('PRIVATE_s','Quest','PRIVATE_credential');
            CREATE TABLE messages(message_id,role,created_at,metadata,sub_chat_id,body);
            INSERT INTO messages VALUES ('a','assistant',1775088000,'{}','PRIVATE_s','PRIVATE_data'),
              ('b','assistant',1775088000,'{"modelId":"kimi-k3"}','PRIVATE_s','PRIVATE_data');""")
        d=self.review()
        self.assertEqual({r["model"]:r["tokens"] for r in d["models"]},
         {"glm-4":11,"qwen3":4,"deepseek-v3":20,"未标明":7,"QoderWork / Quest":None,"kimi-k3":None})
        self.assertEqual(d["totals"]["records"],6)
        self.assertEqual(d["totals"]["unknown_model"],1)

    def test_unresolved_modes_aliases_and_numeric_identifiers(self):
        self.ide([("a","a",{"model_key":"gmodel"}),("a","b",{"model_key":"q35model_preview"}),
                  ("a","c",{"model_key":"auto"}),("a","d",{"model_key":51})])
        d=self.review()
        self.assertEqual(d["totals"]["unknown_model"],0)
        self.assertEqual({s["model"] for s in d["models"]},{"gmodel","q35model_preview","Qoder IDE / Auto","51"})
        self.assertEqual(d["vendors"][0]["vendor"],"未识别")

    def test_explicit_import_no_local_catalog_access(self):
        self.state([("gmodel","Qwen3")])
        p=self.put("export.csv","date,client,model,total_tokens","2026-03-10,Qoder IDE,gmodel,12")
        d=self.review("--input",p,include_local=False)
        self.assertEqual(d["models"][0]["model"],"gmodel")
        self.assertEqual(d["series"][0]["model_kind"],"未解析别名")

    def test_precedence_and_optional_fields(self):
        self.state([("gmodel","Gemini-3-Pro"),("quest","Quest"),("ultimate","Ultimate")])
        db=self.ide([("one","r",dict(model="auto")),("two","s",{"model_key":"gmodel"}),
                     ("three","t",{"model_id":15}),("four","u",{"model_key":"quest"})])
        db.executescript("""CREATE TABLE chat_record(session_id,request_id,extra);
          INSERT INTO chat_record VALUES ('PRIVATE_one','r','{"modelConfig":{"key":"qwen3.5"}}'),
            ('PRIVATE_two','s','{"modelConfig":{"key":"wrong"}}'),
            ('PRIVATE_three','t','broken');
          CREATE TABLE chat_session(session_id,preferred_model_info);
          INSERT INTO chat_session VALUES ('PRIVATE_three','{"preferred_model":"Quest"}');""")
        d=self.review()
        self.assertEqual({r["model"] for r in d["models"]},
                         {"qwen3.5","Gemini-3-Pro","15","Qoder IDE / Quest"})
        self.assertTrue(any("消息型号" in r["model_source"] for r in d["series"]))
        with (self.out/"model-evidence.csv").open(encoding="utf-8-sig") as f:
            rows=list(csv.DictReader(f))
        self.assertEqual(sum(int(r["tokens"]) for r in rows),220)
        self.assertEqual(json.loads((self.out/"diagnostics.json").read_text())["model_kinds"],d["model_kinds"])

    def test_cross_year_history_and_conflict(self):
        self.state([("gmodel","Gemini 2"),("gmodel","Gemini 3")])
        self.put(APP+"Qoder/logs/20251231T120000/a/1-Qoder.log",
                 '[info] [{"name":"qmodel","displayName":"Qwen3"},{"name":"kmodel","displayName":"Kimi-K2"}]')
        self.ide([("a","one",{"model_key":"gmodel"}),("a","two",{"model_key":"kmodel"}),
                  ("a","three",{"model_key":"qmodel"})])
        d=self.review()
        self.assertEqual({r["model"] for r in d["models"]},{"gmodel","Kimi-K2","Qwen3"})
        self.assertEqual(d["totals"]["unknown_model"],0)

    @unittest.skipUnless(shutil.which("zstd"),"zstd fixture required")
    def test_unpadded_orca_and_external_decoder(self):
        db=self.db(APP+"orca/agent-model-catalog.db")
        db.execute('CREATE TABLE "rows"(value)')
        entries=[dict(id=f"mode-{i}/mode-{i}",label=f"Qwen3.{i} / Qwen3.{i}") for i in range(5)]
        raw=json.dumps({"items":entries}).encode()
        data=base64.urlsafe_b64encode(subprocess.check_output(["zstd","-cq"],input=raw)).rstrip(b"=")
        db.execute('INSERT INTO "rows" VALUES(?)',(b"z1:"+data,))
        db.commit()
        db=self.db(".local/share/opencode/opencode.db")
        db.execute("CREATE TABLE session_message(id,type,time_created,data)")
        db.executemany("INSERT INTO session_message VALUES(?,?,?,?)",[
            (str(i),"assistant",1775088000000,json.dumps(dict(model={"id":f"mode-{i}"},tokens={"total":11})))
            for i in range(5)])
        db.commit()
        d=self.review(cmd=[sys.executable,"-S",str(core.CLI)])
        self.assertEqual({m["model"] for m in d["models"]},{f"Qwen3.{i}" for i in range(5)})
        self.assertEqual(d["totals"]["tokens"],55)
