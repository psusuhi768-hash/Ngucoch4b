import sqlite3
from pathlib import Path


# Project paths

BASE_DIR = Path(__file__).resolve().parent.parent

SCHEMA_PATH = BASE_DIR / "database" / "schema.sql"

APP_DB_PATH = BASE_DIR / "database" / "app_state.sqlite"


def get_connection(
    db_path: str | Path = APP_DB_PATH
) -> sqlite3.Connection:

    conn = sqlite3.connect(
        str(db_path),
        timeout=10
    )

    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA foreign_keys = ON")

    conn.execute("PRAGMA recursive_triggers = ON")

    return conn


def init_database(
    db_path: str | Path = APP_DB_PATH
) -> None:

    conn = get_connection(db_path)

    try:
        schema = SCHEMA_PATH.read_text(
            encoding="utf-8"
        )

        conn.executescript(
            "BEGIN;\n" + schema + "\nCOMMIT;"
        )

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


if __name__ == "__main__":

    init_database()

    print("Application database initialized successfully.")

    print(f"Database path: {APP_DB_PATH}")