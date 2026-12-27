"""Opt-in lightweight backup scheduler; run as a separate process."""
import time, logging
from .backup import backup_database

def run_backup_loop(db_path: str, backup_dir: str, interval_seconds: int = 3600):
    logging.basicConfig(level=logging.INFO)
    if interval_seconds < 60: raise ValueError("Backup interval must be at least 60 seconds")
    while True:
        try: logging.info("Backup created: %s", backup_database(db_path, backup_dir))
        except Exception: logging.exception("Scheduled backup failed")
        time.sleep(interval_seconds)
