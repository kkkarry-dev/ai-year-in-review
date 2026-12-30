"""Synthetic client stores and completed model tasks. No content or network required."""
import json
import sqlite3
import unittest
from unittest.mock import patch
from pathlib import Path

import test_review as core

DUMATE="百度搭子"
WENXIN="百度文心"
MAC="Library/Application Support/qianfan-desktop-app/qianfan_desk_xdg"
WIN="AppData/Roaming/qianfan-desktop-app/qianfan_desk_xdg"


def by(d,dim="model",metric="tokens"):
    return {r[dim]:r[metric] for r in d["display"][dim+"s"]}


def seed(uid="cgt-PRIVATE",status="succeeded",amount=125,model="doubao-seedance-2-0-fast-260128"):
    return dict(id=uid,model=model,status=status,created_at=core.S//1000,updated_at=core.S//1000+11,
                content=dict(video_url="https://PRIVATE/video.mp4"),usage=dict(total_tokens=amount,completion_tokens=amount))


def wan(uid="PRIVATE-task",status="SUCCEEDED"):
    return dict(model="happywan-prime",request_id="PRIVATE-request",
                output=dict(task_id=uid,task_status=status,submit_time="2025-01-15 23:59:00.100",
                            end_time="2025-01-16 00:08:00.123",orig_prompt="PRIVATE",video_url="https://PRIVATE/example"),
                usage=dict(video_count=1,duration=8,input_video_duration=3,output_video_duration=5,total=123))


