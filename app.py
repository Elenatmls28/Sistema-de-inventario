import math
import os
import secrets
import sqlite3
from datetime import date, datetime

from flask import Flask, abort, flash, jsonify, redirect, render_template, request, url_for

import db

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32)
app.teardown_appcontext(db.close_db)
db.init_db()

COSTO_PROMEDIO_SQL = """COALESCE(
    (SELECT (
        p.stock_inicial * p.costo_inicial
        + COALESCE(SUM(c.unidades * c.precio_unitario), 0)
    ) / NULLIF(
        p.stock_inicial + COALESCE(SUM(c.unidades), 0), 0
    )
    FROM compras c
    WHERE c.producto_id = p.id AND c.cancelada = 0),
    p.precio_compra
) AS costo_promedio"""


@app.context_processor
def valores_globales():
    return {"today": date.today().isoformat()}


def entero_positivo(valor, campo):
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        raise ValueError(f"{campo} debe ser un número entero.")
    if numero <= 0:
        raise ValueError(f"{campo} debe ser mayor que cero.")
    return numero


def entero_no_negativo(valor, campo):
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        raise ValueError(f"{campo} debe ser un número entero.")
    if numero < 0:
        raise ValueError(f"{campo} no puede ser negativo.")
    return numero


def precio_valido(valor, campo):
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        raise ValueError(f"{campo} debe ser un número válido.")
    if not math.isfinite(numero) or numero < 0:
        raise ValueError(f"{campo} no puede ser negativo.")
    return round(numero, 2)


def fecha_valida(valor, campo="fecha"):
    try:
        return datetime.strptime(valor, "%Y-%m-%d").date().isoformat()
    except (TypeError, ValueError):
        raise ValueError(f"Indica una {campo} válida.")


def categoria_id(con, nombre):
    nombre = nombre.strip()
    if not nombre:
        return None
    fila = con.execute(
        "SELECT id FROM categorias WHERE nombre = ? COLLATE NOCASE", (nombre,)
    ).fetchone()
    if fila:
        return fila["id"]
    cursor = con.execute("INSERT INTO categorias (nombre) VALUES (?)", (nombre,))
    return cursor.lastrowid


def datos_producto_validos(con, form):
    codigo = form.get("codigo", "").strip()
    nombre = form.get("nombre", "").strip()
    if not codigo or not nombre:
        raise ValueError("El código y el nombre son obligatorios.")
    costo = precio_valido(form.get("costo"), "Costo por unidad")
    cat_id = categoria_id(con, form.get("categoria", ""))
    return (
        codigo,
        nombre,
        form.get("descripcion", "").strip(),
        cat_id,
        costo,
    )


def insertar_producto(
    con, datos, proveedor_id=None, bodega_id=None, stock_inicial=0
):
    codigo, nombre, descripcion, categoria, costo = datos
    cursor = con.execute(
        """INSERT INTO productos
           (codigo, nombre, descripcion, categoria_id, se_vende_por,
            unidades_por_caja, precio_compra, precio_venta, stock, stock_inicial,
            costo_inicial, bodega_preferida_id)
           VALUES (?, ?, ?, ?, 'unidad', 1, ?, 0, ?, ?, ?, ?)""",
        (
            codigo,
            nombre,
            descripcion,
            categoria,
            costo,
            stock_inicial,
            stock_inicial,
            costo,
            bodega_id,
        ),
    )
    producto_id = cursor.lastrowid
    con.execute(
        """INSERT INTO inventario_bodegas (producto_id, bodega_id, stock)
           SELECT ?, id, 0 FROM bodegas""",
        (producto_id,),
    )
    con.execute(
        """UPDATE inventario_bodegas SET stock = ?
           WHERE producto_id = ? AND bodega_id = ?""",
        (stock_inicial, producto_id, bodega_id),
    )
    if proveedor_id is not None:
        con.execute(
            """INSERT INTO proveedor_productos (proveedor_id, producto_id)
               VALUES (?, ?)""",
            (proveedor_id, producto_id),
        )
    return producto_id


def sincronizar_stock_producto(con, producto_id):
    con.execute(
        """UPDATE productos
           SET stock = COALESCE(
               (SELECT SUM(stock) FROM inventario_bodegas
                WHERE producto_id = ?), 0
           )
           WHERE id = ?""",
        (producto_id, producto_id),
    )


