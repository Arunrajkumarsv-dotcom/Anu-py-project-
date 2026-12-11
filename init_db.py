"""Create the BookNest database and safely initialize its tables/sample data."""
from pathlib import Path
import psycopg2
from psycopg2 import sql
from config import DB_CONFIG, PROJECT_DIR

def create_database_if_missing():
    admin = dict(DB_CONFIG, dbname="postgres")
    conn = psycopg2.connect(**admin)
    try:
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (DB_CONFIG["dbname"],))
            if cur.fetchone() is None:
                cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DB_CONFIG["dbname"])))
                print(f"Created database '{DB_CONFIG['dbname']}'.")
            else:
                print(f"Database '{DB_CONFIG['dbname']}' already exists.")
    finally:
        conn.close()

def run_schema():
    schema_path = PROJECT_DIR / "schema.sql"
    script = schema_path.read_text(encoding="utf-8")
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(script)
    finally:
        conn.close()
    print("BookNest tables checked and sample data initialized without deleting existing records.")

if __name__ == "__main__":
    try:
        create_database_if_missing()
        run_schema()
        print("Setup complete. Start the app with: python app.py")
    except psycopg2.Error as exc:
        print("\nPostgreSQL setup failed.")
        print(f"Reason: {exc}")
        print("Check that PostgreSQL is running and your .env credentials are correct.")
        raise
