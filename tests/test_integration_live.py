"""
Pruebas de integración en vivo contra datos.gov.co real.

Estas pruebas NO usan mocks. Consultan directamente la plataforma de Datos Abiertos
de Colombia (datos.gov.co) y, opcionalmente, la API FastAPI local si está corriendo.

Para ejecutar:
    python -m pytest tests/test_integration_live.py -v

Estas pruebas se ejecutan por separado de tests/test_secop.py (que usa mocks para CI)
porque dependen de conectividad a internet y de que datos.gov.co esté disponible.
"""

import os
import unittest

# Saltar automáticamente si no hay variable de entorno que habilite pruebas en vivo
RUN_LIVE = os.getenv("SECOP_RUN_LIVE_TESTS", "0") == "1"

if not RUN_LIVE:
    raise unittest.SkipTest(
        "Pruebas de integración en vivo deshabilitadas. "
        "Configura SECOP_RUN_LIVE_TESTS=1 para ejecutarlas."
    )

from app.core import (
    DATASETS,
    DEFAULT_DATASET,
    fetch_from_open_data,
    fetch_by_keyword,
    fetch_proveedor_por_nit,
    normalize_proveedor,
    get_notice_uid,
)


class TestIntegrationLiveNoticeUID(unittest.TestCase):
    """Pruebas de noticeUID contra datos.gov.co real."""

    # noticeUID real conocido de SECOP II - Procesos (p6dx-8zbt)
    URL_PROCESO_REAL = (
        "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index"
        "?noticeUID=CO1.NTC.5111194"
    )

    def test_get_notice_uid_real_url(self):
        """Extrae noticeUID correctamente de una URL real de SECOP."""
        uid = get_notice_uid(self.URL_PROCESO_REAL)
        self.assertIsNotNone(uid)
        self.assertEqual(uid, "CO1.NTC.5111194")

    def test_fetch_from_open_data_real_proceso(self):
        """Consulta un proceso real por URL y verifica campos normalizados."""
        rec = fetch_from_open_data(self.URL_PROCESO_REAL, DEFAULT_DATASET)

        self.assertEqual(rec["Notice UID"], "CO1.NTC.5111194")
        self.assertIsNotNone(rec["ID del proceso"])
        self.assertIsNotNone(rec["Entidad contratante"])
        self.assertIsNotNone(rec["Objeto / descripción"])
        self.assertIn("Consultado", rec)

        # Presupuesto base debe conservarse (incluso si es 0)
        self.assertIsNotNone(rec["Presupuesto base"])

        # Valor del contrato debe ser valor_total_adjudicacion (No disponible si no adjudicado)
        # No asumimos valor específico, solo que el campo existe
        self.assertIn("Valor del contrato", rec)
        self.assertIn("Presupuesto base", rec)


class TestIntegrationLiveBusqueda(unittest.TestCase):
    """Pruebas de búsqueda por palabra clave contra datos.gov.co real."""

    def test_fetch_by_keyword_real(self):
        """Busca un término real y verifica que devuelve registros."""
        records = fetch_by_keyword("salud", DEFAULT_DATASET, limit=5)

        self.assertIsInstance(records, list)
        if records:
            rec = records[0]
            self.assertIn("Notice UID", rec)
            self.assertIn("Entidad contratante", rec)
            self.assertIn("Objeto / descripción", rec)

    def test_fetch_by_keyword_con_filtros_reales(self):
        """Búsqueda con filtros de departamento y valor."""
        records = fetch_by_keyword(
            "salud",
            DEFAULT_DATASET,
            limit=5,
            filters={"departamento": "Antioquia"},
        )
        self.assertIsInstance(records, list)


class TestIntegrationLiveProveedor(unittest.TestCase):
    """Pruebas de consulta de proveedor por NIT contra datos.gov.co real."""

    def test_fetch_proveedor_por_nit_real(self):
        """Consulta un NIT real de proveedor registrado."""
        # NIT de ejemplo conocido en el dataset qmzu-gj57
        row = fetch_proveedor_por_nit("890985092")

        if row:
            self.assertIn("nit", row)
            self.assertIn("nombre", row)
        # Si no hay filas, la prueba aún pasa (el dataset puede no tener ese NIT)


class TestIntegrationLiveNormalizacion(unittest.TestCase):
    """Pruebas de normalización de datos reales."""

    def test_normalize_proveedor_campos_reales(self):
        """Normaliza un registro crudo real de proveedor."""
        row = fetch_proveedor_por_nit("890985092")
        if not row:
            self.skipTest("No se encontró proveedor real para normalizar")

        rec = normalize_proveedor(row)
        self.assertIn("NIT", rec)
        self.assertIn("Nombre", rec)
        self.assertIn("Estado activo", rec)
        self.assertIn("Tipo de empresa", rec)


if __name__ == "__main__":
    unittest.main()