def filtros_fecha():
    desde = request.args.get("desde", "").strip()
    hasta = request.args.get("hasta", "").strip()
    try:
        if desde:
            fecha_valida(desde, "fecha inicial")
        if hasta:
            fecha_valida(hasta, "fecha final")
    except ValueError as error:
        abort(400, description=str(error))
    if desde and hasta and desde > hasta:
        abort(400, description="La fecha inicial debe ser anterior a la fecha final.")
    return desde, hasta


@app.template_filter("colones")
def colones(valor):
    return f"₡{valor:,.0f}"


@app.template_filter("fecha")
def fecha(valor):
    return datetime.strptime(valor, "%Y-%m-%d").strftime("%d-%m-%Y")


@app.route("/")
def inicio():
    con = db.get_db()
    productos = con.execute("SELECT COUNT(*) FROM productos").fetchone()[0]
    ventas = con.execute(
        "SELECT COUNT(*), COALESCE(SUM(total), 0) FROM ventas WHERE cancelada = 0"
    ).fetchone()
    compras = con.execute(
        "SELECT COUNT(*), COALESCE(SUM(total), 0) FROM compras WHERE cancelada = 0"
    ).fetchone()
    ultimas_ventas = con.execute(
        """SELECT v.fecha, p.nombre AS producto, v.unidades,
                  v.total
           FROM ventas v JOIN productos p ON p.id = v.producto_id
           WHERE v.cancelada = 0
           ORDER BY v.fecha DESC, v.id DESC LIMIT 10"""
    ).fetchall()
    return render_template(
        "inicio.html",
        productos=productos,
        ventas=ventas[0],
        total_ventas=ventas[1],
        compras=compras[0],
        total_compras=compras[1],
        ultimas_ventas=ultimas_ventas,
    )


@app.route("/productos", methods=["GET", "POST"])
def productos():
    con = db.get_db()
    if request.method == "POST":
        producto_form_id = request.form.get("producto_id", "").strip()
        destino_error = (
            url_for("productos", editar=producto_form_id, _anchor="registrar")
            if producto_form_id
            else url_for("productos", _anchor="registrar")
        )
        try:
            datos = datos_producto_validos(con, request.form)
            bodega_id = entero_positivo(request.form.get("bodega_id"), "Bodega")
            if con.execute(
                "SELECT 1 FROM bodegas WHERE id = ?", (bodega_id,)
            ).fetchone() is None:
                raise ValueError("Selecciona una bodega existente.")
            producto_id = producto_form_id
            if producto_id:
                producto_id = entero_positivo(producto_id, "Producto")
                actualizado = con.execute(
                    """UPDATE productos
                       SET codigo=?, nombre=?, descripcion=?, categoria_id=?,
                           se_vende_por='unidad', unidades_por_caja=1,
                           precio_compra=?, costo_inicial=?,
                           bodega_preferida_id=?
                       WHERE id=?""",
                    datos[:4]
                    + (datos[4], datos[4], bodega_id, producto_id),
                )
                if actualizado.rowcount != 1:
                    con.rollback()
                    abort(404)
                flash("Producto actualizado.", "success")
            else:
                stock_inicial = entero_no_negativo(
                    request.form.get("stock_inicial", "0"), "Stock inicial"
                )
                proveedor_id = None
                proveedor_form = request.form.get("proveedor_id", "").strip()
                if proveedor_form:
                    proveedor_id = entero_positivo(proveedor_form, "Proveedor")
                    if con.execute(
                        "SELECT 1 FROM proveedores WHERE id = ?", (proveedor_id,)
                    ).fetchone() is None:
                        raise ValueError("Selecciona un proveedor existente.")
                insertar_producto(
                    con, datos, proveedor_id, bodega_id, stock_inicial
                )
                flash("Producto agregado.", "success")
            con.commit()
        except ValueError as error:
            con.rollback()
            flash(str(error), "error")
            return redirect(destino_error)
        except sqlite3.IntegrityError:
            con.rollback()
            flash("Ese código ya está registrado. Usa uno diferente.", "error")
            return redirect(destino_error)
        return redirect(url_for("productos", _anchor="tabla-productos"))

    editar = request.args.get("editar", type=int)
    producto_editar = None
    if editar is not None:
        producto_editar = con.execute(
            f"""SELECT p.*, c.nombre AS categoria,
                       {COSTO_PROMEDIO_SQL}
               FROM productos p LEFT JOIN categorias c ON c.id = p.categoria_id
               WHERE p.id = ?""",
            (editar,),
        ).fetchone()
        if producto_editar is None:
            abort(404)
    stock_id = request.args.get("stock", type=int)
    producto_stock = None
    bodegas_producto = []
    if stock_id is not None:
        producto_stock = con.execute(
            "SELECT id, codigo, nombre FROM productos WHERE id = ?", (stock_id,)
        ).fetchone()
        if producto_stock is None:
            abort(404)
        bodegas_producto = con.execute(
            """SELECT b.id, b.nombre, COALESCE(i.stock, 0) AS stock
               FROM bodegas b
               LEFT JOIN inventario_bodegas i
                 ON i.bodega_id = b.id AND i.producto_id = ?
               ORDER BY b.nombre""",
            (stock_id,),
        ).fetchall()
    lista = con.execute(
        f"""SELECT p.*, c.nombre AS categoria, b.nombre AS bodega_preferida,
                  {COSTO_PROMEDIO_SQL},
                  (SELECT GROUP_CONCAT(b.nombre || ': ' || ib.stock, ' · ')
                   FROM inventario_bodegas ib
                   JOIN bodegas b ON b.id = ib.bodega_id
                   WHERE ib.producto_id = p.id) AS existencias_bodegas
           FROM productos p
           LEFT JOIN categorias c ON c.id = p.categoria_id
           LEFT JOIN bodegas b ON b.id = p.bodega_preferida_id
           ORDER BY p.nombre"""
    ).fetchall()
    proveedores = con.execute(
        "SELECT id, nombre FROM proveedores ORDER BY nombre"
    ).fetchall()
    bodegas = con.execute(
        "SELECT id, nombre FROM bodegas ORDER BY nombre"
    ).fetchall()
    return render_template(
        "productos.html",
        productos=lista,
        producto_editar=producto_editar,
        producto_stock=producto_stock,
        bodegas_producto=bodegas_producto,
        proveedores=proveedores,
        bodegas=bodegas,
    )


