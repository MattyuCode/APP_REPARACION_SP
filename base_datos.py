"""Conexión a MySQL y manejo de las fotos (la base guarda solo las rutas)."""
import configparser
import sys
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import mysql.connector

BASE = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
Error = mysql.connector.Error


def leer_config():
    config = configparser.ConfigParser(interpolation=None)   # permite % en la clave
    if not config.read(BASE / "config.ini", encoding="utf-8-sig"):
        raise FileNotFoundError(f"No se encuentra config.ini en {BASE}")
    return config


def carpeta_fotos():
    # Una ruta relativa se toma desde la carpeta del programa
    return BASE / leer_config().get("fotos", "carpeta", fallback="fotos")


def numero_orden(orden_id):
    """Número que se muestra al cliente: SP_00001, SP_00002, ..."""
    return f"SP_{orden_id:05d}"


def ruta_foto(relativa):
    return carpeta_fotos() / relativa


@contextmanager
def cursor():
    """Abre la conexión; confirma si todo sale bien y deshace si algo falla."""
    c = leer_config()["mysql"]
    con = mysql.connector.connect(
        host=c.get("host", "localhost"), port=c.getint("port", 3306),
        user=c.get("user"), password=c.get("password", ""),
        database=c.get("database", "reparaciones_sp"),
        charset="utf8mb4", collation="utf8mb4_general_ci", connection_timeout=5)
    try:
        cur = con.cursor(dictionary=True, buffered=True)
        yield cur
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def probar_conexion():
    with cursor() as cur:
        for tabla in ("clientes", "ordenes", "fotos"):
            cur.execute(f"SELECT 1 FROM {tabla} LIMIT 1")


SELECCION = """
    SELECT o.id_orden AS id, o.id_cliente, o.producto, o.problema, o.observacion,
           o.precio, o.anticipo, o.saldo, o.estado, o.fecha_ingreso AS ingreso,
           c.nombre_completo AS nombre, c.direccion, c.telefono
    FROM ordenes o JOIN clientes c ON c.id_cliente = o.id_cliente
"""


def buscar_ordenes(texto):
    patron = f"%{texto}%"
    with cursor() as cur:
        cur.execute(SELECCION + """ WHERE c.nombre_completo LIKE %s OR c.telefono LIKE %s
                    OR o.producto LIKE %s OR CONCAT('SP_', LPAD(o.id_orden, 5, '0')) LIKE %s
                    ORDER BY o.id_orden DESC""", (patron,) * 4)
        return cur.fetchall()


def obtener_orden(orden_id):
    """Devuelve (orden, rutas de sus fotos). La orden es None si ya no existe."""
    with cursor() as cur:
        cur.execute(SELECCION + " WHERE o.id_orden = %s", (orden_id,))
        orden = cur.fetchone()
        cur.execute("SELECT ruta FROM fotos WHERE id_orden = %s ORDER BY numero", (orden_id,))
        return orden, [f["ruta"] for f in cur.fetchall()]


def guardar_orden(datos, fotos):
    """Guarda cliente, orden y fotos. Si algo falla, no queda a medias."""
    creadas = []
    try:
        with cursor() as cur:
            # Si el cliente ya existe (mismo nombre y teléfono) se reutiliza
            cur.execute("""SELECT id_cliente FROM clientes
                           WHERE nombre_completo = %s AND telefono = %s LIMIT 1""",
                        (datos["nombre"], datos["telefono"]))
            cliente = cur.fetchone()
            if cliente:
                id_cliente = cliente["id_cliente"]
                if datos["direccion"]:
                    cur.execute("UPDATE clientes SET direccion = %s WHERE id_cliente = %s",
                                (datos["direccion"], id_cliente))
            else:
                cur.execute("""INSERT INTO clientes (nombre_completo, direccion, telefono)
                               VALUES (%s, %s, %s)""",
                            (datos["nombre"], datos["direccion"], datos["telefono"]))
                id_cliente = cur.lastrowid

            cur.execute("""INSERT INTO ordenes (id_cliente, producto, problema, observacion,
                                                precio, anticipo, fecha_ingreso)
                           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                        (id_cliente, datos["producto"], datos["problema"], datos["observacion"],
                         datos["precio"], datos["anticipo"], datos["ingreso"]))
            orden_id = cur.lastrowid

            marca = f"{datetime.now():%Y%m%d%H%M%S}"   # evita sobrescribir fotos
            for numero, foto in enumerate(fotos, 1):
                relativa = f"{numero_orden(orden_id)}/foto_{numero}_{marca}.jpg"
                destino = ruta_foto(relativa)
                destino.parent.mkdir(parents=True, exist_ok=True)
                creadas.append(destino)
                foto.save(destino, quality=90)
                cur.execute("INSERT INTO fotos (id_orden, numero, ruta) VALUES (%s, %s, %s)",
                            (orden_id, numero, relativa))
        return orden_id
    except Exception:
        for archivo in creadas:
            archivo.unlink(missing_ok=True)
        raise


def actualizar_orden(orden_id, datos):
    with cursor() as cur:
        cur.execute("""
            UPDATE ordenes o JOIN clientes c ON c.id_cliente = o.id_cliente
            SET o.producto = %(producto)s, o.problema = %(problema)s,
                o.observacion = %(observacion)s, o.precio = %(precio)s,
                o.anticipo = %(anticipo)s, o.estado = %(estado)s,
                c.nombre_completo = %(nombre)s, c.direccion = %(direccion)s,
                c.telefono = %(telefono)s
            WHERE o.id_orden = %(id)s""", {**datos, "id": orden_id})


def eliminar_orden(orden_id):
    orden, rutas = obtener_orden(orden_id)
    if not orden:
        return
    with cursor() as cur:
        cur.execute("DELETE FROM ordenes WHERE id_orden = %s", (orden_id,))
        # Borra el cliente solo si ya no tiene más órdenes
        cur.execute("""DELETE FROM clientes WHERE id_cliente = %s AND NOT EXISTS
                       (SELECT 1 FROM ordenes WHERE id_cliente = %s)""",
                    (orden["id_cliente"], orden["id_cliente"]))
    # Los archivos se borran solo después de confirmar en la base
    for relativa in rutas:
        try:
            archivo = ruta_foto(relativa)
            archivo.unlink(missing_ok=True)
            if not any(archivo.parent.iterdir()):
                archivo.parent.rmdir()
        except OSError:
            pass