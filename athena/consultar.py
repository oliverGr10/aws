"""Ejecuta SQL en Athena (workgroup 'retailco') y muestra resultados, tiempo y datos escaneados.

Uso:
  uv run python athena/consultar.py "SELECT count(*) FROM retailco_curated.ventas"
  uv run python athena/consultar.py --archivo athena/benchmark.sql
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ingesta"))
from aws_session import sesion_personal  # noqa: E402

PRECIO_USD_TB = 5.0


def ejecutar(athena, sql: str) -> dict:
    qid = athena.start_query_execution(QueryString=sql, WorkGroup="retailco")["QueryExecutionId"]
    while True:
        q = athena.get_query_execution(QueryExecutionId=qid)["QueryExecution"]
        estado = q["Status"]["State"]
        if estado in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        time.sleep(0.7)
    if estado != "SUCCEEDED":
        raise SystemExit(f"{estado}: {q['Status'].get('StateChangeReason')}\n{sql}")
    filas = athena.get_query_results(QueryExecutionId=qid, MaxResults=30)["ResultSet"]["Rows"]
    st = q["Statistics"]
    return {
        "filas": [[c.get("VarCharValue", "") for c in f["Data"]] for f in filas],
        "mb": st["DataScannedInBytes"] / 1024**2,
        "seg": st["EngineExecutionTimeInMillis"] / 1000,
    }


def imprimir(titulo: str, r: dict) -> None:
    print(f"\n-- {titulo}")
    for f in r["filas"]:
        print("   " + " | ".join(f))
    # Athena cobra mínimo 10 MB por consulta
    costo = max(r["mb"], 10) / 1024**2 * PRECIO_USD_TB
    print(f"   [{r['seg']:.2f}s | escaneado {r['mb']:.2f} MB | ~USD {costo:.6f}]")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("sql", nargs="?")
    ap.add_argument("--archivo", type=Path)
    args = ap.parse_args()
    athena = sesion_personal().client("athena")

    if args.archivo:
        # bloques separados por ';' ; la línea '-- titulo:' antes de cada uno le pone nombre
        for bloque in [b.strip() for b in args.archivo.read_text().split(";") if b.strip()]:
            lineas = bloque.splitlines()
            titulo = next((l[len("-- titulo:"):].strip() for l in lineas if l.startswith("-- titulo:")), "consulta")
            sql = "\n".join(l for l in lineas if not l.strip().startswith("--"))
            imprimir(titulo, ejecutar(athena, sql))
    else:
        imprimir("consulta", ejecutar(athena, args.sql))


if __name__ == "__main__":
    main()