@app.post("/productos/<int:producto_id>/eliminar")
def eliminar_producto(producto_id):
    con = db.get_db()
    producto = con.execute(
        "SELECT id, stock FROM productos WHERE id = ?", (producto_id,)
    ).fetchone()
    if producto is None:
        abort(404)

    stock_bodegas = con.execute(
        "SELECT COALESCE(SUM(stock), 0) FROM inventario_bodegas WHERE producto_id = ?",
        (producto_id,),
    ).fetchone()[0]
    movimientos = con.execute(
        """SELECT
               (SELECT COUNT(*) FROM ventas WHERE producto_id = ?) +
               (SELECT COUNT(*) FROM compras WHERE producto_id = ?) +
               (SELECT COUNT(*) FROM ajustes_stock WHERE producto_id = ?)""",
        (producto_id, producto_id, producto_id),
    ).fetchone()[0]
    if producto["stock"] != 0 or stock_bodegas != 0:
        flash(
            "No se puede eliminar: primero deja el stock en cero en todas las bodegas.",
            "error",
        )
        return redirect(url_for("productos", _anchor="tabla-productos"))
    if movimientos:
        flash(
            "No se puede eliminar: el producto tiene historial de entradas, salidas o ajustes.",
            "error",
        )
        return redirect(url_for("productos", _anchor="tabla-productos"))

    with con:
        con.execute(
            "DELETE FROM proveedor_productos WHERE producto_id = ?", (producto_id,)
        )
        con.execute(
            "DELETE FROM inventario_bodegas WHERE producto_id = ?", (producto_id,)
        )
        con.execute("DELETE FROM productos WHERE id = ?", (producto_id,))
    flash("Producto eliminado.", "success")
    return redirect(url_for("productos", _anchor="tabla-productos"))


