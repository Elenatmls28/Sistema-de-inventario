import math
import os
import secrets
import sqlite3
from datetime import date, datetime

from flask import Flask, abort, flash, redirect, render_template, request, url_for

import db

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32)
app.teardown_appcontext(db.close_db)
db.init_db()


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
        """SELECT v.fecha, p.nombre AS producto, v.cantidad, v.presentacion,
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
        try:
            codigo = request.form.get("codigo", "").strip()
            nombre = request.form.get("nombre", "").strip()
            if not codigo or not nombre:
                raise ValueError("El código y el nombre son obligatorios.")
            presentacion = request.form.get("se_vende_por", "unidad")
            if presentacion not in ("unidad", "caja"):
                raise ValueError("Selecciona una presentación válida.")
            unidades_caja = None
            if presentacion == "caja":
                unidades_caja = entero_positivo(
                    request.form.get("unidades_por_caja"), "Unidades por caja"
                )
            compra = precio_valido(
                request.form.get("precio_compra"), "Precio de compra"
            )
            venta = precio_valido(
                request.form.get("precio_venta"), "Precio de venta"
            )
            producto_id = request.form.get("producto_id", "").strip()
            cat_id = categoria_id(con, request.form.get("categoria", ""))
            datos = (
                codigo,
                nombre,
                request.form.get("descripcion", "").strip(),
                cat_id,
                presentacion,
                unidades_caja,
                compra,
                venta,
            )
            if producto_id:
                producto_id = entero_positivo(producto_id, "Producto")
                actualizado = con.execute(
                    """UPDATE productos
                       SET codigo=?, nombre=?, descripcion=?, categoria_id=?,
                           se_vende_por=?, unidades_por_caja=?, precio_compra=?,
                           precio_venta=?
                       WHERE id=?""",
                    datos + (producto_id,),
                )
                if actualizado.rowcount != 1:
                    con.rollback()
                    abort(404)
                flash("Producto actualizado.", "success")
            else:
                con.execute(
                    """INSERT INTO productos
                       (codigo, nombre, descripcion, categoria_id, se_vende_por,
                        unidades_por_caja, precio_compra, precio_venta)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    datos,
                )
                flash("Producto agregado.", "success")
            con.commit()
        except ValueError as error:
            con.rollback()
            flash(str(error), "error")
        except sqlite3.IntegrityError:
            con.rollback()
            flash("Ese código ya está registrado. Usa uno diferente.", "error")
        return redirect(url_for("productos"))

    editar = request.args.get("editar", type=int)
    producto_editar = None
    if editar is not None:
        producto_editar = con.execute(
            """SELECT p.*, c.nombre AS categoria
               FROM productos p LEFT JOIN categorias c ON c.id = p.categoria_id
               WHERE p.id = ?""",
            (editar,),
        ).fetchone()
        if producto_editar is None:
            abort(404)
    lista = con.execute(
        """SELECT p.*, c.nombre AS categoria
           FROM productos p LEFT JOIN categorias c ON c.id = p.categoria_id
           ORDER BY p.nombre"""
    ).fetchall()
    return render_template(
        "productos.html", productos=lista, producto_editar=producto_editar
    )


@app.route("/proveedores", methods=["GET", "POST"])
def proveedores():
    con = db.get_db()
    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        proveedor_id = request.form.get("proveedor_id", "").strip()
        if not nombre:
            flash("El nombre del proveedor es obligatorio.", "error")
            return redirect(url_for("proveedores"))
        datos = (
            nombre,
            request.form.get("telefono", "").strip(),
            request.form.get("correo", "").strip(),
            request.form.get("direccion", "").strip(),
        )
        if proveedor_id:
            try:
                proveedor_id = entero_positivo(proveedor_id, "Proveedor")
            except ValueError as error:
                flash(str(error), "error")
                return redirect(url_for("proveedores"))
            actualizado = con.execute(
                """UPDATE proveedores SET nombre=?, telefono=?, correo=?, direccion=?
                   WHERE id=?""",
                datos + (proveedor_id,),
            )
            if actualizado.rowcount != 1:
                con.rollback()
                abort(404)
            flash("Proveedor actualizado.", "success")
        else:
            con.execute(
                """INSERT INTO proveedores (nombre, telefono, correo, direccion)
                   VALUES (?, ?, ?, ?)""",
                datos,
            )
            flash("Proveedor agregado.", "success")
        con.commit()
        return redirect(url_for("proveedores"))

    editar = request.args.get("editar", type=int)
    proveedor_editar = None
    if editar is not None:
        proveedor_editar = con.execute(
            "SELECT * FROM proveedores WHERE id = ?", (editar,)
        ).fetchone()
        if proveedor_editar is None:
            abort(404)
    lista = con.execute("SELECT * FROM proveedores ORDER BY nombre").fetchall()
    return render_template(
        "proveedores.html",
        proveedores=lista,
        proveedor_editar=proveedor_editar,
    )


