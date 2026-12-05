"""Back up the local database or recover it into a new PostgreSQL database."""

import argparse
import re
import subprocess
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def postgres(*args, **streams):
    subprocess.run(
        ["docker", "compose", "exec", "-T", "db", *args],
        cwd=ROOT,
        check=True,
        **streams,
    )


def backup():
    directory = ROOT / "backups"
    directory.mkdir(exist_ok=True)
    archive = directory / f"airport_{datetime.now():%Y%m%d_%H%M%S_%f}.dump"
    with archive.open("xb") as file:
        postgres("pg_dump", "-U", "airport", "-Fc", "airport", stdout=file)
    with archive.open("rb") as file:
        postgres("pg_restore", "--list", stdin=file, stdout=subprocess.DEVNULL)
    print(archive)


def restore(archive, target):
    if not re.fullmatch(r"airport_recovery_[a-z0-9_]{1,40}", target):
        raise ValueError("Recovery database name must start with airport_recovery_.")
    with archive.open("rb") as file:
        postgres("pg_restore", "--list", stdin=file, stdout=subprocess.DEVNULL)
        file.seek(0)
        postgres("createdb", "-U", "airport", target)
        postgres(
            "pg_restore", "-U", "airport", "-d", target, "--no-owner",
            "--no-privileges", "--single-transaction", "--exit-on-error", stdin=file,
        )
    postgres(
        "psql", "-X", "-U", "airport", "-d", target, "-v", "ON_ERROR_STOP=1",
        "-c", "SELECT (SELECT count(*) FROM flights) AS flights, "
              "(SELECT count(*) FROM system_users) AS users, "
              "(SELECT count(*) FROM audit_log) AS audit_events;",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("backup")
    restore_parser = commands.add_parser("restore")
    restore_parser.add_argument("archive", type=Path)
    restore_parser.add_argument("target")
    options = parser.parse_args()
    if options.command == "backup":
        backup()
    else:
        restore(options.archive, options.target)
