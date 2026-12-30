"""Synthetic DeepSeek Harness logs and SQLite projections. No account required."""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import test_review as core

CLIENT = "DeepSeek Harness"
LOG = ".dsh/sessions/PRIVATE-project/PRIVATE-session/session.v4.jsonl"
HEADER = dict(type="session", version=4, id="PRIVATE-id", isSeeded=False, createdAt=core.S, delegationDepth=0)


def event(kind, seq, **data):
    return dict(type=kind, seq=seq, time=core.S, data=data)


def reply(seq, model="deepseek-v4-pro", tokens=10):
    message = dict(source=dict(provider="router", model=model), content="PRIVATE-content")
    return event("assistant/message", seq, message=message, usage=dict(totalTokens=tokens) if tokens is not None else None)


class Harness(unittest.TestCase):
    setUp, put = core.Review.setUp, core.Review.put
    read, run_cli = core.Review.read, core.Review.run_cli

    def test_isolate_client_and_model_cache_retries_and_period(self):
        chunks = [dict(type="chunk", time=core.S, chunk=dict(type="usage", usage=dict(totalTokens=n))) for n in (4,7)]
        self.put(LOG, HEADER, event("request/context",0,model="deepseek-v4-flash"),
                 event("assistant/attempt",1,stream=chunks), event("llm/retry",2,usage=dict(totalTokens=7)),
                 event("assistant/attempt",3,stream=[]),
                 event("assistant/message",4,stream=chunks, message=reply(4)["data"]["message"],
                       usage=dict(inputTokens=90,outputTokens=15,cacheReadTokens=30,cacheWriteTokens=5,reasoningTokens=9)),
                 event("turn/end",5,usage=dict(totalTokens=147)), reply(6,"qwen3-coder",12),
                 event("compaction/summary",7,model="deepseek-reasoner",usage=dict(totalTokens=11)),
                 reply(8,"deepseek-chat",None), event("user/message",9,usage=dict(totalTokens=900)))
        d=self.read()
        self.assertEqual(d["coverage"][CLIENT]["tokens"],170)
        self.assertEqual((d["totals"]["records"],d["totals"]["metered"]),(5,4))
        self.assertEqual(d["periods"][1]["tokens"],170)
        self.assertEqual({v["vendor"]:v["tokens"] for v in d["vendors"]},{"DeepSeek":158,"阿里巴巴":12})
        self.assertEqual({m["model"]:m["tokens"] for m in d["display"]["models"]},
                         {"DeepSeek-V4-Pro":140,"DeepSeek-V4-Flash":7,"qwen3-coder":12,
                          "deepseek-chat":None,"deepseek-reasoner":11})
        for item in self.out.iterdir():
            self.assertNotIn(b"PRIVATE",item.read_bytes())

    def test_top_generation_only_for_local_or_import(self):
        for suffix, version in (("",0),(".v4",4),(".v10",10),(".v0001",1)):
            self.put(LOG.replace(".v4",suffix),dict(HEADER,version=version),reply(1,tokens=version+1))
        self.put(LOG+".bak",HEADER,reply(99,tokens=1000))
        for args in ((),("--input",str(self.home/".dsh/sessions"))):
            d=self.read(*args)
            self.assertEqual(d["files"][CLIENT],1)
            self.assertEqual(d["totals"]["tokens"],11)
            self.assertEqual(d["diagnostics"]["dsh_older_generations"],2)
            self.out=self.home/"next"

    def test_seeded_history_and_legacy_count(self):
        def marker(seq):
            return event("session/end-seed",seq,inherited=True)
        self.put(LOG,HEADER,reply(0))
        self.put(LOG.replace("PRIVATE-session","fork"),dict(HEADER,id="fork",isSeeded=True),
                 reply(0),marker(1),reply(2),marker(3),reply(4,tokens=20))
        self.put(LOG.replace("PRIVATE-session","old").replace(".v4",".v1"),
                 dict(type="session",version=1,id="old",seedLength=2),reply(0),reply(1),reply(2,tokens=5))
        self.put(LOG.replace("PRIVATE-session","partial"),dict(HEADER,id="partial",isSeeded=True),reply(0))
        d=self.read()
        self.assertEqual(d["totals"]["tokens"],35)
        self.assertEqual(d["diagnostics"]["dsh_seed_incomplete"],1)

    @unittest.skipUnless(shutil.which("zstd"),"needs zstd to build a fixture")
    def test_multiframe_custom_home_and_discovery(self):
        custom = self.home/"other"
        path = custom/Path(LOG).relative_to(".dsh")
        path = path.with_suffix(".jsonl.zstd")
        path.parent.mkdir(parents=True)
        path.write_bytes(b"".join(subprocess.check_output(["zstd","-qc"],input=(json.dumps(row)+"\n").encode())
                                   for row in (HEADER,reply(0),reply(1,tokens=11))))
        with patch.dict(os.environ,{"HOME":str(self.home),"USERPROFILE":str(self.home),"DSH_HOME":str(custom)}):
            self.assertEqual(json.loads(self.run_cli("--discover"))["files"][CLIENT],1)
            self.assertEqual(json.loads(self.run_cli("--discover","--home",str(self.home)))["files"][CLIENT],0)
            self.assertEqual(json.loads(self.run_cli())["totals"]["tokens"],21)
        self.out=self.home/"selected"
        self.assertEqual(self.read("--input",str(path))["totals"]["tokens"],21)

    def test_sqlite_metadata_only_skip_inherited_and_jsonl_mirror(self):
        self.put(LOG,HEADER,reply(0))
        dbpath = self.home/".dsh/sessions/.segments/sessions.sqlite"
        dbpath.parent.mkdir(parents=True)
        db = sqlite3.connect(dbpath)
        db.executescript("""
            CREATE TABLE sessions(session_id TEXT, inherited_count INTEGER);
            INSERT INTO sessions VALUES('PRIVATE-id',0),('fork',1);
            CREATE VIEW session_summary AS SELECT * FROM sessions;
            CREATE TABLE calls(session_id TEXT,segment_id,seq,time,model,input_tokens,output_tokens,
                               cache_read_tokens,cache_write_tokens,reasoning_tokens,body);
            CREATE VIEW session_llm_calls AS SELECT * FROM calls;
        """)
        db.executemany("INSERT INTO calls VALUES(?,?,?,?,?,?,?,?,?,?,?)",[
            (sid,seq+1,seq,core.S,"deepseek-v4-pro",4,3,3,0,2,"PRIVATE-body")
            for sid,seq in (("PRIVATE-id",0),("fork",0),("fork",1))])
        db.commit()
        db.close()
        before=dbpath.read_bytes()
        d=self.read()
        self.assertEqual(d["totals"]["tokens"],20)
        self.assertEqual(d["diagnostics"]["duplicates"],1)
        self.assertEqual(dbpath.read_bytes(),before)
        self.out=self.home/"selected"
        self.assertEqual(self.read("--input",str(dbpath))["totals"]["tokens"],20)

    def test_import_switch_missing_model_and_aliases(self):
        path=self.put("renamed.jsonl",HEADER,event("assistant/message",0,usage=dict(totalTokens=3)),
                      event("request/header",1,header=dict(config=dict(model="deepseek-ai/DeepSeek-R1"))),
                      event("assistant/message",2,usage=dict(totalTokens=11)),
                      event("model/selection",3,model="deepseek-chat"),
                      event("assistant/message",4,usage=dict(prompt_tokens=8,completion_tokens=2,prompt_cache_hit_tokens=6)))
        csv=self.put("export.csv","date,model,total_tokens","2025-03-03,openrouter/deepseek/deepseek-r1,5")
        d=self.read("--input",path,"--input",csv,"--as-client",CLIENT)
        self.assertEqual(d["coverage"][CLIENT]["tokens"],29)
        self.assertEqual({m["model"]:m["tokens"] for m in d["display"]["models"]},
                         {"DeepSeek-R1":16,"deepseek-chat":10,"其他":3})

    def test_web_export_is_not_harness(self):
        data=dict(mapping={"a":dict(message=dict(inserted_at=core.T,model="deepseek-chat",
                                                 fragments=[dict(type="RESPONSE")],usage={"total_tokens":12}))})
        self.put(LOG,HEADER,reply(1,"deepseek-chat",6))
        p=self.put("conversations.json",data)
        d=self.read("--input",p,"--local")
        self.assertEqual(d["coverage"][CLIENT]["tokens"],6)
        self.assertEqual(d["coverage"]["DeepSeek 网页"]["tokens"],12)
        self.assertEqual(d["display"]["vendors"][0]["tokens"],18)

    def test_named_profile_incomplete_and_invalid_usage(self):
        name=LOG.replace(".dsh/",".dsh-work/")
        self.put(name, HEADER, reply(0,"deepseek-r1",15),
                 event("assistant/message",1,usage=dict(inputTokens=10,outputTokens=5)),
                 reply(2,tokens=-1),reply(3,tokens=None))
        self.put(name+".bak",HEADER,reply(4,tokens=4000))
        dbpath=self.home/".dsh/sessions/.segments/sessions.sqlite"
        dbpath.parent.mkdir(parents=True)
        sqlite3.connect(dbpath).close()
        d=self.read()
        self.assertEqual(d["coverage"][CLIENT]["files"],2)
        self.assertEqual(d["totals"]["tokens"],15)
        self.assertEqual(d["totals"]["records"],4)
        self.assertEqual(d["diagnostics"]["dsh_incomplete_usage"],1)
        self.assertEqual(d["diagnostics"]["dsh_missing_view"],1)
        self.assertEqual(d["diagnostics"]["invalid_tokens"],1)

    def test_flat_backup_and_other_session_format(self):
        self.put("flat/session.v2.jsonl",dict(HEADER,version=2),reply(1,tokens=30))
        self.put("flat/session.jsonl",dict(HEADER,version=0),reply(0,tokens=99))
        self.put("flat/sessions/p/id/session.jsonl",dict(timestamp=core.T,client="OpenRouter",
                                                       model="deepseek-v4-pro",total_tokens=10))
        d=self.read("--input",str(self.home/"flat"))
        self.assertEqual(d["totals"]["tokens"],40)
        self.assertEqual(d["coverage"][CLIENT]["tokens"],30)

    @unittest.skipIf(sys.version_info>=(3,14),"Zstandard built into Python")
    def test_missing_decoder_has_specific_diagnostic(self):
        self.put(LOG+".zstd","unreadable compressed fixture")
        result=subprocess.run([sys.executable,"-S",str(core.CLI),"--home",str(self.home),
                               "--out",str(self.out),"--year","2025","--no-images"],
                              capture_output=True,encoding="utf8",env=dict(os.environ,PATH=""))
        self.assertEqual(result.returncode,3)
        self.assertEqual(json.loads(result.stdout)["diagnostics"]["dsh_missing_zstd"],1)
        self.assertIn(CLIENT,result.stderr)
