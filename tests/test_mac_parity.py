"""Cross-check the four supplemental Mac handoff sections using synthetic data."""
import json
from pathlib import Path
import sqlite3
import sys
import unittest

import test_review as core

sys.path.insert(0,str(core.CLI.parent))
APP="Library/Application Support/"
CLINE=APP+"Code/User/globalStorage/saoudrizwan.claude-dev/tasks/"


class MacParity(unittest.TestCase):
    setUp,put,read,run_cli=core.Review.setUp,core.Review.put,core.Review.read,core.Review.run_cli

    def cline(self,task,ids,model=None,n=10):
        self.put(CLINE+task+"/ui_messages.json",[dict(type="say",say="api_req_started",ts=core.S,
            text=json.dumps(dict(tokensIn=n,tokensOut=4,modelId=model)))])
        return Path(self.put(CLINE+task+"/task_metadata.json",dict(
            model_usage=[dict(model_id=x) for x in ids],prompt="PRIVATE_METADATA")))

    def test_cline_only_unambiguous_missing_models(self):
        self.cline("a",["openai/gpt-5.4","openai/gpt-5.4"])
        self.cline("b",["openai/gpt-5.4","google/gemini-3"],n=20)
        self.cline("c",["anthropic/claude-sonnet-4.5"],"qwen3.7",n=30)
        self.cline("d",["/Users/PRIVATE_METADATA/model"],n=40)
        self.cline("e",["google/gemini-3",None],n=50)
        self.cline("f",["sk-PRIVATE_METADATA"],n=60)
        d=self.read()
        self.assertEqual(d["files"]["Cline"],6)
        self.assertEqual(d["totals"]["records"],6)
        self.assertEqual({r["model"]:r["tokens"] for r in d["display"]["models"]},
                         {"gpt-5.4":14,"qwen3.7":34,"其他":186})
        self.assertIn("Cline 任务型号",str(d["model_evidence"]))
        self.assertNotIn("PRIVATE_METADATA",str(d))

    def test_cline_no_following_symlinks_or_reading_sibling_of_explicit_import(self):
        p=self.cline("a",["openai/gpt-5.4"])
        p.rename(p.with_suffix(".old"))
        p.symlink_to(p.with_suffix(".old"))
        self.assertEqual(self.read()["totals"]["unknown_model"],1)
        self.out=self.home/"separate"
        sibling=self.cline("b",["openai/gpt-5.4"],n=30)
        self.assertEqual(self.read("--input",sibling.with_name("ui_messages.json"))["totals"]["unknown_model"],1)

    def test_qoder_aliases_private_evidence_and_display(self):
        aliases=["gm51model","gmodel","gmodel_latest","qmodel","qmodel_latest","qmodel_preview",
                 "q35model_preview","glm-5","claude-sonnet-4.5","mode-opaque","cmodel"]
        self.put(".qoder/projects/x/old.jsonl",*[dict(type="assistant",timestamp=core.T,
            message=dict(id=str(i),model=k,usage=dict(total_tokens=30))) for i,k in enumerate(aliases)])
        d=self.read()
        self.assertEqual({r["model"]:r["tokens"] for r in d["display"]["models"]},
                         {"GLM-5.1":30,"GLM":60,"Qwen":60,"Qwen 预览版":30,"Qwen3.5 预览版":30,
                          "GLM-5":30,"Claude Sonnet 4.5":30,"其他":60})
        self.assertEqual(d["totals"]["tokens"],330)
        evidence=str(d["model_evidence"])
        self.assertIn("gm51model",evidence)
        self.assertIn("内置别名",evidence)
        html=(self.out/"report.html").read_text(encoding="utf8")
        for name in ("qmodel_latest","gm51model","gmodel","mode-opaque"):
            self.assertNotIn(name,html)
        from sharing import public_model
        for name in ("Qwen3.5 预览版","Qwen 预览版","Claude Sonnet 4.5"):
            self.assertEqual(public_model(name),name)
        self.assertIsNone(public_model("Qwen 私有预览版"))

    def test_explicit_local_catalog_beats_hint_and_conflicts_stay_unattributed(self):
        state=self.home/APP/"Qoder/User/globalStorage/state.vscdb"
        state.parent.mkdir(parents=True)
        with sqlite3.connect(state) as db:
            db.execute("create table ItemTable(key,value)")
            db.execute("insert into ItemTable values(?,?)",("aicoding.modelMap.enterprise.cache.PRIVATE",
                json.dumps([dict(key=k,displayName=n) for k,n in
                           [("qmodel","Gemini-3-Pro"),("gmodel","Claude-4"),("gmodel","GLM-5.1")]])))
        self.put(".qoder/projects/x/old.jsonl",*[dict(type="assistant",timestamp=core.T,
            message=dict(id=str(i),model=k,usage=dict(total_tokens=30))) for i,k in enumerate(("qmodel","gmodel"))])
        d=self.read()
        self.assertEqual({r["model"]:r["tokens"] for r in d["display"]["models"]},
                         {"Gemini-3-Pro":30,"其他":30})
        self.assertNotIn("PRIVATE",str(d))

    def test_qwenwork_subchat_level_and_dated_qoder_catalog(self):
        office=self.home/APP/"QwenWorkCN/data/agents.db"
        office.parent.mkdir(parents=True)
        with sqlite3.connect(office) as db:
            db.executescript('''create table sub_chats(id,model_level);
                    create table messages(message_id,role,created_at,metadata,sub_chat_id);
                    insert into sub_chats values(1,'kmodel_latest'),(2,'quest-auto');
                    insert into messages values('1','assistant','2025-03-01','{}',1),
                    ('2','assistant','2025-06-02','{}',1),('3','assistant','2025-08-01','{}',2),
                    ('4','assistant','2025-08-01','{"modelId":"glm-5.1"}',2);''')
        self.put(APP+"Qoder/logs/20250401/1-Qoder.log",dict(name="kmodel_latest",displayName="Kimi-K3"))
        d=self.read()
        self.assertEqual(d["totals"]["records"],4)
        self.assertEqual({r["model"]:r["records"] for r in d["display"]["models"]},
                         {"Kimi-K3":1,"其他":2,"GLM-5.1":1})

    def test_quest_session_hint_and_precedence(self):
        dbpath=self.home/APP/"Qoder/SharedClientCache/cache/db/local.db"
        dbpath.parent.mkdir(parents=True)
        with sqlite3.connect(dbpath) as db:
            db.executescript('''create table chat_session(session_id,session_type,preferred_model_info);
                insert into chat_session values('a','quest','{"preferred_model":"qwen3"}'),
                  ('b','normal','{"preferred_model":"glm-5.1"}');
                create table chat_message(id,session_id,request_id,gmt_create,token_info,model_info,role);
                insert into chat_message values('1','a','x','2025-02-01','{}','{}','assistant'),
                   ('2','b','x','2025-02-02','{}','{}','assistant');''')
        d=self.read()
        self.assertEqual({r["model"] for r in d["display"]["models"]},{"qwen3","其他"})

    def test_share_paths_in_cli_output(self):
        import subprocess
        p=self.put("sample.csv","date,model,client,total_tokens","2025-01-02,qwen3,OpenCode,8")
        r=subprocess.run([sys.executable,"-S",str(core.CLI),"--year","2025","--input",p,"--out",self.out],
                         capture_output=True,text=True,timeout=60)
        self.assertEqual(r.returncode,0,r.stderr)
        result=json.loads(r.stdout)
        for key,f in [("annual","annual.png"),("moments","moments"),("preview","preview.png")]:
            self.assertEqual(Path(result[key]),self.out/"share"/f)
        self.out=self.home/"text"
        self.assertFalse({"annual","moments","preview","share"} & set(json.loads(self.run_cli("--input",p))))
