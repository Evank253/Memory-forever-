import os, sqlite3
from pathlib import Path
from contextlib import contextmanager
SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,name TEXT NOT NULL,description TEXT DEFAULT '',status TEXT DEFAULT 'active',created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS memories(id TEXT PRIMARY KEY,project_id TEXT,layer TEXT NOT NULL,title TEXT NOT NULL,content TEXT NOT NULL,provenance TEXT NOT NULL,confidence TEXT NOT NULL,source_ref TEXT,importance INTEGER DEFAULT 3,tags TEXT DEFAULT '[]',created_at TEXT NOT NULL,updated_at TEXT NOT NULL,version INTEGER DEFAULT 1,status TEXT DEFAULT 'active',digest TEXT NOT NULL,FOREIGN KEY(project_id) REFERENCES projects(id));
CREATE INDEX IF NOT EXISTS idx_mem_project ON memories(project_id);
CREATE INDEX IF NOT EXISTS idx_mem_layer ON memories(layer);
CREATE TABLE IF NOT EXISTS memory_versions(id INTEGER PRIMARY KEY AUTOINCREMENT,memory_id TEXT NOT NULL,version INTEGER NOT NULL,snapshot TEXT NOT NULL,created_at TEXT NOT NULL,digest TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS entities(id TEXT PRIMARY KEY,project_id TEXT,entity_type TEXT NOT NULL,name TEXT NOT NULL,description TEXT DEFAULT '',created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS relationships(id TEXT PRIMARY KEY,source_id TEXT NOT NULL,target_id TEXT NOT NULL,relation_type TEXT NOT NULL,description TEXT DEFAULT '',created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS checkpoints(id TEXT PRIMARY KEY,project_id TEXT,title TEXT NOT NULL,state_json TEXT NOT NULL,created_at TEXT NOT NULL,digest TEXT NOT NULL,FOREIGN KEY(project_id) REFERENCES projects(id));
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,action TEXT NOT NULL,object_type TEXT NOT NULL,object_id TEXT,details TEXT DEFAULT '{}',created_at TEXT NOT NULL);
"""
class Database:
 def __init__(self,path=None):
  self.path=path or os.getenv("FMCS_DB_PATH","./data/fmcs.sqlite3")
  if self.path != ":memory:": Path(self.path).parent.mkdir(parents=True,exist_ok=True)
  self.initialize()
 def connect(self):
  c=sqlite3.connect(self.path,check_same_thread=False); c.row_factory=sqlite3.Row; c.execute("PRAGMA foreign_keys=ON"); return c
 def initialize(self):
  with self.connect() as c: c.executescript(SCHEMA)
 @contextmanager
 def session(self):
  c=self.connect()
  try: yield c; c.commit()
  except Exception: c.rollback(); raise
  finally: c.close()
