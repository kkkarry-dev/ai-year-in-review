"""Local model metadata. Catalogs are lookups, never additional usage events."""
import base64
from bisect import bisect_right
from collections import defaultdict
from contextlib import closing
import io
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess

from metrics import label, localtime, QODER_HINTS
from sources import BAD_DATA, decoder_env, matched, read_error, system_decoder
from stores import model_value


def _unique(mapping, key, value):
    if key and value:
        if key in mapping and mapping[key] != value:
            mapping[key] = None   # Unordered conflicting mappings cannot be resolved reliably.
        else:
            mapping[key] = value


def _clean(value):
    if type(value) is int:
        value = str(value)
    if not isinstance(value, str):
        return None
    value = value.strip()
    # Some Orca catalogs duplicate the entire qualified ID, including the provider.
    while True:
        dup = re.fullmatch(r"(.+?)\s*/\s*\1", value) if len(value) <= 512 else None
        if not dup:
            return label(value, None)
        value = dup[1].strip()


def _walk_catalog(data):
    stack = [data]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            if "id" in item and "label" in item:
                yield _clean(item["id"]), _clean(item["label"])
            stack.extend(v for v in item.values() if isinstance(v, (dict, list)))
        elif isinstance(item, list):
            stack.extend(item)


def _decode_catalog(blob, diag):
    limit = 32 * 1024 * 1024
    if len(blob) > limit:
        raise ValueError
    encoded = blob[3:].strip()
    if isinstance(encoded,str):
        encoded=encoded.encode("ascii")
    raw = base64.b64decode(encoded+b"="*(-len(encoded)%4),altchars=b"-_",validate=True)
    try:
        from compression import zstd
    except ImportError:
        try:
            import zstandard
        except ImportError:
            cmd = system_decoder()
            if not cmd:
                diag["catalog_missing_zstd"] += 1
                return None
            # Use the same local codecs as the session reader. No values in arguments.
            result = subprocess.run(cmd, input=raw, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    env=decoder_env(), timeout=15)
            if result.returncode:
                raise ValueError
            content = result.stdout
        else:
            try:
                with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(raw)) as reader:
                    content = reader.read(limit+1)
            except zstandard.ZstdError as exc:
                raise ValueError from exc
    else:
        try:
            with zstd.open(io.BytesIO(raw),"rb") as reader:
                content = reader.read(limit+1)
        except zstd.ZstdError as exc:
            raise ValueError from exc
    if not content or len(content) > limit:
        raise ValueError
    return json.loads(content)


def _log_date(value, tz):
    match = re.search(r"(?<!\d)(20\d\d)-?(\d\d)-?(\d\d)(?:[T ](\d\d):?(\d\d):?(\d\d)([.]\d+)?(Z|[+-]\d\d:\d\d)?)?", value)
    if match:
        y,m,d,h,mi,s,ms,offset = match.groups()
        try:
            return localtime(f"{y}-{m}-{d}T{h or '00'}:{mi or '00'}:{s or '00'}{ms or ''}{offset or ''}",tz).timestamp()
        except (ValueError, OSError, OverflowError):
            pass


_LOG_PAIR = re.compile(r"""(?:^|[,{ \t])["']?(name|displayName)["']?\s*:\s*["']([^"'\r\n]{1,240})["']""")


def _historical_pairs(path,tz):
    # Prefer the timestamp on the record. A dated log directory is a secondary clue.
    stamp = next((v for p in reversed(path.parts[:-1]) if (v := _log_date(p,tz)) is not None), None)
    with path.open("r",encoding="utf8",errors="replace") as log:
        pair = {}
        for line in log:
            date = _log_date(line[:68],tz) if "20" in line[:68] else None
            if date is not None:
                stamp = date
                pair.clear()
            if stamp is None:
                continue
            if "name" not in line and "displayName" not in line:
                if "}" in line or "{" in line:
                    pair.clear()
                continue
            line = line.replace('\\"','"')
            prev = 0
            for match in _LOG_PAIR.finditer(line):
                if "}" in line[prev:match.start()] or "{" in match[0] or match[1] in pair:
                    pair.clear()
                prev = match.end()
                pair[match[1]] = _clean(match[2])
                if len(pair) == 2:
                    if pair["name"] and pair["displayName"]:
                        yield stamp, pair["name"], pair["displayName"]
                    pair.clear()
            if "}" in line[prev:]:
                pair.clear()


def _readonly(path):
    with path.open("rb"):
        pass
    db = sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=1)
    db.execute("PRAGMA query_only=ON")
    db.execute("PRAGMA trusted_schema=OFF")
    return db


def _metadata_columns(db, table):
    return {r[1] for r in db.execute(f'PRAGMA table_info("{table}")')}


