import argparse, os, secrets
from pathlib import Path
from .db import Database
from .security import generate_master_key

def main():
    p=argparse.ArgumentParser(prog="fmcs")
    s=p.add_subparsers(dest="cmd",required=True)
    s.add_parser("init"); s.add_parser("serve")
    k=s.add_parser("generate-master-key")
    b=s.add_parser("backup")
    b.add_argument("--destination",default=os.getenv("FMCS_BACKUP_DIR","./backups"))
    a=p.parse_args()
    if a.cmd=="init":
        Database()
        env=Path(".env")
        if not env.exists(): env.write_text("FMCS_SESSION_SECRET="+secrets.token_urlsafe(48)+"\\nFMCS_MASTER_KEY="+generate_master_key()+"\\nFMCS_ALLOW_LOCAL_DEV_TOKEN=false\\n")
        print("Database initialized. A local .env was created if one did not exist. Protect it; do not commit it.")
    elif a.cmd=="generate-master-key": print(generate_master_key())
    elif a.cmd=="backup":
        from .backup import backup_database
        print(backup_database(os.getenv("FMCS_DB_PATH","./data/fmcs.sqlite3"),a.destination))
    else:
        import uvicorn
        uvicorn.run("fmcs.api:app",host=os.getenv("FMCS_HOST","127.0.0.1"),port=int(os.getenv("FMCS_PORT","8000")))
if __name__=="__main__": main()
