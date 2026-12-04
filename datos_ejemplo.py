"""Llena la base con datos de prueba (los del diseño). Ejecutar una sola vez."""
import sqlite3
import db

db.init_db()
con = sqlite3.connect(db.DATABASE)

if con.execute("SELECT COUNT(*) FROM productos").fetchone()[0] == 0:
    categoria_id = con.execute(
        "INSERT INTO categorias (nombre) VALUES ('Papelería')"
    ).lastrowid
    proveedor_id = con.execute(
        "INSERT INTO proveedores (nombre) VALUES ('Proveedor de ejemplo')"
    ).lastrowid
    bodega_id = con.execute(
        "SELECT id FROM bodegas WHERE nombre = 'Bodega principal'"
    ).fetchone()[0]
    productos = [
        ("P001", "Papel de fórmula continua", 10000, 10),
        ("P002", "Rollos térmicos", 500, 50),
        ("P003", "Etiquetas para precios", 1000, 0),
        ("P004", "Lapiceros", 300, 20),
    ]
    producto_ids = []
    for codigo, nombre, precio, stock in productos:
        cursor = con.execute(
            """INSERT INTO productos
               (codigo, nombre, categoria_id, precio_compra, stock, stock_inicial,
                costo_inicial, bodega_preferida_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                codigo,
                nombre,
                categoria_id,
                precio,
                stock,
                stock,
                precio,
                bodega_id,
            ),
        )
        producto_id = cursor.lastrowid
        producto_ids.append(producto_id)
        con.execute(
            """INSERT INTO inventario_bodegas (producto_id, bodega_id, stock)
               VALUES (?, ?, ?)""",
            (producto_id, bodega_id, stock),
        )
        con.execute(
            """INSERT INTO proveedor_productos (proveedor_id, producto_id)
               VALUES (?, ?)""",
            (proveedor_id, producto_id),
        )
    con.execute(
        """INSERT INTO ventas
           (fecha, producto_id, cantidad, precio_unitario, total, presentacion,
            unidades_por_presentacion, unidades, bodega_id)
           VALUES ('2026-11-23', ?, 3, 300, 900, 'unidad', 1, 3, ?)""",
        (producto_ids[3], bodega_id),
    )
    con.execute(
        """UPDATE inventario_bodegas SET stock = stock - 3
           WHERE producto_id = ? AND bodega_id = ?""",
        (producto_ids[3], bodega_id),
    )
    con.execute(
        "UPDATE productos SET stock = stock - 3 WHERE id = ?", (producto_ids[3],)
    )
    con.execute(
        """INSERT INTO compras
           (fecha, producto_id, proveedor_id, cajas, unidades_por_caja, unidades,
            precio_unitario, total, bodega_id)
           VALUES ('2026-11-23', ?, ?, 120, 1, 120, 1000, 120000, ?)""",
        (producto_ids[2], proveedor_id, bodega_id),
    )
    con.execute(
        """UPDATE inventario_bodegas SET stock = stock + 120
           WHERE producto_id = ? AND bodega_id = ?""",
        (producto_ids[2], bodega_id),
    )
    con.execute(
        "UPDATE productos SET stock = stock + 120 WHERE id = ?", (producto_ids[2],)
    )
    con.commit()
    print("Datos de ejemplo creados.")
else:
    print("La base ya tiene productos, no se hizo nada.")
con.close()
