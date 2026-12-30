import json
import sqlite3
import unittest

import test_review as core

T=core.T
S=core.S
APP="Library/Application Support/"


class MoreSources(unittest.TestCase):
    setUp, put = core.Review.setUp, core.Review.put
    run_cli, read = core.Review.run_cli, core.Review.read

    def db(self,name,sql):
        f=self.home/name
        f.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(f)
        db.executescript(sql)
        db.close()
        return f

    def test_opencode_new_and_old_precedence(self):
        self.db(".local/share/opencode/opencode.db",f"""
          CREATE TABLE session_message(id,type,time_created,data);
          INSERT INTO session_message VALUES ('m','assistant',{S},'{{"model":{{"id":"mode-{'a'*32}"}},"tokens":{{"input":10,"output":6,"cache":{{"read":7,"write":3}}}}}}'),
            ('n','user',{S},'{{"tokens":{{"total":999}}}}'),('o','assistant',{S},'{{"model":{{"id":"qwen3"}},"tokens":{{"total":72}}}}');
          CREATE TABLE session_v2(total_tokens);
          INSERT INTO session_v2 VALUES (99999);""")
        self.db(".local/share/opencode/opencode-dev.db",f"""
          CREATE TABLE message(id,time_created,data);
          INSERT INTO message VALUES ('p',{S},'{{"role":"assistant","modelID":"glm-4","tokens":{{"total":16}}}}');
          CREATE TABLE session_message(id,type,time_created,data);
          INSERT INTO session_message VALUES ('x','assistant',{S},'{{"tokens":{{"total":9999}}}}');""")
        d=self.read()
        self.assertEqual((d["totals"]["tokens"],d["totals"]["unknown_model"]),(114,0))
        self.assertEqual(next(r for r in d["models"] if r["model"].startswith("mode-"))["kinds"],["未解析别名"])

    def test_qoder_shared_streams_and_missing(self):
        def row(n):
            return dict(timestamp=T,type="assistant",message=dict(id="x",model="qwen3-coder",role="assistant",
                content="PRIVATE-PROMPT",usage=dict(input_tokens=100,cache_read_input_tokens=80,
                output_tokens=n,request_id="req-1")))
        self.put(".qoder/projects/a/xyz/subagents/sub.jsonl",row(1),row(14))
        self.put(".qoder/projects/a/another.jsonl",row(14))
        self.put(".qoder-cli/ai-stats/private.jsonl",dict(timestamp=T,type="assistant",message=dict(usage=dict(total_tokens=12345))))
        self.put(".qoder-cn/projects/b/xxx.jsonl",dict(timestamp=T,type="assistant",
            message=dict(model="qfmodel",id="y",usage=dict(input_tokens=0,output_tokens=0,credits=10))))
        self.put(".qwenworkcn/projects/a/b/c.jsonl",dict(timestamp=T,type="assistant",
            message=dict(id="q",model="qwen-max",usage=dict(total_tokens=17))))
        self.put(".qoderwork/projects/a/agent/1.jsonl",dict(type="assistant",timestamp=T,
            message=dict(id="w",model="auto",usage={"credits":3})))
        d=self.read()
        self.assertEqual((d["totals"]["tokens"],d["totals"]["metered"],d["totals"]["records"]),(131,2,4))
        self.assertEqual(d["coverage"]["QoderWork"]["status"],"仅有记录")
        self.assertEqual(d["coverage"]["QwenWorkCN"]["status"],"已计入")
        self.assertEqual(d["files"]["Qoder CLI"],3)
        self.assertEqual(next(r for r in d["models"] if r["model"]=="qfmodel")["kinds"],["未解析别名"])
        for f in self.out.iterdir():
            self.assertNotIn('PRIVATE-PROMPT', f.read_text(encoding="utf8"))

    def test_desktop_null_and_ide_and_sql_jsonl_overlap(self):
        self.put(".qoder/projects/a/1.jsonl",dict(timestamp=T,type="assistant",
           message=dict(id="msg-1",model="deepseek-v3",usage=dict(total_tokens=102,request_id="req-1"))))
        self.db(APP+"com.qoder.app.stable/main.sqlite",f"""
        CREATE TABLE chat_session_messages(id,request_id,role,created_at,turn_total_tokens,model,content);
        INSERT INTO chat_session_messages VALUES ('abc','req-1','assistant',{S},102,'deepseek-v3','SECRET'),
          ('def','req-2','assistant',{S},NULL,'auto','SECRET'),('g',NULL,'user',{S},500,'auto','SECRET');""")
        self.db(APP+"Qoder/SharedClientCache/cache/db/local.db",f"""
        CREATE TABLE chat_message(message_id,session_id,gmt_create,model_info,token_info,content);
        INSERT INTO chat_message VALUES ('msg2','session-id',{S},'{{"model_key":"ultimate"}}',
        '{{"prompt":100,"cached":45,"completion":10}}','SECRET');""")
        d=self.read()
        self.assertEqual(d["totals"]["tokens"],212)
        self.assertEqual(d["totals"]["records"],3)
        self.assertEqual(d["coverage"]["Qoder Desktop"]["status"],"仅有记录")
        self.assertEqual(d["coverage"]["Qoder IDE"]["tokens"],110)
        self.assertNotIn("SECRET",str(d))
        self.assertEqual(next(r for r in d["models"] if r["model"]=="Qoder IDE / Ultimate")["kinds"],["产品模式"])

    def test_qoder_segments_not_turn_snapshots(self):
        finish=lambda i: dict(type="turn.finished",ts=f"2025-01-{1+i//24:02d}T{i%24:02d}:20:00+08:00",
            seq=i,turn_id=str(i%81),data=dict(input_tokens=200+i,output_tokens=7,
             cache_read_input_tokens=111,cache_creation_input_tokens=5,num_turns=13,reason="private"))
        rows=[finish(i) for i in range(107)]
        self.put(".qoder/logs/sessions/p/private-session/segments/0.jsonl",*rows,rows[-1],
                 dict(rows[0],type="fork.agent.completed"))
        self.put(".qoder/projects/p/private-session.jsonl",dict(timestamp=T,type="assistant",
            message=dict(id="m",model="qwen3-max",usage=dict(input_tokens=300,output_tokens=90))))
        self.put(".qoder-cn/logs/sessions/p/different/segments/a.jsonl",dict(rows[0],
                 data=dict(input_tokens=0,output_tokens=0)))
        self.db(APP+"com.qoder.app.stable/main.sqlite",f"""
           CREATE TABLE chat_session_messages(message_id,session_id,role,created_at,turn_total_tokens);
           INSERT INTO chat_session_messages VALUES ('db-only','private-session','assistant',{S},NULL);""")
        d=self.read()
        self.assertEqual(d["totals"]["tokens"],27820)
        self.assertEqual(d["totals"]["metered"],107)
        self.assertEqual(d["coverage"]["Qoder Desktop"]["status"],"已合并")
        self.assertNotIn("private-session",str(d))

    def test_qoder_ide_migration_and_office_sql(self):
        root=APP+"Qoder/SharedClientCache/cli/projects/"
        self.put(root+"legacy/s.jsonl",dict(role="assistant",id="same",session_id="s",
                 model="qwen3",created_at=S,parts=[{"text":"PRIVATE"}]))
        self.put(root+"new/f/s.jsonl",dict(type="assistant",timestamp=T,sessionId="s",
                 message=dict(id="same",usage=dict(input_tokens=0,output_tokens=0),model="auto")))
        for product in ("QoderWork","QwenWorkCN"):
            for sub in ("","-backup"):
                extra="INSERT INTO messages VALUES ('m2','assistant',1736956800,'{}','PRIVATE');" if sub else ""
                self.db(APP+product+"/data/agents"+sub+".db","""
                CREATE TABLE messages(message_id,role,created_at,metadata,content);
                INSERT INTO messages VALUES ('m1','assistant',1736956800,'{"sessionId":"secret-session","modelId":"qwen3.5"}','PRIVATE');
                INSERT INTO messages VALUES ('u','user',1736956800,'{}','PRIVATE');
                """+extra)
        d=self.read()
        self.assertEqual(d["coverage"]["QwenWorkCN"]["records"],2)
        self.assertEqual(d["coverage"]["QoderWork"]["records"],2)
        self.assertEqual(d["coverage"]["Qoder IDE"]["records"],1)
        self.assertIsNone(d["totals"]["tokens"])
        self.assertNotIn("secret-session",str(d))
        self.assertNotIn("PRIVATE",str(d))

    def test_orca_matched_only_not_additive(self):
        handles=[dict(handle=dict(agent=a,nativeId=s,threadId=s)) for a,s in (
            ("codex","native-1"),("codex","native-2"),("opencode","native-3"),("antigravity","native-4"))]
        self.db(APP+"orca/agent-session-domain.db","""CREATE TABLE agent_session_records(record_json);
          INSERT INTO agent_session_records VALUES ('"""+json.dumps(dict(providerHandleChain=handles))+"""');""")
        self.put(".codex/sessions/a.jsonl",dict(type="session_meta",payload=dict(id="native-1")),
                 dict(type="event_msg",timestamp=T,payload=dict(type="token_count",info=dict(last_token_usage={"total_tokens":130}))))
        self.db(".local/share/opencode/opencode.db",f"""CREATE TABLE session_message(id,type,time_created,data,session_id);
          INSERT INTO session_message VALUES ('msg','assistant',{S},'{{"model":{{"id":"glm-4"}},"tokens":{{"total":45}}}}','native-3');""")
        for base in (APP+"orca/agy-sessions/example/",".gemini/antigravity/"):
            self.db(base+"conversations/native-4.db","""CREATE TABLE gen_metadata(idx,data BLOB,size);
               INSERT INTO gen_metadata VALUES (123,'PRIVATE',3000);""")
        d=self.read()
        self.assertEqual((d["totals"]["tokens"],d["totals"]["records"]),(175,2))
        self.assertEqual(d["orca"]["Codex"],dict(referenced=2,matched=1))
        self.assertEqual(d["orca"]["OpenCode"]["matched"],1)
        self.assertEqual(d["orca"]["Antigravity"]["matched"],1)
        self.assertNotIn("native-",str(d))

    def test_kimi_desktop_workbuddy_anti(self):
        event=dict(type="usage.record",model="k3-agent",time=S,usageScope="turn",
            usage=dict(inputOther=8,output=4,inputCacheRead=20,inputCacheCreation=10))
        for base in (APP+"kimi-desktop/daimon-share/daimon/runtime/kimi-code/home/",".kimi-code/"):
            self.put(base+"sessions/proj/s/agents/main/wire.jsonl",event,dict(event,usageScope="session"))
        work=dict(type="message",status="completed",role="assistant",timestamp=S,sessionId="s",
             id="a",providerData=dict(model="deepseek-v3",traceId="trace"),
             usage=dict(input_tokens=20,output_tokens=15,cache_read_input_tokens=10))
        self.put(".workbuddy/projects/x/y.jsonl",work,dict(work,id="b",status="incomplete"),
            dict(work,id="c",type="function_call"),dict(work,role="user",id="d"))
        agy=dict(type="PLANNER_RESPONSE",step_index=0,created_at=T,model="gemini-3",input_tokens=50,
                 cache_read_tokens=20,output_tokens=13,thinking="PRIVATE")
        for name in ("transcript","transcript_full"):
            self.put(".gemini/antigravity/brain/s/.system_generated/logs/"+name+".jsonl",agy,dict(agy,type="USER_INPUT"))
        d=self.read()
        self.assertEqual(d["totals"]["tokens"],160)
        self.assertEqual(d["totals"]["records"],3)
        self.assertEqual(d["coverage"]["WorkBuddy"]["tokens"],35)
        self.assertEqual(d["coverage"]["Antigravity"]["tokens"],83)
        self.assertNotIn("PRIVATE",str(d))
