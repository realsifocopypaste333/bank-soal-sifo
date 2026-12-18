"""Crash-safe SIFO orchestration: one main ledger + coding + working SQLite stores.

The Django school database remains independent. Git remotes are never contacted here.
"""
from __future__ import annotations
import hashlib, json, os, shutil, sqlite3, subprocess, uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from django.conf import settings

ROOT = Path(settings.BASE_DIR) / "vaults"
DB_ROOT = ROOT / "orchestration"
MAIN_DB, CODING_DB, WORKING_DB = (DB_ROOT / n for n in ("main.sqlite3","coding.sqlite3","working.sqlite3"))
MAIN_GIT, CODING_GIT, WORKING_GIT = (ROOT / n for n in ("main-orchestration","coding-orchestration","working-coding"))
BUSY_TIMEOUT_MS = 15000
MAX_NOTE_CHARS = 100000
MAX_PATH_CHARS = 1024
MAX_WORK_FILE_BYTES = 2 * 1024 * 1024
MAX_SESSION_SNAPSHOT_BYTES = 50 * 1024 * 1024
BATCH_SIZE = 200

class OrchestrationError(RuntimeError): pass

def _now(): return datetime.now(timezone.utc).isoformat(timespec="seconds")
def _json(value): return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",",":"))

@contextmanager
def _db(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    con=sqlite3.connect(path, timeout=BUSY_TIMEOUT_MS/1000)
    con.row_factory=sqlite3.Row
    try:
        con.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA synchronous=NORMAL")
        yield con
    finally: con.close()

SCHEMAS = {
"main": """CREATE TABLE IF NOT EXISTS events(event_id TEXT PRIMARY KEY, source_store TEXT NOT NULL, event_type TEXT NOT NULL, entity_id TEXT NOT NULL, payload_json TEXT NOT NULL, created_at TEXT NOT NULL); CREATE INDEX IF NOT EXISTS events_created_idx ON events(created_at); CREATE TABLE IF NOT EXISTS entities(entity_key TEXT PRIMARY KEY,entity_type TEXT NOT NULL,last_event_id TEXT NOT NULL,updated_at TEXT NOT NULL); CREATE TABLE IF NOT EXISTS checkpoints(checkpoint_id TEXT PRIMARY KEY,manifest_json TEXT NOT NULL,created_at TEXT NOT NULL,complete INTEGER NOT NULL CHECK(complete IN (0,1)));""",
"coding": """CREATE TABLE IF NOT EXISTS notes(note_id TEXT PRIMARY KEY,project TEXT NOT NULL,title TEXT NOT NULL,body TEXT NOT NULL,source_path TEXT NOT NULL,content_sha256 TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL); CREATE TABLE IF NOT EXISTS outbox(event_id TEXT PRIMARY KEY,event_type TEXT NOT NULL,entity_id TEXT NOT NULL,payload_json TEXT NOT NULL,created_at TEXT NOT NULL,delivered_at TEXT);""",
"working": """CREATE TABLE IF NOT EXISTS work_sessions(session_id TEXT PRIMARY KEY,project_root TEXT NOT NULL,goal TEXT NOT NULL,status TEXT NOT NULL,started_at TEXT NOT NULL,finished_at TEXT); CREATE TABLE IF NOT EXISTS file_changes(change_id TEXT PRIMARY KEY,session_id TEXT NOT NULL REFERENCES work_sessions(session_id),relative_path TEXT NOT NULL,operation TEXT NOT NULL,content_sha256 TEXT,test_result TEXT NOT NULL,recorded_at TEXT NOT NULL); CREATE TABLE IF NOT EXISTS file_snapshots(change_id TEXT PRIMARY KEY REFERENCES file_changes(change_id),content BLOB NOT NULL,created_at TEXT NOT NULL); CREATE TABLE IF NOT EXISTS outbox(event_id TEXT PRIMARY KEY,event_type TEXT NOT NULL,entity_id TEXT NOT NULL,payload_json TEXT NOT NULL,created_at TEXT NOT NULL,delivered_at TEXT);"""
}

def _init_one(name,path):
    with _db(path) as db:
        db.executescript(SCHEMAS[name])
        db.execute("PRAGMA user_version=1")
        db.commit()

def initialize():
    DB_ROOT.mkdir(parents=True,exist_ok=True)
    for name,path in (("main",MAIN_DB),("coding",CODING_DB),("working",WORKING_DB)):
        _init_one(name,path)
    for vault in (MAIN_GIT,CODING_GIT,WORKING_GIT): _ensure_git(vault)
    return status()

def _ensure_git(path):
    path.mkdir(parents=True,exist_ok=True)
    if not (path/".git").exists():
        subprocess.run(["git","init","-q",str(path)],check=True,capture_output=True,text=True)
        (path/".gitignore").write_text("*.sqlite3-wal\n*.sqlite3-shm\n*.tmp\n",encoding="utf-8")
        _git_commit(path,"Initialize SIFO orchestration vault")

def _git_commit(path,message):
    subprocess.run(["git","-C",str(path),"add","-A"],check=True,capture_output=True,text=True)
    staged=subprocess.run(["git","-C",str(path),"diff","--cached","--quiet"])
    if staged.returncode==0: return None
    subprocess.run(["git","-C",str(path),"-c","user.name=SIFO Orchestrator","-c","user.email=sifo-local@localhost","commit","-m",message],check=True,capture_output=True,text=True)
    return subprocess.check_output(["git","-C",str(path),"rev-parse","HEAD"],text=True).strip()

def _queue(db,event_type,entity_id,payload):
    event_id=str(uuid.uuid4()); stamp=_now()
    db.execute("INSERT INTO outbox(event_id,event_type,entity_id,payload_json,created_at) VALUES(?,?,?,?,?)",(event_id,event_type,str(entity_id),_json(payload),stamp))
    return event_id

def sync_outboxes(batch_size=BATCH_SIZE):
    initialize_stores_only()
    if not 1 <= int(batch_size) <= 2000: raise OrchestrationError("batch_size must be 1..2000")
    delivered={"coding":0,"working":0}
    for source,path in (("coding",CODING_DB),("working",WORKING_DB)):
        with _db(path) as src:
            rows=src.execute("SELECT * FROM outbox WHERE delivered_at IS NULL ORDER BY created_at LIMIT ?",(int(batch_size),)).fetchall()
        for row in rows:
            with _db(MAIN_DB) as main:
                main.execute("BEGIN IMMEDIATE")
                main.execute("INSERT OR IGNORE INTO events(event_id,source_store,event_type,entity_id,payload_json,created_at) VALUES(?,?,?,?,?,?)",(row["event_id"],source,row["event_type"],row["entity_id"],row["payload_json"],row["created_at"]))
                main.execute("INSERT INTO entities(entity_key,entity_type,last_event_id,updated_at) VALUES(?,?,?,?) ON CONFLICT(entity_key) DO UPDATE SET entity_type=excluded.entity_type,last_event_id=excluded.last_event_id,updated_at=excluded.updated_at WHERE excluded.updated_at>=entities.updated_at",(source+":"+row["entity_id"],row["event_type"],row["event_id"],row["created_at"]))
                main.commit()
            # Ack only after primary ledger commit: retries retain the same UUID.
            with _db(path) as src: src.execute("UPDATE outbox SET delivered_at=? WHERE event_id=? AND delivered_at IS NULL",(_now(),row["event_id"])); src.commit()
            delivered[source]+=1
    return delivered

def initialize_stores_only():
    for name,path in (("main",MAIN_DB),("coding",CODING_DB),("working",WORKING_DB)):
        if not path.exists(): _init_one(name,path)

def status():
    stores={}
    for name,path in (("main",MAIN_DB),("coding",CODING_DB),("working",WORKING_DB)):
        try:
            with _db(path) as db:
                integrity=db.execute("PRAGMA integrity_check").fetchone()[0]
                stores[name]={"path":str(path.relative_to(settings.BASE_DIR)),"exists":True,"integrity":integrity,"schema":db.execute("PRAGMA user_version").fetchone()[0]}
        except (sqlite3.Error,OSError) as exc: stores[name]={"path":str(path),"exists":path.exists(),"error":str(exc)}
    return {"healthy":all(x.get("integrity")=="ok" and x.get("schema")==1 for x in stores.values()),"stores":stores,"git_vaults":{n:{"path":str(p.relative_to(settings.BASE_DIR)),"initialized":(p/".git").exists()} for n,p in (("main",MAIN_GIT),("coding",CODING_GIT),("working",WORKING_GIT))}}

def add_coding_note(project,title,body):
    initialize_stores_only(); project=str(project).strip()[:160]; title=str(title).strip()[:300]; body=str(body)
    if not project or not title or not body.strip() or len(body)>MAX_NOTE_CHARS: raise OrchestrationError("project/title/body invalid or note too large")
    note_id=str(uuid.uuid4()); stamp=_now(); safe="".join(c if c.isalnum() or c in "._-" else "-" for c in project).strip("-.") or "project"
    _ensure_git(CODING_GIT); rel=Path(safe)/(note_id+".md"); target=CODING_GIT/rel; target.parent.mkdir(parents=True,exist_ok=True)
    content=f"# {title}\n\nProject: {project}\nNote-ID: {note_id}\n\n{body.rstrip()}\n"; target.write_text(content,encoding="utf-8"); digest=hashlib.sha256(content.encode()).hexdigest()
    with _db(CODING_DB) as db:
        db.execute("BEGIN IMMEDIATE"); db.execute("INSERT INTO notes VALUES(?,?,?,?,?,?,?,?)",(note_id,project,title,body,rel.as_posix(),digest,stamp,stamp)); _queue(db,"coding_note.created",note_id,{"project":project,"title":title,"content_sha256":digest,"source_path":rel.as_posix()}); db.commit()
    commit=_git_commit(CODING_GIT,"Add coding note: "+title); sync_outboxes()
    return {"note_id":note_id,"sha256":digest,"git_commit":commit}

def start_work(project_root,goal):
    root=Path(project_root).expanduser().resolve()
    if not root.is_dir() or not str(goal).strip(): raise OrchestrationError("project root must exist and goal is required")
    initialize_stores_only()
    with _db(WORKING_DB) as db:
        row=db.execute("SELECT session_id,goal,started_at FROM work_sessions WHERE project_root=? AND status='active' ORDER BY started_at DESC LIMIT 1",(str(root),)).fetchone()
        if row: return {"session_id":row["session_id"],"reused":True,"goal":row["goal"],"started_at":row["started_at"]}
        sid=str(uuid.uuid4()); stamp=_now(); db.execute("BEGIN IMMEDIATE"); db.execute("INSERT INTO work_sessions VALUES(?,?,?,'active',?,NULL)",(sid,str(root),str(goal)[:2000],stamp)); _queue(db,"working_session.started",sid,{"project_root":str(root),"goal":str(goal)[:2000]}); db.commit()
    sync_outboxes(); return {"session_id":sid,"reused":False,"started_at":stamp}

def record_file_change(session_id,relative_path,operation="modified",test_result=""):
    if operation not in {"created","modified","deleted","tested"}: raise OrchestrationError("invalid operation")
    relative=str(relative_path).strip()
    if not relative or len(relative)>MAX_PATH_CHARS: raise OrchestrationError("invalid path")
    initialize_stores_only()
    with _db(WORKING_DB) as db: session=db.execute("SELECT project_root,status FROM work_sessions WHERE session_id=?",(session_id,)).fetchone()
    if not session or session["status"]!="active": raise OrchestrationError("work session missing or inactive")
    root=Path(session["project_root"]).resolve(); target=(root/relative).resolve()
    try: target.relative_to(root)
    except ValueError: raise OrchestrationError("path escapes project root") from None
    content=None
    if operation in {"created","modified"}:
        if not target.is_file(): raise OrchestrationError("file does not exist")
        with target.open("rb") as stream: content=stream.read(MAX_WORK_FILE_BYTES+1)
        if len(content)>MAX_WORK_FILE_BYTES: raise OrchestrationError("file snapshot exceeds 2 MiB")
    digest=hashlib.sha256(content).hexdigest() if content is not None else None; cid=str(uuid.uuid4()); stamp=_now()
    with _db(WORKING_DB) as db:
        db.execute("BEGIN IMMEDIATE")
        if content is not None:
            used=db.execute("SELECT COALESCE(SUM(length(content)),0) FROM file_snapshots JOIN file_changes USING(change_id) WHERE session_id=?",(session_id,)).fetchone()[0]
            if used+len(content)>MAX_SESSION_SNAPSHOT_BYTES: raise OrchestrationError("session snapshots exceed 50 MiB")
        db.execute("INSERT INTO file_changes VALUES(?,?,?,?,?,?,?)",(cid,session_id,relative,operation,digest,str(test_result)[:4000],stamp))
        if content is not None: db.execute("INSERT INTO file_snapshots VALUES(?,?,?)",(cid,sqlite3.Binary(content),stamp))
        _queue(db,"working_file."+operation,cid,{"session_id":session_id,"path":relative,"sha256":digest,"snapshot_bytes":len(content or b""),"test_result":str(test_result)[:4000]}); db.commit()
    sync_outboxes(); return {"change_id":cid,"sha256":digest}

def finish_work(session_id):
    initialize_stores_only(); stamp=_now()
    with _db(WORKING_DB) as db:
        db.execute("BEGIN IMMEDIATE"); cur=db.execute("UPDATE work_sessions SET status='finished',finished_at=? WHERE session_id=? AND status='active'",(stamp,session_id))
        if not cur.rowcount: raise OrchestrationError("active session not found")
        _queue(db,"working_session.finished",session_id,{"finished_at":stamp}); db.commit()
    sync_outboxes(); return {"session_id":session_id,"finished_at":stamp}

def snapshot_all_stores():
    initialize(); stamp=_now(); checkpoint=str(uuid.uuid4()); archive_dir=ROOT/"snapshots"/checkpoint; archive_dir.mkdir(parents=True,exist_ok=False)
    manifest={"checkpoint_id":checkpoint,"created_at":stamp,"stores":{}}
    for name,path in (("main",MAIN_DB),("coding",CODING_DB),("working",WORKING_DB)):
        backup=archive_dir/(name+".sqlite3")
        with _db(path) as src:
            dst=sqlite3.connect(backup)
            try: src.backup(dst)
            finally: dst.close()
        with _db(backup) as check:
            integrity=check.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity!="ok": raise OrchestrationError(f"{name} snapshot integrity failure: {integrity}")
            rows={}
            for (table,) in check.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
                rows[table]=check.execute('SELECT COUNT(*) FROM "'+table.replace('"','""')+'"').fetchone()[0]
        manifest["stores"][name]={"file":backup.name,"sha256":hashlib.sha256(backup.read_bytes()).hexdigest(),"bytes":backup.stat().st_size,"rows":rows,"integrity":integrity}
    manifest_path=archive_dir/"manifest.json"; manifest_path.write_text(_json(manifest)+"\n",encoding="utf-8")
    manifest["manifest_sha256"]=hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    _ensure_git(MAIN_GIT); cp=MAIN_GIT/"checkpoints"/checkpoint; cp.mkdir(parents=True,exist_ok=True)
    shutil.copy2(manifest_path,cp/"manifest.json")
    shutil.copy2(manifest_path,archive_dir/"manifest.json")
    commit=_git_commit(MAIN_GIT,"Publish complete checkpoint "+checkpoint)
    with _db(MAIN_DB) as db: db.execute("INSERT INTO checkpoints VALUES(?,?,?,1)",(checkpoint,_json(manifest),stamp)); db.commit()
    return {"checkpoint_id":checkpoint,"manifest":str(manifest_path.relative_to(settings.BASE_DIR)),"git_commit":commit,"complete":True}
