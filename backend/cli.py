"""Local SQLite commands. Run from the repository root with python -m backend.cli."""
import argparse
import json
import sys
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .app.database import data_directory, open_database
from .app.config import load_settings
from .app.migration import SOURCES, migrate
from .app.models import Project
from .app.reports import MAX_BYTES, import_report


def main():
    parser = argparse.ArgumentParser(description="Import local evidence into a FlakeGuard project.")
    commands = parser.add_subparsers(dest="action", required=True)
    upload = commands.add_parser("import", help="import one or more JUnit files")
    upload.add_argument("--project-id", required=True, type=int)
    upload.add_argument("files", nargs="+", type=Path)
    legacy = commands.add_parser("migrate", help="back up and import legacy JSON")
    legacy.add_argument("--project-id", required=True, type=int)
    legacy.add_argument("--source", type=Path, default=Path.cwd())
    args = parser.parse_args()
    engine = None
    try:
        directory = data_directory()
        engine = open_database(directory)
        with Session(engine) as db:
            if args.action == "migrate":
                summary = migrate(db, args.project_id, args.source, directory)
                print(json.dumps(summary, indent=2))
                return int(any(summary[name]["invalid"] for name in SOURCES))
            if db.get(Project, args.project_id) is None:
                raise ValueError("Project not found.")
            invalid = False
            for path in args.files:
                try:
                    with path.open("rb") as report:
                        outcome = import_report(db, args.project_id, path.name, report.read(MAX_BYTES + 1))
                except OSError:
                    print(f"{path.name}: could not read file", file=sys.stderr)
                    invalid = True
                    continue
                print(outcome.model_dump_json())
                invalid |= outcome.status == "invalid"
            return int(invalid)
    except (ValueError, OSError) as error:
        print(str(error), file=sys.stderr)
        return 1
    except SQLAlchemyError:
        print("Database operation failed. Check the data directory and retry.", file=sys.stderr)
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    try:
        load_settings()
    except (ValueError, OSError) as error:
        raise SystemExit(f"FlakeGuard configuration error: {error}") from None
    raise SystemExit(main())
