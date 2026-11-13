"""Verified local snapshots followed by a TLS-only copy into an empty Azure catalog."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import ssl
import subprocess
from datetime import datetime, timezone

import certifi
from sqlalchemy import create_engine, select, text, func
from sqlalchemy.engine import URL
from backend.app.core.database import engine as source_engine, Base
from backend.app.core.tenancy import tenant_engine
from backend.app.platform import Catalog, Company
from backend.app.core.mysql_tenants import provision
from backend.scripts.migrate_mysql import copy_tables

HOST='inventario-saas-upn.mysql.database.azure.com'
DATABASE='inventario_catalog'
PREFIX='invtenant_'

def digest_rows(rows):
    return hashlib.sha256(json.dumps(sorted(json.dumps(dict(r),sort_keys=True,default=str) for r in rows)).encode()).hexdigest()

def inventory(engine, metadata):
    with engine.connect() as conn:
        return {t.name:{'count':len(rows),'sha256':digest_rows(rows)} for t in metadata.sorted_tables for rows in [list(conn.execute(select(t)).mappings())]}

def main():
    root=Path(__file__).resolve().parents[2]
    backup=root.parent/'backups'/('azure_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir(parents=True,mode=0o700)
    os.chmod(backup,0o700)
    report={'backup':str(backup),'created_databases':[],'status':'preparing'}
    with source_engine.connect() as conn:
        companies=list(conn.execute(select(Company.__table__)).mappings())
    sources={'catalog':(source_engine,Base.metadata)}
    report['source_inventory']={'catalog':{**inventory(source_engine,Base.metadata),**inventory(source_engine,Catalog.metadata)}}
    snapshot=create_engine('sqlite:///'+str(backup/'catalog.db'))
    copy_tables(source_engine,snapshot,Base.metadata)
    replacements={}
    for c in companies:
        src=tenant_engine(c['id']); path=backup/('tenant_'+c['id']+'.db')
        dest=create_engine('sqlite:///'+str(path))
        copy_tables(src,dest,Base.metadata)
        assert inventory(src,Base.metadata)==inventory(dest,Base.metadata)
        replacements[c['id']]='sqlite:///'+str(path)
        report['source_inventory'][c['id']]=inventory(src,Base.metadata)
    def rewrite_backup(name,rows):
        if name=='saas_companies':
            for r in rows:r['database_url']=replacements[r['id']]
        return rows
    copy_tables(source_engine,snapshot,Catalog.metadata,rewrite_backup)
    assert inventory(source_engine,Base.metadata)==inventory(snapshot,Base.metadata)
    original_hashes={}
    original_dir=backup/'original_sqlite';original_dir.mkdir()
    for p in (root/'backend').rglob('*.db'):
        original_hashes[str(p)]=hashlib.sha256(p.read_bytes()).hexdigest()
        out=original_dir/p.relative_to(root/'backend');out.parent.mkdir(parents=True,exist_ok=True)
        with sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True) as src, sqlite3.connect(out) as dst:src.backup(dst)
    uploads=root/'backend'/'uploads'
    if uploads.exists():shutil.copytree(uploads,backup/'uploads')
    for p in backup.rglob('*.db'):
        with sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True) as db:
            assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
    report['backup_files']={str(p.relative_to(backup)):hashlib.sha256(p.read_bytes()).hexdigest() for p in backup.rglob('*') if p.is_file()}
    for rel,sha in report['backup_files'].items():assert hashlib.sha256((backup/rel).read_bytes()).hexdigest()==sha
    if uploads.exists():
        for p in uploads.rglob('*'):
            if p.is_file():assert p.read_bytes()==(backup/'uploads'/p.relative_to(uploads)).read_bytes()
    report['backup_verified']=True
    print('Respaldo verificado:',backup,flush=True)
    prompt='text returned of (display dialog "Contraseña de inventarioadmin para verificar y migrar el catálogo a Azure con TLS. Solo se usará en memoria." with title "Migración segura a Azure" default answer "" with hidden answer buttons {"Cancelar", "Continuar"} default button "Continuar" cancel button "Cancelar")'
    answer=subprocess.run(['osascript','-e',prompt],capture_output=True,text=True)
    if answer.returncode:raise RuntimeError('Contraseña no proporcionada; Azure no fue modificado')
    password=answer.stdout.removesuffix('\n');del answer
    ctx=ssl.create_default_context(cafile=certifi.where());ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    assert ctx.check_hostname and ctx.verify_mode==ssl.CERT_REQUIRED
    url=URL.create('mysql+pymysql',username='inventarioadmin',password=password,host=HOST,port=3306,query={'charset':'utf8mb4'})
    args={'ssl':ctx,'connect_timeout':15,'read_timeout':30,'write_timeout':30}
    server=create_engine(url,connect_args=args,isolation_level='AUTOCOMMIT')
    try:
        with server.connect() as conn:
            report['tls']=conn.connection.driver_connection._sock.version()
            names=[DATABASE]+[PREFIX+hashlib.sha256(c['id'].encode()).hexdigest()[:32] for c in companies]
            for name in names:
                exists=conn.scalar(text('SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME=:n'),{'n':name})
                if exists:
                    tables=conn.scalar(text('SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=:n'),{'n':name})
                    if tables:raise RuntimeError('Destino no vacío: '+name+'; no se modifica')
                    if name!=DATABASE:raise RuntimeError('Base de empresa ya existente: '+name)
            grants=[r[0].upper() for r in conn.execute(text('SHOW GRANTS'))]
            global_grants=[g for g in grants if ' ON *.* TO ' in g]
            required={'CREATE','SELECT','INSERT','REFERENCES','INDEX'}
            combined=' '.join(global_grants)
            if 'ALL PRIVILEGES' not in combined and not all(p in combined for p in required):
                raise RuntimeError('No se verificaron privilegios globales suficientes para crear y copiar bases: CREATE, SELECT, INSERT, REFERENCES, INDEX')
            report['permissions_verified']=True;report['empty_destination_verified']=True
            # Revalidate local sources immediately before any Azure write.
            assert report['source_inventory']['catalog']=={**inventory(source_engine,Base.metadata),**inventory(source_engine,Catalog.metadata)}
            for c in companies:assert report['source_inventory'][c['id']]==inventory(tenant_engine(c['id']),Base.metadata)
            if not conn.scalar(text('SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME=:n'),{'n':DATABASE}):
                conn.execute(text(f'CREATE DATABASE `{DATABASE}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci'))
                report['created_databases'].append(DATABASE)
        target=create_engine(url.set(database=DATABASE),connect_args=args)
        azure_replacements={}
        for c in companies:
            stored,dest=provision(c['id'],base_url=url,connect_args=args,prefix=PREFIX)
            report['created_databases'].append(dest.url.database)
            src=create_engine(replacements[c['id']]);copy_tables(src,dest,Base.metadata)
            assert inventory(src,Base.metadata)==inventory(dest,Base.metadata)
            azure_replacements[c['id']]=stored
        copy_tables(snapshot,target,Base.metadata)
        def rewrite(name,rows):
            if name=='saas_companies':
                for r in rows:r['database_url']=azure_replacements[r['id']]
            return rows
        copy_tables(snapshot,target,Catalog.metadata,rewrite)
        report['target_inventory']={**inventory(target,Base.metadata),**inventory(target,Catalog.metadata)}
        expected={**inventory(snapshot,Base.metadata),**inventory(snapshot,Catalog.metadata)}
        for t,stats in expected.items():
            assert stats['count']==report['target_inventory'][t]['count']
            if t!='saas_companies':assert stats==report['target_inventory'][t]
        assert original_hashes=={p:hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in original_hashes}
        assert report['source_inventory']['catalog']=={**inventory(source_engine,Base.metadata),**inventory(source_engine,Catalog.metadata)}
        for c in companies:assert report['source_inventory'][c['id']]==inventory(tenant_engine(c['id']),Base.metadata)
        report['status']='success'
        print('Migración validada. Bases creadas:',report['created_databases'])
        print('Conteos:',{k:v['count'] for k,v in report['target_inventory'].items()})
    except Exception as exc:
        report['status']='failed';report['error']=str(exc).replace(password,'[OCULTO]')
        print('ERROR:',report['error'])
        raise RuntimeError(report['error']) from None
    finally:
        password=None
        (backup/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
        os.chmod(backup/'report.json',0o600)
        server.dispose()

if __name__=='__main__':main()