@app.post("/productos/<int:producto_id>/stock")
def cambiar_stock(producto_id):
    con = db.get_db()
    try:
        bodega_id = entero_positivo(request.form.get("bodega_id"), "Bodega")
        stock_nuevo = entero_no_negativo(request.form.get("stock"), "Stock")
        motivo = request.form.get("motivo", "").strip()
        if not motivo:
            raise ValueError("Indica el motivo del ajuste de stock.")
        if con.execute(
            "SELECT 1 FROM productos WHERE id = ?", (producto_id,)
        ).fetchone() is None:
            abort(404)
        if con.execute(
            "SELECT 1 FROM bodegas WHERE id = ?", (bodega_id,)
        ).fetchone() is None:
            raise ValueError("Selecciona una bodega válida.")

        with con:
            actual = con.execute(
                """SELECT stock FROM inventario_bodegas
                   WHERE producto_id = ? AND bodega_id = ?""",
                (producto_id, bodega_id),
            ).fetchone()
            stock_anterior = actual["stock"] if actual else 0
            con.execute(
                """INSERT INTO inventario_bodegas (producto_id, bodega_id, stock)
                   VALUES (?, ?, ?)
                   ON CONFLICT(producto_id, bodega_id)
                   DO UPDATE SET stock = excluded.stock""",
                (producto_id, bodega_id, stock_nuevo),
            )
            sincronizar_stock_producto(con, producto_id)
            con.execute(
                """INSERT INTO ajustes_stock
                   (producto_id, bodega_id, fecha, stock_anterior, stock_nuevo, motivo)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    producto_id,
                    bodega_id,
                    date.today().isoformat(),
                    stock_anterior,
                    stock_nuevo,
                    motivo,
                ),
            )
    except ValueError as error:
        flash(str(error), "error")
        return redirect(
            url_for("productos", stock=producto_id, _anchor="cambiar-stock")
        )
    flash("Stock actualizado y ajuste guardado.", "success")
    return redirect(url_for("productos", _anchor="tabla-productos"))


@app.route("/proveedores", methods=["GET", "POST"])
def proveedores():
    con = db.get_db()
    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        proveedor_id = request.form.get("proveedor_id", "").strip()
        if not nombre:
            flash("El nombre del proveedor es obligatorio.", "error")
            return redirect(url_for("proveedores"))
        try:
            producto_ids = sorted({
                entero_positivo(producto_id, "Producto")
                for producto_id in request.form.getlist("producto_ids")
            })
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("proveedores"))
        datos = (
            nombre,
            request.form.get("telefono", "").strip(),
            request.form.get("correo", "").strip(),
            request.form.get("direccion", "").strip(),
        )
        try:
            with con:
                if proveedor_id:
                    proveedor_id = entero_positivo(proveedor_id, "Proveedor")
                    actualizado = con.execute(
                        """UPDATE proveedores
                           SET nombre=?, telefono=?, correo=?, direccion=?
                           WHERE id=?""",
                        datos + (proveedor_id,),
                    )
                    if actualizado.rowcount != 1:
                        abort(404)
                    con.execute(
                        "DELETE FROM proveedor_productos WHERE proveedor_id = ?",
                        (proveedor_id,),
                    )
                    mensaje = "Proveedor actualizado."
                else:
                    cursor = con.execute(
                        """INSERT INTO proveedores
                           (nombre, telefono, correo, direccion)
                           VALUES (?, ?, ?, ?)""",
                        datos,
                    )
                    proveedor_id = cursor.lastrowid
                    mensaje = "Proveedor agregado."
                con.executemany(
                    """INSERT INTO proveedor_productos (proveedor_id, producto_id)
                       VALUES (?, ?)""",
                    [(proveedor_id, producto_id) for producto_id in producto_ids],
                )
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("proveedores"))
        except sqlite3.IntegrityError:
            flash("Verifica que los productos seleccionados existan.", "error")
            return redirect(url_for("proveedores"))
        flash(mensaje, "success")
        return redirect(url_for("proveedores"))

    editar = request.args.get("editar", type=int)
    proveedor_editar = None
    productos_asociados = set()
    if editar is not None:
        proveedor_editar = con.execute(
            "SELECT * FROM proveedores WHERE id = ?", (editar,)
        ).fetchone()
        if proveedor_editar is None:
            abort(404)
        productos_asociados = {
            row["producto_id"]
            for row in con.execute(
                "SELECT producto_id FROM proveedor_productos WHERE proveedor_id = ?",
                (editar,),
            ).fetchall()
        }
    catalogo = con.execute(
        "SELECT id, codigo, nombre FROM productos ORDER BY nombre"
    ).fetchall()
    lista = con.execute(
        """SELECT pr.*,
                  GROUP_CONCAT(p.nombre, ', ') AS productos
           FROM proveedores pr
           LEFT JOIN proveedor_productos pp ON pp.proveedor_id = pr.id
           LEFT JOIN productos p ON p.id = pp.producto_id
           GROUP BY pr.id
           ORDER BY pr.nombre"""
    ).fetchall()
    return render_template(
        "proveedores.html",
        proveedores=lista,
        proveedor_editar=proveedor_editar,
        productos=catalogo,
        productos_asociados=productos_asociados,
    )


@app.post("/proveedores/<int:proveedor_id>/eliminar")
def eliminar_proveedor(proveedor_id):
    con = db.get_db()
    proveedor = con.execute(
        "SELECT id FROM proveedores WHERE id = ?", (proveedor_id,)
    ).fetchone()
    if proveedor is None:
        abort(404)
    compras_asociadas = con.execute(
        "SELECT COUNT(*) FROM compras WHERE proveedor_id = ?", (proveedor_id,)
    ).fetchone()[0]
    if compras_asociadas:
        flash(
            "No se puede eliminar: el proveedor tiene historial de entradas.",
            "error",
        )
        return redirect(url_for("proveedores"))

    with con:
        con.execute(
            "DELETE FROM proveedor_productos WHERE proveedor_id = ?", (proveedor_id,)
        )
        con.execute("DELETE FROM proveedores WHERE id = ?", (proveedor_id,))
    flash("Proveedor eliminado.", "success")
    return redirect(url_for("proveedores"))


@app.route("/bodegas", methods=["GET", "POST"])
def bodegas():
    con = db.get_db()
    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        bodega_id = request.form.get("bodega_id", "").strip()
        if not nombre:
            flash("El nombre de la bodega es obligatorio.", "error")
            return redirect(url_for("bodegas"))
        datos = (
            nombre,
            request.form.get("direccion", "").strip(),
            request.form.get("telefono", "").strip(),
            request.form.get("descripcion", "").strip(),
        )
        try:
            if bodega_id:
                bodega_id = entero_positivo(bodega_id, "Bodega")
                actualizado = con.execute(
                    """UPDATE bodegas
                       SET nombre=?, direccion=?, telefono=?, descripcion=?
                       WHERE id=?""",
                    datos + (bodega_id,),
                )
                if actualizado.rowcount != 1:
                    abort(404)
                mensaje = "Bodega actualizada."
            else:
                cursor = con.execute(
                    """INSERT INTO bodegas (nombre, direccion, telefono, descripcion)
                       VALUES (?, ?, ?, ?)""",
                    datos,
                )
                bodega_id = cursor.lastrowid
                mensaje = "Bodega agregada."
            con.execute(
                """INSERT OR IGNORE INTO inventario_bodegas
                   (producto_id, bodega_id, stock)
                   SELECT id, ?, 0 FROM productos""",
                (bodega_id,),
            )
            con.commit()
        except ValueError as error:
            con.rollback()
            flash(str(error), "error")
            return redirect(url_for("bodegas"))
        except sqlite3.IntegrityError:
            con.rollback()
            flash("Ya existe una bodega con ese nombre.", "error")
            return redirect(url_for("bodegas"))
        flash(mensaje, "success")
        return redirect(url_for("bodegas"))

    editar = request.args.get("editar", type=int)
    bodega_editar = None
    if editar is not None:
        bodega_editar = con.execute(
            "SELECT * FROM bodegas WHERE id = ?", (editar,)
        ).fetchone()
        if bodega_editar is None:
            abort(404)
    lista = con.execute(
        """SELECT b.*,
                  COUNT(DISTINCT CASE WHEN ib.stock > 0 THEN ib.producto_id END)
                    AS productos_con_stock,
                  COALESCE(SUM(ib.stock), 0) AS unidades
           FROM bodegas b
           LEFT JOIN inventario_bodegas ib ON ib.bodega_id = b.id
           GROUP BY b.id
           ORDER BY b.nombre"""
    ).fetchall()
    return render_template(
        "bodegas.html", bodegas=lista, bodega_editar=bodega_editar
    )


@app.route("/ventas", methods=["GET", "POST"])
def ventas():
    con = db.get_db()
    if request.method == "POST":
        try:
            producto_id = entero_positivo(
                request.form.get("producto_id"), "Producto"
            )
            bodega_id = entero_positivo(request.form.get("bodega_id"), "Bodega")
            cantidad = entero_positivo(request.form.get("cantidad"), "Cantidad")
            precio = precio_valido(
                request.form.get("precio_unitario"), "Precio por unidad"
            )
            fecha_movimiento = fecha_valida(
                request.form.get("fecha") or date.today().isoformat()
            )
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("ventas", _anchor="registrar"))

        producto = con.execute(
            "SELECT * FROM productos WHERE id = ?", (producto_id,)
        ).fetchone()
        inventario = con.execute(
            """SELECT stock FROM inventario_bodegas
               WHERE producto_id = ? AND bodega_id = ?""",
            (producto_id, bodega_id),
        ).fetchone()
        if producto is None or inventario is None:
            flash("Selecciona un producto y una bodega existentes.", "error")
            return redirect(url_for("ventas", _anchor="registrar"))
        presentacion = "unidad"
        por_presentacion = 1
        unidades = cantidad
        if inventario["stock"] < unidades:
            flash(
                f"Inventario insuficiente en esa bodega. Hay {inventario['stock']} unidades "
                f"disponibles y se necesitan {unidades}.",
                "error",
            )
            return redirect(url_for("ventas", _anchor="registrar"))
        total = round(unidades * precio, 2)
        try:
            with con:
                actualizacion = con.execute(
                    """UPDATE inventario_bodegas SET stock = stock - ?
                       WHERE producto_id = ? AND bodega_id = ? AND stock >= ?""",
                    (unidades, producto_id, bodega_id, unidades),
                )
                if actualizacion.rowcount != 1:
                    raise ValueError(
                        "El inventario cambió; verifica el stock de la bodega e intenta de nuevo."
                    )
                sincronizar_stock_producto(con, producto_id)
                con.execute(
                    """INSERT INTO ventas
                       (fecha, producto_id, cantidad, precio_unitario, total,
                        presentacion, unidades_por_presentacion, unidades, bodega_id)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        fecha_movimiento,
                        producto_id,
                        cantidad,
                        precio,
                        total,
                        presentacion,
                        por_presentacion,
                        unidades,
                        bodega_id,
                    ),
                )
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("ventas", _anchor="registrar"))
        flash("Salida registrada y stock actualizado.", "success")
        return redirect(url_for("ventas"))

    desde, hasta = filtros_fecha()
    condiciones = ["v.cancelada = 0"]
    parametros = []
    if desde:
        condiciones.append("v.fecha >= ?")
        parametros.append(desde)
    if hasta:
        condiciones.append("v.fecha <= ?")
        parametros.append(hasta)
    historial = con.execute(
        """SELECT v.*, p.codigo, p.nombre AS producto, b.nombre AS bodega,
                  CASE
                    WHEN v.presentacion = 'caja'
                         AND v.unidades_por_presentacion > 0
                    THEN v.precio_unitario * 1.0 / v.unidades_por_presentacion
                    ELSE v.precio_unitario
                  END AS precio_por_unidad
           FROM ventas v JOIN productos p ON p.id = v.producto_id
           JOIN bodegas b ON b.id = v.bodega_id
           WHERE """ + " AND ".join(condiciones) +
        " ORDER BY v.fecha DESC, v.id DESC",
        parametros,
    ).fetchall()
    productos_disponibles = con.execute(
        f"""SELECT p.id, p.codigo, p.nombre, {COSTO_PROMEDIO_SQL}
           FROM productos p ORDER BY p.nombre"""
    ).fetchall()
    bodegas_disponibles = con.execute(
        "SELECT id, nombre FROM bodegas ORDER BY nombre"
    ).fetchall()
    existencias = con.execute(
        "SELECT producto_id, bodega_id, stock FROM inventario_bodegas"
    ).fetchall()
    stock_por_producto = {}
    for existencia in existencias:
        stock_por_producto.setdefault(existencia["producto_id"], {})[
            str(existencia["bodega_id"])
        ] = existencia["stock"]
    productos_venta = []
    for producto in productos_disponibles:
        datos_producto = dict(producto)
        datos_producto["stock_bodegas"] = stock_por_producto.get(
            producto["id"], {}
        )
        productos_venta.append(datos_producto)
    return render_template(
        "ventas.html",
        ventas=historial,
        productos=productos_venta,
        bodegas=bodegas_disponibles,
        desde=desde,
        hasta=hasta,
    )


