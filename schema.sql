-- Categorías: se crean desde la pantalla de productos si no existen
CREATE TABLE IF NOT EXISTS categorias (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS bodegas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL UNIQUE,
    direccion TEXT,
    telefono TEXT,
    descripcion TEXT
);

CREATE TABLE IF NOT EXISTS proveedores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    telefono TEXT,
    correo TEXT,
    direccion TEXT
);

CREATE TABLE IF NOT EXISTS proveedor_productos (
    proveedor_id INTEGER NOT NULL REFERENCES proveedores(id),
    producto_id INTEGER NOT NULL REFERENCES productos(id),
    PRIMARY KEY (proveedor_id, producto_id)
);

CREATE TABLE IF NOT EXISTS productos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL UNIQUE,
    nombre TEXT NOT NULL,
    descripcion TEXT,
    categoria_id INTEGER REFERENCES categorias(id),
    se_vende_por TEXT NOT NULL DEFAULT 'unidad' CHECK (se_vende_por IN ('unidad', 'caja')),
    unidades_por_caja INTEGER,              -- solo si viene en cajas
    precio_compra REAL NOT NULL DEFAULT 0,
    precio_venta REAL NOT NULL DEFAULT 0,
    stock INTEGER NOT NULL DEFAULT 0        -- siempre en unidades
);

CREATE TABLE IF NOT EXISTS inventario_bodegas (
    producto_id INTEGER NOT NULL REFERENCES productos(id),
    bodega_id INTEGER NOT NULL REFERENCES bodegas(id),
    stock INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0),
    PRIMARY KEY (producto_id, bodega_id)
);

CREATE TABLE IF NOT EXISTS ajustes_stock (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    producto_id INTEGER NOT NULL REFERENCES productos(id),
    bodega_id INTEGER NOT NULL REFERENCES bodegas(id),
    fecha TEXT NOT NULL,
    stock_anterior INTEGER NOT NULL,
    stock_nuevo INTEGER NOT NULL,
    motivo TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ventas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL,                    -- formato AAAA-MM-DD
    producto_id INTEGER NOT NULL REFERENCES productos(id),
    cantidad INTEGER NOT NULL,              -- unidades de venta (unidades o cajas)
    precio_unitario REAL NOT NULL,
    total REAL NOT NULL,
    presentacion TEXT NOT NULL DEFAULT 'unidad',
    unidades_por_presentacion INTEGER NOT NULL DEFAULT 1,
    unidades INTEGER NOT NULL DEFAULT 0,    -- unidades descontadas del inventario
    bodega_id INTEGER REFERENCES bodegas(id),
    cancelada INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS compras (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL,
    producto_id INTEGER NOT NULL REFERENCES productos(id),
    proveedor_id INTEGER NOT NULL REFERENCES proveedores(id),
    cajas INTEGER NOT NULL DEFAULT 1,
    unidades_por_caja INTEGER NOT NULL DEFAULT 1,
    unidades INTEGER NOT NULL,              -- cajas x unidades_por_caja
    precio_unitario REAL NOT NULL DEFAULT 0,
    total REAL NOT NULL DEFAULT 0,
    bodega_id INTEGER REFERENCES bodegas(id),
    cancelada INTEGER NOT NULL DEFAULT 0
);
