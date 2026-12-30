"""Five client/model coverage checks. Fixtures contain no actual chat history."""
import json
import sqlite3
import unittest
from pathlib import Path

import test_review as core

CDB="Library/Application Support/Cursor/User/globalStorage/state.vscdb"
WDB="AppData/Roaming/Cursor/User/globalStorage/state.vscdb"
BUILD="Grok Build"
GROOT=".grok/sessions/PRIVATE/s1/updates.jsonl"
GHOST=".grok/agent-host/sessions/s1/usage.json"


def totals(d,dimension="model"):
    return {r[dimension]:r["tokens"] for r in d["display"][dimension+"s"]}


def update(kind,ms=core.S,model=None,usage=None,total=None):
    data=dict(sessionUpdate=kind)
    if model:
        data["_meta"]={"modelId":model}
    if usage:
        data["usage"]=usage
    meta=dict(agentTimestampMs=ms)
    if total is not None:
        meta["totalTokens"]=total
    return dict(method="session/update",params=dict(sessionId="s1",update=data,_meta=meta))


def inference(sid,ts=core.T):
    return dict(msg="shell.turn.inference_done",ts=ts,sid=sid,
                ctx=dict(loop_index=1,prompt_tokens=20,completion_tokens=8,cached_prompt_tokens=10,reasoning_tokens=2))


def bubble(model,ts=core.T,n=20,role=2):
    return dict(type=role,createdAt=ts,modelInfo=dict(modelName=model),text="PRIVATE-prompt",
                tokenCount=dict(inputTokens=n,outputTokens=3))


