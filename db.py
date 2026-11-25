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
    with open(os.path.join(BASE_DIR, "schema.sql"), encoding="utf-8") as f:
        con.executescript(f.read())
    con.close()
