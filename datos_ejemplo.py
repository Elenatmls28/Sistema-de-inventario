"""Llena la base con datos de prueba (los del diseño). Ejecutar una sola vez."""
import sqlite3
import db

db.init_db()
con = sqlite3.connect(db.DATABASE)

if con.execute("SELECT COUNT(*) FROM productos").fetchone()[0] == 0:
    con.execute("INSERT INTO categorias (nombre) VALUES ('Papelería')")
    con.execute("INSERT INTO proveedores (nombre) VALUES ('Proveedor de ejemplo')")
    productos = [
        ("P001", "Papel de fórmula continua", 10000, 10),
        ("P002", "Rollos térmicos", 500, 50),
        ("P003", "Etiquetas para precios", 1000, 10),
        ("P004", "Lapiceros", 300, 20),
    ]
    for codigo, nombre, precio, stock in productos:
        con.execute(
            "INSERT INTO productos (codigo, nombre, categoria_id, precio_venta, stock) "
            "VALUES (?, ?, 1, ?, ?)", (codigo, nombre, precio, stock))
    con.execute("INSERT INTO ventas (fecha, producto_id, cantidad, precio_unitario, total) "
                "VALUES ('2026-11-23', 4, 3, 300, 900)")
    con.execute("INSERT INTO compras (fecha, producto_id, proveedor_id, cajas, unidades_por_caja, unidades) "
                "VALUES ('2026-11-23', 3, 1, 3, 40, 120)")
    con.commit()
    print("Datos de ejemplo creados.")
else:
    print("La base ya tiene productos, no se hizo nada.")
con.close()
