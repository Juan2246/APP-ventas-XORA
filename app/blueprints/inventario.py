"""Inventario: consulta del stock y alta, edición y reposición de mercadería."""

from datetime import datetime

from flask import Blueprint, current_app, jsonify, request

from app.extensions import db
from app.models import Producto, Variante
from app.servicios.unidades import (
    CAJA,
    CAJETILLA,
    TIPO_CIGARRERIA,
    TIPO_GENERAL,
    multiplicador,
    normalizar_unidad,
)
from app.servicios.validacion import (
    DatoInvalido,
    cuerpo_json,
    entero,
    numero_opcional,
    texto,
)

bp = Blueprint("inventario", __name__)


@bp.route("/api/search", methods=["GET"])
def search_products():
    """Variantes del inventario, filtradas por nombre, origen o diseño.

    Sin término de búsqueda devuelve el inventario completo: la pantalla lo
    necesita entero para calcular sus totales.
    """
    termino = request.args.get("q", "")

    consulta = db.session.query(Variante, Producto).join(Producto)
    if termino:
        consulta = consulta.filter(
            Producto.nombre.ilike(f"%{termino}%")
            | Variante.origen.ilike(f"%{termino}%")
            | Variante.diseno.ilike(f"%{termino}%")
        )

    return jsonify(
        [
            {
                "id": variante.id,
                "nombre": producto.nombre,
                "tipo": producto.tipo,
                "categoria": producto.categoria,
                "origen": variante.origen,
                "diseno": variante.diseno,
                "precio_sugerido": variante.precio_sugerido,
                "stock": variante.stock,
                "planchas_por_caja": producto.planchas_por_caja,
                "cajetillas_por_plancha": producto.cajetillas_por_plancha,
                "precio_sugerido_plancha": variante.precio_sugerido_plancha,
                "precio_sugerido_caja": variante.precio_sugerido_caja,
                "precio_costo": variante.precio_costo,
            }
            for variante, producto in consulta.all()
        ]
    )


