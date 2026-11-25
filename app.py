from datetime import datetime
from flask import Flask, render_template
import db

app = Flask(__name__)
app.teardown_appcontext(db.close_db)
db.init_db()


# ---------- Filtros para mostrar datos con el formato del diseño ----------
@app.template_filter("colones")
def colones(valor):
    return f"₡{valor:,.0f}"                      # 10000 -> ₡10,000


@app.template_filter("fecha")
def fecha(valor):
    return datetime.strptime(valor, "%Y-%m-%d").strftime("%d-%m-%Y")


# ---------- Inicio ----------
@app.route("/")
def inicio():
    con = db.get_db()
    productos = con.execute("SELECT COUNT(*) FROM productos").fetchone()[0]
    ventas = con.execute("SELECT COUNT(*) FROM ventas WHERE cancelada = 0").fetchone()[0]
    compras = con.execute("SELECT COUNT(*) FROM compras WHERE cancelada = 0").fetchone()[0]
    ultimas_ventas = con.execute(
        """SELECT v.fecha, p.nombre AS producto, v.cantidad, v.total
           FROM ventas v JOIN productos p ON p.id = v.producto_id
           WHERE v.cancelada = 0
           ORDER BY v.fecha DESC, v.id DESC LIMIT 10"""
    ).fetchall()
    return render_template(
        "inicio.html",
        productos=productos, ventas=ventas, compras=compras,
        ultimas_ventas=ultimas_ventas,
    )


# ---------- Páginas pendientes (las vamos reemplazando una por una) ----------
for ruta, titulo in [("productos", "Productos"), ("proveedores", "Proveedores"),
                     ("ventas", "Ventas"), ("compras", "Compras")]:
    app.add_url_rule(f"/{ruta}", ruta,
                     lambda t=titulo: render_template("pendiente.html", titulo=t))


if __name__ == "__main__":
    app.run(debug=True)
