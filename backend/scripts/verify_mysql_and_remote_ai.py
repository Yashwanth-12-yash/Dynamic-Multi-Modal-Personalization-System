"""Diagnostic verification script for MySQL 8 schema/FKs and live remote Llama/SDXL providers."""

import asyncio
import sys
from pathlib import Path

from sqlalchemy import inspect, text

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.database.session import db_manager  # noqa: E402
from app.services.image_generator import image_generator  # noqa: E402
from app.services.text_generator import text_generator  # noqa: E402


async def main() -> int:
    settings = get_settings()
    print(f"Configured DATABASE_URL dialect: {settings.database_url.split(':', 1)[0]}")
    print(f"ALLOW_SQLITE_FALLBACK: {settings.allow_sqlite_fallback}")

    db_manager.init_engine()
    db_ok = db_manager.verify_connection()
    db_info = db_manager.status_detail(db_ok)
    print("Database Status:", db_info)

    if db_ok and db_manager.engine is not None:
        inspector = inspect(db_manager.engine)
        tables = sorted(inspector.get_table_names())
        print(f"Tables present ({len(tables)}):", tables)
        for tbl in tables:
            fks = inspector.get_foreign_keys(tbl)
            if fks:
                print(f"  FKs on {tbl}: {[(fk['constrained_columns'], fk['referred_table']) for fk in fks]}")
        with db_manager.engine.connect() as conn:
            conn.execute(text("SELECT 1"))

    llm_health = await text_generator.check_health()
    print("LLM Health:", llm_health)

    img_health = await image_generator.check_health()
    print("Image Health:", img_health)
    return 0 if db_ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