@app.post("/ventas/<int:venta_id>/eliminar")
def eliminar_venta(venta_id):
    con = db.get_db()
    venta = con.execute(
        """SELECT producto_id, bodega_id, unidades
           FROM ventas WHERE id = ? AND cancelada = 0""",
        (venta_id,),
    ).fetchone()
    if venta is None:
        abort(404)
    if venta["bodega_id"] is None:
        flash("No se puede eliminar: la salida no tiene una bodega asociada.", "error")
        return redirect(url_for("ventas", _anchor="historial"))

    try:
        with con:
            con.execute(
                """INSERT INTO inventario_bodegas (producto_id, bodega_id, stock)
                   VALUES (?, ?, ?)
                   ON CONFLICT(producto_id, bodega_id)
                   DO UPDATE SET stock = stock + excluded.stock""",
                (venta["producto_id"], venta["bodega_id"], venta["unidades"]),
            )
            sincronizar_stock_producto(con, venta["producto_id"])
            actualizada = con.execute(
                """UPDATE ventas SET cancelada = 1
                   WHERE id = ? AND cancelada = 0""",
                (venta_id,),
            )
            if actualizada.rowcount != 1:
                raise ValueError("La salida ya fue anulada.")
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("ventas", _anchor="historial"))

    flash("Salida anulada del historial activo y stock restaurado.", "success")
    return redirect(url_for("ventas", _anchor="historial"))


