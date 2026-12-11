from fastapi.testclient import TestClient
from fmcs.api import app,TOKEN
c=TestClient(app); H={"Authorization":"Bearer "+TOKEN}
def test_health(): assert c.get("/api/health").status_code==200
def test_auth(): assert c.get("/api/projects").status_code==401
def test_project_memory_version_checkpoint_export():
 p=c.post("/api/projects",headers=H,json={"name":"sample"}).json()
 m=c.post("/api/memories",headers=H,json={"project_id":p["id"],"title":"Decision","content":"Keep source references","layer":"semantic","confidence":"SUPPORTED"}).json()
 assert m["version"]==1
 u=c.patch("/api/memories/"+m["id"],headers=H,json={"content":"Keep all source references"}).json();assert u["version"]==2
 assert len(c.get("/api/memories/"+m["id"]+"/versions",headers=H).json())==2
 cp=c.post("/api/checkpoints",headers=H,json={"project_id":p["id"],"title":"checkpoint","state":{"next":"test"}}).json()
 assert c.post("/api/checkpoints/"+cp["id"]+"/restore",headers=H).json()["state"]["next"]=="test"
 assert c.get("/api/export",headers=H).json()["payload"]["format"]=="fmcs-core-export"
def test_bad_layer(): assert c.post("/api/memories",headers=H,json={"title":"a","content":"b","layer":"bogus"}).status_code==400
