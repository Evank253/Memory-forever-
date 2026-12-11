import hashlib,json,uuid
from datetime import datetime,timezone
LAYERS={"working","episodic","semantic","procedural","strategic"}
PROVENANCE={"USER_PROVIDED","SOURCE_DISCOVERED","INDEPENDENTLY_VERIFIED","AI_PROPOSED","IMPORTED","SYSTEM_GENERATED","UNKNOWN_ORIGIN"}
CONFIDENCE={"VERIFIED","SUPPORTED","UNCONFIRMED","ASSUMPTION","DISPUTED","SUPERSEDED","NOT_MEASURED"}
def now(): return datetime.now(timezone.utc).isoformat()
def uid(): return str(uuid.uuid4())
def canonical(x): return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False)
def digest(x): return hashlib.sha256(x if isinstance(x,bytes) else canonical(x).encode()).hexdigest()
def rowdict(r): return dict(r) if r else None
def audit(c,a,t,i=None,d=None): c.execute("INSERT INTO audit(action,object_type,object_id,details,created_at) VALUES(?,?,?,?,?)",(a,t,i,canonical(d or {}),now()))
def serialize(r):
 d=rowdict(r)
 if d: d["tags"]=json.loads(d["tags"])
 return d
def create_project(c,d):
 t=now(); i=uid()
 c.execute("INSERT INTO projects VALUES(?,?,?,?,?,?)",(i,d["name"],d.get("description",""),d.get("status","active"),t,t))
 audit(c,"create","project",i)
 return rowdict(c.execute("SELECT * FROM projects WHERE id=?",(i,)).fetchone())
def create_memory(c,d):
 layer=d.get("layer","episodic"); prov=d.get("provenance","USER_PROVIDED"); conf=d.get("confidence","NOT_MEASURED")
 if layer not in LAYERS or prov not in PROVENANCE or conf not in CONFIDENCE: raise ValueError("Invalid layer, provenance, or confidence")
 pid=d.get("project_id")
 if pid and not c.execute("SELECT 1 FROM projects WHERE id=?",(pid,)).fetchone(): raise ValueError("Unknown project_id")
 tags=d.get("tags",[])
 if not isinstance(tags,list): raise ValueError("tags must be a list")
 t=now(); i=uid(); payload={"id":i,"project_id":pid,"layer":layer,"title":d["title"],"content":d["content"],"provenance":prov,"confidence":conf,"source_ref":d.get("source_ref"),"importance":max(1,min(5,int(d.get("importance",3)))),"tags":tags,"created_at":t,"updated_at":t,"version":1,"status":"active"}
 dg=digest(payload)
 c.execute("INSERT INTO memories(id,project_id,layer,title,content,provenance,confidence,source_ref,importance,tags,created_at,updated_at,version,status,digest) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(i,pid,layer,payload["title"],payload["content"],prov,conf,payload["source_ref"],payload["importance"],canonical(tags),t,t,1,"active",dg))
 r=c.execute("SELECT * FROM memories WHERE id=?",(i,)).fetchone()
 c.execute("INSERT INTO memory_versions(memory_id,version,snapshot,created_at,digest) VALUES(?,?,?,?,?)",(i,1,canonical(serialize(r)),t,dg))
 audit(c,"create","memory",i,{"layer":layer,"project_id":pid})
 return serialize(r)
def update_memory(c,i,patch):
 r=c.execute("SELECT * FROM memories WHERE id=?",(i,)).fetchone()
 if not r:return None
 d=serialize(r); allowed={"title","content","layer","provenance","confidence","source_ref","importance","tags","status","project_id"}
 d.update({k:v for k,v in patch.items() if k in allowed})
 if d["layer"] not in LAYERS or d["provenance"] not in PROVENANCE or d["confidence"] not in CONFIDENCE: raise ValueError("Invalid metadata")
 if not isinstance(d["tags"],list):raise ValueError("tags must be a list")
 t=now(); v=r["version"]+1
 p={k:d[k] for k in ["id","project_id","layer","title","content","provenance","confidence","source_ref","importance","tags","created_at","status"]}
 p.update(updated_at=t,version=v); dg=digest(p)
 c.execute("UPDATE memories SET project_id=?,layer=?,title=?,content=?,provenance=?,confidence=?,source_ref=?,importance=?,tags=?,updated_at=?,version=?,status=?,digest=? WHERE id=?",(d["project_id"],d["layer"],d["title"],d["content"],d["provenance"],d["confidence"],d["source_ref"],d["importance"],canonical(d["tags"]),t,v,d["status"],dg,i))
 nr=c.execute("SELECT * FROM memories WHERE id=?",(i,)).fetchone()
 c.execute("INSERT INTO memory_versions(memory_id,version,snapshot,created_at,digest) VALUES(?,?,?,?,?)",(i,v,canonical(serialize(nr)),t,dg))
 audit(c,"update","memory",i,{"version":v})
 return serialize(nr)
