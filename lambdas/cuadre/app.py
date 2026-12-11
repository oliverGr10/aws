"""Lambda Cuadre (equivale a JOB_03_CUADRE de la malla legacy).

Compara lo que se EXTRAJO de Oracle (suma de todos los manifiestos de raw/ventas)
contra lo que quedó en la capa curated (consulta en Athena):
  - filas esperadas = filas en curated
  - sin duplicados (filas = venta_id distintos)
  - monto esperado = monto en curated

No lanza error si descuadra: devuelve {"cuadra": false, ...} y la malla decide con un Choice.
Entrada opcional: {"forzar_descuadre": true}  -> simula un descuadre para probar la rama de alerta.
"""
import json
import os
import time
from decimal import Decimal

import boto3

s3 = boto3.client("s3")
athena = boto3.client("athena")
BUCKET = os.environ["BUCKET"]
WORKGROUP = os.environ.get("WORKGROUP", "retailco")

SQL = "SELECT count(*), count(DISTINCT venta_id), sum(monto_total) FROM retailco_curated.ventas"


def esperado_desde_manifiestos():
    filas, monto = 0, Decimal(0)
    for p in s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix="raw/_manifests/ventas/"):
        for o in p.get("Contents", []):
            m = json.loads(s3.get_object(Bucket=BUCKET, Key=o["Key"])["Body"].read())
            filas += m["filas"]
            monto += Decimal(m["suma_control"]["monto_total"])
    return filas, monto


def consultar_athena():
    qid = athena.start_query_execution(QueryString=SQL, WorkGroup=WORKGROUP)["QueryExecutionId"]
    while True:
        q = athena.get_query_execution(QueryExecutionId=qid)["QueryExecution"]["Status"]
        if q["State"] in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        time.sleep(1)
    if q["State"] != "SUCCEEDED":
        raise RuntimeError(f"Athena {q['State']}: {q.get('StateChangeReason')}")  # error técnico -> Catch
    fila = athena.get_query_results(QueryExecutionId=qid)["ResultSet"]["Rows"][1]["Data"]
    return int(fila[0]["VarCharValue"]), int(fila[1]["VarCharValue"]), Decimal(fila[2]["VarCharValue"])


def handler(event, context):
    esp_filas, esp_monto = esperado_desde_manifiestos()
    if event.get("forzar_descuadre"):
        esp_filas += 1  # simulación
    cur_filas, cur_ids, cur_monto = consultar_athena()

    cuadra = esp_filas == cur_filas and cur_ids == cur_filas and abs(esp_monto - cur_monto) < Decimal("0.01")
    detalle = (f"esperado {esp_filas} filas / {esp_monto} | curated {cur_filas} filas "
               f"({cur_ids} ids unicos) / {cur_monto}")
    print(("CUADRA: " if cuadra else "DESCUADRE: ") + detalle)
    return {"cuadra": cuadra, "filas_curated": cur_filas, "monto_curated": str(cur_monto), "detalle": detalle}
