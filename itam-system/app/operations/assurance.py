"""Integrity checks for new audit rows. Legacy rows remain explicitly unsealed."""
from datetime import datetime
import hmac
import json
import os
import click
from flask import current_app
from app.extensions import db
from app.models import AuditLog
from .models import Seal


def signature(row):
    key=os.environ.get("AUDIT_SIGNING_KEY") or current_app.secret_key
    values=[row.id,row.user_id,row.action,row.entity_type,row.entity_id,row.old_value,row.new_value,
            row.ip_address,row.created_at.isoformat()]
    return hmac.digest(key.encode(),json.dumps(values,ensure_ascii=True).encode(),"sha256").hex()


def seal(row):
    row.created_at=datetime.utcnow()
    db.session.flush()
    db.session.add(Seal(audit_id=row.id,signature=signature(row)))


def configure(app):
    @app.cli.command("verify-audit")
    def verify():
        checked=legacy=0
        for row,mark in db.session.query(AuditLog,Seal).outerjoin(Seal,Seal.audit_id==AuditLog.id).yield_per(500):
            if not mark:
                legacy+=1
            elif not hmac.compare_digest(mark.signature,signature(row)):
                raise click.ClickException(f"Integrity mismatch at audit record {row.id}")
            else:
                checked+=1
        click.echo(f"Verified {checked} records. Unsealed records: {legacy}.")
