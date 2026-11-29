"""Administrative CLI for consistent backups, SHA-256 verification, retention, and restore."""

from __future__ import annotations

import argparse
import json
import sys

from backend.app.core.backups import (
    apply_retention_policy,
    create_backup,
    list_backups,
    record_recovery_drill,
    restore_backup,
    verify_backup,
)
from backend.app.platform import migrate_catalog


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m backend.scripts.backup_cli",
        description="Gestión de respaldos coherentes, verificación SHA-256, retención y restauración.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Genera un respaldo coherente (catálogo, empresas y fotos).")
    p_run.add_argument("--trigger", choices=["manual", "scheduled"], default="manual")
    p_run.add_argument("--actor", default="cli")
    p_run.add_argument("--backup-dir", default=None)
    p_run.add_argument("--no-verify", action="store_true")
    p_run.add_argument("--apply-retention", action="store_true")

    p_ver = sub.add_parser("verify", help="Verifica integridad SHA-256 y legibilidad de un respaldo.")
    p_ver.add_argument("--backup-id", default=None)
    p_ver.add_argument("--latest", action="store_true")
    p_ver.add_argument("--backup-dir", default=None)

    p_list = sub.add_parser("list", help="Lista respaldos locales disponibles.")
    p_list.add_argument("--backup-dir", default=None)

    p_prune = sub.add_parser("prune", help="Aplica política de retención configurable.")
    p_prune.add_argument("--keep-count", type=int, default=None)
    p_prune.add_argument("--keep-days", type=int, default=None)
    p_prune.add_argument("--backup-dir", default=None)

    p_rest = sub.add_parser("restore", help="Restaura un respaldo verificado hacia un destino.")
    p_rest.add_argument("backup_id", help="Identificador del respaldo (bkp-...).")
    p_rest.add_argument("--target-url", required=True, help="URL SQLAlchemy de destino.")
    p_rest.add_argument("--target-catalog", default=None, help="Esquema catálogo destino en MySQL.")
    p_rest.add_argument("--target-prefix", default="invrestore_", help="Prefijo de esquemas empresa.")
    p_rest.add_argument("--target-uploads", required=True, help="Directorio destino de fotografías.")
    p_rest.add_argument("--target-tenant-dir", default=None, help="Directorio destino SQLite de tenants.")
    p_rest.add_argument("--backup-dir", default=None)
    p_rest.add_argument("--confirm-destructive-in-place", action="store_true")

    p_drill = sub.add_parser("record-drill", help="Registra una prueba de recuperación DRP en el catálogo.")
    p_drill.add_argument("--json-file", required=True, help="Ruta a JSON con resultados reales de la prueba.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "run":
        migrate_catalog()
        result = create_backup(
            trigger_type=args.trigger,
            actor=args.actor,
            verify=not args.no_verify,
            apply_retention=args.apply_retention,
            backup_dir=args.backup_dir,
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0 if result.get("status") == "completed" and (args.no_verify or result.get("verified")) else 1

    if args.command == "verify":
        target_id = args.backup_id
        if args.latest or not target_id:
            items = list_backups(backup_dir=args.backup_dir)
            if not items:
                print(json.dumps({"error": "No existen respaldos locales disponibles."}, ensure_ascii=False))
                return 1
            target_id = items[0]["backup_id"]
        result = verify_backup(target_id, backup_dir=args.backup_dir)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0 if result["verified"] else 1

    if args.command == "list":
        print(json.dumps(list_backups(backup_dir=args.backup_dir), indent=2, ensure_ascii=False))
        return 0

    if args.command == "prune":
        result = apply_retention_policy(
            keep_count=args.keep_count,
            keep_days=args.keep_days,
            backup_dir=args.backup_dir,
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    if args.command == "restore":
        result = restore_backup(
            args.backup_id,
            target_database_url=args.target_url,
            target_catalog_db=args.target_catalog,
            target_tenant_prefix=args.target_prefix,
            target_upload_dir=args.target_uploads,
            target_tenant_dir=args.target_tenant_dir,
            backup_dir=args.backup_dir,
            allow_in_place=bool(args.confirm_destructive_in_place),
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    if args.command == "record-drill":
        migrate_catalog()
        with open(args.json_file, encoding="utf-8") as fh:
            payload = json.load(fh)
        result = record_recovery_drill(**payload)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
