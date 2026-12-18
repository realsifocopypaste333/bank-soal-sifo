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
        current = db.execute("PRAGMA user_version").fetchone()[0]
        if current > 1:
            raise OrchestrationError(f"{path.name} schema {current} is newer than this application supports.")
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
    missing=[str(path) for path in (MAIN_DB,CODING_DB,WORKING_DB) if not path.is_file()]
    if missing:
        raise OrchestrationError("Required orchestration store is missing; run the explicit init action: " + ", ".join(missing))

def _display_path(path):
    try: return str(path.relative_to(settings.BASE_DIR))
    except ValueError: return str(path)

def status():
    stores={}
    for name,path in (("main",MAIN_DB),("coding",CODING_DB),("working",WORKING_DB)):
        if not path.is_file():
            stores[name] = {"path": _display_path(path), "exists": False, "error": "required store is missing"}
            continue
        try:
            with _db(path) as db:
                integrity=db.execute("PRAGMA integrity_check").fetchone()[0]
                stores[name]={"path":_display_path(path),"exists":True,"integrity":integrity,"schema":db.execute("PRAGMA user_version").fetchone()[0]}
        except (sqlite3.Error,OSError) as exc: stores[name]={"path":str(path),"exists":path.exists(),"error":str(exc)}
    return {"healthy":all(x.get("integrity")=="ok" and x.get("schema")==1 for x in stores.values()),"stores":stores,"git_vaults":{n:{"path":_display_path(p),"initialized":(p/".git").exists()} for n,p in (("main",MAIN_GIT),("coding",CODING_GIT),("working",WORKING_GIT))}}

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

def _operation_lock_path():
    return DB_ROOT / ".orchestrator.lock"

@contextmanager
def _operation_lock():
    import fcntl
    DB_ROOT.mkdir(parents=True, exist_ok=True)
    with _operation_lock_path().open("a+") as stream:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        try: yield
        finally: fcntl.flock(stream.fileno(), fcntl.LOCK_UN)

def _sqlite_metadata(path):
    with _db(path) as db:
        integrity=db.execute("PRAGMA integrity_check").fetchone()[0]
        fk=[tuple(row) for row in db.execute("PRAGMA foreign_key_check")]
        if integrity!="ok" or fk: raise OrchestrationError(f"SQLite validation failed for {path.name}: {integrity}; foreign_keys={fk[:5]}")
        tables={}
        for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
            tables[table]=db.execute('SELECT COUNT(*) FROM "'+table.replace('"','""')+'"').fetchone()[0]
        return {"integrity":integrity,"foreign_key_errors":len(fk),"schema":db.execute("PRAGMA user_version").fetchone()[0],"rows":tables}

def snapshot_all_stores():
    initialize_stores_only()
    health = status()
    if not health["healthy"]:
        raise OrchestrationError("Cannot snapshot: one or more orchestration stores are unhealthy.")
    seven_zip=shutil.which("7z") or shutil.which("7zz")
    if not seven_zip: raise OrchestrationError("7z/7zz is required; install p7zip-full or 7zip before snapshotting.")
    with _operation_lock():
        stamp=_now(); checkpoint=str(uuid.uuid4()); archive_dir=ROOT/"snapshots"/checkpoint
        archive_dir.mkdir(parents=True,exist_ok=False)
        manifest={"checkpoint_id":checkpoint,"created_at":stamp,"stores":{}}
        for name,path in (("main",MAIN_DB),("coding",CODING_DB),("working",WORKING_DB)):
            backup=archive_dir/(name+".sqlite3")
            with _db(path) as source:
                destination=sqlite3.connect(backup)
                try: source.backup(destination)
                finally: destination.close()
            meta=_sqlite_metadata(backup)
            manifest["stores"][name]={"file":backup.name,"sha256":hashlib.sha256(backup.read_bytes()).hexdigest(),"bytes":backup.stat().st_size,**meta}
        manifest_path=archive_dir/"manifest.json"
        manifest_path.write_text(_json(manifest)+"\\n",encoding="utf-8")
        archive=archive_dir/"checkpoint.7z"
        subprocess.run([seven_zip,"a","-t7z","-mx=5","checkpoint.7z","main.sqlite3","coding.sqlite3","working.sqlite3"],cwd=archive_dir,check=True,capture_output=True,text=True)
        subprocess.run([seven_zip,"t","checkpoint.7z"],cwd=archive_dir,check=True,capture_output=True,text=True)
        archive_hash=hashlib.sha256(archive.read_bytes()).hexdigest()
        manifest["archive"]={"file":archive.name,"sha256":archive_hash,"bytes":archive.stat().st_size}
        manifest_path.write_text(_json(manifest)+"\\n",encoding="utf-8")
        _ensure_git(MAIN_GIT)
        checkpoint_vault=MAIN_GIT/"checkpoints"/checkpoint
        checkpoint_vault.mkdir(parents=True,exist_ok=True)
        shutil.copy2(archive,checkpoint_vault/"checkpoint.7z")
        shutil.copy2(manifest_path,checkpoint_vault/"manifest.json")
        commit=_git_commit(MAIN_GIT,"Publish verified three-store checkpoint "+checkpoint)
        with _db(MAIN_DB) as db:
            db.execute("INSERT INTO checkpoints VALUES(?,?,?,1)",(checkpoint,_json(manifest),stamp)); db.commit()
        return {"checkpoint_id":checkpoint,"archive":str(archive.relative_to(settings.BASE_DIR)),"archive_sha256":archive_hash,"git_commit":commit,"complete":True}