class FiveSources(unittest.TestCase):
    setUp,put,read,run_cli=core.Review.setUp,core.Review.put,core.Review.read,core.Review.run_cli

    def safe(self):
        for f in self.out.iterdir():
            self.assertNotIn(b'PRIVATE',f.read_bytes())

    def db(self,rel,items):
        p=self.home/rel
        p.parent.mkdir(parents=True,exist_ok=True)
        with sqlite3.connect(p) as c:
            c.execute('CREATE TABLE cursorDiskKV(key TEXT PRIMARY KEY,value TEXT)')
            c.executemany("INSERT INTO cursorDiskKV VALUES (?,?)",[(k,json.dumps(v)) for k,v in items])
        c.close()
        return p

    def test_model_families_do_not_confuse_muse_spark_with_spark(self):
        sources=["Meta/Muse-Spark","muse_spark","muse spark","openrouter/meta-llama/muse-spark",
                 "meta-models/Muse-Spark-Open-816B-A42B","spark-4","xai/grok-4.1-fast","x-ai/grok-4.1-fast",
                 "cursor/composer-1.5","Cursor Composer 1.5","cursor/claude-opus-4"]
        f=self.put("models.json",[dict(timestamp=core.T,model=m,total_tokens=2) for m in sources])
        d=self.read("--input",f)
        self.assertEqual(totals(d,"vendor"),{"Meta":10,"科大讯飞":2,"xAI":4,"Cursor":4,"Anthropic":2})
        self.assertEqual(totals(d)["Muse Spark"],8)
        self.assertEqual(totals(d)["Muse Spark Open 816B A42B"],2)
        self.assertEqual(totals(d)["Composer 1.5"],4)

    def test_grok_build_host_replaces_legacy_and_inference_for_matching_session_only(self):
        self.put(GHOST,dict(sessionId="s1",session=dict(totalTokens=99000),turns=[
             dict(turnId="PRIVATE-a",endedAt=core.T,totalTokens=130,modelUsage={
                 "grok-4.7":dict(inputTokens=100,outputTokens=20,cachedReadTokens=50,reasoningTokens=8),
                 "meta/muse-spark":dict(totalTokens=10)}),
             dict(turnId="PRIVATE-b",endedAt="2025-01-05",totalTokens=40,primaryModelId="grok-4.7")]))
        self.put(GROOT,update("turn_completed",model="grok-4.7",usage=dict(totalTokens=120)))
        self.put(".grok/logs/unified.jsonl",inference("s1"),
                 dict(msg="model changed",ts=core.T,sid="s2",ctx=dict(model="grok-4.7")),
                 inference("s2"),inference("s2"))
        d=self.read()
        self.assertEqual(totals(d,"client"),{BUILD:198})
        self.assertEqual(totals(d,"vendor"),{"Meta":10,"xAI":188})
        self.assertEqual(d["periods"][0]["tokens"],40)
        self.assertEqual(d["totals"]["records"],4)
        self.safe()

    def test_grok_build_updates_do_not_repeat_cache_reasoning_or_snapshots(self):
        self.put(GROOT,update("user_message_chunk",model="grok-4.5"),
                 update("agent_thought_chunk",total=180),update("agent_message_chunk",total=190),
                 update("turn_completed",usage=dict(inputTokens=170,outputTokens=20,reasoningTokens=10,cachedReadTokens=25)),
                 update("user_message_chunk",core.S+1000,model="grok-4.6"),
                 update("turn_completed",core.S+2000,usage=dict(totalTokens=34)))
        d=self.read()
        self.assertEqual(totals(d,"client"),{BUILD:224})
        self.assertEqual(d["totals"]["records"],2)

    def test_grok_legacy_baseline_across_year(self):
        self.put(GROOT,update("available_commands_update",1735603200000,total=100),
                 update("user_message_chunk",model="grok-4"),update("agent_message_chunk",total=120),
                 update("agent_message_chunk",total=160),update("agent_message_chunk",total=160),
                 update("user_message_chunk",core.S+3000,model="grok-4.5"),
                 update("agent_message_chunk",core.S+4000,total=200))
        d=self.read()
        self.assertEqual(d["totals"]["tokens"],100)
        self.assertEqual(d["totals"]["records"],2)

    def test_grok_export_and_model_unknown(self):
        def reply(role,key,when,**extra):
            return dict(response=dict(sender=role,_id=key,create_time=when,message="PRIVATE",**extra))
        a=reply("assistant","PRIVATE-1",{"$date":{"$numberLong":str(core.S)}},model_name="grok-4.6",usage=dict(total_tokens=98))
        p=self.put("prod-grok-backend.json",dict(conversations=[dict(conversation={"id":"PRIVATE"},responses=[
            reply("human","h",core.T),a,reply("tool","t",core.T),a,reply("grok","u",core.T)])]))
        d=self.read("--input",p)
        self.assertEqual(totals(d,"client"),{"Grok":98})
        self.assertEqual((d["totals"]["records"],d["totals"]["unknown_model"]),(2,1))
        self.assertEqual(totals(d,"vendor")["xAI"],98)
        self.safe()

    def test_cursor_bubbles_filter_user_empty_and_non_bubble_without_any_changes(self):
        path=self.db(CDB,[("bubbleId:PRIVATE:b1",bubble("composer-2",n=30)),
                          ("bubbleId:PRIVATE:b2",bubble("grok-4",role=1)),
                          ("unrelated:PRIVATE",bubble("gpt-4")),
                          ("bubbleId:PRIVATE:b3",dict(bubble("claude-sonnet-4"),tokenCount={})),
                          ("bubbleId:PRIVATE:b4",dict(bubble("grok-4"),isError=True))])
        original=path.read_bytes()
        self.db(WDB,[("bubbleId:PRIVATE:b1",bubble("composer-2",n=30)),
                     ("bubbleId:PRIVATE:b5",bubble("muse-spark"))])
        self.db("AppData/Roaming/Code/User/globalStorage/state.vscdb",[("bubbleId:a:b",bubble("gpt-4"))])
        d=self.read()
        self.assertEqual(d["files"]["Cursor"],2)
        self.assertEqual(totals(d,"client"),{"Cursor":56})
        self.assertEqual(d["totals"]["records"],3)
        self.assertEqual(path.read_bytes(),original)
        self.safe()

    def test_cursor_official_exports_take_precedence_on_matching_days(self):
        self.db(CDB,[("bubbleId:PRIVATE:b1",bubble("composer-2")),("bubbleId:a:b",bubble("grok-4","2025-01-17"))])
        csv=self.put("usage.csv","Date,Kind,Model,Input (w/ Cache Write),Input (w/o Cache Write),Cache Read,Output Tokens,Total Tokens",
                     "2025-01-16,Included,composer-2,1,2,3,4,10","2025-01-18,Included,composer-2,1,2,3,4,",
                     "2025-01-18,Errored,grok-4,1,2,3,4,999")
        js=self.put("usage.json",dict(usageEventsDisplay=[
             dict(timestamp=str(core.S),model="composer-2",tokenUsage=dict(inputTokens=25,outputTokens=5,
                       cacheReadTokens=16,cacheWriteTokens=4,totalCents=808),conversationId="PRIVATE"),
             dict(timestamp=str(core.S+3000),model="grok-4",chargedCents=34,conversationId="PRIVATE")]))
        d=self.read("--local","--input",csv,"--input",js)
        self.assertEqual(d["totals"]["tokens"],83)
        self.assertEqual(d["totals"]["records"],4)
        self.assertEqual(d["diagnostics"]["cursor_overlap"],2)
        self.safe()

    def test_openclaw_reset_archives_hermes_alias_and_private_directories(self):
        def msg(key,model):
            return dict(type="message",timestamp=core.T,id=key,message=dict(model=model,role="assistant",
                        content="PRIVATE",usage=dict(input=2,output=3,cacheRead=7,cacheWrite=8)))
        p=".openclaw/agents/main/sessions/"
        self.put(p+"session-a.jsonl",msg("1","grok-4"),msg("2","delivery-mirror"))
        self.put(p+"session-a.jsonl.reset.2025-01-16T00-01-01.000Z",msg("1","grok-4"),msg("3","meta/muse-spark"))
        self.put(p+"session-b.jsonl.deleted.2025-01-15",msg("5","grok-4"))
        f=self.put("usage.csv","date,client,model,total_tokens","2025-01-20,Hermess,meta/muse-spark,10")
        d=self.read("--local","--input",f)
        self.assertEqual(totals(d,"client"),{"Hermes":10,"OpenClaw":40})
        self.assertEqual(totals(d,"vendor"),{"Meta":30,"xAI":20})
        self.safe()

    def test_meta_ai_export_skips_people_and_keeps_unreported_models_unknown(self):
        f=self.put("messages.json",dict(messages=[
            dict(sender_name="PRIVATE",timestamp_ms=core.S,content="PRIVATE"),
            dict(sender_name="Meta AI",timestamp_ms=core.S),
            dict(sender_name="Meta AI",timestamp_ms=core.S+1234,model="muse-spark",usage={"total_tokens":12})]))
        d=self.read("--input",f,"--as-client","Meta AI")
        self.assertEqual((d["totals"]["records"],d["totals"]["unknown_model"]),(2,1))
        self.assertEqual(totals(d,"client"),{"Meta AI":12})
        self.safe()

    def test_profiles_can_use_each_others_models(self):
        self.put(".openclaw-work/agents/main/sessions/a.jsonl",dict(type="message",id="abc",
                 timestamp=core.T,message=dict(role="assistant",model="muse-spark",usage=dict(totalTokens=17))))
        p=self.home/".hermes/profiles/PRIVATE/state.db"
        p.parent.mkdir(parents=True)
        c=sqlite3.connect(p)
        c.executescript("""
            CREATE TABLE sessions(id,started_at,model,input_tokens,output_tokens);
            CREATE TABLE session_model_usage(session_id,model,input_tokens,output_tokens);
            INSERT INTO sessions VALUES ('s','2025-01-05','grok-4',120,35);
            INSERT INTO session_model_usage VALUES ('s','xai/grok-4.5',120,35);
        """)
        c.close()
        d=self.read()
        self.assertEqual(totals(d,"client"),{"OpenClaw":17,"Hermes":155})
        self.assertEqual(totals(d,"vendor"),{"Meta":17,"xAI":155})
        self.safe()

    def test_short_cursor_export_drops_errors_and_overrides_same_day(self):
        self.db(CDB,[("bubbleId:x:1",bubble("composer-2"))])
        f=self.put("events.csv","Date,Kind,Model,Total Tokens",
                   "2025-01-16,Included,composer-2,52","2025-01-16,Errored,grok-4,999")
        d=self.read("--local","--input",f,"--as-client","Cursor")
        self.assertEqual(totals(d,"client"),{"Cursor":52})
        self.assertEqual(d["diagnostics"]["cursor_overlap"],1)
        self.assertEqual(d["diagnostics"]["cursor_failed"],1)

    def test_demo_shows_a_change_of_grok_version_in_both_metrics(self):
        display=self.read("--demo-extended")["display"]
        for metric in ("records","tokens"):
            def value(period,model):
                return sum(r[metric] or 0 for r in display["series"]
                           if r["period"]==period and r["model"]==model)
            for period,first,last in [(9,"Grok-4.5","Grok-4.7"),(24,"Grok-4.7","Grok-4.5")]:
                self.assertGreater(value(period,first),value(period,last))
                self.assertGreater(value(period,last),0)