@bp.route("/api/inventory", methods=["GET"])
def get_inventory():
    """Inventario completo para la tabla de existencias."""
    return jsonify(
        [
            {
                "id": variante.id,
                "producto": producto.nombre,
                "categoria": producto.categoria,
                "origen": variante.origen,
                "diseno": variante.diseno,
                "stock": int(variante.stock // variante.multiplicador),
                "stock_real": variante.stock,
                "multiplicador": variante.multiplicador,
                "precio": variante.precio_sugerido,
                "precio_costo": variante.precio_costo,
                "fecha_vencimiento": (
                    variante.fecha_vencimiento.strftime("%Y-%m-%d")
                    if variante.fecha_vencimiento
                    else ""
                ),
            }
            for variante, producto in db.session.query(Variante, Producto)
            .join(Producto)
            .all()
        ]
    )


def _aplicar_empaquetado(producto, datos):
    """Fija el empaquetado del producto según su tipo.

    Un producto general no tiene niveles: sus factores vuelven a 1 para que un
    cambio de cigarrería a general no deje multiplicadores viejos activos.
    """
    producto.tipo = datos.get("tipo", TIPO_GENERAL)
    if producto.tipo == TIPO_CIGARRERIA:
        producto.planchas_por_caja = entero(
            datos.get("planchas_por_caja", 1), "planchas por caja", minimo=1
        )
        producto.cajetillas_por_plancha = entero(
            datos.get("cajetillas_por_plancha", 1), "cajetillas por plancha", minimo=1
        )
    else:
        producto.planchas_por_caja = 1
        producto.cajetillas_por_plancha = 1


def _exigir_mismo_empaquetado(producto, datos):
    """Evita que una carga nueva cambie las medidas de un producto con stock.

    Las existencias ya guardadas se contaron con el empaquetado anterior:
    cambiarlo desde un alta las volvería incorrectas sin avisar.
    """
    es_cigarreria = producto.tipo == TIPO_CIGARRERIA
    pedido = (
        datos.get("tipo", TIPO_GENERAL),
        datos.get("planchas_por_caja", 1) if es_cigarreria else 1,
        datos.get("cajetillas_por_plancha", 1) if es_cigarreria else 1,
    )
    actual = (
        producto.tipo or TIPO_GENERAL,
        producto.planchas_por_caja or 1,
        producto.cajetillas_por_plancha or 1,
    )
    if pedido != actual:
        raise DatoInvalido(
            f"«{producto.nombre}» ya existe con otro empaque. "
            "Usa Reabastecer, o Editar si el empaque cambió."
        )


def _hermanas(producto_id, origen, diseno):
    """Variantes que comparten existencias reales (mismo artículo físico)."""
    return Variante.query.filter_by(
        producto_id=producto_id, origen=origen, diseno=diseno
    ).all()


def _editar(producto, variante, datos):
    """Actualiza los datos descriptivos y los precios. No toca el stock."""
    producto.nombre = texto(datos.get("nombre"), "nombre")
    producto.categoria = datos.get("categoria")
    _aplicar_empaquetado(producto, datos)

    variante.origen = datos.get("origen")
    variante.diseno = datos.get("diseno")
    variante.precio_sugerido = numero_opcional(datos.get("precio_sugerido"), "precio de venta")

    if producto.tipo == TIPO_CIGARRERIA:
        variante.precio_sugerido_plancha = numero_opcional(datos.get("precio_sugerido_plancha"), "precio por plancha")
        variante.precio_sugerido_caja = numero_opcional(datos.get("precio_sugerido_caja"), "precio por caja")
    else:
        variante.precio_sugerido_plancha = 0
        variante.precio_sugerido_caja = 0

    variante.precio_costo = numero_opcional(datos.get("precio_costo"), "costo por unidad")


def _reponer(producto, variante, datos):
    """Suma mercadería al stock y recalcula el coste unitario del lote.

    La cantidad llega en la unidad que compró el negocio (cajas, planchas o
    cajetillas) y se convierte a unidad base. Si se indica el coste total del
    lote, el coste por unidad se deriva de él.
    """
    cantidad = entero(datos.get("stock") or 0, "cantidad")
    unidad = normalizar_unidad(producto, datos.get("unit_type", CAJETILLA))
    unidades_base = cantidad * multiplicador(producto, unidad)

    variante.stock += unidades_base

    costo_lote = numero_opcional(datos.get("costo_total"), "costo total")
    if costo_lote > 0 and unidades_base > 0:
        variante.precio_costo = costo_lote / unidades_base

    for hermana in _hermanas(producto.id, variante.origen, variante.diseno):
        hermana.stock = variante.stock
        if costo_lote > 0:
            hermana.precio_costo = variante.precio_costo


def _leer_fecha(valor):
    if not valor:
        return None
    try:
        return datetime.strptime(valor, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        raise DatoInvalido("La fecha de vencimiento no es válida.") from None


def _crear(datos):
    """Da de alta mercadería, reutilizando el producto si el nombre ya existe."""
    nombre = texto(datos.get("nombre"), "nombre")
    producto = Producto.query.filter_by(nombre=nombre).first()
    if not producto:
        producto = Producto(nombre=nombre, categoria=datos.get("categoria"))
        _aplicar_empaquetado(producto, datos)
        db.session.add(producto)
        db.session.flush()
    else:
        _exigir_mismo_empaquetado(producto, datos)

    cantidad = entero(datos.get("stock") or 0, "cantidad")
    unidad = normalizar_unidad(producto, datos.get("unit_type", CAJA))
    unidades_base = cantidad * multiplicador(producto, unidad)

    costo_lote = numero_opcional(datos.get("costo_total"), "costo total")
    if unidades_base > 0 and costo_lote > 0:
        costo_unitario = costo_lote / unidades_base
    elif datos.get("precio_costo"):
        costo_unitario = numero_opcional(datos.get("precio_costo"), "costo por unidad")
    else:
        costo_unitario = 0

    es_cigarreria = producto.tipo == TIPO_CIGARRERIA
    variante = Variante(
        producto_id=producto.id,
        origen=datos.get("origen"),
        diseno=datos.get("diseno"),
        fecha_vencimiento=_leer_fecha(datos.get("fecha_vencimiento")),
        stock=unidades_base,
        precio_costo=costo_unitario,
        precio_sugerido=numero_opcional(datos.get("precio_sugerido"), "precio de venta"),
        precio_sugerido_plancha=(
            numero_opcional(datos.get("precio_sugerido_plancha"), "precio por plancha") if es_cigarreria else 0
        ),
        precio_sugerido_caja=(
            numero_opcional(datos.get("precio_sugerido_caja"), "precio por caja") if es_cigarreria else 0
        ),
        multiplicador=1.0,
    )

    # Si ya existía este artículo, las existencias se acumulan en un único
    # pool compartido por todas sus filas.
    hermanas = _hermanas(producto.id, datos.get("origen"), datos.get("diseno"))
    if hermanas:
        pool = hermanas[0].stock + unidades_base
        variante.stock = pool
        for hermana in hermanas:
            hermana.stock = pool

    db.session.add(variante)


@bp.route("/api/product", methods=["POST"])
def manage_product():
    """Alta, edición o reposición de mercadería.

    La operación la decide el cuerpo de la petición: sin `variant_id` es un
    alta; con él, `action_type` distingue entre editar y reponer.
    """
    try:
        datos = cuerpo_json()
        id_variante = datos.get("variant_id")

        if id_variante:
            variante = db.session.get(Variante, id_variante)
            if not variante:
                return (
                    jsonify({"success": False, "message": "Variante no encontrada"}),
                    404,
                )

            accion = datos.get("action_type", "new")
            if accion == "edit":
                _editar(variante.producto, variante, datos)
            elif accion == "restock":
                _reponer(variante.producto, variante, datos)

            db.session.commit()
            return jsonify({"success": True, "message": "Producto actualizado"})

        _crear(datos)
        db.session.commit()
        return jsonify({"success": True, "message": "Mercadería cargada"})

    except DatoInvalido as error:
        db.session.rollback()
        return jsonify({"success": False, "message": str(error)}), 400
    except Exception:
        db.session.rollback()
        current_app.logger.exception("No se pudo guardar la mercadería")
        mensaje = "No se pudo guardar. No se cambió nada."
        return jsonify({"success": False, "message": mensaje}), 500
