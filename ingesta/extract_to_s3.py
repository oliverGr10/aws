"""Lab 2: ingesta Oracle (on-premise) -> S3 capa raw.

Modos:
  full         extrae la tabla completa (carga inicial o tablas pequeñas: dimensiones)
  incremental  extrae solo filas con FECHA_MOD > último watermark (tablas grandes: ventas)

Estructura en S3:
  raw/<tabla>/fecha_carga=YYYY-MM-DD/<tabla>_<modo>_<HHMMSS>.csv.gz   <- datos
  raw/_manifests/<tabla>/fecha_carga=YYYY-MM-DD/<...>.json            <- control: filas, sumas, watermark

El watermark se guarda por ahora en data/state/watermarks.json; en el Lab 5 pasa a DynamoDB.

Uso:
  uv run python ingesta/extract_to_s3.py --modo full
  uv run python ingesta/extract_to_s3.py --modo incremental --tablas ventas
"""
import argparse
import csv
import gzip
import io
import json
import sys
import time
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import oracledb

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "onprem"))
from aws_session import bucket_datalake, sesion_personal  # noqa: E402
from db import conectar  # noqa: E402

# Qué columna sirve de watermark y qué columna numérica usamos para el cuadre
TABLAS = {
    "tiendas":   {"watermark": "fecha_mod", "suma": None},
    "productos": {"watermark": "fecha_mod", "suma": "precio_lista"},
    "clientes":  {"watermark": "fecha_mod", "suma": None},
    "ventas":    {"watermark": "fecha_mod", "suma": "monto_total"},
}
ESTADO = ROOT / "data" / "state" / "watermarks.json"
FMT_TS = "%Y-%m-%d %H:%M:%S.%f"


def leer_watermarks() -> dict:
    return json.loads(ESTADO.read_text()) if ESTADO.exists() else {}


def guardar_watermarks(wm: dict) -> None:
    ESTADO.parent.mkdir(parents=True, exist_ok=True)
    ESTADO.write_text(json.dumps(wm, indent=2))


def a_texto(v):
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.strftime(FMT_TS)
    if isinstance(v, date):
        return v.isoformat()
    return str(v)


def extraer_tabla(con, s3, bucket: str, tabla: str, modo: str, wm_anterior: str | None) -> dict | None:
    cfg = TABLAS[tabla]
    where, params = "", {}
    if modo == "incremental" and wm_anterior:
        where = f"WHERE {cfg['watermark']} > :wm"
        params["wm"] = datetime.strptime(wm_anterior, FMT_TS)

    cur = con.cursor()
    cur.arraysize = 10_000  # lee en bloques: no carga toda la tabla en memoria de golpe
    if params:
        # IMPORTANTE: por defecto un datetime se enlaza como DATE y pierde los microsegundos;
        # eso hace que el incremental vuelva a traer filas ya cargadas. Lo forzamos a TIMESTAMP.
        cur.setinputsizes(wm=oracledb.DB_TYPE_TIMESTAMP)
    t0 = time.time()
    cur.execute(f"SELECT * FROM {tabla} {where} ORDER BY {cfg['watermark']}", params)
    columnas = [d[0].lower() for d in cur.description]
    i_wm = columnas.index(cfg["watermark"])
    i_suma = columnas.index(cfg["suma"]) if cfg["suma"] else None

    buf = io.BytesIO()
    filas, suma, wm_max = 0, Decimal(0), None
    with gzip.GzipFile(fileobj=buf, mode="wb") as gz:
        texto = io.TextIOWrapper(gz, encoding="utf-8", newline="")
        w = csv.writer(texto)
        w.writerow(columnas)
        while lote := cur.fetchmany():
            for fila in lote:
                w.writerow([a_texto(v) for v in fila])
                filas += 1
                if i_suma is not None and fila[i_suma] is not None:
                    suma += Decimal(str(fila[i_suma]))
                wm_max = fila[i_wm]  # viene ordenado: la última es la mayor
        texto.flush()
        texto.detach()  # suelta el gzip sin cerrarlo; el "with" lo cierra y escribe el final del archivo

    if filas == 0:
        print(f"  {tabla:<10} sin filas nuevas (watermark {wm_anterior})")
        return None

    hoy, hora = date.today().isoformat(), datetime.now().strftime("%H%M%S")
    clave = f"raw/{tabla}/fecha_carga={hoy}/{tabla}_{modo}_{hora}.csv.gz"
    s3.put_object(Bucket=bucket, Key=clave, Body=buf.getvalue(), ContentType="text/csv", ContentEncoding="gzip")

    manifiesto = {
        "tabla": tabla, "modo": modo, "archivo": f"s3://{bucket}/{clave}", "filas": filas,
        "suma_control": {cfg["suma"]: str(suma)} if cfg["suma"] else None,
        "watermark_desde": wm_anterior, "watermark_hasta": a_texto(wm_max),
        "extraido_en": datetime.now().isoformat(timespec="seconds"), "segundos": round(time.time() - t0, 2),
    }
    s3.put_object(Bucket=bucket, Key=f"raw/_manifests/{tabla}/fecha_carga={hoy}/{tabla}_{modo}_{hora}.json",
                  Body=json.dumps(manifiesto, indent=2).encode(), ContentType="application/json")
    print(f"  {tabla:<10} {filas:>8,} filas | {len(buf.getvalue())/1024:>7.0f} KB gz | {manifiesto['segundos']}s -> {clave}")
    return manifiesto


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--modo", choices=["full", "incremental"], required=True)
    ap.add_argument("--tablas", nargs="+", default=list(TABLAS), choices=list(TABLAS))
    args = ap.parse_args()

    sesion = sesion_personal()
    bucket = bucket_datalake(sesion)
    s3 = sesion.client("s3")
    con = conectar()
    wm = leer_watermarks()

    print(f"== Ingesta {args.modo} -> s3://{bucket}/raw/ ==")
    for tabla in args.tablas:
        m = extraer_tabla(con, s3, bucket, tabla, args.modo, wm.get(tabla) if args.modo == "incremental" else None)
        if m:
            wm[tabla] = m["watermark_hasta"]  # solo avanza si la carga terminó bien
    guardar_watermarks(wm)


if __name__ == "__main__":
    main()
