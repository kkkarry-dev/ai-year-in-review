"""End-to-end tests using invented local metadata, never real sessions."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import unittest
import test_review as core

S=core.S//1000
T=core.T
APP='Library/Application Support/'
AG='.gemini/antigravity'
LOG='/brain/s/.system_generated/logs/transcript.jsonl'


def enc(n):
    prefix=bytearray()
    while n>=128:
        prefix.append((n%128)+128)
        n>>=7
    return bytes(prefix)+bytes([n])


def pb(tag, value):
    if isinstance(value,int):
        return enc(8*tag)+enc(value)
    if isinstance(value,str):
        value=value.encode()
    return enc(8*tag+2)+enc(len(value))+value


def generation(uid='secret',secs=S,model='Gemini 3 Pro',response='PRIVATE',buckets=None):
    usage=buckets if buckets is not None else (pb(1,1250)+pb(2,101)+pb(3,30)+pb(4,6)+pb(5,220)+pb(9,10)+pb(10,20))
    chat=pb(4,usage+pb(7,uid)+pb(11,response))+pb(19,'gemini-pro-default')
    if model:
        chat+=pb(21,model)
    if secs is not None:
        chat+=pb(9,pb(4,pb(1,secs)+pb(2,999)))
    return pb(1,chat)+pb(4,'PRIVATE-GEN')+pb(15,'PRIVATE-TEXT')


class MoreAgents(unittest.TestCase):
    setUp,put,read,run_cli=core.Review.setUp,core.Review.put,core.Review.read,core.Review.run_cli

    def db(self,rel,items,steps=()):
        p=self.home/rel
        p.parent.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(p)) as db:
            db.executescript('create table gen_metadata(idx integer primary key,data blob,size);'
                             'create table steps(idx integer primary key, metadata blob, content);')
            db.executemany('insert into gen_metadata values(?,?,0)',enumerate(items))
            db.executemany("insert into steps values(?,?,'PRIVATE')",enumerate(steps))
            db.commit()
        return p

    def test_ag_db_copies_and_transcript_no_double_count(self):
        p=self.db(AG+'-acp/conversations/s.db',[generation(),generation(),generation(secs=1600000000,response='prior')])
        self.db(APP+'orca/antigravity-chat/antigravity-acp/conversations/s.db',[generation()])
        self.put(AG+LOG,dict(step_index=2,type='PLANNER_RESPONSE',timestamp=T,input_tokens=5,output_tokens=15))
        orig=p.read_bytes()
        d=self.read()
        self.assertEqual(d['coverage']['Antigravity']['status'],'已计入')
        self.assertEqual(d['totals']['tokens'],357)
        self.assertEqual(d['totals']['records'],1)
        self.assertEqual(d['display']['models'][0]['model'],'Gemini 3 Pro')
        self.assertEqual(d['display']['vendors'][0]['vendor'],'Google')
        self.assertEqual(d['periods'][1]['tokens'],357)
        self.assertEqual(orig,p.read_bytes())
        for f in self.out.iterdir():
            self.assertNotIn(b'PRIVATE',f.read_bytes())
        self.assertEqual(d['files']['Antigravity'],3)

    def test_ag_missing_time_requires_exact_step_or_skip(self):
        def step(bot,when):
            return pb(1,pb(1,when))+pb(12,'PRIVATE-GEN')+pb(9,pb(7,bot))
        self.db(AG+'-ide/implicit/s.db',[
            generation('a',None,'Claude Sonnet 4.5','x',pb(2,10)+pb(9,2)+pb(10,1)),
            generation('b',None,None,'y'),generation('c',None,None,'z')],
            [step('a',S),step('b',S+34),step('b',S+118)])
        d=self.read()
        self.assertEqual(d['totals']['tokens'],13)
        self.assertEqual(d['totals']['records'],1)
        self.assertEqual(d['display']['vendors'][0]['vendor'],'Anthropic')
        self.assertEqual(d['diagnostics']['agy_missing_time'],2)

    def test_ag_invalid_data_unattributed_and_no_placeholder_model(self):
        self.db(AG+'/s.db',[b'\xff'*200,b'\x0a\xff',pb(1,pb(4,pb(1,1298))),
                generation(model=None),generation(response='bad',buckets=pb(2,2**64-1)+pb(3,3))])
        d=self.read()
        self.assertEqual(d['totals']['records'],1)
        self.assertEqual(d['totals']['unknown_model'],1)
        self.assertEqual(d['totals']['tokens'],357)
        self.assertEqual(d['diagnostics']['agy_invalid_rows'],4)
        self.assertNotIn("gemini-pro-default",str(d))

    def test_ag_legacy_only_does_not_create_activity(self):
        self.put(AG+'/conversations/secret.pb','PRIVATE')
        self.db(AG+'/conversations/other.db',[b'\x80'])
        inv=json.loads(self.run_cli('--discover','--home',self.home))
        self.assertEqual(inv['files']['Antigravity'],2)
        self.assertEqual(inv['diagnostics'],{})
        answer=json.loads(self.run_cli('--home',self.home,code=3))
        self.assertEqual(answer['coverage']['Antigravity']['status'],'仅有索引')
        self.assertEqual(answer['diagnostics']['agy_legacy_files'],1)
        self.assertFalse((self.out/'report.html').exists())
        self.assertNotIn('secret',str(answer))

    def test_ag_transcript_nested_usage_mac_windows_and_explicit_import(self):
        r=dict(type='PLANNER_RESPONSE',stepIndex=0,createdAt=T,modelId='gemini-3',
               usage=dict(inputTokens=10,outputTokens=2,cacheReadTokens=8,cacheWriteTokens=3))
        p=self.put('AppData/Roaming/orca/agy-sessions/hash'+LOG,r,dict(r,type='USER_INPUT'))
        self.put(AG+'-cli'+LOG,dict(r,stepIndex=1,usage={}))
        d=self.read()
        self.assertEqual((d['totals']['tokens'],d['totals']['records']),(23,2))
        self.out=self.home/'forced'
        self.assertEqual(self.read('--input',p,'--as-client','Antigravity')['totals']['tokens'],23)

    def test_ag_single_database_import_and_named_json(self):
        p=self.db('backup/s.db',[generation()])
        d=self.read('--input',p,'--as-client','Antigravity')
        self.assertEqual(d['totals']['tokens'],357)
        self.out=self.home/'forced'
        p=self.put('standard.csv','date,model,total_tokens','2025-01-02,gemini-3,111')
        self.assertEqual(self.read('--input',p,'--as-client','Antigravity')['totals']['tokens'],111)

    def test_ag_db_foreign_schema_and_other_month(self):
        self.db(AG+'/conversations/s.db',[generation()])
        self.put(AG+LOG,dict(type='PLANNER_RESPONSE',timestamp='2025-05-01',model='gemini-3',
                             usageMetadata=dict(totalTokenCount=65)))
        x=self.home/AG/'conversations/m.db'
        with closing(sqlite3.connect(x)) as db:
            db.execute("create view gen_metadata as select 5 as idx,'PRIVATE' as data")
        d=self.read()
        self.assertEqual(d['totals']['tokens'],422)
        self.assertEqual(d['diagnostics']['agy_unrecognized_db'],1)
        self.assertEqual(d['monthly']['Antigravity'][4]['tokens'],65)

    def test_chinese_agent_logs_and_unknown_models(self):
        msg=dict(type="assistant",timestamp=T,uuid="PRIVATE",message={"role":"assistant","model":"qwen3.7",
                 "usage":{"input_tokens":8,"output_tokens":2},"content":"PRIVATE"})
        self.put('.iflow/projects/demo/session-a.jsonl',msg,dict(msg,isMeta=True,uuid='x'))
        self.put('.lingma/cache/projects/1/conversation-history/s/log.jsonl',
                 dict(role='assistant',createdAt=T,message=dict(content='PRIVATE')),dict(msg,type='user',message={}))
        self.put('.lingma/projects/1/transcript/test.jsonl',dict(msg,uuid="3"))
        self.put('.zcode/projects/p/abc.jsonl',dict(role='assistant',timestamp=T,model='glm-5.2',
                 token_usage=dict(prompt_tokens=80,completion_tokens=21)),dict(role='user',timestamp=T))
        d=self.read()
        self.assertEqual({r['client']:(r['records'],r['tokens']) for r in d['clients']},
                         {'通义灵码':(2,10),'ZCode':(1,101),'iFlow CLI':(1,10)})
        self.assertEqual(d['totals']['unknown_model'],1)
        self.assertNotIn('PRIVATE',str(d))

    def test_trae_rollout_duplicate_and_legacy(self):
        meta=dict(type='session_meta',payload=dict(id='s',model='doubao-1.5-pro'))
        native=dict(type='token_usage_record',timestamp=T,payload=dict(thread_id='s',response_id='x',
            model_identity=dict(model='deepseek-v3'),usage=dict(input_tokens=120,output_tokens=15,
            cached_input_tokens=35,reasoning_output_tokens=10)))
        mirror=dict(type='event_msg',timestamp=T,payload=dict(type='token_count',info=dict(last_token_usage=dict(total_tokens=135))))
        for directory in ('sessions','archived_sessions'):
            self.put('.trae/cli/'+directory+'/2025/01/16/rollout-s.jsonl',meta,native,mirror)
        def span(cat,i):
            values={'span.category':cat,'usage.input_tokens':40,'usage.output_tokens':10,'model.name':'glm-5'}
            return dict(startTime=S*1000000,spanID=i,tags=[dict(key=k,value=v) for k,v in values.items()])
        self.put('Library/Caches/trae-cli/sessions/other/traces.jsonl',span('model.stream.eino',1),
                span('model.real_call',2),span('model.call',3),span('model.generate',4))
        d=self.read()
        self.assertEqual((d['totals']['tokens'],d['totals']['records']),(235,3))
        self.assertEqual(d['display']['clients'][0]['client'],'TRAE CLI')
        self.assertEqual({r['model'] for r in d['display']['models']},{'DeepSeek-V3','GLM-5'})

    def test_qwenpaw_daily_rollup_and_copaw_migration(self):
        ledger={'2025-04-15':{'PRIVATE\x1fsrv\x1fqwen3-coder':dict(prompt_tokens=100,completion_tokens=35,
                cache_eligible_input_tokens=130,cache_read_tokens=30),'other:glm-5.1':dict(prompt_tokens=90,completion_tokens=25)},
                '2025-04-16':{'other:deepseek-r1':dict(prompt_tokens=1,completion_tokens=4)},
                '2024-09-01':{'other:glm-5.1':dict(total_tokens=456)}}
        self.put('.qwenpaw/token_usage.json',ledger)
        self.put('.copaw/token_usage.json',ledger)
        d=self.read()
        self.assertEqual(d['coverage']['QwenPaw']['tokens'],285)
        self.assertEqual(d['totals']['records'],3)
        self.assertEqual([r['tokens'] for r in d['periods'][6:8]],[280,5])
        self.assertNotIn('PRIVATE',str(d))
        self.assertEqual({r['vendor'] for r in d['display']['vendors']},{'阿里巴巴','智谱','DeepSeek'})

    def test_wukong_only_metered_tasks_not_tool_actions(self):
        path=self.home/'.wukong/data/wukong.db'
        path.parent.mkdir(parents=True)
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""CREATE TABLE todos(id,session_id,actual_tokens,input_tokens,output_tokens,updated_at,title);
            INSERT INTO todos VALUES('a','s',600,350,200,'2025-01-07','PRIVATE');
            CREATE TABLE fork_agent_tasks(id,parent_session_id,tokens_used,completed_at,status,model,goal);
            INSERT INTO fork_agent_tasks VALUES('x','s',50,'2025-01-07','completed','qwen3','PRIVATE');
            INSERT INTO fork_agent_tasks VALUES('y','other',20,'2025-02-01','completed','glm-5.1','PRIVATE');
            CREATE TABLE steps(id,llm_response,started_at);
            INSERT INTO steps VALUES(1,'PRIVATE','2025-01-07');""")
        d=self.read()
        self.assertEqual(d['coverage']['悟空 Wukong']['tokens'],620)
        self.assertEqual((d['totals']['records'],d['totals']['unknown_model']),(2,1))
        self.assertNotIn('PRIVATE',str(d))

    def test_cherry_export_metadata(self):
        msg=dict(id='PRIVATE',role='assistant',model=dict(id='moonshotai/kimi-k3'),createdAt=T,
                 usage=dict(total_tokens=33),content='PRIVATE')
        p=self.put('export.json',dict(localStorage={"settings":"PRIVATE"},indexedDB={"topics":[
            {"messages":[msg,dict(msg,role='user',id='u'),dict(msg,id='fail',status="error"),
                         dict(msg,id='i',modelId='qwen3.7',usage={})]}],"message_blocks":[msg]}))
        d=self.read('--input',p)
        self.assertEqual(d['coverage']['Cherry Studio']['tokens'],33)
        self.assertEqual(d['totals']['records'],2)
        self.assertEqual({r['model'] for r in d['display']['models']},{'Kimi-K3','qwen3.7'})
        self.assertNotIn('PRIVATE',str(d))

    def test_chinese_office_exports_and_headers(self):
        p=self.put('usage.csv','使用时间,客户端,模型版本,输入 Token,输出 Token,请求ID',
            '2025-10-01,飞书 Aily,豆包-1.5-pro,20,8,a','2025-10-01,飞书 Aily,豆包-1.5-pro,20,8,a',
            '2025-11-01,钉钉 AI,通义千问3.7,60,12,b','2025-12-01,WPS AI,混元-2,35,18,c')
        d=self.read('--input',p)
        self.assertEqual(d['totals']['tokens'],153)
        self.assertEqual({r['vendor'] for r in d['display']['vendors']},{'字节跳动','阿里巴巴','腾讯'})
        self.out=self.home/'oa'
        path=self.put('messages.json',dict(messages=[dict(role='assistant',createdAt=T,model='deepseek-v3',usageMetadata=dict(totalTokenCount=86)),
                 dict(role='user',createdAt=T,model='deepseek-v3',usage=dict(total_tokens=3)),dict(role='assistant',createdAt=T)]))
        office=self.read('--input',path,'--as-client','腾讯元宝')
        self.assertEqual((office['coverage']['腾讯元宝']['tokens'],office['totals']['records']),(86,2))

    def test_domestic_model_aliases(self):
        tags={'深度求索-V3':'DeepSeek','月之暗面/Kimi-K3':'月之暗面','Qwen/Qwen3.7':'阿里巴巴',
              'zai-org/GLM-5.2':'智谱','ByteDance-Seed/Seed-2.0':'字节跳动','MiniMaxAI/MiniMax-M2.5':'MiniMax',
              'tencent/Hunyuan-2':'腾讯','百度/文心-5':'百度','stepfun-ai/Step-3.5':'阶跃星辰',
              'XiaomiMiMo/MiMo-V2':'小米','讯飞星火-4':'科大讯飞','百川-3':'百川智能'}
        p=self.put('models.csv','date,client,model,total_tokens',*['2025-09-01,OpenCode,'+k+',1' for k in tags])
        d=self.read('--input',p)
        self.assertEqual({r['vendor'] for r in d['display']['vendors']},set(tags.values()))
        self.assertEqual(len(d['display']['models']),len(tags))

    def test_discovery_reports_office_installations_without_fabricating_activity(self):
        for name in ('Antigravity IDE','Feishu','DingTalk','Doubao','Yuanbao','wpsoffice'):
            self.put(APP+name+'/PRIVATE.txt','PRIVATE')
        inv=json.loads(self.run_cli('--discover','--home',self.home))
        self.assertIn('Antigravity',inv['app_hints'])
        self.assertTrue({'飞书','钉钉','豆包','腾讯元宝','WPS AI'}<=set(inv['needs_export']))
        self.assertNotIn('PRIVATE',str(inv))
        self.assertFalse(any(inv['files'].values()))

    def test_office_csv_roles_and_unknown_usage(self):
        p=self.put('messages.csv','时间,客户端,角色,模型,总 Token 数,消息ID',
                   '2025-04-03,豆包办公,用户,豆包-2,40,u','2025-04-04,豆包办公,助手,,,a',
                   '2025-04-04,豆包办公,助手,豆包-2,33,b')
        for idx,opts in enumerate([(),('--as-client','豆包办公')]):
            self.out=self.home/str(idx)
            d=self.read('--input',p,*opts)
            self.assertEqual(d['totals']['tokens'],33)
            self.assertEqual(d['totals']['records'],2)
            self.assertEqual(d['totals']['unknown_model'],1)

    def test_csv_template_header_variations_and_volcengine_models(self):
        template=core.CLI.parents[1]/'references/office-template.csv'
        p=self.put('test.csv',template.read_text(encoding='utf-8-sig').strip(),
             '2025-06-01,飞书 Aily,volcengine/doubao-seed-1.6,,100,40,,a',
             '2025-06-02,WPS AI,dashscope/qwen3-coder,,10,4,15,b',
             '2025-06-03,钉钉 AI,deepseek-ai/deepseek-r1,,10,2,,c')
        d=self.read('--input',p)
        self.assertEqual({r['vendor']:r['tokens'] for r in d['display']['vendors']},
                         {'字节跳动':140,'阿里巴巴':15,'DeepSeek':12})

    def test_legacy_files_and_transcript_only_have_different_status(self):
        self.put(AG+'/conversations/only.pb','PRIVATE')
        self.put(AG+'-cli'+LOG,dict(type='PLANNER_RESPONSE',timestamp=T,model='gemini-3'))
        answer=json.loads(self.run_cli('--home',self.home,'--discover'))
        self.assertEqual(answer['antigravity'],dict(databases=0,legacy=1,transcripts=1))
        d=self.read()
        self.assertEqual(d['coverage']['Antigravity']['status'],'仅有记录')
        self.assertIsNone(d['totals']['tokens'])
        self.assertNotIn('PRIVATE',str(d))
