"""Malla nocturna LEGACY de RetailCo: simula cómo Control-M orquesta los jobs on-premise.

Es el proceso que vas a MIGRAR a AWS (Glue + Step Functions). Cada job:
  - tiene dependencias (no corre si su predecesor falló, igual que una "condición" en Control-M),
  - registra inicio, fin, estado y filas en MALLA_LOG (historial de ejecuciones).

Uso:
    uv run python onprem/legacy_malla/malla.py                     # procesa ayer
    uv run python onprem/legacy_malla/malla.py --fecha 2026-12-01
    uv run python onprem/legacy_malla/malla.py --falla JOB_02_RESUMEN_DIARIO   # simula una caída
"""
import argparse
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import conectar  # noqa: E402

JOBS = [
    {
        "nombre": "JOB_01_VALIDA_CARGA",
        "depende_de": None,
        "sql": "SELECT COUNT(*) FROM ventas WHERE fecha_venta = :fecha",
        "tipo": "validacion",  # falla si no hay ventas del día
    },
    {
        "nombre": "JOB_02_RESUMEN_DIARIO",
        "depende_de": "JOB_01_VALIDA_CARGA",
        "sql": """
            MERGE INTO resumen_ventas_diario r
            USING (
                SELECT v.fecha_venta, v.tienda_id, p.categoria,
                       SUM(v.cantidad) unidades, SUM(v.monto_total) monto_total, COUNT(*) tickets
                FROM ventas v JOIN productos p ON p.producto_id = v.producto_id
                WHERE v.fecha_venta = :fecha
                GROUP BY v.fecha_venta, v.tienda_id, p.categoria
            ) s
            ON (r.fecha_venta = s.fecha_venta AND r.tienda_id = s.tienda_id AND r.categoria = s.categoria)
            WHEN MATCHED THEN UPDATE SET r.unidades = s.unidades, r.monto_total = s.monto_total,
                                         r.tickets = s.tickets, r.fecha_proceso = SYSTIMESTAMP
            WHEN NOT MATCHED THEN INSERT (fecha_venta, tienda_id, categoria, unidades, monto_total, tickets)
                                  VALUES (s.fecha_venta, s.tienda_id, s.categoria, s.unidades, s.monto_total, s.tickets)
        """,
        "tipo": "dml",
    },
    {
        "nombre": "JOB_03_CUADRE",
        "depende_de": "JOB_02_RESUMEN_DIARIO",
        # control de calidad: el total del resumen debe cuadrar con el detalle
        "sql": """
            SELECT (SELECT NVL(SUM(monto_total),0) FROM ventas WHERE fecha_venta = :fecha) -
                   (SELECT NVL(SUM(monto_total),0) FROM resumen_ventas_diario WHERE fecha_venta = :fecha)
            FROM dual
        """,
        "tipo": "cuadre",
    },
]


def log(cur, job, estado, filas, inicio, detalle=None):
    cur.execute("INSERT INTO malla_log (job, estado, filas, inicio, fin, detalle) VALUES (:1,:2,:3,:4,SYSTIMESTAMP,:5)",
                [job, estado, filas, inicio, detalle])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fecha", type=date.fromisoformat, default=date.today() - timedelta(days=1))
    ap.add_argument("--falla", help="nombre de un job para simular su caída")
    args = ap.parse_args()

    con = conectar()
    cur = con.cursor()
    estados: dict[str, str] = {}
    print(f"== Malla RetailCo | fecha de proceso {args.fecha} ==")

    for job in JOBS:
        nombre, dep = job["nombre"], job["depende_de"]
        if dep and estados.get(dep) != "OK":
            estados[nombre] = "NO_CORRE"
            print(f"  [ESPERA ] {nombre}: su predecesor {dep} no terminó OK")
            continue

        inicio, t0 = datetime.now(), time.time()
        try:
            if args.falla == nombre:
                raise RuntimeError("falla simulada")
            cur.execute(job["sql"], fecha=args.fecha)
            if job["tipo"] == "validacion":
                filas = cur.fetchone()[0]
                if filas == 0:
                    raise RuntimeError(f"no hay ventas para {args.fecha}")
            elif job["tipo"] == "cuadre":
                dif = cur.fetchone()[0]
                filas = 0
                if abs(dif) > 0.01:
                    raise RuntimeError(f"descuadre de {dif}")
            else:
                filas = cur.rowcount
            con.commit()
            log(cur, nombre, "OK", filas, inicio)
            estados[nombre] = "OK"
            print(f"  [OK     ] {nombre}: {filas:,} filas en {time.time()-t0:.2f}s")
        except Exception as e:  # noqa: BLE001
            con.rollback()
            log(cur, nombre, "ERROR", None, inicio, str(e)[:400])
            estados[nombre] = "ERROR"
            print(f"  [ERROR  ] {nombre}: {e}  -> el operador recibiría la alerta")
        con.commit()

    sys.exit(0 if all(v == "OK" for v in estados.values()) else 1)


if __name__ == "__main__":
    main()