@app.route("/ventas", methods=["GET", "POST"])
def ventas():
    con = db.get_db()
    if request.method == "POST":
        try:
            producto_id = entero_positivo(
                request.form.get("producto_id"), "Producto"
            )
            cantidad = entero_positivo(request.form.get("cantidad"), "Cantidad")
            fecha_movimiento = fecha_valida(
                request.form.get("fecha") or date.today().isoformat()
            )
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("ventas", _anchor="registrar"))

        producto = con.execute(
            "SELECT * FROM productos WHERE id = ?", (producto_id,)
        ).fetchone()
        if producto is None:
            flash("El producto seleccionado no existe.", "error")
            return redirect(url_for("ventas", _anchor="registrar"))
        presentacion = producto["se_vende_por"]
        por_presentacion = (
            producto["unidades_por_caja"] or 1
            if presentacion == "caja"
            else 1
        )
        unidades = cantidad * por_presentacion
        if producto["stock"] < unidades:
            flash(
                f"Inventario insuficiente. Hay {producto['stock']} unidades "
                f"disponibles y se necesitan {unidades}.",
                "error",
            )
            return redirect(url_for("ventas", _anchor="registrar"))
        precio = producto["precio_venta"]
        total = round(cantidad * precio, 2)
        try:
            with con:
                actualizacion = con.execute(
                    """UPDATE productos SET stock = stock - ?
                       WHERE id = ? AND stock >= ?""",
                    (unidades, producto_id, unidades),
                )
                if actualizacion.rowcount != 1:
                    raise ValueError("El inventario cambió; verifica el stock e intenta de nuevo.")
                con.execute(
                    """INSERT INTO ventas
                       (fecha, producto_id, cantidad, precio_unitario, total,
                        presentacion, unidades_por_presentacion, unidades)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        fecha_movimiento,
                        producto_id,
                        cantidad,
                        precio,
                        total,
                        presentacion,
                        por_presentacion,
                        unidades,
                    ),
                )
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("ventas", _anchor="registrar"))
        flash("Venta registrada y stock actualizado.", "success")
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
        """SELECT v.*, p.codigo, p.nombre AS producto
           FROM ventas v JOIN productos p ON p.id = v.producto_id
           WHERE """ + " AND ".join(condiciones) +
        " ORDER BY v.fecha DESC, v.id DESC",
        parametros,
    ).fetchall()
    productos_disponibles = con.execute(
        """SELECT id, codigo, nombre, stock, se_vende_por, unidades_por_caja,
                  precio_venta
           FROM productos ORDER BY nombre"""
    ).fetchall()
    return render_template(
        "ventas.html",
        ventas=historial,
        productos=productos_disponibles,
        desde=desde,
        hasta=hasta,
    )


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
            cantidad = entero_positivo(request.form.get("cantidad"), "Cantidad")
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
        if producto is None or proveedor is None:
            flash("Selecciona un producto y un proveedor existentes.", "error")
            return redirect(url_for("compras", _anchor="registrar"))
        unidades_por_caja = (
            producto["unidades_por_caja"] or 1
            if producto["se_vende_por"] == "caja"
            else 1
        )
        unidades = cantidad * unidades_por_caja
        precio = producto["precio_compra"]
        total = round(unidades * precio, 2)
        with con:
            con.execute(
                """INSERT INTO compras
                   (fecha, producto_id, proveedor_id, cajas, unidades_por_caja,
                    unidades, precio_unitario, total)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    fecha_movimiento,
                    producto_id,
                    proveedor_id,
                    cantidad,
                    unidades_por_caja,
                    unidades,
                    precio,
                    total,
                ),
            )
            con.execute(
                "UPDATE productos SET stock = stock + ? WHERE id = ?",
                (unidades, producto_id),
            )
        flash("Compra registrada y stock actualizado.", "success")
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
        """SELECT c.*, p.codigo, p.nombre AS producto, pr.nombre AS proveedor
           FROM compras c
           JOIN productos p ON p.id = c.producto_id
           JOIN proveedores pr ON pr.id = c.proveedor_id
           WHERE """ + " AND ".join(condiciones) +
        " ORDER BY c.fecha DESC, c.id DESC",
        parametros,
    ).fetchall()
    productos_disponibles = con.execute(
        """SELECT id, codigo, nombre, stock, se_vende_por, unidades_por_caja
           FROM productos ORDER BY nombre"""
    ).fetchall()
    proveedores_disponibles = con.execute(
        "SELECT id, nombre FROM proveedores ORDER BY nombre"
    ).fetchall()
    return render_template(
        "compras.html",
        compras=historial,
        productos=productos_disponibles,
        proveedores=proveedores_disponibles,
        desde=desde,
        hasta=hasta,
    )


if __name__ == "__main__":
    app.run(debug=True)
