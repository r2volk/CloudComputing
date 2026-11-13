"""Copy SQLite to an EMPTY configured MySQL catalog. Never writes to SQLite."""

import argparse
from pathlib import Path
from sqlalchemy import create_engine, select, func
from sqlalchemy.engine import make_url
from backend.app.core.database import Base, engine
from backend.app import models
from backend.app.platform import Catalog, Company
from backend.app.core.mysql_tenants import provision


def copy_tables(source, dest, metadata, rewrite=None):
    metadata.create_all(dest)
    with dest.begin() as out, source.connect() as src:
        for table in metadata.sorted_tables:
            if out.scalar(select(func.count()).select_from(table)):
                raise RuntimeError("El destino debe estar vacío: " + table.name)
        for table in metadata.sorted_tables:
            rows = [dict(r) for r in src.execute(select(table)).mappings()]
            if rewrite:
                rows = rewrite(table.name, rows)
            if rows:
                out.execute(table.insert(), rows)
            if out.scalar(select(func.count()).select_from(table)) != len(rows):
                raise RuntimeError("Verificación fallida: " + table.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    args = parser.parse_args()
    if engine.dialect.name != "mysql":
        raise RuntimeError("Configure destino MySQL")
    if not args.source.is_file():
        raise RuntimeError("No existe la base origen")
    source = create_engine("sqlite:///" + str(args.source.resolve()))
    # Refuse populated targets before copying any tenant databases.
    for meta in (Base.metadata, Catalog.metadata):
        meta.create_all(engine)
        with engine.connect() as conn:
            if any(
                conn.scalar(select(func.count()).select_from(t))
                for t in meta.sorted_tables
            ):
                raise RuntimeError("Destino no vacío; no se modifica")
    with source.connect() as conn:
        companies = list(conn.execute(select(Company.__table__)).mappings())
    replacements = {}
    for c in companies:
        url = make_url(c["database_url"])
        if url.get_backend_name() != "sqlite":
            raise RuntimeError("Origen tenant debe ser SQLite")
        if not Path(url.database).is_file():
            raise RuntimeError("Base tenant ausente")
        stored, target = provision(c["id"])
        copy_tables(create_engine(url), target, Base.metadata)
        replacements[c["id"]] = stored
    copy_tables(source, engine, Base.metadata)

    def rewrite(name, rows):
        if name == "saas_companies":
            for r in rows:
                r["database_url"] = replacements[r["id"]]
        return rows

    copy_tables(source, engine, Catalog.metadata, rewrite)
    print("Copia completada y conteos verificados; SQLite no fue modificado.")


if __name__ == "__main__":
    main()
