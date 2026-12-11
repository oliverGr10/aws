"""Crea el modelo y carga datos ficticios de RetailCo en el Oracle local.

Uso:
    uv run python onprem/seed_data.py               # carga inicial (borra y recrea)
    uv run python onprem/seed_data.py --incremental # agrega ventas de "hoy" (para probar cargas incrementales)
"""
import argparse
import random
import time
from datetime import date, timedelta
from pathlib import Path

import oracledb

from db import conectar, ejecutar_script

random.seed(42)

CIUDADES = {
    "Lima": "Centro", "Callao": "Centro", "Ica": "Centro", "Huancayo": "Centro",
    "Arequipa": "Sur", "Cusco": "Sur", "Tacna": "Sur", "Puno": "Sur",
    "Trujillo": "Norte", "Chiclayo": "Norte", "Piura": "Norte", "Cajamarca": "Norte",
}
CATEGORIAS = {
    "Abarrotes": (2, 40), "Bebidas": (2, 25), "Limpieza": (5, 60), "Cuidado personal": (5, 80),
    "Electrohogar": (80, 1500), "Tecnología": (100, 4000), "Ropa": (20, 250), "Juguetes": (15, 300),
}
NOMBRES = ["Ana", "Luis", "María", "Jorge", "Rosa", "Carlos", "Lucía", "Pedro", "Elena", "Diego", "Sofía", "Miguel"]
APELLIDOS = ["Quispe", "Flores", "Rojas", "Torres", "Díaz", "Vargas", "Castro", "Ramos", "Mendoza", "Chávez"]
TABLAS = ["malla_log", "resumen_ventas_diario", "ventas", "clientes", "productos", "tiendas"]


def recrear_modelo(cur: oracledb.Cursor) -> None:
    for t in TABLAS:
        try:
            cur.execute(f"DROP TABLE {t} CASCADE CONSTRAINTS PURGE")
        except oracledb.DatabaseError:
            pass  # no existía
    ejecutar_script(cur, Path(__file__).parent / "sql" / "ddl.sql")


def generar_ventas(desde_id: int, dias: list[date], por_dia: int, n_tiendas: int, productos: list, n_clientes: int):
    filas, vid = [], desde_id
    for d in dias:
        factor = 1.4 if d.weekday() >= 5 else 1.0  # más ventas el fin de semana
        for _ in range(int(por_dia * factor)):
            vid += 1
            pid, precio = random.choice(productos)
            cant = random.choices([1, 2, 3, 4, 6], weights=[60, 20, 10, 6, 4])[0]
            desc = random.choice([0, 0, 0, 0.05, 0.10, 0.15])
            cliente = random.randint(1, n_clientes) if random.random() > 0.25 else None  # 25% sin cliente identificado
            filas.append((vid, d, random.randint(1, n_tiendas), pid, cliente, cant, precio, desc,
                          round(cant * precio * (1 - desc), 2), random.choice(["TIENDA", "TIENDA", "TIENDA", "WEB"])))
    return filas


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", type=int, default=90, help="días de historia")
    ap.add_argument("--ventas-dia", type=int, default=1500, help="ventas promedio por día")
    ap.add_argument("--incremental", action="store_true", help="solo agrega las ventas de hoy")
    args = ap.parse_args()

    con = conectar()
    cur = con.cursor()
    t0 = time.time()

    if args.incremental:
        cur.execute("SELECT (SELECT NVL(MAX(venta_id),0) FROM ventas), (SELECT COUNT(*) FROM tiendas), "
                    "(SELECT COUNT(*) FROM clientes) FROM dual")
        max_id, n_t, n_c = cur.fetchone()
        cur.execute("SELECT producto_id, precio_lista FROM productos")
        productos = cur.fetchall()
        ventas = generar_ventas(max_id, [date.today()], args.ventas_dia, n_t, productos, n_c)
        cur.executemany("INSERT INTO ventas (venta_id, fecha_venta, tienda_id, producto_id, cliente_id, cantidad, "
                        "precio_unit, descuento, monto_total, canal) VALUES (:1,:2,:3,:4,:5,:6,:7,:8,:9,:10)", ventas)
        con.commit()
        print(f"Incremental: {len(ventas):,} ventas nuevas de {date.today()} en {time.time()-t0:.1f}s")
        return

    recrear_modelo(cur)

    tiendas, tid = [], 0
    for ciudad, region in CIUDADES.items():
        for i in range(random.randint(1, 4) if ciudad != "Lima" else 8):
            tid += 1
            tiendas.append((tid, f"RetailCo {ciudad} {i+1}", ciudad, region, date(2015, 1, 1) + timedelta(days=random.randint(0, 3000))))
    cur.executemany("INSERT INTO tiendas (tienda_id, nombre, ciudad, region, fecha_apertura) VALUES (:1,:2,:3,:4,:5)", tiendas)

    productos, pid = [], 0
    for cat, (pmin, pmax) in CATEGORIAS.items():
        for i in range(60):
            pid += 1
            productos.append((pid, f"{cat} item {i+1:03d}", cat, round(random.uniform(pmin, pmax), 2)))
    cur.executemany("INSERT INTO productos (producto_id, nombre, categoria, precio_lista) VALUES (:1,:2,:3,:4)", productos)

    clientes = [(c, f"{random.choice(NOMBRES)} {random.choice(APELLIDOS)}", random.choice(["REGULAR", "REGULAR", "FRECUENTE", "VIP"]),
                 random.choice(list(CIUDADES)), date(2018, 1, 1) + timedelta(days=random.randint(0, 2900))) for c in range(1, 8001)]
    cur.executemany("INSERT INTO clientes (cliente_id, nombre, segmento, ciudad, fecha_alta) VALUES (:1,:2,:3,:4,:5)", clientes)

    dias = [date.today() - timedelta(days=d) for d in range(args.dias, 0, -1)]
    ventas = generar_ventas(0, dias, args.ventas_dia, len(tiendas), [(p[0], p[3]) for p in productos], len(clientes))
    for i in range(0, len(ventas), 20_000):  # inserción por lotes (bulk)
        cur.executemany("INSERT INTO ventas (venta_id, fecha_venta, tienda_id, producto_id, cliente_id, cantidad, "
                        "precio_unit, descuento, monto_total, canal) VALUES (:1,:2,:3,:4,:5,:6,:7,:8,:9,:10)", ventas[i:i+20_000])
    con.commit()

    print(f"Tiendas: {len(tiendas)} | Productos: {len(productos)} | Clientes: {len(clientes):,} | "
          f"Ventas: {len(ventas):,} ({args.dias} días) | {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
