import argparse,os,secrets
from pathlib import Path
from .db import Database
def main():
 p=argparse.ArgumentParser(prog="fmcs");s=p.add_subparsers(dest="cmd",required=True);s.add_parser("init");s.add_parser("serve");a=p.parse_args()
 if a.cmd=="init":
  Database()
  t=os.getenv("FMCS_API_TOKEN","")
  if not t:
   path=Path(os.getenv("FMCS_TOKEN_FILE","./data/api_token"));path.parent.mkdir(parents=True,exist_ok=True)
   if path.exists():t=path.read_text().strip()
   else:
    t=secrets.token_urlsafe(32);path.write_text(t)
    try:path.chmod(0o600)
    except OSError:pass
  print("FMCS-CORE initialized. API token (store securely):")
  print(t)
 else:
  import uvicorn;uvicorn.run("fmcs.api:app",host=os.getenv("FMCS_HOST","127.0.0.1"),port=int(os.getenv("FMCS_PORT","8000")))
if __name__=="__main__":main()
