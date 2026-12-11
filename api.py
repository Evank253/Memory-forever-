import os,secrets,json
from pathlib import Path
from fastapi import FastAPI,Depends,Header,HTTPException,Query
from fastapi.responses import HTMLResponse
from .db import Database
from .core import *
DB=Database()
TOKEN=os.getenv("FMCS_API_TOKEN","")
if not TOKEN:
 token_path=Path(os.getenv("FMCS_TOKEN_FILE","./data/api_token"))
 if token_path.exists():
  TOKEN=token_path.read_text().strip()
 else:
  token_path.parent.mkdir(parents=True,exist_ok=True)
  TOKEN=secrets.token_urlsafe(32)
  token_path.write_text(TOKEN)
  try: token_path.chmod(0o600)
  except OSError: pass
  print("\\nFMCS-CORE API TOKEN (save securely): "+TOKEN+"\\n")
app=FastAPI(title="FMCS-CORE",version="0.1.0")
def auth(authorization:str|None=Header(default=None)):
 if not authorization or not authorization.startswith("Bearer ") or not secrets.compare_digest(authorization[7:],TOKEN): raise HTTPException(401,"Bearer token required")
@app.get("/api/health")
def health(): return {"status":"ok","product":"FMCS-CORE","version":"0.1.0"}
@app.get("/",response_class=HTMLResponse)
def home(): return (Path(__file__).resolve().parent.parent/"web"/"index.html").read_text()
@app.get("/api/projects",dependencies=[Depends(auth)])
def projects():
 with DB.session() as c:return [rowdict(r) for r in c.execute("SELECT * FROM projects ORDER BY updated_at DESC")]
@app.post("/api/projects",dependencies=[Depends(auth)])
def project_add(d:dict):
 if not d.get("name"):raise HTTPException(400,"name required")
 with DB.session() as c:return create_project(c,d)
@app.get("/api/memories",dependencies=[Depends(auth)])
def memories(project_id:str|None=None,layer:str|None=None,limit:int=Query(200,ge=1,le=1000)):
 q="SELECT * FROM memories WHERE status='active'"; a=[]
 if project_id:q+=" AND project_id=?";a.append(project_id)
 if layer:
  if layer not in LAYERS:raise HTTPException(400,"invalid layer")
  q+=" AND layer=?";a.append(layer)
 q+=" ORDER BY updated_at DESC LIMIT ?";a.append(limit)
 with DB.session() as c:return [serialize(r) for r in c.execute(q,a)]
@app.post("/api/memories",dependencies=[Depends(auth)])
def memory_add(d:dict):
 if not d.get("title") or not d.get("content"):raise HTTPException(400,"title and content required")
 try:
  with DB.session() as c:return create_memory(c,d)
 except ValueError as e:raise HTTPException(400,str(e))
@app.get("/api/memories/{i}",dependencies=[Depends(auth)])
def memory_get(i:str):
 with DB.session() as c:
  r=c.execute("SELECT * FROM memories WHERE id=?",(i,)).fetchone()
  if not r:raise HTTPException(404,"not found")
  return serialize(r)
@app.patch("/api/memories/{i}",dependencies=[Depends(auth)])
def memory_patch(i:str,d:dict):
 try:
  with DB.session() as c:
   r=update_memory(c,i,d)
   if not r:raise HTTPException(404,"not found")
   return r
 except ValueError as e:raise HTTPException(400,str(e))
@app.delete("/api/memories/{i}",dependencies=[Depends(auth)])
def memory_archive(i:str):
 with DB.session() as c:
  if not c.execute("SELECT 1 FROM memories WHERE id=?",(i,)).fetchone():raise HTTPException(404,"not found")
  c.execute("UPDATE memories SET status='archived',updated_at=? WHERE id=?",(now(),i));audit(c,"archive","memory",i);return {"archived":True}
@app.get("/api/memories/{i}/versions",dependencies=[Depends(auth)])
def memory_versions(i:str):
 with DB.session() as c:return [rowdict(r) for r in c.execute("SELECT * FROM memory_versions WHERE memory_id=? ORDER BY version",(i,))]
@app.post("/api/entities",dependencies=[Depends(auth)])
def entity_add(d:dict):
 if not d.get("name") or not d.get("entity_type"):raise HTTPException(400,"name and entity_type required")
 i=uid();t=now()
 with DB.session() as c:
  c.execute("INSERT INTO entities VALUES(?,?,?,?,?,?)",(i,d.get("project_id"),d["entity_type"],d["name"],d.get("description",""),t));audit(c,"create","entity",i)
  return rowdict(c.execute("SELECT * FROM entities WHERE id=?",(i,)).fetchone())
@app.get("/api/entities",dependencies=[Depends(auth)])
def entities():
 with DB.session() as c:return [rowdict(r) for r in c.execute("SELECT * FROM entities ORDER BY name")]
@app.post("/api/relationships",dependencies=[Depends(auth)])
def relationship_add(d:dict):
 if not all(d.get(k) for k in ("source_id","target_id","relation_type")):raise HTTPException(400,"source_id, target_id, relation_type required")
 i=uid();t=now()
 with DB.session() as c:
  c.execute("INSERT INTO relationships VALUES(?,?,?,?,?,?)",(i,d["source_id"],d["target_id"],d["relation_type"],d.get("description",""),t));audit(c,"create","relationship",i);return {"id":i}
