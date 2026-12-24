"""Local PostgreSQL backup and recovery to a NEW database only."""
from argparse import ArgumentParser
from datetime import datetime, timezone
from pathlib import Path
import os
import secrets
import subprocess
from urllib.parse import urlsplit, unquote

from cryptography.fernet import Fernet
from dotenv import dotenv_values
import psycopg2
from psycopg2 import sql

root=Path(__file__).resolve().parents[1]
cfg=dotenv_values(root/"instance"/"migration.env")
key=dotenv_values(root/"instance"/"backup.env").get("BACKUP_KEY")
if not key:
    raise SystemExit("Set BACKUP_KEY in instance/backup.env and escrow a separate copy.")
cipher=Fernet(key)
uri=cfg["DATABASE_URL"]
parsed=urlsplit(uri)
if parsed.hostname not in {"localhost","127.0.0.1"}:
    raise SystemExit("This tool is restricted to local preview databases.")
env={**os.environ,"PGHOST":parsed.hostname,"PGPORT":str(parsed.port or 5432),
     "PGUSER":unquote(parsed.username),"PGPASSWORD":unquote(parsed.password)}
bin_dir=Path(os.getenv("PG_BIN",r"C:\Program Files\PostgreSQL\18\bin"))
parser=ArgumentParser()
parser.add_argument("--restore",type=Path)
args=parser.parse_args()
if not args.restore:
    raw=subprocess.check_output([str(bin_dir/"pg_dump"),"--no-owner","--no-acl","-Fc",parsed.path[1:]],env=env)
    directory=root/"instance"/"backups"
    directory.mkdir(exist_ok=True)
    target=directory/(datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")+".enc")
    with target.open("xb") as output:
        output.write(cipher.encrypt(raw))
    print(target.name)
else:
    data=cipher.decrypt(args.restore.read_bytes())
    name="assetops_recovery_"+secrets.token_hex(6)
    admin=psycopg2.connect(uri)
    admin.autocommit=True
    admin.cursor().execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    admin.close()
    subprocess.run([str(bin_dir/"pg_restore"),"--exit-on-error","--no-owner","--no-acl","-d",name],input=data,env=env,check=True)
    print(name)
