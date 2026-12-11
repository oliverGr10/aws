-- Modelo del DWH on-premise de RetailCo (esquema RETAILCO).
-- Cada tabla tiene FECHA_MOD para poder hacer cargas incrementales (watermark).

CREATE TABLE tiendas (
  tienda_id     NUMBER PRIMARY KEY,
  nombre        VARCHAR2(100) NOT NULL,
  ciudad        VARCHAR2(50)  NOT NULL,
  region        VARCHAR2(30)  NOT NULL,
  fecha_apertura DATE         NOT NULL,
  fecha_mod     TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL
);

CREATE TABLE productos (
  producto_id   NUMBER PRIMARY KEY,
  nombre        VARCHAR2(120) NOT NULL,
  categoria     VARCHAR2(40)  NOT NULL,
  precio_lista  NUMBER(10,2)  NOT NULL,
  fecha_mod     TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL
);

CREATE TABLE clientes (
  cliente_id    NUMBER PRIMARY KEY,
  nombre        VARCHAR2(120) NOT NULL,
  segmento      VARCHAR2(20)  NOT NULL,
  ciudad        VARCHAR2(50)  NOT NULL,
  fecha_alta    DATE          NOT NULL,
  fecha_mod     TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL
);

CREATE TABLE ventas (
  venta_id      NUMBER PRIMARY KEY,
  fecha_venta   DATE          NOT NULL,
  tienda_id     NUMBER NOT NULL REFERENCES tiendas,
  producto_id   NUMBER NOT NULL REFERENCES productos,
  cliente_id    NUMBER          REFERENCES clientes,
  cantidad      NUMBER(5)     NOT NULL,
  precio_unit   NUMBER(10,2)  NOT NULL,
  descuento     NUMBER(4,2)   DEFAULT 0 NOT NULL,
  monto_total   NUMBER(12,2)  NOT NULL,
  canal         VARCHAR2(10)  NOT NULL,
  fecha_mod     TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL
);

CREATE INDEX ix_ventas_fecha     ON ventas (fecha_venta);
CREATE INDEX ix_ventas_fecha_mod ON ventas (fecha_mod);

-- Tabla destino de la malla legacy (lo que hoy "produce" el on-premise).
CREATE TABLE resumen_ventas_diario (
  fecha_venta   DATE         NOT NULL,
  tienda_id     NUMBER       NOT NULL,
  categoria     VARCHAR2(40) NOT NULL,
  unidades      NUMBER       NOT NULL,
  monto_total   NUMBER(14,2) NOT NULL,
  tickets       NUMBER       NOT NULL,
  fecha_proceso TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL,
  CONSTRAINT pk_resumen PRIMARY KEY (fecha_venta, tienda_id, categoria)
);

-- Bitácora de la malla (equivale al historial de ejecuciones de Control-M).
CREATE TABLE malla_log (
  ejecucion_id  NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  job           VARCHAR2(60) NOT NULL,
  estado        VARCHAR2(10) NOT NULL,
  filas         NUMBER,
  inicio        TIMESTAMP NOT NULL,
  fin           TIMESTAMP,
  detalle       VARCHAR2(400)
);
