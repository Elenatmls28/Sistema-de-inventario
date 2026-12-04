import os
import sqlite3
from flask import g

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "inventario.db")


def get_db():
    """Abre la conexión a la base de datos (una por cada petición)."""
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row          # permite usar fila["nombre"]
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(e=None):
    """Cierra la conexión al terminar la petición."""
    con = g.pop("db", None)
    if con is not None:
        con.close()


def init_db():
    """Crea las tablas si todavía no existen."""
    con = sqlite3.connect(DATABASE)
    try:
        with open(os.path.join(BASE_DIR, "schema.sql"), encoding="utf-8") as f:
            con.executescript(f.read())

        # Mantiene compatibles las bases creadas con versiones anteriores.
        additions = {
            "productos": {
                "stock_inicial": "INTEGER NOT NULL DEFAULT 0",
                "costo_inicial": "REAL NOT NULL DEFAULT 0",
                "bodega_preferida_id": "INTEGER REFERENCES bodegas(id)",
            },
            "ventas": {
                "presentacion": "TEXT NOT NULL DEFAULT 'unidad'",
                "unidades_por_presentacion": "INTEGER NOT NULL DEFAULT 1",
                "unidades": "INTEGER NOT NULL DEFAULT 0",
                "bodega_id": "INTEGER REFERENCES bodegas(id)",
            },
            "compras": {
                "precio_unitario": "REAL NOT NULL DEFAULT 0",
                "total": "REAL NOT NULL DEFAULT 0",
                "bodega_id": "INTEGER REFERENCES bodegas(id)",
            },
        }
        compras_anteriores = {
            row[1]
            for row in con.execute("PRAGMA table_info(compras)")
        }
        for table, columns in additions.items():
            existing = {
                row[1] for row in con.execute(f"PRAGMA table_info({table})")
            }
            for column, definition in columns.items():
                if column not in existing:
                    con.execute(
                        f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
                    )

        con.execute(
            """INSERT OR IGNORE INTO bodegas
               (nombre, descripcion) VALUES ('Bodega principal', 'Bodega predeterminada')"""
        )
        bodega_principal = con.execute(
            "SELECT id FROM bodegas WHERE nombre = 'Bodega principal'"
        ).fetchone()[0]

        con.execute(
            "UPDATE compras SET bodega_id = ? WHERE bodega_id IS NULL",
            (bodega_principal,),
        )
        con.execute(
            "UPDATE ventas SET bodega_id = ? WHERE bodega_id IS NULL",
            (bodega_principal,),
        )
        con.execute(
            """INSERT OR IGNORE INTO inventario_bodegas
               (producto_id, bodega_id, stock)
               SELECT id, ?, stock FROM productos""",
            (bodega_principal,),
        )
        con.execute(
            """INSERT OR IGNORE INTO proveedor_productos (proveedor_id, producto_id)
               SELECT DISTINCT proveedor_id, producto_id FROM compras"""
        )

        if "precio_unitario" not in compras_anteriores:
            con.execute(
                """UPDATE compras
                   SET precio_unitario = COALESCE(
                       (SELECT precio_compra FROM productos
                        WHERE productos.id = compras.producto_id), 0
                   )"""
            )
        if "total" not in compras_anteriores:
            con.execute(
                "UPDATE compras SET total = unidades * precio_unitario"
            )
        con.execute(
            "UPDATE ventas SET unidades = cantidad WHERE unidades = 0"
        )
        con.execute(
            """UPDATE productos
               SET se_vende_por = 'unidad', unidades_por_caja = 1
               WHERE se_vende_por != 'unidad' OR unidades_por_caja IS NOT 1"""
        )
        con.execute(
            """UPDATE productos
               SET stock = COALESCE(
                   (SELECT SUM(stock) FROM inventario_bodegas
                    WHERE inventario_bodegas.producto_id = productos.id), 0
               )"""
        )
        con.commit()
    finally:
        con.close()