def restore_all_stores(checkpoint_id):
    seven_zip=shutil.which("7z") or shutil.which("7zz")
    if not seven_zip: raise OrchestrationError("7z/7zz is required for restore.")
    if not checkpoint_id or any(ch not in "0123456789abcdef-" for ch in checkpoint_id.lower()): raise OrchestrationError("Invalid checkpoint id.")
    archive=MAIN_GIT/"checkpoints"/checkpoint_id/"checkpoint.7z"
    manifest_file=MAIN_GIT/"checkpoints"/checkpoint_id/"manifest.json"
    if not archive.is_file() or not manifest_file.is_file(): raise OrchestrationError("Checkpoint archive or manifest is missing.")
    with _operation_lock():
        manifest=json.loads(manifest_file.read_text(encoding="utf-8"))
        if manifest.get("checkpoint_id")!=checkpoint_id or set(manifest.get("stores",{}))!={"main","coding","working"}: raise OrchestrationError("Checkpoint manifest is incomplete or mismatched.")
        if hashlib.sha256(archive.read_bytes()).hexdigest()!=manifest.get("archive",{}).get("sha256"): raise OrchestrationError("Checkpoint archive SHA-256 mismatch.")
        subprocess.run([seven_zip,"t",str(archive)],check=True,capture_output=True,text=True)
        import tempfile
        with tempfile.TemporaryDirectory(prefix="sifo-restore-") as tmp:
            subprocess.run([seven_zip,"x","-y",f"-o{tmp}",str(archive)],check=True,capture_output=True,text=True)
            staged={}
            for name in ("main","coding","working"):
                meta=manifest["stores"][name]; candidate=Path(tmp)/meta["file"]
                if not candidate.is_file() or hashlib.sha256(candidate.read_bytes()).hexdigest()!=meta["sha256"]: raise OrchestrationError(f"{name} snapshot hash mismatch.")
                observed=_sqlite_metadata(candidate)
                if observed["schema"]!=meta["schema"] or observed["rows"]!=meta["rows"] or observed["integrity"]!="ok" or observed["foreign_key_errors"]: raise OrchestrationError(f"{name} snapshot metadata validation failed.")
                staged[name]=candidate
            # Preserve all current stores before changing any live path.
            recovery=ROOT/"recovery-backups"/_now().replace(":","-")
            recovery.mkdir(parents=True,exist_ok=False)
            live={"main":MAIN_DB,"coding":CODING_DB,"working":WORKING_DB}
            for name,path in live.items():
                if path.exists():
                    with _db(path) as old:
                        backup=sqlite3.connect(recovery/(name+".sqlite3"))
                        try: old.backup(backup)
                        finally: backup.close()
            replaced=[]
            try:
                for name,path in live.items():
                    for suffix in ("-wal","-shm"):
                        side=Path(str(path)+suffix)
                        if side.exists(): side.unlink()
                    temp_target=path.with_suffix(path.suffix+".restore.tmp")
                    shutil.copy2(staged[name],temp_target)
                    os.replace(temp_target,path); replaced.append(name)
                for name,path in live.items(): _sqlite_metadata(path)
            except Exception:
                for name in replaced:
                    backup=recovery/(name+".sqlite3")
                    if backup.exists(): os.replace(backup,live[name])
                raise
        return {"checkpoint_id":checkpoint_id,"restored":True,"recovery_backup":str(recovery.relative_to(settings.BASE_DIR))}