class Creators(unittest.TestCase):
    setUp,put,read,run_cli=core.Review.setUp,core.Review.put,core.Review.read,core.Review.run_cli

    def check_privacy(self):
        for file in self.out.iterdir():
            self.assertNotIn(b"PRIVATE",file.read_bytes())

    def make_db(self,base,rows):
        path=self.home/base/"data/opencode/opencode.db"
        path.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(path)
        db.execute("CREATE TABLE message(id,session_id,time_created,time_updated,data)")
        for key,updated,data in rows:
            db.execute("INSERT INTO message VALUES(?,?,?,?,?)",
                       (key,"PRIVATE-session",core.S,updated,json.dumps(data)))
        db.commit()
        db.close()
        return path

    def test_du_mate_native_provenance_cache_and_latest_copy(self):
        first=dict(role="assistant",providerID="QianfanPersonalQuota",modelID="ernie-5.0",content="PRIVATE",
                   tokens=dict(input=1070,output=888,reasoning=818,cache=dict(read=768,write=0)))
        self.make_db(MAC+"/install-PRIVATE",[
            ("msg1",3,first),("msg2",2,dict(first,providerID="anthropic",tokens=dict(total=999))),
            ("msg3",2,dict(first,role="user")),("msg4",2,dict(first,tokens=dict(total=0)))])
        self.make_db(WIN+"/another",[
            ("msg1",2,dict(first,tokens=dict(total=9000))),
            ("msg5",3,dict(role="assistant",model=dict(id="glm-5",providerID="QianfanPersonalQuota"),
                            tokens=dict(total=17)))])
        self.assertEqual(json.loads(self.run_cli("--discover","--home",str(self.home)))["files"][DUMATE],2)
        d=self.read()
        self.assertEqual(d["coverage"][DUMATE]["records"],3)
        self.assertEqual(d["coverage"][DUMATE]["metered"],2)
        self.assertEqual(by(d,"client"),{DUMATE:2743})
        self.assertEqual(by(d,"vendor"),{"百度":2726,"智谱":17})
        self.assertEqual(d["diagnostics"]["dumate_unverified"],1)
        self.assertEqual(d["diagnostics"]["duplicates"],1)
        self.check_privacy()

    def test_du_mate_explicit_copy_and_wenxin_conversations(self):
        p=self.make_db("offline",[("msg",1,dict(role="assistant",providerID="QianfanPersonalQuota",
                                                modelID="qwen3-coder",tokens=dict(total=24)))])
        d=self.read("--input",str(p),"--as-client","DuMate")
        self.assertEqual(by(d,"client"),{DUMATE:24})
        self.out=self.home/"two"
        doc=dict(conversations=[dict(model="ERNIE-4.5",messages=[
            dict(role="user",createdAt=core.T,content="PRIVATE"),
            dict(role="assistant",createdAt=core.T,id="PRIVATE-1",content="PRIVATE",usage={"total_tokens":29}),
            dict(role="assistant",createdAt=core.T,id="PRIVATE-2",model="文心5.0",content="PRIVATE")])])
        path=self.put("chat.json",doc)
        d=self.read("--input",path,"--as-client","文心AI")
        self.assertEqual(by(d,"client"),{WENXIN:29})
        self.assertEqual(d["totals"]["records"],2)
        self.assertEqual(by(d,"vendor"),{"百度":29})
        self.assertEqual(by(d,"model","records"),{"ERNIE-4.5":1,"文心5.0":1})
        self.check_privacy()

    def test_video_tasks_success_only_repeat_across_exports_and_period(self):
        one=self.put("tasks.json",dict(tasks=[seed(),seed("failed","failed"),wan(),wan("waiting","PENDING")]))
        two=self.put("more.jsonl",seed(),wan(),seed("gone","cancelled"),seed("wait","running"))
        d=self.read("--input",one,"--input",two)
        self.assertEqual((d["totals"]["tokens"],d["totals"]["records"],d["totals"]["metered"]),(125,2,1))
        self.assertEqual(d["periods"][0]["records"],1)
        self.assertEqual(d["periods"][1]["tokens"],125)
        self.assertEqual(by(d,"vendor"),{"字节跳动":125,"阿里巴巴":None})
        self.assertEqual(by(d,"client"),{"火山方舟":125,"阿里云百炼":None})
        self.assertEqual(d["diagnostics"]["duplicates"],2)
        self.assertEqual(d["diagnostics"]["generation_skipped"],4)
        self.check_privacy()

    def test_libtv_replies_and_bare_entry_do_not_invent_model(self):
        batch=dict(projectUrl="https://www.liblib.tv/canvas?projectId=PRIVATE",messages=[
              dict(id="u",role="user",content="PRIVATE",createdAt=core.S),
              dict(id="PRIVATE-a",role="assistant",createdAt=core.S,content="PRIVATE"),
              dict(id="PRIVATE-b",role="assistant",modelName="seedance-2.0",createdAt=core.S),
              dict(id="PRIVATE-c",role="assistant",content="PRIVATE")])
        p=self.put("messages.json",[batch,batch])
        d=self.read("--input",p)
        self.assertEqual(by(d,"client","records"),{"LibTV":2})
        self.assertEqual(by(d,"model","records"),{"Seedance 2.0":1,"其他":1})
        self.assertEqual(d["diagnostics"]["generation_missing_time"],2)
        self.assertEqual(d["metric"],"records")
        self.check_privacy()

    def test_csv_mixed_clients_status_and_credits_are_not_tokens(self):
        path=self.put("jobs.csv","生成时间,平台,模型名称,任务ID,任务状态,积分,时长,总Token数",
                      "2025-05-15,LibTV,Seedance 2.0,PRIVATE-1,成功,99,5,",
                      "2025-05-15,LibTV,Seedance 2.0,PRIVATE-1,已完成,99,5,",
                      "2025-05-16,LibTV,HappyWan,PRIVATE-2,失败,11,6,300",
                      "2025-05-16,LibTV,happywan,PRIVATE-3,完成,16,12,",
                      "2025-05-16,文心 AI,ernie-5.0,PRIVATE-4,成功,5,,24",
                      "2025-05-16,DuMate,deepseek-v4-pro,PRIVATE-5,成功,2,,36")
        d=self.read("--input",path)
        self.assertEqual(by(d,"client"),{"LibTV":None,WENXIN:24,DUMATE:36})
        self.assertEqual(by(d,"model"),{"Seedance 2.0":None,"HappyWan":None,"ERNIE-5.0":24,"DeepSeek-V4-Pro":36})
        self.assertEqual(d["coverage"]["LibTV"]["status"],"仅有记录")
        self.check_privacy()

    def test_existing_agents_and_gateway_ids_show_in_ordinary_rankings(self):
        cases=[("bytedance/seedance-2-0","字节跳动"),("doubao-seedance-2-0-fast-260128","字节跳动"),
               ("HappyWan Prime","阿里巴巴"),("wan2.6-t2v","阿里巴巴"),("通义万相2.6","阿里巴巴"),
               ("google/veo-3.1-generate-preview","Google"),("openai/sora-2-pro","OpenAI"),
               ("kling-v2.6-pro","快手"),("可灵 3.0","快手"),("Hailuo-02","MiniMax"),
               ("vidu-q2","生数科技"),("gen-4.5","Runway"),("pika-2.2","Pika"),("PixVerse-v5","爱诗科技"),
               ("hunyuan-video","腾讯"),("grok-imagine-video","xAI"),("ERNIE-X1","百度")]
        self.put(".claude/projects/private/tool.jsonl",*[dict(type="assistant",timestamp=core.T,
                 message=dict(id=str(i),model=model,usage=dict(input_tokens=10,output_tokens=2))) for i,(model,_) in enumerate(cases)])
        d=self.read()
        self.assertEqual(d["totals"]["tokens"],len(cases)*12)
        self.assertEqual(set(by(d,"vendor")),{v for _,v in cases})
        self.assertNotIn("其他",by(d))
        self.assertEqual(by(d,"client"),{"Claude Code":len(cases)*12})

    def test_codex_claude_tool_outputs_strict_success_and_no_prompt_mining(self):
        def native(result):
            return dict(timestamp=core.T,type="response_item",payload=dict(type="function_call_output",
                        output=json.dumps(result)))
        self.put(".codex/sessions/s.jsonl",native(seed()),native(seed()),native(wan()),native(seed("q","queued")),
                 native(dict(model="seedance-2",total_tokens=999,timestamp=core.T)),
                 dict(type="response_item",timestamp=core.T,payload=dict(type="message",role="user",
                      content=json.dumps(seed("user")))))
        self.put(".claude/projects/test/s.jsonl",dict(type="user",timestamp=core.T,message=dict(role="user",
                 content=[dict(type="tool_result",content=[dict(type="text",text=json.dumps(seed("c")))]),
                          dict(type="text",text=json.dumps(seed("prompt")))])))
        d=self.read()
        self.assertEqual((d["totals"]["records"],d["totals"]["tokens"]),(3,250))
        self.assertEqual(by(d,"vendor"),{"阿里巴巴":None,"字节跳动":250})
        self.check_privacy()

    def test_share_model_vocabulary_and_app_hints(self):
        for folder in ("Applications/DuMate.app","Applications/文心AI.app","AppData/Roaming/LibTV"):
            (self.home/folder).mkdir(parents=True)
        info=json.loads(self.run_cli("--discover","--home",str(self.home)))
        self.assertTrue({DUMATE,WENXIN,"LibTV"}<=set(info["app_hints"]))
        self.assertTrue({WENXIN,"LibTV"}<=set(info["needs_export"]))
        self.assertNotIn(DUMATE,info["needs_export"])
        self.assertEqual(info["files"][DUMATE],0)

    def test_ordinary_and_tool_libtv_response_share_one_message(self):
        batch=dict(projectUrl="https://www.liblib.tv/canvas?projectId=PRIVATE",messages=[
                   dict(id="same",role="assistant",createdAt=core.S,model="HappyWan Prime",content="PRIVATE"),
                   dict(id="other",role="user",createdAt=core.S,model="happywan",content="PRIVATE")])
        self.put(".codex/sessions/test.jsonl",dict(type="response_item",timestamp=core.T,
                 payload=dict(type="function_call_output",output="Chunk ID: 5\nOutput:\n"+json.dumps(batch))))
        p=self.put("session.json",batch)
        d=self.read("--local","--input",p)
        self.assertEqual(d["diagnostics"]["generation_tool_results"],1)
        self.assertEqual(d["diagnostics"]["duplicates"],1)
        self.assertEqual(by(d,"model","records"),{"HappyWan Prime":1})
        self.check_privacy()

    def test_export_columns_and_share_labels(self):
        p=self.put("result.csv","createdAt,modelName,taskId,taskStatus,totalTokens",
                   "2025-05-01,doubao-seedance-2-0-fast-260128,A,SUCCEEDED,20",
                   "2025-05-01,happywan-prime,B,CANCELLED,90",
                   "2025-05-01,libtv/HappyWan-Prime,C,completed,")
        d=self.read("--input",p)
        self.assertEqual(by(d),{"Seedance 2.0 Fast 260128":20,"HappyWan Prime":None})
        self.assertEqual(by(d,"client"),{"LibTV":None,"API":20})
        import sys
        with patch.object(sys,"path",[str(core.CLI.parent),*sys.path]):
            from sharing import public_model
        for name in ("Seedance 2.0 Fast 260128","HappyWan Prime","Wan2.6-T2V","可灵 3.0","ERNIE-5.0"):
            self.assertEqual(public_model(name),name)
        for name in ("Seedance secret-team","HappyWan PRIVATE","Wan-employee-002"):
            self.assertIsNone(public_model(name))
