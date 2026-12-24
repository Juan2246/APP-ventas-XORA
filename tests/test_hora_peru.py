"""Las ventas se guardan en UTC, pero el negocio vive en la hora de Perú."""

from datetime import date, datetime

import pytest

from app import hora
from app.extensions import db
from app.models import Sale, SaleDetail


@pytest.fixture
def vender_a_las(app, catalogo):
    """Registra una venta con una hora UTC exacta."""

    def vender(momento_utc, total=100.0):
        venta = Sale(fecha=momento_utc, total=total, metodo_pago="efectivo")
        venta.details.append(
            SaleDetail(
                variante_id=catalogo["variante_polo"],
                cantidad=1,
                precio_unitario=total,
                costo_unitario=40.0,
            )
        )
        db.session.add(venta)
        db.session.commit()

    return vender


@pytest.fixture
def hoy_es(monkeypatch):
    def fijar(dia):
        monkeypatch.setattr(hora, "hoy_peru", lambda: dia)

    return fijar


def test_la_noche_de_lima_sigue_siendo_el_mismo_dia():
    # 01:30 UTC del día 11 = 20:30 del día 10 en Lima
    assert hora.a_hora_peru(datetime(2026, 3, 11, 1, 30)) == datetime(2026, 3, 10, 20, 30)


def test_una_venta_nocturna_cuenta_en_su_dia(client, vender_a_las, hoy_es):
    hoy_es(date(2026, 3, 10))
    vender_a_las(datetime(2026, 3, 11, 1, 30))

    datos = client.get("/api/reports").get_json()

    assert datos["cards"] == {"income": 100.0, "profit": 60.0, "avg_ticket": 100.0}
    assert datos["charts"]["trend"]["labels"] == ["2026-03-10"]


def test_al_dia_siguiente_esa_venta_es_de_ayer(client, vender_a_las, hoy_es):
    hoy_es(date(2026, 3, 11))
    vender_a_las(datetime(2026, 3, 11, 1, 30))

    comparacion = client.get("/api/reports").get_json()["charts"]["comparison"]

    assert comparacion == {"yesterday": 100.0, "today": 0.0}


def test_la_ultima_noche_del_anio_no_salta_al_siguiente(client, vender_a_las, hoy_es):
    hoy_es(date(2026, 12, 31))
    vender_a_las(datetime(2027, 1, 1, 2, 0))

    graficos = client.get("/api/reports").get_json()["charts"]

    assert graficos["trend"]["labels"] == ["2026-12-31"]
    assert graficos["categories"]["values"] == [60.0]


def test_el_historial_filtra_y_muestra_la_hora_de_peru(client, vender_a_las):
    vender_a_las(datetime(2026, 3, 11, 1, 30))

    del_dia = client.get("/api/history?date=2026-03-10").get_json()

    assert [fila["fecha"] for fila in del_dia] == ["2026-03-10 20:30"]
    assert client.get("/api/history?date=2026-03-11").get_json() == []
