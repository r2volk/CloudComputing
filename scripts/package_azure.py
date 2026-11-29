"""Build an allowlisted deployment ZIP; run the React production build first."""
import argparse
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import hashlib

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--python-packages', type=Path, help="Production Linux wheels installed with pip --target.")
args = parser.parse_args()
assert (root/'frontend/dist/index.html').is_file(), 'Compile React first'
files = [
    root / name
    for name in (
        "requirements.txt",
        "backend/__init__.py",
        "backend/scripts/__init__.py",
        "backend/scripts/backup_cli.py",
        "backend/scripts/azure_backup.py",
        "backend/scripts/migrate_deployment.py",
        "scripts/azure_start.sh",
        "scripts/run_scheduled_backup.sh",
        "scripts/backup_scheduler_loop.sh",
    )
]
files += list((root/'backend/app').rglob('*.py'))
files += [p for p in (root/'frontend/dist').rglob('*') if p.is_file() and not p.name.startswith('.')]
for p in files:
    assert not p.is_symlink()
    assert not {'.env', '.git', '__pycache__', 'node_modules', 'uploads', 'tenants', 'backups'}.intersection(p.relative_to(root).parts)
    assert p.suffix not in {'.db', '.sqlite', '.sqlite3', '.pem', '.key', '.log', '.map'}
args.output.parent.mkdir(parents=True, exist_ok=True)
with ZipFile(args.output, 'w', ZIP_DEFLATED) as archive:
    for p in files: archive.write(p, p.relative_to(root))
    if args.python_packages:
        wheels = args.python_packages.resolve()
        if not wheels.is_dir():
            raise ValueError("The Python package directory does not exist")
        for p in sorted(wheels.rglob('*')):
            if p.is_symlink():
                raise ValueError("Python package directory contains a symlink")
            relative = p.relative_to(wheels)
            if (
                p.is_file()
                and "bin" not in relative.parts
                and "__pycache__" not in relative.parts
                and not any(part == "tests" or part.startswith("test_") for part in relative.parts)
                and not any(part.startswith(".") for part in relative.parts)
                and p.suffix not in {".pem", ".key", ".pfx", ".db", ".sql", ".sqlite", ".pyc"}
            ):
                archive.write(p, Path(".python_packages/lib/site-packages") / relative)
with ZipFile(args.output) as archive: assert archive.testzip() is None
with ZipFile(args.output) as archive:
    count = len(archive.infolist())
print(f'ZIP validado: {count} archivos; SHA256 {hashlib.sha256(args.output.read_bytes()).hexdigest()}')
