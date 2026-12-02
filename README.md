# Sistema de inventario

Aplicación para registrar productos, proveedores, compras y ventas. Está hecha
con Flask y SQLite; el inventario se guarda como unidades disponibles.

## Requisitos

- Python 3.10 o posterior.
- Git para guardar y sincronizar cambios con GitHub.

## Instalar y ejecutar en Windows

Abre PowerShell en la carpeta del proyecto y ejecuta:

```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

Visita <http://127.0.0.1:5000>. Mantén abierta la terminal mientras utilizas
la aplicación; pulsa `Ctrl+C` para detenerla.

Si PowerShell no permite activar el entorno virtual, puedes saltarte la
activación y ejecutar estos comandos:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe app.py
```

Los datos de ejemplo son opcionales:

```powershell
python datos_ejemplo.py
```

Este comando solo carga los ejemplos cuando aún no hay productos.

## Cómo usar el sistema

1. En **Productos**, registra código, nombre, descripción, categoría y precios.
   Usa la barra de búsqueda para encontrar productos por nombre. Puedes escribir
   una categoría nueva; se guardará automáticamente. La presentación puede ser
   por unidad o por caja. Para las cajas, indica las unidades que trae cada una.
   Al crear un producto, puedes asignarle un proveedor.
2. En **Proveedores**, agrega los datos de contacto y selecciona los productos
   que ofrece. Usa el buscador de la lista para encontrar productos por código
   o nombre.
3. En **Bodegas**, registra cada ubicación donde guardas inventario.
4. En **Compras**, selecciona primero el proveedor y luego busca por código o
   nombre. Solo aparecen los productos asignados a ese proveedor. Si el producto
   no existe, usa **Crear producto** en el formulario; quedará asociado y podrás
   completar la compra. La compra suma unidades a la bodega elegida.
5. En **Ventas**, elige primero la bodega de salida y busca el producto por
   código o nombre. Solo aparecen productos con stock en esa bodega. Si se vende
   por caja, se descuentan las unidades incluidas en esas cajas.
6. En **Productos**, cada fila tiene dos acciones: **Editar** modifica los datos
   del catálogo y **Cambiar stock** establece el nuevo conteo para una bodega.
   El ajuste requiere un motivo y queda registrado en la base de datos.
7. En las páginas de compras y ventas, usa los campos **Desde** y **Hasta** para
   consultar el historial por fechas.
8. **Inicio** muestra los conteos de productos, ventas y compras, los montos
   acumulados y las ventas recientes.

Los botones **Eliminar** piden confirmación. Al eliminar una venta, sus unidades
se devuelven a la bodega y la venta se marca como anulada. Al eliminar una
compra, sus unidades se descuentan; si no hay suficiente stock para hacerlo sin
dejar existencias negativas, la eliminación se rechaza. Los productos solo se
eliminan si tienen stock cero y no tienen ventas, compras ni ajustes asociados.
Los proveedores solo se eliminan si no tienen compras registradas. Las ventas y
compras anuladas se conservan en la base de datos, pero no aparecen en los
historiales normales ni en los totales.

Los movimientos guardan el precio usado al registrarse. Actualizar el precio
del catálogo no cambia ventas ni compras anteriores. En una base antigua, los
precios de compras históricas se aproximan con el precio de compra actual del
producto, porque las versiones anteriores no guardaban ese dato.

Al iniciar, la aplicación crea una **Bodega principal** y asigna a ella el stock
que ya existía. También conserva los historiales anteriores, asociándolos a esa
bodega predeterminada. Se recomienda hacer una copia de seguridad antes de la
primera ejecución de una versión nueva.

## Base de datos y copias de seguridad

SQLite guarda la información en `inventario.db`. La aplicación crea las tablas
que faltan y añade las nuevas columnas al iniciar, sin borrar los registros.
Antes de cambios importantes, detén la aplicación y copia `inventario.db` a un
lugar seguro. No subas la base con datos reales a GitHub.

## Guardar cambios en GitHub

El proyecto ya está conectado al repositorio
<https://github.com/Elenatmls28/sistema-de-inventario>. GitHub es la copia
remota; Git registra los cambios en el equipo y luego los envía al repositorio.
En VS Code puedes hacer lo mismo desde el icono **Control de código fuente**:

1. Revisa la lista de archivos modificados.
2. Escribe un mensaje breve, por ejemplo `Agregar compras y ventas`.
3. Pulsa **Confirmar** (Commit).
4. Pulsa **Publicar rama** para subirla a GitHub.
5. En GitHub, crea una solicitud de cambios (pull request) hacia `main`, revisa
   los cambios y usa **Merge pull request** cuando estés lista para integrarlos.

También puedes usar PowerShell. Crea una rama para cada grupo de cambios y
sube esa rama; no publiques directamente en `main`:

```powershell
git switch -c feature/descripcion-corta
git status
git add app.py db.py schema.sql templates static README.md
git commit -m "Describir el cambio"
git push --set-upstream origin feature/descripcion-corta
```

Después abre el repositorio en GitHub y pulsa **Compare & pull request** para
proponer la rama hacia `main`. `git status` permite revisar qué se incluirá
antes de confirmarlo. El archivo `.gitignore` excluye `inventario.db`, el
entorno `venv/` y archivos temporales; no uses `git add -f` para forzarlos.

Si GitHub indica que las historias no coinciden, no uses `git push --force` ni
borres la rama remota. Abre una copia nueva con **Clone Repository** desde VS
Code o GitHub Desktop para partir de la versión remota correcta.

## Empresas y usuarios

La versión actual es para una instalación de una sola empresa y no incluye
inicio de sesión. El aislamiento de datos, cuentas y personalización por empresa
se dejarán para una etapa posterior, después de estabilizar las funciones de
inventario.
