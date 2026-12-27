"""Memory Forever distribution API v0.2.1; development qualification candidate."""
import os, json, uuid, sqlite3
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse
from .db import Database
from .core import *
from .security import hash_password, verify_password, issue_session, current_principal, encrypt_text, decrypt_text
from .intelligence import extract_candidates, find_duplicates, find_contradiction_candidates, rank_lexical
from .continuity import build_handoff, verify_handoff

DB=Database()
app=FastAPI(title="Memory Forever",version="0.2.1")

def principal(p=Depends(current_principal)): return p
def owned_project(c, pid, tenant):
    r=c.execute("SELECT id FROM projects WHERE id=? AND tenant_id=?",(pid,tenant)).fetchone()
    if not r: raise HTTPException(404,"Project not found")
def init_schema():
    with DB.session() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS tenants(id TEXT PRIMARY KEY,name TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,tenant_id TEXT NOT NULL,email TEXT NOT NULL,password_hash TEXT NOT NULL,role TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(tenant_id,email),FOREIGN KEY(tenant_id) REFERENCES tenants(id));
        CREATE TABLE IF NOT EXISTS handoffs(id TEXT PRIMARY KEY,tenant_id TEXT NOT NULL,project_id TEXT NOT NULL,packet TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS memory_embeddings(memory_id TEXT PRIMARY KEY,tenant_id TEXT NOT NULL,provider TEXT NOT NULL,model TEXT NOT NULL,vector_json TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS import_id_map(tenant_id TEXT NOT NULL,source_tenant_id TEXT NOT NULL,object_type TEXT NOT NULL,source_id TEXT NOT NULL,target_id TEXT NOT NULL,PRIMARY KEY(tenant_id,source_tenant_id,object_type,source_id));
        """)
        # Add tenant columns safely to the v0.1-compatible tables.
        for table in ("projects","memories","memory_versions","entities","relationships","checkpoints","audit"):
            cols={r["name"] for r in c.execute(f"PRAGMA table_info({table})")}
            if "tenant_id" not in cols: c.execute(f"ALTER TABLE {table} ADD COLUMN tenant_id TEXT")
init_schema()

@app.get("/api/health")
def health(): return {"status":"ok","product":"Memory Forever","version":"0.2.1","mode":"development-qualification"}

@app.post("/api/register")
def register(d:dict):
    email=(d.get("email") or "").strip().lower(); password=d.get("password") or ""; name=(d.get("workspace") or "Personal workspace").strip()
    if "@" not in email: raise HTTPException(400,"Valid email required")
    try: ph=hash_password(password)
    except ValueError as e: raise HTTPException(400,str(e))
    tid=uid()
    user_id=uid(); t=now()
    with DB.session() as c:
        c.execute("INSERT INTO tenants VALUES(?,?,?)",(tid,name,t))
        c.execute("INSERT INTO users VALUES(?,?,?,?,?,?)",(user_id,tid,email,ph,"owner",t))
    return {"user_id":user_id,"tenant_id":tid,"access_token":issue_session(user_id,tid),"token_type":"bearer","expires_in":3600}

@app.post("/api/login")
def login(d:dict):
    email=(d.get("email") or "").strip().lower(); password=d.get("password") or ""
    with DB.session() as c: rows=c.execute("SELECT * FROM users WHERE email=?",(email,)).fetchall()
    for r in rows:
        if verify_password(password,r["password_hash"]):
            return {"access_token":issue_session(r["id"],r["tenant_id"]),"token_type":"bearer","expires_in":3600}
    raise HTTPException(401,"Invalid email or password")

@app.get("/api/me")
def me(p=Depends(principal)):
    with DB.session() as c:
        r=c.execute("SELECT id,email,role,tenant_id FROM users WHERE id=? AND tenant_id=?",(p["sub"],p["tenant"])).fetchone()
        if not r: raise HTTPException(401,"Session user not found")
        return rowdict(r)

@app.get("/",response_class=HTMLResponse)
def home(): return (Path(__file__).resolve().parent/"web"/"index.html").read_text()

@app.get("/api/projects")
def projects(p=Depends(principal)):
    with DB.session() as c:return [rowdict(r) for r in c.execute("SELECT * FROM projects WHERE tenant_id=? ORDER BY updated_at DESC",(p["tenant"],))]
@app.post("/api/projects")
def project_add(d:dict,p=Depends(principal)):
    if not d.get("name"):raise HTTPException(400,"name required")
    t=now();i=uid()
    with DB.session() as c:
        c.execute("INSERT INTO projects(id,name,description,status,created_at,updated_at,tenant_id) VALUES(?,?,?,?,?,?,?)",(i,d["name"],d.get("description",""),"active",t,t,p["tenant"]))
        audit(c,"create","project",i,{"tenant":p["tenant"]})
        c.execute("UPDATE audit SET tenant_id=? WHERE id=last_insert_rowid()",(p["tenant"],))
        return rowdict(c.execute("SELECT * FROM projects WHERE id=?",(i,)).fetchone())

@app.get("/api/memories")
def memories(project_id:str|None=None,layer:str|None=None,limit:int=Query(200,ge=1,le=1000),p=Depends(principal)):
    q="SELECT * FROM memories WHERE tenant_id=? AND status='active'"; a=[p["tenant"]]
    if project_id:q+=" AND project_id=?";a.append(project_id)
    if layer:
        if layer not in LAYERS:raise HTTPException(400,"invalid layer")
        q+=" AND layer=?";a.append(layer)
    q+=" ORDER BY updated_at DESC LIMIT ?";a.append(limit)
    with DB.session() as c:
        rows=[serialize(r) for r in c.execute(q,a)]
        for row in rows:
            try: row["content"]=decrypt_text(row["content"])
            except Exception: row["content"]="[unavailable: encryption key mismatch or legacy plaintext]"
        return rows
@app.post("/api/memories")
def memory_add(d:dict,p=Depends(principal)):
    if not d.get("title") or not d.get("content"):raise HTTPException(400,"title and content required")
    if d.get("project_id"):
        with DB.session() as c: owned_project(c,d["project_id"],p["tenant"])
    try:
        # Encrypt memory body before persistence. The title remains searchable metadata.
        d=dict(d); d["content"]=encrypt_text(d["content"])
        with DB.session() as c:
            r=create_memory(c,d)
            c.execute("UPDATE memories SET tenant_id=? WHERE id=?",(p["tenant"],r["id"]))
            c.execute("UPDATE memory_versions SET tenant_id=? WHERE memory_id=?",(p["tenant"],r["id"]))
            c.execute("UPDATE audit SET tenant_id=? WHERE object_id=?",(p["tenant"],r["id"]))
            return {**r,"content":"[encrypted]"}
    except ValueError as e:raise HTTPException(400,str(e))
@app.get("/api/memories/{i}")
def memory_get(i:str,p=Depends(principal)):
    with DB.session() as c:
        r=c.execute("SELECT * FROM memories WHERE id=? AND tenant_id=?",(i,p["tenant"])).fetchone()
        if not r:raise HTTPException(404,"not found")
        d=serialize(r)
        try:d["content"]=decrypt_text(d["content"])
        except Exception:d["content"]="[unavailable: encryption key mismatch or legacy plaintext]"
        return d
@app.patch("/api/memories/{i}")
def memory_patch(i:str,d:dict,p=Depends(principal)):
    with DB.session() as c:
        r=c.execute("SELECT * FROM memories WHERE id=? AND tenant_id=?",(i,p["tenant"])).fetchone()
        if not r:raise HTTPException(404,"not found")
        patch=dict(d)
        if patch.get("project_id"):
            owned_project(c,patch["project_id"],p["tenant"])
        if "content" in patch:patch["content"]=encrypt_text(patch["content"])
        try:
            updated=update_memory(c,i,patch)
            c.execute("UPDATE memory_versions SET tenant_id=? WHERE memory_id=?",(p["tenant"],i))
            c.execute("UPDATE audit SET tenant_id=? WHERE object_id=? AND tenant_id IS NULL",(p["tenant"],i))
            return {**updated,"content":"[encrypted]"}
        except ValueError as e:raise HTTPException(400,str(e))
@app.delete("/api/memories/{i}")
def memory_archive(i:str,p=Depends(principal)):
    with DB.session() as c:
        r=c.execute("SELECT id FROM memories WHERE id=? AND tenant_id=?",(i,p["tenant"])).fetchone()
        if not r:raise HTTPException(404,"not found")
        c.execute("UPDATE memories SET status='archived',updated_at=? WHERE id=?",(now(),i));audit(c,"archive","memory",i);c.execute("UPDATE audit SET tenant_id=? WHERE id=last_insert_rowid()",(p["tenant"],));return {"archived":True}
@app.get("/api/memories/{i}/versions")
def memory_versions(i:str,p=Depends(principal)):
    with DB.session() as c:
        if not c.execute("SELECT id FROM memories WHERE id=? AND tenant_id=?",(i,p["tenant"])).fetchone():raise HTTPException(404,"not found")
        return [rowdict(r) for r in c.execute("SELECT * FROM memory_versions WHERE memory_id=? AND tenant_id=? ORDER BY version",(i,p["tenant"]))]

@app.post("/api/intelligence/extract")
def extraction(d:dict,p=Depends(principal)):
    text=d.get("text","")
    if not text or len(text)>100000:raise HTTPException(400,"text required; maximum 100,000 characters")
    return {"candidates":extract_candidates(text),"automatic_persistence":False,"human_approval_required":True}
@app.get("/api/intelligence/review")
def intelligence_review(p=Depends(principal)):
    with DB.session() as c:
        rows=[serialize(r) for r in c.execute("SELECT * FROM memories WHERE tenant_id=? AND status='active'",(p["tenant"],))]
    return {"possible_duplicates":find_duplicates(rows),"possible_contradictions":find_contradiction_candidates(rows),"note":"Heuristic candidates only; no automated truth adjudication."}
@app.get("/api/search")
def search(q:str=Query(...,min_length=1),limit:int=Query(50,ge=1,le=200),p=Depends(principal)):
    with DB.session() as c: rows=[serialize(r) for r in c.execute("SELECT * FROM memories WHERE tenant_id=? AND status='active'",(p["tenant"],))]
    for row in rows:
        try: row["content"]=decrypt_text(row["content"])
        except Exception: row["content"]=""
    ranked=rank_lexical(q,rows)
    return [{"id":r["id"],"title":r["title"],"layer":r["layer"],"confidence":r["confidence"],"importance":r["importance"],"snippet":r["content"][:240]} for r in ranked[:limit]]

@app.post("/api/handoffs")
def handoff_add(d:dict,p=Depends(principal)):
    pid=d.get("project_id")
    with DB.session() as c:
        owned_project(c,pid,p["tenant"])
        rows=[serialize(r) for r in c.execute("SELECT * FROM memories WHERE tenant_id=? AND project_id=? AND status='active'",(p["tenant"],pid))]
        packet=build_handoff(pid,rows,d.get("decisions",[]))
        # Do not place encrypted memory bodies in the portable packet.
        for m in packet["memories"]:m["content"]="[encrypted; retrieve through authenticated API]"
        packet.pop("sha256",None);packet["sha256"]=digest(packet)
        i=packet["id"];c.execute("INSERT INTO handoffs VALUES(?,?,?,?,?)",(i,p["tenant"],pid,canonical(packet),now()))
        return packet
@app.get("/api/handoffs")
def handoffs(p=Depends(principal)):
    with DB.session() as c:return [{"id":r["id"],"project_id":r["project_id"],"packet":json.loads(r["packet"]),"created_at":r["created_at"]} for r in c.execute("SELECT * FROM handoffs WHERE tenant_id=? ORDER BY created_at DESC",(p["tenant"],))]
@app.get("/api/handoffs/{i}/verify")
def handoff_verify(i:str,p=Depends(principal)):
    with DB.session() as c:r=c.execute("SELECT packet FROM handoffs WHERE id=? AND tenant_id=?",(i,p["tenant"])).fetchone()
    if not r:raise HTTPException(404,"not found")
    return {"valid":verify_handoff(json.loads(r["packet"]))}

@app.post("/api/checkpoints")
def checkpoint_add(d:dict,p=Depends(principal)):
    if not d.get("title"):raise HTTPException(400,"title required")
    pid=d.get("project_id")
    with DB.session() as c:
        if pid:owned_project(c,pid,p["tenant"])
        # Store checkpoint state only for the authenticated tenant.
        state=d.get("state",{});i=uid();t=now();dg=digest(state)
        c.execute("INSERT INTO checkpoints(id,project_id,title,state_json,created_at,digest,tenant_id) VALUES(?,?,?,?,?,?,?)",(i,pid,d["title"],canonical(state),t,dg,p["tenant"]))
        return {"id":i,"digest":dg,"created_at":t}
@app.get("/api/checkpoints")
def checkpoints(p=Depends(principal)):
    with DB.session() as c:return [rowdict(r) for r in c.execute("SELECT * FROM checkpoints WHERE tenant_id=? ORDER BY created_at DESC",(p["tenant"],))]
@app.post("/api/checkpoints/{i}/restore")
def checkpoint_restore(i:str,p=Depends(principal)):
    with DB.session() as c:
        r=c.execute("SELECT * FROM checkpoints WHERE id=? AND tenant_id=?",(i,p["tenant"])).fetchone()
        if not r:raise HTTPException(404,"not found")
        s=json.loads(r["state_json"])
        if digest(s)!=r["digest"]:raise HTTPException(409,"integrity failure")
        return {"verified":True,"state":s,"digest":r["digest"]}

@app.get("/api/export")
def export_data(p=Depends(principal)):
    with DB.session() as c:
        data={}
        export_queries={
            "projects":"SELECT * FROM projects WHERE tenant_id=?",
            "memories":"SELECT * FROM memories WHERE tenant_id=?",
            "memory_versions":"SELECT * FROM memory_versions WHERE tenant_id=?",
            "entities":"SELECT * FROM entities WHERE tenant_id=?",
            "relationships":"SELECT * FROM relationships WHERE tenant_id=?",
            "checkpoints":"SELECT * FROM checkpoints WHERE tenant_id=?",
            "audit":"SELECT * FROM audit WHERE tenant_id=?",
            "handoffs":"SELECT * FROM handoffs WHERE tenant_id=?",
        }
        for table,query in export_queries.items():
            data[table]=[rowdict(r) for r in c.execute(query,(p["tenant"],))]

        # A portable user export contains plaintext memory bodies so it can be
        # re-encrypted under a different installation's master key on import.
        # The downloaded archive is therefore sensitive and must be protected.
        for memory in data["memories"]:
            value=memory.get("content","")
            if isinstance(value,str) and value.startswith("gAAAA"):
                try:
                    memory["content"]=decrypt_text(value)
                except Exception as exc:
                    raise HTTPException(409,"Memory cannot be exported: encryption key mismatch") from exc
            tags=memory.get("tags",[])
            if isinstance(tags,str):
                try: tags=json.loads(tags)
                except Exception as exc: raise HTTPException(409,"Memory tags are corrupt") from exc
            memory["tags"]=tags
            fields=("id","project_id","layer","title","content","provenance","confidence","source_ref","importance","tags","created_at","updated_at","version","status")
            memory["digest"]=digest({key:memory.get(key) for key in fields})

        for version in data["memory_versions"]:
            try:
                snapshot=json.loads(version["snapshot"]) if isinstance(version.get("snapshot"),str) else dict(version.get("snapshot") or {})
            except Exception as exc:
                raise HTTPException(409,"Memory version snapshot is corrupt") from exc
            value=snapshot.get("content")
            if isinstance(value,str) and value.startswith("gAAAA"):
                try:
                    snapshot["content"]=decrypt_text(value)
                except Exception as exc:
                    raise HTTPException(409,"Memory version cannot be exported: encryption key mismatch") from exc
            version["snapshot"]=canonical(snapshot)
            fields=("id","project_id","layer","title","content","provenance","confidence","source_ref","importance","tags","created_at","updated_at","version","status")
            version["digest"]=digest({key:snapshot.get(key) for key in fields})

        payload={"format":"fmcs-core-export","schema_version":2,"tenant_id":p["tenant"],"exported_at":now(),"data":data}
        return {"payload":payload,"sha256":digest(payload)}
@app.get("/api/audit")
def audit_list(limit:int=Query(100,ge=1,le=1000),p=Depends(principal)):
    with DB.session() as c:return [rowdict(r) for r in c.execute("SELECT * FROM audit WHERE tenant_id=? ORDER BY id DESC LIMIT ?",(p["tenant"],limit))]

def _import_memory_content(value):
    if not isinstance(value, str):
        raise HTTPException(400, "Memory content must be text")
    # Fernet tokens have a stable version prefix. Never reinterpret an
    # apparently encrypted token that fails authentication as plaintext.
    if value.startswith("gAAAA"):
        try:
            decrypt_text(value)
        except Exception as exc:
            raise HTTPException(400, "Encrypted memory is incompatible with this installation key; import aborted") from exc
        return value
    return encrypt_text(value)

def _import_snapshot(raw):
    try:
        snapshot = json.loads(raw) if isinstance(raw, str) else dict(raw)
    except Exception as exc:
        raise HTTPException(400, "Invalid memory-version snapshot") from exc
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("content"), str):
        raise HTTPException(400, "Memory-version snapshot has no valid content")
    snapshot["content"] = _import_memory_content(snapshot["content"])
    return canonical(snapshot)

@app.post("/api/import")
def import_data(body:dict,p=Depends(principal)):
    payload=body.get("payload")
    if not isinstance(payload,dict) or payload.get("format")!="fmcs-core-export":
        raise HTTPException(400,"Unsupported export format")
    if body.get("sha256") != digest(payload):
        raise HTTPException(400,"Export digest mismatch")
    if payload.get("schema_version") not in (1,2):
        raise HTTPException(400,"Unsupported export schema version")
    data=payload.get("data")
    if not isinstance(data,dict):
        raise HTTPException(400,"Export data is missing")
    tables=("projects","memories","memory_versions","entities","relationships","checkpoints","audit","handoffs")
    for table in tables:
        if table in data and not isinstance(data[table],list):
            raise HTTPException(400,"Invalid export table: "+table)
    counts={name+"_imported":0 for name in tables}
    counts["skipped"]=0
    source_tenant=str(payload.get("tenant_id") or "legacy-unknown-source")
    id_maps={name:{} for name in ("projects","memories","entities","relationships","checkpoints","handoffs")}

    with DB.session() as c:
        def resolve_id(kind, source_id, table):
            """Map source IDs to destination IDs without crossing tenant ownership."""
            if not isinstance(source_id,str) or not source_id:
                raise HTTPException(400,"Invalid "+kind+" identifier")
            table_id_queries={
                "projects":"SELECT tenant_id FROM projects WHERE id=?",
                "memories":"SELECT tenant_id FROM memories WHERE id=?",
                "entities":"SELECT tenant_id FROM entities WHERE id=?",
                "relationships":"SELECT tenant_id FROM relationships WHERE id=?",
                "checkpoints":"SELECT tenant_id FROM checkpoints WHERE id=?",
                "handoffs":"SELECT tenant_id FROM handoffs WHERE id=?",
            }
            if table not in table_id_queries:
                raise HTTPException(400,"Unsupported import object type")
            saved=c.execute(
                "SELECT target_id FROM import_id_map WHERE tenant_id=? AND source_tenant_id=? AND object_type=? AND source_id=?",
                (p["tenant"],source_tenant,kind,source_id)
            ).fetchone()
            if saved:
                target_id=saved["target_id"]
            else:
                existing=c.execute(table_id_queries[table],(source_id,)).fetchone()
                if existing is None or existing["tenant_id"]==p["tenant"]:
                    target_id=source_id
                else:
                    target_id=uid()
                c.execute(
                    "INSERT INTO import_id_map(tenant_id,source_tenant_id,object_type,source_id,target_id) VALUES(?,?,?,?,?)",
                    (p["tenant"],source_tenant,kind,source_id,target_id)
                )
            existing_target=c.execute(table_id_queries[table],(target_id,)).fetchone()
            already_owned=bool(existing_target and existing_target["tenant_id"]==p["tenant"])
            return target_id,already_owned

        # Projects are imported first so all later foreign references can be remapped.
        for item in data.get("projects",[]):
            if not isinstance(item,dict) or not item.get("id") or not item.get("name"):
                raise HTTPException(400,"Invalid project record")
            local_id,exists=resolve_id("projects",item["id"],"projects")
            id_maps["projects"][item["id"]]=local_id
            if exists:
                counts["skipped"]+=1
                continue
            c.execute("INSERT INTO projects(id,name,description,status,created_at,updated_at,tenant_id) VALUES(?,?,?,?,?,?,?)",
                (local_id,item["name"],item.get("description",""),item.get("status","active"),item.get("created_at") or now(),item.get("updated_at") or now(),p["tenant"]))
            counts["projects_imported"]+=1

        for item in data.get("memories",[]):
            if not isinstance(item,dict) or not item.get("id") or not item.get("title"):
                raise HTTPException(400,"Invalid memory record")
            local_id,exists=resolve_id("memories",item["id"],"memories")
            id_maps["memories"][item["id"]]=local_id
            if exists:
                counts["skipped"]+=1
                continue
            source_pid=item.get("project_id")
            pid=id_maps["projects"].get(source_pid,source_pid)
            if pid and not c.execute("SELECT 1 FROM projects WHERE id=? AND tenant_id=?",(pid,p["tenant"])).fetchone():
                raise HTTPException(400,"Memory references a project unavailable to this tenant")
            if item.get("layer") not in LAYERS or item.get("provenance") not in PROVENANCE or item.get("confidence") not in CONFIDENCE:
                raise HTTPException(400,"Invalid memory metadata")
            tags=item.get("tags",[])
            if isinstance(tags,str):
                try: tags=json.loads(tags)
                except Exception as exc: raise HTTPException(400,"Invalid memory tags") from exc
            if not isinstance(tags,list): raise HTTPException(400,"Invalid memory tags")
            content=_import_memory_content(item.get("content"))
            created_at=item.get("created_at") or now()
            updated_at=item.get("updated_at") or created_at
            version_number=int(item.get("version",1))
            importance=max(1,min(5,int(item.get("importance",3))))
            memory_digest=digest({"id":local_id,"project_id":pid,"layer":item["layer"],"title":item["title"],"content":content,"provenance":item["provenance"],"confidence":item["confidence"],"source_ref":item.get("source_ref"),"importance":importance,"tags":tags,"created_at":created_at,"updated_at":updated_at,"version":version_number,"status":item.get("status","active")})
            c.execute("""INSERT INTO memories(id,project_id,layer,title,content,provenance,confidence,source_ref,importance,tags,created_at,updated_at,version,status,digest,tenant_id)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (local_id,pid,item["layer"],item["title"],content,item["provenance"],item["confidence"],item.get("source_ref"),importance,canonical(tags),created_at,updated_at,version_number,item.get("status","active"),memory_digest,p["tenant"]))
            counts["memories_imported"]+=1

        for version in data.get("memory_versions",[]):
            if not isinstance(version,dict):
                raise HTTPException(400,"Invalid memory version record")
            source_memory_id=version.get("memory_id")
            local_memory_id=id_maps["memories"].get(source_memory_id)
            if not local_memory_id:
                # Allow an idempotent import when the matching memory was already mapped.
                saved=c.execute(
                    "SELECT target_id FROM import_id_map WHERE tenant_id=? AND source_tenant_id=? AND object_type='memories' AND source_id=?",
                    (p["tenant"],source_tenant,source_memory_id)
                ).fetchone()
                local_memory_id=saved["target_id"] if saved else None
            if not local_memory_id:
                counts["skipped"]+=1
                continue
            if c.execute("SELECT 1 FROM memory_versions WHERE memory_id=? AND version=?",(local_memory_id,version.get("version"))).fetchone():
                counts["skipped"]+=1
                continue
            snapshot=json.loads(version["snapshot"]) if isinstance(version.get("snapshot"),str) else dict(version.get("snapshot") or {})
            if not isinstance(snapshot,dict) or not isinstance(snapshot.get("content"),str):
                raise HTTPException(400,"Memory-version snapshot has no valid content")
            snapshot["id"]=local_memory_id
            source_pid=snapshot.get("project_id")
            snapshot["project_id"]=id_maps["projects"].get(source_pid,source_pid)
            snapshot["content"]=_import_memory_content(snapshot["content"])
            snapshot["tenant_id"]=p["tenant"]
            snapshot_text=canonical(snapshot)
            digest_fields=("id","project_id","layer","title","content","provenance","confidence","source_ref","importance","tags","created_at","updated_at","version","status")
            version_digest=digest({k:snapshot.get(k) for k in digest_fields})
            c.execute("INSERT INTO memory_versions(memory_id,version,snapshot,created_at,digest,tenant_id) VALUES(?,?,?,?,?,?)",
                (local_memory_id,version["version"],snapshot_text,version.get("created_at") or now(),version_digest,p["tenant"]))
            counts["memory_versions_imported"]+=1

        for item in data.get("entities",[]):
            if not isinstance(item,dict) or not item.get("id") or not item.get("name") or not item.get("entity_type"):
                raise HTTPException(400,"Invalid entity record")
            local_id,exists=resolve_id("entities",item["id"],"entities")
            id_maps["entities"][item["id"]]=local_id
            if exists:
                counts["skipped"]+=1
                continue
            source_pid=item.get("project_id")
            pid=id_maps["projects"].get(source_pid,source_pid)
            if pid and not c.execute("SELECT 1 FROM projects WHERE id=? AND tenant_id=?",(pid,p["tenant"])).fetchone():
                raise HTTPException(400,"Entity references a project unavailable to this tenant")
            c.execute("INSERT INTO entities(id,project_id,entity_type,name,description,created_at,tenant_id) VALUES(?,?,?,?,?,?,?)",
                (local_id,pid,item["entity_type"],item["name"],item.get("description",""),item.get("created_at") or now(),p["tenant"]))
            counts["entities_imported"]+=1

        for item in data.get("relationships",[]):
            if not isinstance(item,dict) or not item.get("id") or not item.get("source_id") or not item.get("target_id") or not item.get("relation_type"):
                raise HTTPException(400,"Invalid relationship record")
            local_source=id_maps["entities"].get(item["source_id"],item["source_id"])
            local_target=id_maps["entities"].get(item["target_id"],item["target_id"])
            valid_entities={r["id"] for r in c.execute("SELECT id FROM entities WHERE tenant_id=?",(p["tenant"],))}
            if local_source not in valid_entities or local_target not in valid_entities:
                raise HTTPException(400,"Relationship references an entity unavailable to this tenant")
            local_id,exists=resolve_id("relationships",item["id"],"relationships")
            id_maps["relationships"][item["id"]]=local_id
            if exists:
                counts["skipped"]+=1
                continue
            c.execute("INSERT INTO relationships(id,source_id,target_id,relation_type,description,created_at,tenant_id) VALUES(?,?,?,?,?,?,?)",
                (local_id,local_source,local_target,item["relation_type"],item.get("description",""),item.get("created_at") or now(),p["tenant"]))
            counts["relationships_imported"]+=1

        for item in data.get("checkpoints",[]):
            if not isinstance(item,dict) or not item.get("id") or not item.get("title"):
                raise HTTPException(400,"Invalid checkpoint record")
            local_id,exists=resolve_id("checkpoints",item["id"],"checkpoints")
            id_maps["checkpoints"][item["id"]]=local_id
            if exists:
                counts["skipped"]+=1
                continue
            source_pid=item.get("project_id")
            pid=id_maps["projects"].get(source_pid,source_pid)
            if pid and not c.execute("SELECT 1 FROM projects WHERE id=? AND tenant_id=?",(pid,p["tenant"])).fetchone():
                raise HTTPException(400,"Checkpoint references a project unavailable to this tenant")
            try: state=json.loads(item["state_json"]) if isinstance(item["state_json"],str) else item["state_json"]
            except Exception as exc: raise HTTPException(400,"Invalid checkpoint state") from exc
            if digest(state)!=item.get("digest"):
                raise HTTPException(400,"Checkpoint state digest mismatch")
            c.execute("INSERT INTO checkpoints(id,project_id,title,state_json,created_at,digest,tenant_id) VALUES(?,?,?,?,?,?,?)",
                (local_id,pid,item["title"],canonical(state),item.get("created_at") or now(),item["digest"],p["tenant"]))
            counts["checkpoints_imported"]+=1

        for item in data.get("handoffs",[]):
            if not isinstance(item,dict) or not item.get("id") or not item.get("project_id") or not isinstance(item.get("packet"),str):
                raise HTTPException(400,"Invalid handoff record")
            try: packet=json.loads(item["packet"])
            except Exception as exc: raise HTTPException(400,"Invalid handoff packet") from exc
            if not isinstance(packet,dict) or packet.get("id")!=item["id"] or packet.get("project_id")!=item["project_id"] or not verify_handoff(packet):
                raise HTTPException(400,"Handoff integrity verification failed")
            local_id,exists=resolve_id("handoffs",item["id"],"handoffs")
            id_maps["handoffs"][item["id"]]=local_id
            if exists:
                counts["skipped"]+=1
                continue
            source_pid=item["project_id"]
            pid=id_maps["projects"].get(source_pid,source_pid)
            if not c.execute("SELECT 1 FROM projects WHERE id=? AND tenant_id=?",(pid,p["tenant"])).fetchone():
                raise HTTPException(400,"Handoff references a project unavailable to this tenant")
            packet["id"]=local_id
            packet["project_id"]=pid
            for memory in packet.get("memories",[]):
                if isinstance(memory,dict) and memory.get("id"):
                    memory["id"]=id_maps["memories"].get(memory["id"],memory["id"])
                    if memory.get("project_id"):
                        memory["project_id"]=id_maps["projects"].get(memory["project_id"],memory["project_id"])
            packet.pop("sha256",None)
            packet["sha256"]=digest(packet)
            c.execute("INSERT INTO handoffs(id,tenant_id,project_id,packet,created_at) VALUES(?,?,?,?,?)",
                (local_id,p["tenant"],pid,canonical(packet),item.get("created_at") or now()))
            counts["handoffs_imported"]+=1

        for item in data.get("audit",[]):
            if not isinstance(item,dict) or not item.get("action") or not item.get("object_type"):
                raise HTTPException(400,"Invalid audit record")
            object_type=item["object_type"]
            object_id=item.get("object_id")
            mapping_key={"project":"projects","memory":"memories","entity":"entities",
                         "relationship":"relationships","checkpoint":"checkpoints","handoff":"handoffs"}.get(object_type)
            if mapping_key and object_id:
                object_id=id_maps[mapping_key].get(object_id,object_id)
            c.execute("INSERT INTO audit(action,object_type,object_id,details,created_at,tenant_id) VALUES(?,?,?,?,?,?)",
                (item["action"],object_type,object_id,item.get("details") if isinstance(item.get("details"),str) else canonical(item.get("details",{})),item.get("created_at") or now(),p["tenant"]))
            counts["audit_imported"]+=1
        audit(c,"import","archive",None,counts)
        c.execute("UPDATE audit SET tenant_id=? WHERE id=last_insert_rowid()",(p["tenant"],))
    counts["id_map"]=id_maps
    return counts