@app.post("/compras/productos")
def crear_producto_compra():
    con = db.get_db()
    try:
        proveedor_id = entero_positivo(
            request.form.get("proveedor_id"), "Proveedor"
        )
        bodega_id = entero_positivo(request.form.get("bodega_id"), "Bodega")
        if con.execute(
            "SELECT 1 FROM proveedores WHERE id = ?", (proveedor_id,)
        ).fetchone() is None:
            raise ValueError("Selecciona un proveedor existente.")
        if con.execute(
            "SELECT 1 FROM bodegas WHERE id = ?", (bodega_id,)
        ).fetchone() is None:
            raise ValueError("Selecciona una bodega existente.")
        datos = datos_producto_validos(con, request.form)
        with con:
            producto_id = insertar_producto(
                con, datos, proveedor_id, bodega_id, 0
            )
        return jsonify(
            {
                "id": producto_id,
                "codigo": datos[0],
                "nombre": datos[1],
                "costo_promedio": datos[4],
                "proveedor_id": proveedor_id,
            }
        ), 201
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    except sqlite3.IntegrityError:
        con.rollback()
        return jsonify(
            {"error": "Ese código ya está registrado. Usa uno diferente."}
        ), 409


@app.route("/compras", methods=["GET", "POST"])
def compras():
    con = db.get_db()
    if request.method == "POST":
        try:
            producto_id = entero_positivo(
                request.form.get("producto_id"), "Producto"
            )
            proveedor_id = entero_positivo(
                request.form.get("proveedor_id"), "Proveedor"
            )
            bodega_id = entero_positivo(request.form.get("bodega_id"), "Bodega")
            cantidad = entero_positivo(request.form.get("cantidad"), "Cantidad")
            precio = precio_valido(
                request.form.get("precio_unitario"), "Precio por unidad"
            )
            fecha_movimiento = fecha_valida(
                request.form.get("fecha") or date.today().isoformat()
            )
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("compras", _anchor="registrar"))

        producto = con.execute(
            "SELECT * FROM productos WHERE id = ?", (producto_id,)
        ).fetchone()
        proveedor = con.execute(
            "SELECT id FROM proveedores WHERE id = ?", (proveedor_id,)
        ).fetchone()
        bodega = con.execute(
            "SELECT id FROM bodegas WHERE id = ?", (bodega_id,)
        ).fetchone()
        proveedor_lleva_producto = con.execute(
            """SELECT 1 FROM proveedor_productos
               WHERE proveedor_id = ? AND producto_id = ?""",
            (proveedor_id, producto_id),
        ).fetchone()
        if producto is None or proveedor is None or bodega is None:
            flash("Selecciona un producto, proveedor y bodega existentes.", "error")
            return redirect(url_for("compras", _anchor="registrar"))
        if proveedor_lleva_producto is None:
            flash("Ese proveedor no tiene asignado el producto seleccionado.", "error")
            return redirect(url_for("compras", _anchor="registrar"))
        unidades_por_caja = 1
        unidades = cantidad
        total = round(unidades * precio, 2)
        with con:
            con.execute(
                """INSERT INTO compras
                   (fecha, producto_id, proveedor_id, cajas, unidades_por_caja,
                    unidades, precio_unitario, total, bodega_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    fecha_movimiento,
                    producto_id,
                    proveedor_id,
                    cantidad,
                    unidades_por_caja,
                    unidades,
                    precio,
                    total,
                    bodega_id,
                ),
            )
            con.execute(
                """INSERT INTO inventario_bodegas (producto_id, bodega_id, stock)
                   VALUES (?, ?, ?)
                   ON CONFLICT(producto_id, bodega_id)
                   DO UPDATE SET stock = stock + excluded.stock""",
                (producto_id, bodega_id, unidades),
            )
            con.execute(
                "UPDATE productos SET stock = stock + ? WHERE id = ?",
                (unidades, producto_id),
            )
        flash("Entrada registrada y stock actualizado.", "success")
        return redirect(url_for("compras"))

    desde, hasta = filtros_fecha()
    condiciones = ["c.cancelada = 0"]
    parametros = []
    if desde:
        condiciones.append("c.fecha >= ?")
        parametros.append(desde)
    if hasta:
        condiciones.append("c.fecha <= ?")
        parametros.append(hasta)
    historial = con.execute(
        """SELECT c.*, p.codigo, p.nombre AS producto, pr.nombre AS proveedor,
                  b.nombre AS bodega
           FROM compras c
           JOIN productos p ON p.id = c.producto_id
           JOIN proveedores pr ON pr.id = c.proveedor_id
           JOIN bodegas b ON b.id = c.bodega_id
           WHERE """ + " AND ".join(condiciones) +
        " ORDER BY c.fecha DESC, c.id DESC",
        parametros,
    ).fetchall()
    productos_disponibles = con.execute(
        f"""SELECT p.id, p.codigo, p.nombre, {COSTO_PROMEDIO_SQL},
                   GROUP_CONCAT(pp.proveedor_id) AS proveedores_ids
           FROM productos p
           LEFT JOIN proveedor_productos pp ON pp.producto_id = p.id
           GROUP BY p.id
           ORDER BY p.nombre"""
    ).fetchall()
    proveedores_disponibles = con.execute(
        "SELECT id, nombre FROM proveedores ORDER BY nombre"
    ).fetchall()
    bodegas_disponibles = con.execute(
        "SELECT id, nombre FROM bodegas ORDER BY nombre"
    ).fetchall()
    return render_template(
        "compras.html",
        compras=historial,
        productos=productos_disponibles,
        proveedores=proveedores_disponibles,
        bodegas=bodegas_disponibles,
        desde=desde,
        hasta=hasta,
    )


@app.post("/compras/<int:compra_id>/eliminar")
def eliminar_compra(compra_id):
    con = db.get_db()
    compra = con.execute(
        """SELECT producto_id, bodega_id, unidades
           FROM compras WHERE id = ? AND cancelada = 0""",
        (compra_id,),
    ).fetchone()
    if compra is None:
        abort(404)
    if compra["bodega_id"] is None:
        flash("No se puede eliminar: la entrada no tiene una bodega asociada.", "error")
        return redirect(url_for("compras", _anchor="historial"))

    inventario = con.execute(
        """SELECT stock FROM inventario_bodegas
           WHERE producto_id = ? AND bodega_id = ?""",
        (compra["producto_id"], compra["bodega_id"]),
    ).fetchone()
    if inventario is None or inventario["stock"] < compra["unidades"]:
        flash(
            "No se puede eliminar: el stock actual de esa bodega es insuficiente para revertir la compra.",
            "error",
        )
        return redirect(url_for("compras", _anchor="historial"))

    try:
        with con:
            actualizacion = con.execute(
                """UPDATE inventario_bodegas SET stock = stock - ?
                   WHERE producto_id = ? AND bodega_id = ? AND stock >= ?""",
                (
                    compra["unidades"],
                    compra["producto_id"],
                    compra["bodega_id"],
                    compra["unidades"],
                ),
            )
            if actualizacion.rowcount != 1:
                raise ValueError(
                    "El stock cambió; verifica el inventario de la bodega e intenta de nuevo."
                )
            sincronizar_stock_producto(con, compra["producto_id"])
            actualizada = con.execute(
                """UPDATE compras SET cancelada = 1
                   WHERE id = ? AND cancelada = 0""",
                (compra_id,),
            )
            if actualizada.rowcount != 1:
                raise ValueError("La entrada ya fue anulada.")
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("compras", _anchor="historial"))

    flash("Entrada anulada del historial activo y stock actualizado.", "success")
    return redirect(url_for("compras", _anchor="historial"))


if __name__ == "__main__":
    app.run(debug=True)
