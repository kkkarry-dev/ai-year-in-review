import csv
import json
import os
import sqlite3
import shutil
import subprocess
import sys
import unittest
import test_review as core

APP="Library/Application Support/"
IDE=APP+"Qoder/SharedClientCache/"
T="2026-01-01T00:00:00+08:00"


class History(unittest.TestCase):
    setUp,put=core.Review.setUp,core.Review.put

    def run_review(self,*args,code=0,python_opts=()):
        r=subprocess.run([sys.executable,*python_opts,str(core.CLI),"--no-share","--year","2026","--tz","+08:00",
             "--home",str(self.home),"--out",str(self.out),*args],capture_output=True,encoding="utf8")
        self.assertEqual(r.returncode,code,r.stderr+r.stdout[:120])
        if not code and "--diagnose" not in args:
            return json.loads((self.out/"summary.json").read_text(encoding="utf8"))
        return r.stdout

    def ide(self,name,rows):
        path=self.home/IDE/"cache/db"/name
        path.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(path)
        db.execute("CREATE TABLE chat_message(id,session_id,request_id,gmt_create,token_info,model_info,role,content)")
        db.executemany("INSERT INTO chat_message VALUES(?,?,?,?,?,?,?,?)",rows)
        db.commit()
        db.close()

    def test_ide_backup_id_not_request_and_no_session_join(self):
        base=("m1","session-PRIVATE","shared-request",1775088000000,
              '{"prompt_tokens":90,"completion_tokens":12,"cached_tokens":75,"max_input_tokens":120000}',
              '{"model_key":"q35model_preview"}',"assistant","SECRET")
        self.ide("local.db",[base,("m2",*base[1:]),("m3",*base[1:4],"",*base[5:]),
               ("m4",*base[1:4],'{"max_input_tokens":8000}',*base[5:]),
               ("m5",*base[1:6],"user","SECRET")])
        self.ide("local.db.bak-20260630",[base,("old",*base[1:3],1767225600000,*base[4:])])
        self.put(IDE+"cli/projects/a/sub/msgs.jsonl",dict(role="assistant",id="m1",session_id=base[1],
             created_at=base[3],model="ultimate",parts=[]))
        d=self.run_review()
        self.assertEqual(d["totals"]["tokens"],306)
        self.assertEqual(d["totals"]["records"],5)
        self.assertEqual(d["totals"]["first"],"2026-01-01")
        self.assertEqual(d["totals"]["unknown_model"],0)
        self.assertEqual(d["models"][0]["model"],"q35model_preview")
        self.assertEqual(d["models"][0]["kinds"],["未解析别名"])
        self.assertNotIn("PRIVATE",str(d))
        self.assertNotIn("SECRET",str(d))

    def test_recover_h1_and_track_missing_separately(self):
        def old(i):
            return dict(role="assistant",id=str(i),created_at=f"2026-{i:02}-01",model="qwen3",parts=[dict(text="secret")])
        self.put(".qoder/cache/projects/p/conversation-history/a/msgs.json",dict(messages=[old(1)]))
        self.put(".qoder/archived_sessions/a/log.jsonl",old(2))
        self.put(".qoderwork/projects/foo/archive/chat.jsonl",old(3))
        self.put(IDE+"cli/projects/root/a/a.jsonl",old(4),dict(type="assistant",timestamp="2026-04-01",
             message=dict(id="4",usage=dict(input_tokens=0,output_tokens=0,cache_read_input_tokens=0,cache_creation_input_tokens=0))))
        self.put(".qwenworkcn/projects/a/a.jsonl",old(5))
        self.put(".qoder-cli/projects/f/1.jsonl",old(6))
        self.put(".qoder/logs/sessions/p/abc/segments/a.jsonl",dict(type="turn.finished",ts="2026-11-05",
                data=dict(input_tokens=12,output_tokens=8)))
        d=self.run_review()
        self.assertEqual([p["records"] for p in d["periods"][:12:2]],[1]*6)
        self.assertEqual(d["totals"]["first_metered"],"2026-11-05")
        self.assertEqual(d["totals"]["first"],"2026-01-01")
        self.assertEqual(d["monthly"]["Qoder IDE"][3]["status"],"仅有记录")
        self.assertEqual(d["monthly"]["Qoder CLI"][10]["tokens"],20)
        self.assertEqual(d["monthly"]["Qoder CLI"][6]["status"],"没有发现")
        self.assertEqual(d["monthly"]["ChatGPT"][0]["status"],"需导入")
        with (self.out/"monthly-coverage.csv").open(encoding="utf-8-sig") as fp:
            rows=list(csv.DictReader(fp))
        self.assertEqual(len(rows),len(d["monthly"])*12)
        self.assertEqual(sum(int(row['tokens'] or 0) for row in rows),20)

    def test_legacy_db_only_dated_entries_and_november_segment(self):
        self.put(".qoder/projects/foo/s.jsonl",dict(type="assistant",timestamp=T,sessionId="s",
             message=dict(id="a",model="qwen3.5",usage={})))
        self.put(".qoder/logs/sessions/w/s/segments/new.jsonl",dict(type="turn.finished",ts="2026-11-15",
             data=dict(input_tokens=20,output_tokens=2)))
        d=self.run_review()
        self.assertEqual((d["totals"]["first"],d["totals"]["tokens"]),("2026-01-01",22))

    def test_qoder_old_and_new_delta_same_request_id(self):
        self.put(IDE+"cli/projects/abc/1.jsonl",*[dict(role="assistant",session_id="s",id=str(i),
                   request_id="same",created_at=T,model="gmodel",parts=[]) for i in range(4)])
        self.put(IDE+"cli/projects/other/1.jsonl",*[dict(type="assistant",sessionId="s",timestamp=T,
                   message=dict(id=str(i),usage={"input_tokens":0,"output_tokens":0})) for i in range(4)])
        d=self.run_review()
        self.assertEqual(d["totals"]["records"],4)
        self.assertIsNone(d["totals"]["tokens"])

    @unittest.skipUnless(shutil.which("zstd"),"requires zstd test fixture")
    def test_zstd_history_system_python_without_package(self):
        target=self.home/".codex/archived_sessions/one.jsonl.zst"
        target.parent.mkdir(parents=True)
        raw=json.dumps(dict(type="event_msg",timestamp=T,payload=dict(type="token_count",
            info=dict(last_token_usage=dict(total_tokens=303)))))
        target.write_bytes(subprocess.check_output(["zstd","-cq"],input=raw.encode()))
        d=self.run_review(python_opts=("-S",))
        self.assertEqual(d["totals"]["tokens"],303)

    def test_flash_database_is_qwen_office_not_opencode(self):
        path=self.home/".qwenworkcn/.harness/flash-cli/qwenwork/qwenwork.db"
        path.parent.mkdir(parents=True)
        db=sqlite3.connect(path)
        db.executescript("""
          CREATE TABLE session_message(id,session_id,type,time_created,data);
          CREATE TABLE message(id,session_id,time_created,data);
          INSERT INTO message VALUES ('a','qa',1767225600000,'{"modelID":"qwen3.5","role":"assistant","tokens":{"total":65000,"input":348,"cache":{"read":50000}}}'),
             ('b','qb',1767225600000,'{"role":"assistant","modelID":"qwen3","tokens":{"input":0,"output":0,"cache":{"read":0}}}'),
             ('c','qu',1767225600000,'{"role":"user","tokens":{"total":1000}}');
        """)
        db.close()
        aux=self.home/APP/"QwenWorkCN/data/agents-1.db"
        aux.parent.mkdir(parents=True)
        db=sqlite3.connect(aux)
        db.executescript("""
           CREATE TABLE messages(message_id,role,created_at,metadata);
           INSERT INTO messages VALUES ('ux','assistant',1767225600,'{}'), ('uxb','assistant',1767312000,'{}');
        """)
        db.close()
        d=self.run_review()
        self.assertEqual(d["coverage"]["QwenWorkCN"]["tokens"],65000)
        self.assertEqual(d["coverage"]["QwenWorkCN"]["records"],3)
        self.assertEqual(d["totals"]["metered"],1)
        self.assertEqual(d["coverage"]["OpenCode"]["records"],0)

    def test_primary_ide_wins_over_backup_and_jsonl(self):
        a=("id-1","s","request",1775088000000,'{"prompt_tokens":90,"completion_tokens":12}',
           '{"model_key":"q35model_preview"}',"assistant","redacted")
        self.ide("local.db.bak-20260630",[(*a[:4],'{"prompt_tokens":800,"completion_tokens":12}',*a[5:])])
        self.ide("local.db",[a])
        self.put(IDE+"cli/projects/s/1.jsonl",dict(timestamp="2026-04-02",sessionId="s",type="assistant",
            message=dict(id="id-1",usage=dict(total_tokens=9999))))
        self.assertEqual(self.run_review()["totals"]["tokens"],102)

    def test_permission_failure_is_counted_without_content(self):
        sys.path.insert(0,str(core.CLI.parent))
        try:
            from sources import Diagnostics, matched
            from metrics import coverage
            from unittest.mock import patch
            diag=Diagnostics()
            with patch("os.scandir",side_effect=PermissionError(1,"Operation not permitted","PRIVATE")):
                self.assertEqual(list(matched(self.home,"**/*.jsonl","Qoder CLI",diag)),[])
            self.assertEqual(coverage({"Qoder CLI":0},[],diag)["Qoder CLI"]["status"],"缺权限")
            self.assertNotIn("PRIVATE",str(diag))
        finally:
            sys.path.pop(0)

    def test_structural_inventory_has_no_raw_values_even_when_unrecognized(self):
        self.put(".qoder/projects/p/secret-path.jsonl",dict(type="assistant",timestamp=T,
            message=dict(id="msg-private",content="secret prompt",model="sensitive-model",
                         usage=dict(input_tokens=50,unknown_secret_field="secret key"))))
        self.ide("local.db",[("private-id","p","r",123,'{}','{}',"assistant","SECRET")])
        out=self.run_review("--diagnose")
        text=(self.out/"formats.json").read_text(encoding="utf8")
        for private in ("secret","private","sensitive-model",str(self.home)):
            self.assertNotIn(private,(out+text).lower())
        self.assertIn("input_tokens",text)
        self.assertIn("token_info",text)
        self.assertFalse((self.out/"report.html").exists())

    def test_doubao_office_export_missing_tokens(self):
        path=self.put("导出.json",dict(messages=[
             dict(role="user",createdAt=T,content="SECRET"),
             dict(role="assistant",message_id="1",createdAt=T,content="SECRET"),
             dict(role="bot",message_id="2",createdAt="2026-04-01",usage=dict(total_tokens=121),
                  model="doubao-seed")]))
        d=self.run_review("--input",path,"--as-client","豆包办公")
        self.assertEqual(d["coverage"]["豆包办公"]["records"],2)
        self.assertEqual(d["monthly"]["豆包办公"][0]["status"],"仅有记录")
        self.assertEqual(d["totals"]["tokens"],121)
        self.assertNotIn("SECRET",str(d))

    def test_unsupported_and_opaque_only_still_generates_monthly_diagnostics(self):
        self.put(".qoder/projects/a/1.jsonl",dict(type="unknown"))
        self.run_review(code=3)
        self.assertTrue((self.out/"monthly-coverage.csv").exists())
        self.assertTrue((self.out/"diagnostics.json").exists())
        self.assertFalse((self.out/"report.html").exists())

    def test_partial_office_historical_and_legacy_login_filtered(self):
        self.put(".qwenworkcn/projects/a/session.jsonl",dict(type="assistant",timestamp=T,sessionId="x",
            message=dict(id="new",usage=dict(input_tokens=20,output_tokens=1))))
        self.put(".qwenworkcn/projects/a/old.jsonl",dict(timestamp=T,type="assistant",
            message=dict(id="legacy",model="mode-"+"f"*32,usage=dict(credits=10))))
        self.put(".qwenworkcn/projects/a/config.jsonl",dict(type="config",token="SECRET"))
        d=self.run_review()
        self.assertEqual(d["totals"]["records"],2)
        self.assertEqual(d["monthly"]["QwenWorkCN"][0]["metered"],1)
        self.assertEqual(next(r for r in d["series"] if r["model"].startswith("mode-"))["model_kind"],"未解析别名")

    def test_accepted_only_local_import_no_scan(self):
        path=self.put("history.csv","date,model,total_tokens","2026-01-01,qwen3,300")
        self.put(".qoder/projects/p/msg.jsonl",dict(type="assistant",timestamp=T,usage=dict(total_tokens=9999)))
        r=subprocess.run([sys.executable,str(core.CLI),"--year","2026","--input",path,
              "--as-client","Qoder IDE","--out",str(self.out)],capture_output=True,encoding="utf8")
        self.assertEqual(r.returncode,0,r.stderr)
        d=json.loads((self.out/"summary.json").read_text(encoding="utf8"))
        self.assertEqual(d["coverage"]["Qoder IDE"]["tokens"],300)

    def test_claude_vscode_and_stats_cache_supplement_only(self):
        self.put(".claude/projects/x/m.jsonl",dict(timestamp="2026-02-07",entrypoint="claude-vscode",
                    type="assistant",message=dict(id="abc",model="glm-4.6",
                      usage=dict(input_tokens=90,output_tokens=10))),
                 dict(timestamp="2026-02-08",type="assistant",message=dict(id="old",
                       model="qwen3-max",usage=dict(input_tokens=50,output_tokens=9))))
        self.put(".claude/stats-cache.json",dict(dailyModelTokens=[
            {"date":"2026-02-05","tokensByModel":{"GLM-4.6":500}},
            {"date":"2026-02-05","tokensByModel":{"GLM-4.6":500}},
            {"date":"2026-02-06","tokensByModel":{"GLM-4.6":300}},
            {"date":"2026-02-07","tokensByModel":{"GLM-4.6":341}},
            {"date":"2026-02-08","tokensByModel":{"qwen3-max":341}},
            {"date":"2026-02-10","tokensByModel":{"GLM-4.6":50}}],
            dailyActivity=[dict(date="2026-01-01",messageCount=20)],modelUsage={"glm-4.6":99999}))
        d=self.run_review()
        self.assertEqual((d["totals"]["tokens"],d["totals"]["records"]),(1009,5))
        self.assertEqual(d["coverage"]["Claude Code 日汇总"]["tokens"],850)
        self.assertEqual(d["coverage"]["Claude VS Code"]["tokens"],100)
        self.assertEqual(d["coverage"]["Claude Code"]["tokens"],59)
        self.assertEqual({m["vendor"] for m in d["vendors"]},{"智谱","阿里巴巴"})
        self.assertEqual(d["totals"]["first"],"2026-02-05")
        self.assertIsNone(d["periods"][0]["tokens"])

    def test_id_dedup_id_shared_across_ingestion_and_import(self):
        path=self.put(".qoder/projects/p/log.jsonl",dict(timestamp=T,type="assistant",
                     message=dict(id="qoder-msg",model="glm-4",usage={"total_tokens":45})))
        path=self.put("old.csv","date,model,client,request_id,total_tokens","2026-01-01,glm-4,Qoder CLI,qoder-msg,45")
        d=self.run_review("--input",path)
        self.assertEqual(d["totals"]["tokens"],45)

    def test_legacy_keys_stay_distinct_until_catalog_mapping(self):
        self.put(".qoder/projects/p/log.jsonl",dict(timestamp=T,type="assistant",
            message=dict(id="r1",model="gmodel",usage=dict(credits=0.3))))
        self.put(".qoder/projects/p/file.jsonl",dict(timestamp=T,type="assistant",
            message=dict(id="r2",model="q35model_preview",usage=dict(total_tokens=345))))
        d=self.run_review()
        self.assertEqual(d["totals"]["unknown_model"],0)
        self.assertEqual({r["model"] for r in d["models"]},{"gmodel","q35model_preview"})
        self.assertEqual({r["model_kind"] for r in d["series"]},{"未解析别名"})

    def test_no_raw_secrets_in_model_labels(self):
        self.put(".qoder/projects/p/log.jsonl",dict(timestamp=T,type="assistant",
                     message=dict(model="sk-myPrivate",usage={"total_tokens":40})),
                     dict(timestamp=T,type="assistant",message=dict(model="AKID"+"G"*24,usage={"total_tokens":1})),
                     dict(timestamp=T,type="assistant",message=dict(model="LTAI"+"R"*20,usage={"total_tokens":3})))
        d=self.run_review()
        self.assertEqual(d['totals']['unknown_model'],3)

    def test_unknown_agent_with_claude_shaped_data_keeps_its_name(self):
        log=self.put("export.jsonl",dict(type="assistant",timestamp=T,client="Other IDE",
             message=dict(model="glm-4",usage=dict(total_tokens=75))))
        d=self.run_review("--input",log)
        self.assertEqual(d["clients"][0]["client"],"Other IDE")
        self.assertEqual(d["vendors"][0]["vendor"],"智谱")
        self.assertNotIn("导入",d["coverage"])

    def test_invalid_metadata_does_not_break_other_clients(self):
        self.put(".qwenworkcn/projects/bad.jsonl",dict(type="assistant",timestamp=T,sessionId={"id":"invalid"},
            message=dict(id="weird",model="qwen3",usage=dict(total_tokens=15))))
        self.put(".qoder/projects/old.jsonl",dict(role="assistant",id="good",created_at=T,model="glm-4",parts=[]))
        d=self.run_review()
        self.assertEqual(d["coverage"]["Qoder CLI"]["records"],1)

    def test_node_can_read_zstd_without_system_codec(self):
        node=shutil.which("node")
        if not node or subprocess.call([node,"-e","process.exit(require('node:zlib').zstdCompressSync?0:2)"]):
            self.skipTest("Node zstd codec not available")
        dest=self.home/".codex/sessions/y.jsonl.zst"
        dest.parent.mkdir(parents=True)
        raw=json.dumps(dict(type="event_msg",timestamp=T,payload=dict(type="token_count",
            info=dict(last_token_usage=dict(total_tokens=79)))))
        dest.write_bytes(subprocess.check_output([node,"-e",
          "process.stdout.write(require('node:zlib').zstdCompressSync(require('node:fs').readFileSync(0)))"],input=raw.encode()))
        tools=self.home/"bin"
        tools.mkdir()
        if os.name=="nt":
            self.skipTest("Isolated PATH test uses POSIX symlinks")
        (tools/"node").symlink_to(node)
        r=subprocess.run([sys.executable,"-S",str(core.CLI),"--home",str(self.home),
            "--out",str(self.out),"--tz","+08:00","--year","2026"],env={**os.environ,"PATH":str(tools)},
            capture_output=True,encoding="utf8")
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(json.loads((self.out/"summary.json").read_text())["totals"]["tokens"],79)
