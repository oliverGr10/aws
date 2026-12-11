"""Conexión al Oracle local de RetailCo (modo thin: no necesita Oracle Client)."""
import os
from pathlib import Path

import oracledb
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def conectar() -> oracledb.Connection:
    dsn = f"{os.getenv('ORACLE_HOST', 'localhost')}:{os.getenv('ORACLE_PORT', '1521')}/{os.getenv('ORACLE_SERVICE', 'FREEPDB1')}"
    return oracledb.connect(
        user=os.getenv("ORACLE_USER", "retailco"),
        password=os.getenv("ORACLE_PASSWORD", "RetailCo_Local_2026"),
        dsn=dsn,
    )


def ejecutar_script(cur: oracledb.Cursor, ruta: Path) -> None:
    """Ejecuta un .sql con sentencias separadas por ';' (sin bloques PL/SQL)."""
    texto = "\n".join(l for l in ruta.read_text().splitlines() if not l.strip().startswith("--"))
    for sentencia in (s.strip() for s in texto.split(";")):
        if sentencia:
            cur.execute(sentencia)
