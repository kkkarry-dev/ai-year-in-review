"""Optional large synthetic regression for the overlapping IDE and office stores."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

CLI = Path(__file__).resolve().parents[1]/"scripts/review.py"
T=1775088000000


def run(root):
    app=root/"Library/Application Support"
    base=app/"Qoder/SharedClientCache"
    db=base/"cache/db"
    db.mkdir(parents=True)
    for name,n in (("local.db",90471),("local.db.bak-20260630",69923)):
        conn=sqlite3.connect(db/name)
        conn.execute("create table chat_message (id,session_id,request_id,gmt_create,token_info,model_info,role,content)")
        conn.executemany("insert into chat_message values (?,?,?,?,?,?,?,?)",
            ((f'm{i}',f's{i%134}' if i<87598 else f'q{i%2}',f'r{i//3}',T+i*50000,
              '{"prompt_tokens":15,"completion_tokens":2,"cached_tokens":5,"max_input_tokens":1000}' if i<87817
              else '{"prompt_tokens":0,"completion_tokens":0}' if i<87874 else '',
              '{"model_key":"q35model_preview"}' if i<53360 else '{}',"assistant","NEVER_EXPORT") for i in range(n)))
        if name=="local.db":
            conn.execute("create table chat_record(session_id,request_id,extra)")
            conn.executemany("insert into chat_record values(?,?,?)",(
                (f's{i%134}',f'r{i//3}','{"modelConfig":{"key":"gmodel"}}') for i in range(53360,87598)))
        else:
            conn.execute("create table chat_session(session_id,preferred_model_info)")
            conn.executemany("insert into chat_session values(?,?)",
                [(f'q{i}','{"preferred_model":"Quest"}') for i in range(2)])
        conn.commit()
        conn.close()
    state=app/"Qoder/User/globalStorage"
    state.mkdir(parents=True)
    conn=sqlite3.connect(state/"state.vscdb")
    conn.execute("create table ItemTable(key,value)")
    conn.execute("insert into ItemTable values(?,?)",("aicoding.modelMap.enterprise.cache.synthetic",
        json.dumps([{"key":"gmodel","displayName":"Gemini-3-Pro"},
                    {"key":"q35model_preview","displayName":"Qwen3.5-Plus"}])))
    conn.commit()
    conn.close()
    logs=base/"cli/projects/p/a"
    logs.mkdir(parents=True)
    with (logs/'xx.jsonl').open("w",encoding="utf8") as fp:
        for i in range(24596):
            print(json.dumps(dict(id=f'm{i}' if i<24590 else f'extra{i}',role="assistant",
                      session_id=f's{i%134}',created_at=T+i*50000,parts=[])),file=fp)
    office=root/'.qwenworkcn/.harness/flash-cli/qwenwork'
    office.mkdir(parents=True)
    conn=sqlite3.connect(office/"qwenwork.db")
    conn.execute("create table session_message(id,type,time_created,data)")
    conn.execute("create table message (id,session_id,time_created,data)")
    conn.executemany("insert into message values (?,?,?,?)",((f'm{i}','sid',T+i,
        '{"role":"assistant","modelID":"qwen3.5","tokens":{"total":90}}' if i<19353 else
        '{"role":"assistant","tokens":{"input":0,"output":0}}') for i in range(19386)))
    conn.commit()
    conn.close()
    cmd=["zsh",sys.argv[1]] if len(sys.argv)>1 else [sys.executable,str(CLI)]
    result=subprocess.run([*cmd,"--home",str(root),"--out",str(root),"--year","2026"],capture_output=True)
    assert result.returncode==0,result.stderr[:200]
    d=json.loads((root/'summary.json').read_text(encoding="utf8"))
    assert d['totals']['tokens']==87817*17+19353*90 and d['totals']['records']==90477+19386
    assert 'NEVER_EXPORT' not in str(d)
    actual={m["model"]:m["metered"] for m in d["models"] if m["metered"]}
    assert actual=={"Qwen3.5-Plus":53360,"Gemini-3-Pro":34238,"Qoder IDE / Quest":219,"qwen3.5":19353},actual
    print("Synthetic only. Metered counts by model or mode:",actual)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as td:
        run(Path(td))
