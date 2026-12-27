import os
from .scheduler import run_backup_loop
if __name__ == "__main__":
    run_backup_loop(os.getenv("FMCS_DB_PATH","./data/fmcs.sqlite3"),
                    os.getenv("FMCS_BACKUP_DIR","./backups"),
                    int(os.getenv("FMCS_BACKUP_INTERVAL_SECONDS","3600")))
