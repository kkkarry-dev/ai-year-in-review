"""Read the narrow usage projection of Antigravity's local SQLite history.

The on-disk protobuf layout is version-dependent. See references/sources.md.
Unknown fields are skipped by length. IDs are used in memory for joins only.
"""
from contextlib import closing
import re
import sqlite3


def _ag_int(buf, pos):
    n=0
    for shift in range(0,70,7):
        if pos>=len(buf):
            raise ValueError
        b=buf[pos]
        if shift==63 and b>1:
            raise ValueError
        pos+=1
        n|=(b&127)<<shift
        if b<128:
            return n,pos
    raise ValueError


def _ag_fields(blob, integers=(), strings=()):
    """Read a bounded, flat set of singular fields with known wire types."""
    if not isinstance(blob,(bytes,memoryview)):
        raise ValueError
    data=memoryview(blob)
    pos=0
    result={}
    while pos<len(data):
        key,pos=_ag_int(data,pos)
        field,wire=divmod(key,8)
        if not 0<field<2**29 or field in result:
            raise ValueError
        if field in integers and wire!=0 or field in strings and wire!=2:
            raise ValueError
        if wire==0:
            value,pos=_ag_int(data,pos)
        elif wire in (1,2,5):
            size=8 if wire==1 else 4
            if wire==2:
                size,pos=_ag_int(data,pos)
            if size>len(data)-pos:
                raise ValueError
            value=data[pos:pos+size]
            pos+=size
        else:
            raise ValueError
        if field in integers or field in strings:
            result[field]=value
    return result


def _ag_time(blob):
    clock=_ag_fields(blob,(1,2))
    sec=clock.get(1,0)
    if not 1_000_000_000<=sec<=253402300799 or clock.get(2,0)>=10**9:
        raise ValueError
    return sec


def _ag_key(field):
    return bytes(field) if field and len(field)<=512 else None


def _ag_name(chat):
    for tag in (21,19):
        raw=_ag_key(chat.get(tag))
        if not raw:
            continue
        try:
            label=raw.decode('utf8').strip()
        except UnicodeError:
            continue
        if not label or re.search(r'placeholder|(?:^|[-_ ])(?:default|auto|latest)$',label,re.I):
            continue
        # Do not convert numeric model enums or private routing IDs into labels.
        if re.match(r'^(?:gemini|claude|gpt|gemma|qwen|deepseek|glm|kimi|llama|mistral|grok|o[134])',label,re.I):
            return label


def _ag_generation(blob):
    root=_ag_fields(blob,strings=(1,4))
    chat=_ag_fields(root.get(1),strings=(4,9,19,21))
    usage=_ag_fields(chat.get(4),integers=(2,3,4,5,9,10),strings=(7,11))
    if not any(k in usage for k in (2,3,4,5,9,10)):
        raise ValueError
    # Field 3 includes thinking. Only add fields 9 and 10 if 3 was omitted.
    split=usage.get(9,0)+usage.get(10,0)
    n=usage.get(2,0)+usage.get(3,split)+usage.get(4,0)+usage.get(5,0)
    if not 0<n<10**15 or split>=10**15:
        raise ValueError
    clock=_ag_fields(chat[9],strings=(4,)) if 9 in chat else {}
    timestamp=_ag_time(clock[4]) if 4 in clock else None
    return (timestamp,_ag_name(chat),n,_ag_key(usage.get(11)),_ag_key(root.get(4)),_ag_key(usage.get(7)))


def _ag_table(db,table,columns):
    schema=db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone()
    if not schema or not re.match(r'^\s*create\s+table\b',schema[0] or '',re.I):
        return False
    stored={r[1] for r in db.execute('PRAGMA table_xinfo("'+table+'")') if r[6]==0}
    return set(columns)<=stored


def _ag_steps(db):
    """An exact step UUID + bot ID wins. A conflicting date is unusable."""
    stamps={}
    if not _ag_table(db,"steps",["metadata"]):
        return stamps
    for (blob,) in db.execute("""SELECT metadata FROM steps WHERE typeof(metadata)='blob'
                                 AND length(metadata) BETWEEN 1 AND 1048576"""):
        try:
            row=_ag_fields(blob,strings=(1,9,12))
            uid=_ag_key(row.get(12))
            if not uid:
                continue
            ts=_ag_time(row[1]) if 1 in row else None
            bot=_ag_key(_ag_fields(row[9],strings=(7,)).get(7)) if 9 in row else None
            for key in {(uid,None),(uid,bot)}:
                stamps[key]=ts if stamps.get(key,ts)==ts else None
        except ValueError:
            continue
    return stamps


def gravity_rows(path,diag):
    """Open read-only. Never inspect legacy .pb bodies or infer time from mtimes."""
    sid=path.stem
    diag.observe("Antigravity",sid)
    if path.suffix==".pb":
        diag["agy_legacy_files"]+=1
        return
    diag["metadata_databases"]+=1
    with path.open("rb") as f:
        if f.read(16)!=b"SQLite format 3\x00":
            diag["agy_unrecognized_db"]+=1
            return
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=1)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        if not _ag_table(db,"gen_metadata",["idx","data"]):
            diag["agy_unrecognized_db"]+=1
            return
        steps=None
        query="""SELECT idx,CASE WHEN typeof(data)='blob' AND length(data) BETWEEN 1 AND 4194304
                  THEN data END FROM gen_metadata"""
        for idx,blob in db.execute(query):
            try:
                if type(idx) is not int or idx<0:
                    raise ValueError
                when,model,n,rid,uuid,bot=_ag_generation(blob)
            except ValueError:
                diag["agy_invalid_rows"]+=1
                continue
            if when is None and uuid:
                if steps is None:
                    steps=_ag_steps(db)
                when=steps.get((uuid,bot),steps.get((uuid,None)))
                if when is not None:
                    diag["agy_step_times"]+=1
            if when is None:
                diag["agy_missing_time"]+=1
                continue
            diag["agy_valid_rows"]+=1
            yield dict(timestamp=when,model=model,total_tokens=n,id=rid or idx)
