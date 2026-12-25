"""Lo que el servidor no debe aceptar, aunque la pantalla lo envíe."""

import pytest

from app.extensions import db
from app.models import Producto, Sale, Variante


def _vender(client, referencia, total=12.0, **linea):
    cuerpo = {"id": referencia, "cantidad": 1, "precio": 12.0, **linea}
    return client.post(
        "/process_sale",
        json={"total": total, "metodo_pago": "Efectivo", "items": [cuerpo]},
    )


@pytest.mark.parametrize("cantidad", [-3, 0, 1.5, "2", True, None])
def test_rechaza_cantidades_que_no_son_enteros_positivos(client, catalogo, cantidad):
    respuesta = _vender(client, catalogo["variante_polo"], cantidad=cantidad)

    assert respuesta.status_code == 400
    assert db.session.get(Variante, catalogo["variante_polo"]).stock == 40
    assert Sale.query.count() == 0


@pytest.mark.parametrize("precio", [-1, None, "gratis", float("nan"), float("inf")])
def test_rechaza_precios_imposibles(client, catalogo, precio):
    assert _vender(client, catalogo["variante_polo"], precio=precio).status_code == 400
    assert Sale.query.count() == 0


def test_el_total_guardado_sale_de_las_lineas_y_no_de_la_pantalla(client, catalogo):
    respuesta = _vender(client, catalogo["variante_polo"], total=1.0, cantidad=2)

    assert respuesta.status_code == 200
    assert Sale.query.one().total == 24.0


def test_rechaza_una_venta_sin_lineas(client, catalogo):
    respuesta = client.post(
        "/process_sale", json={"total": 0, "metodo_pago": "Efectivo", "items": []}
    )

    assert respuesta.status_code == 400
    assert Sale.query.count() == 0


def test_rechaza_una_unidad_desconocida(client, catalogo):
    respuesta = _vender(client, f"{catalogo['variante_cigarro']}_tonelada")

    assert respuesta.status_code == 400


def test_un_cuerpo_que_no_es_un_objeto_no_rompe_el_servidor(client, catalogo):
    for ruta in ("/process_sale", "/api/product", "/api/category", "/api/origin"):
        assert client.post(ruta, json=["x"]).status_code == 400


@pytest.mark.parametrize(
    "cambio", [{"stock": -5}, {"precio_sugerido": -1}, {"nombre": "   "}]
)
def test_rechaza_mercaderia_imposible(client, catalogo, cambio):
    datos = {"nombre": "Gorra", "stock": 5, "precio_sugerido": 10, **cambio}

    assert client.post("/api/product", json=datos).status_code == 400
    assert Producto.query.filter_by(nombre="Gorra").first() is None


def test_reponer_no_puede_restar_stock(client, catalogo):
    respuesta = client.post(
        "/api/product",
        json={
            "variant_id": catalogo["variante_polo"],
            "action_type": "restock",
            "stock": -10,
        },
    )

    assert respuesta.status_code == 400
    assert db.session.get(Variante, catalogo["variante_polo"]).stock == 40


def test_cargar_un_nombre_existente_no_borra_su_empaquetado(client, catalogo):
    respuesta = client.post(
        "/api/product",
        json={"nombre": "Lucky", "tipo": "general", "origen": "China", "stock": 5},
    )

    assert respuesta.status_code == 400
    lucky = Producto.query.filter_by(nombre="Lucky").one()
    assert (lucky.planchas_por_caja, lucky.cajetillas_por_plancha) == (5, 10)


def test_el_inventario_dice_el_tipo_de_cada_producto(client, catalogo):
    tipos = {p["nombre"]: p["tipo"] for p in client.get("/api/search").get_json()}

    assert tipos == {"Polo básico": "general", "Lucky": "cigarreria"}


@pytest.mark.parametrize("ruta", ["/", "/inventario", "/historial", "/reportes"])
def test_las_pantallas_no_dependen_de_internet(client, ruta):
    respuesta = client.get(ruta)
    pagina = respuesta.get_data(as_text=True)

    assert respuesta.status_code == 200
    assert 'src="http' not in pagina
    assert 'link href="http' not in pagina
    assert "frame-ancestors 'none'" in respuesta.headers["Content-Security-Policy"]


def test_el_historial_no_muestra_datos_vacios(client, catalogo):
    _vender(client, f"{catalogo['variante_cigarro']}_cajetilla")

    assert client.get("/api/history").get_json()[0]["variante"] == "Perú"