class ModelCatalog:
    def __init__(self):
        self.qoder = {}
        self.orca = {}
        self.history = {}
        self.requests = {}
        self.sessions = {}

    def _state(self, db):
        # Do not fetch ItemTable keys or values into Python, including unrelated settings.
        sql = """SELECT json_extract(e.value,'$.key'),json_extract(e.value,'$.displayName')
                 FROM ItemTable AS i, json_each(
                    CASE WHEN i.key LIKE 'aicoding.modelMap.enterprise.cache.%'
                         THEN CASE WHEN json_valid(i.value) THEN i.value ELSE '[]' END
                         ELSE '[]' END) AS e
                 WHERE i.key LIKE 'aicoding.modelMap.enterprise.cache.%' AND e.type='object'"""
        for key,name in db.execute(sql):
            _unique(self.qoder, _clean(key), _clean(name))

    def _orca(self, db, diag):
        for (blob,) in db.execute("""SELECT value FROM "rows"
                                  WHERE substr(CAST(value AS BLOB),1,3)=x'7A313A'"""):
            try:
                for key,name in _walk_catalog(_decode_catalog(blob,diag)):
                    _unique(self.orca, key, name)
            except BAD_DATA + (subprocess.TimeoutExpired, EOFError):
                diag["invalid_catalog"] += 1

    def _ide(self, db, backup):
        cols = _metadata_columns(db, "chat_record")
        if {"session_id","request_id","extra"} <= cols:
            sql = """SELECT session_id,request_id, json_extract(extra,'$.modelConfig.key')
                     FROM chat_record WHERE session_id IS NOT NULL AND request_id IS NOT NULL
                     AND json_valid(extra)"""
            for sid,rid,key in db.execute(sql):
                if sid in ("",None) or rid in ("",None):
                    continue
                index=(str(sid),str(rid))
                if not backup or index not in self.requests:
                    _unique(self.requests, index, _clean(key))
        cols = _metadata_columns(db, "chat_session")
        sid_col = next((s for s in ("session_id","id") if s in cols),None)
        if sid_col and "preferred_model_info" in cols:
            sql = f"""SELECT {sid_col},json_extract(preferred_model_info,'$.preferred_model')
                      FROM chat_session WHERE json_valid(preferred_model_info)"""
            if "session_type" in cols:
                sql+=" AND session_type='quest'"
            for sid,preferred in db.execute(sql):
                if sid not in ("",None) and str(sid) not in self.sessions:
                    value = _clean(model_value(preferred))
                    if value:
                        self.sessions[str(sid)] = value

    def hint(self,sid,request):
        if sid not in (None,""):
            if request not in (None,""):
                key = self.requests.get((str(sid),str(request)))
                if key:
                    return key,"请求配置"
            if str(sid) in self.sessions:
                return self.sessions[str(sid)],"会话偏好推定"
        return None,""

    def lookup(self, client, key, when):
        if client in ("OpenCode","QwenWorkCN") and key in self.orca:
            return (self.orca[key],"Orca 目录") if self.orca[key] else (None,"")
        if client in ("Qoder IDE","Qoder CLI","Qoder Desktop","QoderWork","QwenWorkCN","千问办公","Qoder"):
            if key in self.history:
                stamps,names = self.history[key]
                i = bisect_right(stamps,when.timestamp()) - 1
                # A future snapshot must never rename an older record.
                return (names[i],"历史目录推定") if i >= 0 and names[i] else (None,"")
            if key in self.qoder:
                return (self.qoder[key],"Qoder 目录") if self.qoder[key] else (None,"")
            if key in QODER_HINTS:
                return None,"内置别名"
        return None,""

    def load(self, files, home, local, tz, diag):
        # Keep imported-only data isolated. Only consult directories from the selected home.
        entries = set(files.values())
        has_qoder = bool(entries & {"Qoder IDE","Qoder CLI","Qoder Desktop","QoderWork","QwenWorkCN","导入"})
        has_orca = bool(entries & {"OpenCode","QwenWorkCN","导入"})
        history = defaultdict(dict)
        visited = set()
        if local:
            base = home or Path.home()
            env = {} if home else os.environ
            roots = (base/"Library/Application Support", Path(env.get("APPDATA") or base/"AppData/Roaming"),
                     Path(env.get("XDG_CONFIG_HOME") or base/".config"))
            for root in roots:
                if has_qoder:
                    for app in ("Qoder","Qoder CN","qoder"):
                        folder=root/app
                        for path in matched(folder/"User/globalStorage","state.vscdb","Qoder 模型目录",diag):
                            try:
                                if path.resolve() in visited:
                                    continue
                                visited.add(path.resolve())
                                with closing(_readonly(path.resolve())) as db:
                                    self._state(db)
                            except (OSError,sqlite3.Error) as exc:
                                read_error(diag,"Qoder 模型目录",exc)
                        for path in matched(folder/"logs","**/1-Qoder.log","Qoder 历史目录",diag):
                            try:
                                if path.resolve() in visited:
                                    continue
                                visited.add(path.resolve())
                                for date,key,name in _historical_pairs(path,tz):
                                    _unique(history[key],date,name)
                            except OSError as exc:
                                read_error(diag,"Qoder 历史目录",exc)
                if has_orca:
                    for path in matched(root/"orca","agent-model-catalog.db","Orca 模型目录",diag):
                        try:
                            with closing(_readonly(path.resolve())) as db:
                                self._orca(db,diag)
                        except (OSError,sqlite3.Error) as exc:
                            read_error(diag,"Orca 模型目录",exc)
        for key,versions in history.items():
            dates=sorted(versions)
            self.history[key]=(dates,[versions[d] for d in dates])
        # Prefer main store, then newest backup. Do not require chat_session to exist.
        ide = [p for p,c in files.items() if c in ("Qoder IDE","导入")
               and (p.name=="local.db" or p.name.startswith("local.db.bak-"))]
        for path in sorted(ide,key=lambda p:(p.name=="local.db",p.name), reverse=True):
            try:
                with closing(_readonly(path)) as db:
                    self._ide(db,path.name!="local.db")
            except (OSError,sqlite3.Error) as exc:
                read_error(diag,"Qoder 请求配置",exc)
        return self