@app.get("/api/relationships",dependencies=[Depends(auth)])
def relationships():
 with DB.session() as c:return [rowdict(r) for r in c.execute("SELECT * FROM relationships")]
@app.post("/api/checkpoints",dependencies=[Depends(auth)])
def checkpoint_add(d:dict):
 if not d.get("title"):raise HTTPException(400,"title required")
 state=d.get("state",{});i=uid();t=now();dg=digest(state)
 with DB.session() as c:
  pid=d.get("project_id")
  if pid and not c.execute("SELECT 1 FROM projects WHERE id=?",(pid,)).fetchone():raise HTTPException(400,"unknown project")
  c.execute("INSERT INTO checkpoints VALUES(?,?,?,?,?,?)",(i,pid,d["title"],canonical(state),t,dg));audit(c,"checkpoint","project",pid,{"id":i})
  return {"id":i,"project_id":pid,"title":d["title"],"state":state,"created_at":t,"digest":dg}
@app.get("/api/checkpoints",dependencies=[Depends(auth)])
def checkpoints(project_id:str|None=None):
 with DB.session() as c:
  q="SELECT * FROM checkpoints";a=[]
  if project_id:q+=" WHERE project_id=?";a=[project_id]
  q+=" ORDER BY created_at DESC"
  return [{"id":r["id"],"project_id":r["project_id"],"title":r["title"],"state":json.loads(r["state_json"]),"created_at":r["created_at"],"digest":r["digest"]} for r in c.execute(q,a)]
@app.post("/api/checkpoints/{i}/restore",dependencies=[Depends(auth)])
def checkpoint_restore(i:str):
 with DB.session() as c:
  r=c.execute("SELECT * FROM checkpoints WHERE id=?",(i,)).fetchone()
  if not r:raise HTTPException(404,"not found")
  s=json.loads(r["state_json"])
  if digest(s)!=r["digest"]:raise HTTPException(409,"integrity failure")
  audit(c,"restore","checkpoint",i);return {"restored":True,"state":s,"digest":r["digest"]}
@app.get("/api/search",dependencies=[Depends(auth)])
def search(q:str=Query(...,min_length=1)):
 term="%"+q+"%"
 with DB.session() as c:return [serialize(r) for r in c.execute("SELECT * FROM memories WHERE status='active' AND (title LIKE ? OR content LIKE ? OR tags LIKE ?) ORDER BY importance DESC LIMIT 100",(term,term,term))]
@app.get("/api/export",dependencies=[Depends(auth)])
def export_data():
 with DB.session() as c:
  data={t:[rowdict(r) for r in c.execute("SELECT * FROM "+t)] for t in ["projects","memories","memory_versions","entities","relationships","checkpoints","audit"]}
  p={"format":"fmcs-core-export","schema_version":1,"exported_at":now(),"data":data};return {"payload":p,"sha256":digest(p)}
@app.post("/api/import",dependencies=[Depends(auth)])
def import_data(b:dict):
 p=b.get("payload")
 if not isinstance(p,dict) or p.get("format")!="fmcs-core-export" or p.get("schema_version")!=1:raise HTTPException(400,"unsupported export")
 if b.get("sha256") and digest(p)!=b["sha256"]:raise HTTPException(400,"digest mismatch")
 counts={"projects":0,"memories":0,"skipped":0}; data=p.get("data",{})
 with DB.session() as c:
  for x in data.get("projects",[]):
   if c.execute("SELECT 1 FROM projects WHERE id=?",(x["id"],)).fetchone():counts["skipped"]+=1;continue
   c.execute("INSERT INTO projects VALUES(?,?,?,?,?,?)",(x["id"],x["name"],x.get("description",""),x.get("status","active"),x["created_at"],x["updated_at"]));counts["projects"]+=1
  for x in data.get("memories",[]):
   if c.execute("SELECT 1 FROM memories WHERE id=?",(x["id"],)).fetchone():counts["skipped"]+=1;continue
   if x["layer"] not in LAYERS or x["provenance"] not in PROVENANCE or x["confidence"] not in CONFIDENCE:raise HTTPException(400,"invalid memory metadata")
   pid=x.get("project_id")
   if pid and not c.execute("SELECT 1 FROM projects WHERE id=?",(pid,)).fetchone():counts["skipped"]+=1;continue
   c.execute("INSERT INTO memories VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(x["id"],pid,x["layer"],x["title"],x["content"],x["provenance"],x["confidence"],x.get("source_ref"),x.get("importance",3),canonical(x.get("tags",[])),x["created_at"],x["updated_at"],x.get("version",1),x.get("status","active"),x["digest"]));counts["memories"]+=1
  audit(c,"import","archive",None,counts)
 return counts
@app.get("/api/audit",dependencies=[Depends(auth)])
def audit_list(limit:int=Query(100,ge=1,le=1000)):
 with DB.session() as c:return [rowdict(r) for r in c.execute("SELECT * FROM audit ORDER BY id DESC LIMIT ?",(limit,))]
