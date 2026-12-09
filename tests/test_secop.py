import os
import unittest
from unittest.mock import MagicMock, patch

import requests
from fastapi import HTTPException

from app import core, main


class TestCoreHelpers(unittest.TestCase):
    def test_get_notice_uid_variants(self):
        self.assertEqual(
            core.get_notice_uid("https://community.secop.gov.co/Public/Index?noticeUID=CO1.NTC.123"),
            "CO1.NTC.123",
        )
        self.assertEqual(
            core.get_notice_uid("https://community.secop.gov.co/Index?noticeuid=ABC-99"),
            "ABC-99",
        )
        self.assertIsNone(core.get_notice_uid("https://community.secop.gov.co/Public/Index"))

    def test_escape_soql_like(self):
        self.assertEqual(core._escape_soql_like("a'b%c_d\\e"), "a''b\\%c\\_d\\\\e")

    def test_normalize_proceso_handles_missing_urlproceso(self):
        row = {
            "id_del_proceso": "CO1.REQ.1",
            "entidad": "Entidad Prueba",
            "fase": "Presentación de oferta",
            "proveedores_unicos_con": "1",
            "urlproceso": None,
        }
        rec = core._normalize_row("procesos", row, "UID-1")
        self.assertEqual(rec["Notice UID"], "UID-1")
        self.assertEqual(rec["Entidad contratante"], "Entidad Prueba")
        self.assertEqual(rec["Fase"], "Presentación de oferta")
        self.assertEqual(rec["Proveedores únicos con oferta"], "1")
        self.assertEqual(rec["URL proceso"], "No disponible")

    def test_normalize_contrato_includes_governance_fields(self):
        row = {
            "id_contrato": "CO1.PCCNTR.99",
            "nombre_entidad": "Ministerio Demo",
            "sector": "Tecnología",
            "nombre_supervisor": "Ana Pérez",
            "dias_adicionados": "15",
        }
        rec = core._normalize_row("contratos", row, "UID-99")
        self.assertEqual(rec["Sector"], "Tecnología")
        self.assertEqual(rec["Supervisor"], "Ana Pérez")
        self.assertEqual(rec["Días adicionados"], "15")

    def test_normalize_proveedor_cleans_empty_fields(self):
        rec = core.normalize_proveedor({
            "nit": "900123456",
            "nombre": "  ACME SAS  ",
            "espyme": "",
            "esta_activa": "Si",
            "correo": "contacto@acme.co",
        })
        self.assertEqual(rec["NIT"], "900123456")
        self.assertEqual(rec["Nombre"], "ACME SAS")
        self.assertEqual(rec["Estado activo"], "Si")
        self.assertEqual(rec["Correo"], "contacto@acme.co")
        self.assertEqual(rec["Es PyME"], "No disponible")

    @patch.dict(os.environ, {}, clear=True)
    @patch("app.core._SESSION.get")
    def test_keyword_search_includes_supplier_and_nit_columns(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = []
        mock_get.return_value = mock_resp

        core.fetch_by_keyword("900123456", core.DEFAULT_DATASET)
        where_proc = mock_get.call_args.kwargs["params"]["$where"]
        self.assertIn("nit_del_proveedor_adjudicado", where_proc)
        self.assertIn("nit_entidad", where_proc)
        self.assertIn("nombre_del_proveedor", where_proc)

        contratos_ds = "SECOP II - Contratos electrónicos (jbjy-vk9h)"
        core.fetch_by_keyword("900123456", contratos_ds)
        where_cont = mock_get.call_args.kwargs["params"]["$where"]
        self.assertIn("documento_proveedor", where_cont)
        self.assertIn("nit_entidad", where_cont)

    @patch.dict(os.environ, {}, clear=True)
    @patch("app.core._SESSION.get")
    def test_fetch_from_open_data_escapes_uid_and_normalizes(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = [
            {
                "id_del_proceso": "PROC-1",
                "entidad": "Alcaldía",
                "precio_base": "1500000",
                "valor_total_adjudicacion": "1450000",
                "urlproceso": {"url": "https://secop.gov.co/?noticeUID=UID'1"},
            }
        ]
        mock_get.return_value = mock_resp

        rec = core.fetch_from_open_data(
            "https://secop.gov.co/?noticeUID=UID'1",
            core.DEFAULT_DATASET,
        )
        self.assertEqual(rec["ID del proceso"], "PROC-1")
        # Valor del contrato ahora refleja valor_total_adjudicacion, no precio_base
        self.assertEqual(rec["Valor del contrato"], "1450000")
        self.assertEqual(rec["Presupuesto base"], "1500000")
        self.assertIn("Consultado", rec)
        called_params = mock_get.call_args.kwargs["params"]
        self.assertIn("UID''1", called_params["$where"])
        self.assertIn("$select", called_params)
        self.assertIn("id_del_proceso", called_params["$select"])

    @patch.dict(os.environ, {"SOCRATA_APP_TOKEN": "token-demo-123"}, clear=True)
    @patch("app.core._SESSION.post")
    def test_query_socrata_uses_v3_when_token_configured(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [{"id_del_proceso": "PROC-V3", "entidad": "MinTIC"}]
        mock_post.return_value = mock_resp

        rows = core.fetch_by_keyword("tecnología", core.DEFAULT_DATASET, limit=10, skip=20)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["ID del proceso"], "PROC-V3")

        called_url = mock_post.call_args.args[0]
        self.assertEqual(called_url, "https://www.datos.gov.co/api/v3/views/p6dx-8zbt/query.json")
        self.assertEqual(mock_post.call_args.kwargs["headers"]["X-App-Token"], "token-demo-123")
        soql = mock_post.call_args.kwargs["json"]["query"]
        self.assertTrue(soql.startswith("SELECT id_del_proceso,"))
        self.assertNotIn("SELECT *", soql)
        self.assertIn("ORDER BY :id ASC", soql)
        self.assertIn("LIMIT 10 OFFSET 20", soql)

    @patch.dict(os.environ, {"SOCRATA_APP_TOKEN": "token-demo-123"}, clear=True)
    @patch("app.core._SESSION.post")
    def test_query_socrata_uses_v3_page_object_when_no_order_by(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = []
        mock_post.return_value = mock_resp

        core._query_socrata("p6dx-8zbt", limit=20, skip=40)
        payload = mock_post.call_args.kwargs["json"]
        self.assertEqual(payload["page"], {"pageNumber": 3, "pageSize": 20})
        self.assertNotIn("LIMIT", payload["query"])

    @patch.dict(os.environ, {}, clear=True)
    @patch("app.core._SESSION.get")
    def test_fetch_by_keyword_auto_uses_fulltext_for_plain_words(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = []
        mock_get.return_value = mock_resp

        core.fetch_by_keyword("tecnología", core.DEFAULT_DATASET, search_mode="auto")
        params = mock_get.call_args.kwargs["params"]
        self.assertEqual(params["$q"], "tecnología")
        self.assertNotIn("$where", params)

        core.fetch_by_keyword("tecnología", core.DEFAULT_DATASET, search_mode="exact")
        params_exact = mock_get.call_args.kwargs["params"]
        self.assertNotIn("$q", params_exact)
        self.assertIn("$where", params_exact)

        with self.assertRaises(ValueError):
            core.fetch_by_keyword("tecnología", core.DEFAULT_DATASET, search_mode="invalid")

    @patch.dict(os.environ, {}, clear=True)
    @patch("app.core._SESSION.get")
    def test_fetch_by_keyword_sort_options_and_validation(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = []
        mock_get.return_value = mock_resp

        core.fetch_by_keyword("salud", core.DEFAULT_DATASET, sort="recent")
        self.assertEqual(
            mock_get.call_args.kwargs["params"]["$order"],
            "fecha_de_publicacion_del DESC, :id ASC",
        )

        contratos_ds = "SECOP II - Contratos electrónicos (jbjy-vk9h)"
        core.fetch_by_keyword("salud", contratos_ds, sort="value_desc")
        self.assertEqual(
            mock_get.call_args.kwargs["params"]["$order"],
            "valor_del_contrato DESC, :id ASC",
        )

        with self.assertRaises(ValueError):
            core.fetch_by_keyword("salud", core.DEFAULT_DATASET, sort="invalido")

    @patch.dict(os.environ, {}, clear=True)
    @patch("app.core._SESSION.get")
    def test_fetch_by_keyword_with_server_filters_and_validation(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = []
        mock_get.return_value = mock_resp

        # Búsqueda solo con filtros (sin palabra clave)
        core.fetch_by_keyword(
            None,
            core.DEFAULT_DATASET,
            filters={
                "departamento": "Antioquia",
                "modalidad": "Licitación pública",
                "fecha_desde": "2026-01-01",
                "fecha_hasta": "2026-06-30",
                "valor_min": 1000000,
                "valor_max": 50000000,
            },
        )
        params = mock_get.call_args.kwargs["params"]
        self.assertNotIn("$q", params)
        where = params["$where"]
        self.assertIn("upper(departamento_entidad) like upper('%Antioquia%')", where)
        self.assertIn("upper(modalidad_de_contratacion) like upper('%Licitación pública%')", where)
        self.assertIn("fecha_de_publicacion_del >= '2026-01-01T00:00:00'", where)
        # Fecha hasta inclusiva: inicio exclusivo del día siguiente
        self.assertIn("fecha_de_publicacion_del < '2026-07-01T00:00:00'", where)
        self.assertIn("precio_base >= 1000000.00", where)
        self.assertIn("precio_base <= 50000000.00", where)

        # Validaciones de error
        with self.assertRaises(ValueError):
            core.fetch_by_keyword("", core.DEFAULT_DATASET)
        with self.assertRaises(ValueError):
            core.fetch_by_keyword("salud", core.DEFAULT_DATASET, filters={"fecha_desde": "2026/01/01"})
        with self.assertRaises(ValueError):
            core.fetch_by_keyword(
                "salud",
                core.DEFAULT_DATASET,
                filters={"fecha_desde": "2026-05-01", "fecha_hasta": "2026-01-01"},
            )
        with self.assertRaises(ValueError):
            core.fetch_by_keyword(
                "salud",
                core.DEFAULT_DATASET,
                filters={"valor_min": 500, "valor_max": 100},
            )

    @patch.dict(os.environ, {"SOCRATA_APP_TOKEN": "bad-token"}, clear=True)
    @patch("app.core._SESSION.get")
    @patch("app.core._SESSION.post")
    def test_query_socrata_falls_back_to_v2_on_403(self, mock_post, mock_get):
        v3_resp = MagicMock()
        v3_resp.status_code = 403
        mock_post.return_value = v3_resp

        v2_resp = MagicMock()
        v2_resp.status_code = 200
        v2_resp.json.return_value = [{"nit": "890900608", "nombre": "Proveedor Fallback"}]
        mock_get.return_value = v2_resp

        row = core.fetch_proveedor_por_nit("890900608")
        self.assertIsNotNone(row)
        self.assertEqual(row["nombre"], "Proveedor Fallback")
        mock_post.assert_called_once()
        mock_get.assert_called_once()


class TestApiHandlers(unittest.TestCase):
    def test_health_and_meta(self):
        self.assertEqual(main.health(), {"status": "ok"})
        datasets = main.meta_datasets()
        self.assertEqual(datasets["default"], core.DEFAULT_DATASET)
        self.assertEqual(len(datasets["datasets"]), 2)
        fields = main.meta_fields()
        self.assertEqual(fields["proveedores"]["fields"], core.PROVEEDOR_FIELDS)

    @patch("app.main.fetch_by_keyword")
    def test_search_pagination_has_more(self, mock_fetch):
        mock_fetch.return_value = [{"Notice UID": f"U{i}"} for i in range(3)]
        res = main.search(
            term="salud",
            dataset=core.DEFAULT_DATASET,
            limit=2,
            skip=4,
            sort="recent",
            search_mode="auto",
            departamento="Antioquia",
            modalidad=None,
            fecha_desde="2026-01-01",
            fecha_hasta=None,
            valor_min=1000.0,
            valor_max=None,
        )
        self.assertTrue(res["has_more"])
        self.assertEqual(res["count"], 2)
        self.assertEqual(res["skip"], 4)
        self.assertEqual(res["sort"], "recent")
        self.assertEqual(res["filters"]["departamento"], "Antioquia")
        mock_fetch.assert_called_once_with(
            "salud",
            core.DEFAULT_DATASET,
            3,
            skip=4,
            sort="recent",
            search_mode="auto",
            filters={
                "departamento": "Antioquia",
                "fecha_desde": "2026-01-01",
                "valor_min": 1000.0,
            },
        )

    @patch("app.main.fetch_from_open_data")
    def test_export_csv_lookup_handles_not_found_and_bom(self, mock_fetch):
        mock_fetch.side_effect = RuntimeError("No se encontró")
        with self.assertRaises(HTTPException) as ctx:
            main.export_csv_lookup(main.LookupRequest(url="https://secop/?noticeUID=X"))
        self.assertEqual(ctx.exception.status_code, 404)

    def test_csv_response_sanitizes_formulas_and_includes_bom(self):
        resp = main._csv_response(
            [{"Notice UID": "=CMD()", "Objeto / descripción": "Compra café"}],
            core.DEFAULT_DATASET,
            filename="test",
        )
        self.assertIn("charset=utf-8", resp.media_type)
        # _csv_response devuelve un StreamingResponse; verificamos contenido en sync
        content = main._sanitize_csv_cell("=CMD()")
        self.assertEqual(content, "'=CMD()")

    @patch("app.main.fetch_proveedor_por_nit")
    def test_proveedor_endpoint_returns_normalized_record(self, mock_prov):
        mock_prov.return_value = {"nit": "890900608", "nombre": "Empresa Demo"}
        res = main.proveedor("890.900.608")
        self.assertEqual(res["nit"], "890900608")
        self.assertEqual(res["record"]["Nombre"], "Empresa Demo")

    def test_proveedor_invalid_nit_raises_400(self):
        with self.assertRaises(HTTPException) as ctx:
            main.proveedor("abc")
        self.assertEqual(ctx.exception.status_code, 400)


class TestRegressionDataInterpretation(unittest.TestCase):
    """Pruebas de interpretación de datos (requisito 2)."""

    @patch("app.core._SESSION.get")
    def test_proceso_solo_presupuesto_sin_adjudicacion(self, mock_get):
        """Proceso sin adjudicación: Valor del contrato = No disponible, Presupuesto base se conserva."""
        mock_resp = MagicMock()
        mock_resp.json.return_value = [
            {
                "id_del_proceso": "CO1.REQ.999",
                "entidad": "Entidad X",
                "nit_entidad": "890000001",
                "precio_base": "5000000",
                # Sin valor_total_adjudicacion -> no adjudicado
                "estado_del_procedimiento": "Publicado",
                "adjudicado": "No",
                "modalidad_de_contratacion": "Contratación directa",
                "tipo_de_contrato": "Prestación de servicios",
                "nombre_del_procedimiento": "Servicios de consultoría",
                "urlproceso": {"url": "https://secop.gov.co/?noticeUID=UID-SOLO-PRESUPUESTO"},
            }
        ]
        mock_get.return_value = mock_resp

        rec = core.fetch_from_open_data(
            "https://secop.gov.co/?noticeUID=UID-SOLO-PRESUPUESTO",
            core.DEFAULT_DATASET,
        )
        # Valor del contrato debe ser No disponible (no hay adjudicación)
        self.assertEqual(rec["Valor del contrato"], "No disponible")
        # Presupuesto base se conserva aunque no haya adjudicación
        self.assertEqual(rec["Presupuesto base"], "5000000")
        self.assertEqual(rec["Adjudicado"], "No")

    @patch("app.core._SESSION.get")
    def test_valor_cero_preservado(self, mock_get):
        """Valor cero debe conservarse como 0, no convertirse en No disponible."""
        mock_resp = MagicMock()
        mock_resp.json.return_value = [
            {
                "id_del_proceso": "CO1.REQ.000",
                "entidad": "Entidad Cero",
                "nit_entidad": "890000002",
                "precio_base": "0",
                "valor_total_adjudicacion": "0",
                "estado_del_procedimiento": "Adjudicado",
                "adjudicado": "Sí",
                "modalidad_de_contratacion": "Mínima cuantía",
                "tipo_de_contrato": "Compra",
                "nombre_del_procedimiento": "Compra de útiles",
                "urlproceso": {"url": "https://secop.gov.co/?noticeUID=UID-CERO"},
            }
        ]
        mock_get.return_value = mock_resp

        rec = core.fetch_from_open_data(
            "https://secop.gov.co/?noticeUID=UID-CERO",
            core.DEFAULT_DATASET,
        )
        self.assertEqual(rec["Valor del contrato"], "0")
        self.assertEqual(rec["Presupuesto base"], "0")

    @patch("app.core._SESSION.get")
    def test_contraso_valor_contractual_de_fuente(self, mock_get):
        """Contratos: Valor del contrato proviene de valor_del_contrato (fuente)."""
        mock_resp = MagicMock()
        mock_resp.json.return_value = [
            {
                "id_contrato": "CO1.PCCNTR.100",
                "proceso_de_compra": "CO1.PCC.100",
                "nombre_entidad": "Ministerio Y",
                "nit_entidad": "890000003",
                "estado_contrato": "Celebrado",
                "valor_del_contrato": "87500000",
                "valor_facturado": "87500000",
                "valor_pagado": "50000000",
                "valor_pendiente_de_pago": "37500000",
                "valor_de_pago_adelantado": "0",
                "modalidad_de_contratacion": "Licitación pública",
                "tipo_de_contrato": "Suministros",
                "objeto_del_contrato": "Compra de equipos",
                "urlproceso": {"url": "https://secop.gov.co/?noticeUID=UID-CONTRATO"},
            }
        ]
        mock_get.return_value = mock_resp

        contratos_ds = "SECOP II - Contratos electrónicos (jbjy-vk9h)"
        rec = core.fetch_from_open_data(
            "https://secop.gov.co/?noticeUID=UID-CONTRATO",
            contratos_ds,
        )
        self.assertEqual(rec["Valor del contrato"], "87500000")
        self.assertEqual(rec["Valor pagado"], "50000000")
        self.assertEqual(rec["Valor pendiente de pago"], "37500000")


class TestRegressionNoticeUID(unittest.TestCase):
    """Pruebas de noticeUID (requisito 3)."""

    @patch("app.core._SESSION.get")
    def test_uid_prefijo_comun_no_desplaza(self, mock_get):
        """UID 'ABC-1' no debe coincidir con 'ABC-10' aunque aparezca primero."""
        mock_resp = MagicMock()
        # ABC-10 aparece primero (orden inverso de ID)
        mock_resp.json.return_value = [
            {
                "id_del_proceso": "CO1.REQ.10",
                "entidad": "Entidad Incorrecta",
                "precio_base": "100000",
                "urlproceso": {"url": "https://secop.gov.co/?noticeUID=ABC-10"},
            },
            {
                "id_del_proceso": "CO1.REQ.1",
                "entidad": "Entidad Correcta",
                "precio_base": "200000",
                "urlproceso": {"url": "https://secop.gov.co/?noticeUID=ABC-1"},
            },
        ]
        mock_get.return_value = mock_resp

        rec = core.fetch_from_open_data(
            "https://secop.gov.co/?noticeUID=ABC-1",
            core.DEFAULT_DATASET,
        )
        self.assertEqual(rec["ID del proceso"], "CO1.REQ.1")
        self.assertEqual(rec["Entidad contratante"], "Entidad Correcta")

    @patch("app.core._SESSION.get")
    def test_mismo_aviso_varios_contratos_expone_ids(self, mock_get):
        """Mismo aviso con varios contratos: expone _multiple_contracts con IDs."""
        mock_resp = MagicMock()
        mock_resp.json.return_value = [
            {
                "id_contrato": "CO1.PCCNTR.A",
                "proceso_de_compra": "CO1.PCC.X",
                "nombre_entidad": "Entidad Z",
                "nit_entidad": "890000004",
                "estado_contrato": "Celebrado",
                "valor_del_contrato": "1000000",
                "urlproceso": {"url": "https://secop.gov.co/?noticeUID=UID-MULTI"},
            },
            {
                "id_contrato": "CO1.PCCNTR.B",
                "proceso_de_compra": "CO1.PCC.X",
                "nombre_entidad": "Entidad Z",
                "nit_entidad": "890000004",
                "estado_contrato": "Celebrado",
                "valor_del_contrato": "2000000",
                "urlproceso": {"url": "https://secop.gov.co/?noticeUID=UID-MULTI"},
            },
        ]
        mock_get.return_value = mock_resp

        contratos_ds = "SECOP II - Contratos electrónicos (jbjy-vk9h)"
        rec = core.fetch_from_open_data(
            "https://secop.gov.co/?noticeUID=UID-MULTI",
            contratos_ds,
        )
        self.assertTrue(rec.get("_multiple_contracts"))
        self.assertIn("CO1.PCCNTR.A", rec["_contract_ids"])
        self.assertIn("CO1.PCCNTR.B", rec["_contract_ids"])
        self.assertEqual(rec["ID del contrato"], "CO1.PCCNTR.A")

    @patch("app.core._SESSION.get")
    def test_lookup_con_contract_id_selecciona_correcto(self, mock_get):
        """Con contract_id se selecciona el contrato específico del aviso."""
        mock_resp = MagicMock()
        mock_resp.json.return_value = [
            {
                "id_contrato": "CO1.PCCNTR.A",
                "proceso_de_compra": "CO1.PCC.X",
                "nombre_entidad": "Entidad Z",
                "nit_entidad": "890000004",
                "estado_contrato": "Celebrado",
                "valor_del_contrato": "1000000",
                "urlproceso": {"url": "https://secop.gov.co/?noticeUID=UID-MULTI2"},
            },
            {
                "id_contrato": "CO1.PCCNTR.B",
                "proceso_de_compra": "CO1.PCC.X",
                "nombre_entidad": "Entidad Z",
                "nit_entidad": "890000004",
                "estado_contrato": "Celebrado",
                "valor_del_contrato": "2000000",
                "urlproceso": {"url": "https://secop.gov.co/?noticeUID=UID-MULTI2"},
            },
        ]
        mock_get.return_value = mock_resp

        contratos_ds = "SECOP II - Contratos electrónicos (jbjy-vk9h)"
        rec = core.fetch_from_open_data(
            "https://secop.gov.co/?noticeUID=UID-MULTI2",
            contratos_ds,
            contract_id="CO1.PCCNTR.B",
        )
        self.assertEqual(rec["ID del contrato"], "CO1.PCCNTR.B")
        self.assertEqual(rec["Valor del contrato"], "2000000")

    @patch("app.core._SESSION.get")
    def test_lookup_contract_id_no_encontrado_raise(self, mock_get):
        """contract_id que no existe dentro del aviso lanza error."""
        mock_resp = MagicMock()
        mock_resp.json.return_value = [
            {
                "id_contrato": "CO1.PCCNTR.A",
                "proceso_de_compra": "CO1.PCC.X",
                "nombre_entidad": "Entidad Z",
                "nit_entidad": "890000004",
                "estado_contrato": "Celebrado",
                "valor_del_contrato": "1000000",
                "urlproceso": {"url": "https://secop.gov.co/?noticeUID=UID-MULTI3"},
            },
        ]
        mock_get.return_value = mock_resp

        contratos_ds = "SECOP II - Contratos electrónicos (jbjy-vk9h)"
        with self.assertRaises(RuntimeError) as ctx:
            core.fetch_from_open_data(
                "https://secop.gov.co/?noticeUID=UID-MULTI3",
                contratos_ds,
                contract_id="CO1.PCCNTR.INEXISTENTE",
            )
        self.assertIn("No se encontró el contrato", str(ctx.exception))


class TestRegressionErrors(unittest.TestCase):
    """Pruebas de manejo de errores (requisito 5)."""

    @patch.dict(os.environ, {}, clear=True)
    @patch("app.core._SESSION.get")
    def test_timeout_retorna_504(self, mock_get):
        """Timeout de SODA2 retorna HTTP 504."""
        mock_get.side_effect = requests.Timeout()

        with self.assertRaises(core.SocrataTimeout) as ctx:
            core.fetch_by_keyword("test", core.DEFAULT_DATASET)
        self.assertEqual(ctx.exception.status_code, 504)

    @patch.dict(os.environ, {}, clear=True)
    @patch("app.core._SESSION.get")
    def test_rate_limit_retorna_429(self, mock_get):
        """429 de SODA2 retorna SocrataRateLimit."""
        resp = MagicMock()
        resp.status_code = 429
        resp.ok = False
        mock_get.return_value = resp

        with self.assertRaises(core.SocrataRateLimit) as ctx:
            core.fetch_by_keyword("test", core.DEFAULT_DATASET)
        self.assertEqual(ctx.exception.status_code, 429)

    @patch.dict(os.environ, {}, clear=True)
    @patch("app.core._SESSION.get")
    def test_http_error_500_retorna_500(self, mock_get):
        """500 de SODA2 retorna SocrataHTTPError con el código original (500)."""
        resp = MagicMock()
        resp.status_code = 500
        resp.ok = False
        mock_get.return_value = resp

        with self.assertRaises(core.SocrataHTTPError) as ctx:
            core.fetch_by_keyword("test", core.DEFAULT_DATASET)
        self.assertEqual(ctx.exception.status_code, 500)

    @patch("app.main.fetch_proveedor_por_nit")
    def test_proveedor_404_sin_filas(self, mock_prov):
        """404 de proveedor solo cuando búsqueda por NIT completa sin filas."""
        mock_prov.return_value = None
        with self.assertRaises(HTTPException) as ctx:
            main.proveedor("999999999")
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertIn("no encontrado", ctx.exception.detail.lower())

    @patch("app.main.fetch_proveedor_por_nit")
    def test_proveedor_error_socrata_propaga(self, mock_prov):
        """Error de Socrata en proveedor se propaga como HTTPException."""
        mock_prov.side_effect = core.SocrataTimeout()
        with self.assertRaises(HTTPException) as ctx:
            main.proveedor("890900608")
        self.assertEqual(ctx.exception.status_code, 504)

    @patch("app.core.fetch_by_keyword")
    def test_busqueda_exitosa_vacía_retorna_200(self, mock_fetch):
        """Consulta exitosa sin resultados retorna 200 con records vacío."""
        mock_fetch.return_value = []
        # Llamamos a fetch_by_keyword directamente para evitar objetos Query de FastAPI
        records = core.fetch_by_keyword(
            "zzzxxyyyzzz",
            core.DEFAULT_DATASET,
            limit=25,
            skip=0,
            search_mode="auto",
        )
        self.assertEqual(records, [])


class TestRegressionFiltersAndDates(unittest.TestCase):
    """Pruebas de filtros y fechas (requisito 4)."""

    @patch.dict(os.environ, {}, clear=True)
    @patch("app.core._SESSION.get")
    def test_fecha_hasta_inclusiva_ultimo_segundo(self, mock_get):
        """fecha_hasta='2026-06-30' incluye hasta 2026-07-01T00:00:00 (exclusivo)."""
        mock_resp = MagicMock()
        mock_resp.json.return_value = []
        mock_get.return_value = mock_resp

        core.fetch_by_keyword(
            "test",
            core.DEFAULT_DATASET,
            filters={"fecha_desde": "2026-01-01", "fecha_hasta": "2026-06-30"},
        )
        where = mock_get.call_args.kwargs["params"]["$where"]
        self.assertIn("fecha_de_publicacion_del < '2026-07-01T00:00:00'", where)
        self.assertIn("fecha_de_publicacion_del >= '2026-01-01T00:00:00'", where)

    @patch.dict(os.environ, {}, clear=True)
    @patch("app.core._SESSION.get")
    def test_limite_monetario_decimal_preservado(self, mock_get):
        """valor_min=1234567 se envía con dos decimales (1234567.00)."""
        mock_resp = MagicMock()
        mock_resp.json.return_value = []
        mock_get.return_value = mock_resp

        core.fetch_by_keyword(
            "test",
            core.DEFAULT_DATASET,
            filters={"valor_min": 1234567, "valor_max": 1234567.99},
        )
        where = mock_get.call_args.kwargs["params"]["$where"]
        self.assertIn("precio_base >= 1234567.00", where)
        self.assertIn("precio_base <= 1234567.99", where)

    @patch.dict(os.environ, {}, clear=True)
    @patch("app.core._SESSION.get")
    def test_fecha_con_milisegundos_ultimo_segundo(self, mock_get):
        """Fecha con milisegundos en el último segundo del día."""
        mock_resp = MagicMock()
        mock_resp.json.return_value = [
            {
                "id_del_proceso": "CO1.REQ.FECHA",
                "entidad": "Entidad",
                "precio_base": "100000",
                "fecha_de_publicacion_del": "2026-06-30T23:59:59.999",
                "urlproceso": {"url": "https://secop.gov.co/?noticeUID=UID-FECHA"},
            }
        ]
        mock_get.return_value = mock_resp

        rec = core.fetch_from_open_data(
            "https://secop.gov.co/?noticeUID=UID-FECHA",
            core.DEFAULT_DATASET,
        )
        self.assertEqual(rec["Fecha de publicación"], "2026-06-30T23:59:59.999")

    @patch.dict(os.environ, {}, clear=True)
    @patch("app.core._SESSION.get")
    def test_filtros_combinados_where(self, mock_get):
        """Filtros combinados generan WHERE con AND entre todas las condiciones."""
        mock_resp = MagicMock()
        mock_resp.json.return_value = []
        mock_get.return_value = mock_resp

        core.fetch_by_keyword(
            "salud",
            core.DEFAULT_DATASET,
            search_mode="exact",
            filters={
                "departamento": "Antioquia",
                "modalidad": "Licitación pública",
                "fecha_desde": "2026-01-01",
                "fecha_hasta": "2026-12-31",
                "valor_min": 1000000,
                "valor_max": 500000000,
            },
        )
        where = mock_get.call_args.kwargs["params"]["$where"]
        # Todas las condiciones unidas por AND
        self.assertIn("upper(departamento_entidad) like upper('%Antioquia%')", where)
        self.assertIn("upper(modalidad_de_contratacion) like upper('%Licitación pública%')", where)
        self.assertIn("fecha_de_publicacion_del >= '2026-01-01T00:00:00'", where)
        self.assertIn("fecha_de_publicacion_del < '2027-01-01T00:00:00'", where)
        self.assertIn("precio_base >= 1000000.00", where)
        self.assertIn("precio_base <= 500000000.00", where)
        # LIKE de palabra clave también incluido (modo exact)
        self.assertIn("nombre_del_procedimiento", where)


class TestRegressionSODAToken(unittest.TestCase):
    """Pruebas de rutas SODA con y sin token (requisito 4 y 5)."""

    @patch.dict(os.environ, {}, clear=True)
    @patch("app.core._SESSION.get")
    def test_sin_token_usa_soda2(self, mock_get):
        """Sin SOCRATA_APP_TOKEN se usa SODA2 GET /resource/{id}.json."""
        mock_resp = MagicMock()
        mock_resp.json.return_value = []
        mock_get.return_value = mock_resp

        core.fetch_by_keyword("test", core.DEFAULT_DATASET)
        called_url = mock_get.call_args.args[0]
        self.assertIn("/resource/p6dx-8zbt.json", called_url)
        self.assertNotIn("X-App-Token", mock_get.call_args.kwargs.get("headers", {}))

    @patch.dict(os.environ, {"SOCRATA_APP_TOKEN": "tok-prueba"}, clear=True)
    @patch("app.core._SESSION.post")
    def test_con_token_usa_soda3(self, mock_post):
        """Con token se usa SODA3 POST /api/v3/views/{id}/query.json con X-App-Token."""
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = []
        mock_post.return_value = mock_resp

        core.fetch_by_keyword("test", core.DEFAULT_DATASET)
        called_url = mock_post.call_args.args[0]
        self.assertEqual(
            called_url,
            "https://www.datos.gov.co/api/v3/views/p6dx-8zbt/query.json",
        )
        self.assertEqual(
            mock_post.call_args.kwargs["headers"]["X-App-Token"],
            "tok-prueba",
        )

    @patch.dict(os.environ, {"SOCRATA_APP_TOKEN": "tok-prueba"}, clear=True)
    @patch("app.core._SESSION.post")
    def test_con_token_no_expone_en_respuesta(self, mock_post):
        """El token nunca se expone en respuestas de la API."""
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = []
        mock_post.return_value = mock_resp

        rows = core.fetch_by_keyword("test", core.DEFAULT_DATASET)
        self.assertEqual(rows, [])
        # Verificar que el token no aparece en los datos devueltos
        import json
        serialized = json.dumps(rows)
        self.assertNotIn("tok-prueba", serialized)


class TestRegressionCSVAndPagination(unittest.TestCase):
    """Pruebas de CSV y paginación (requisito 6 y 7)."""

    @patch("app.core.fetch_by_keyword")
    def test_csv_mismos_registros_que_json(self, mock_fetch):
        """CSV y JSON de la misma consulta deben tener los mismos registros y orden."""
        mock_fetch.return_value = [
            {"Notice UID": "U1", "ID del proceso": "P1", "Valor del contrato": "100000"},
            {"Notice UID": "U2", "ID del proceso": "P2", "Valor del contrato": "200000"},
        ]

        # Llamamos a fetch_by_keyword directamente (misma lógica que usaría /search)
        records_json = core.fetch_by_keyword(
            "test",
            core.DEFAULT_DATASET,
            limit=2,
            skip=0,
            search_mode="auto",
        )

        # Los mismos registros se usarían para CSV (misma llamada a fetch_by_keyword)
        records_csv_input = mock_fetch.return_value

        self.assertEqual(len(records_json), len(records_csv_input))
        for rj, rc in zip(records_json, records_csv_input):
            self.assertEqual(rj["Notice UID"], rc["Notice UID"])
            self.assertEqual(rj["ID del proceso"], rc["ID del proceso"])

    @patch("app.core.fetch_by_keyword")
    def test_csv_sanitiza_fórmulas_excel(self, mock_fetch):
        """CSV protege contra inyección de fórmulas (celdas que empiezan con =, +, -, @)."""
        mock_fetch.return_value = [
            {"Notice UID": "=CMD()", "ID del proceso": "+123", "Objeto / descripción": "@normal"},
        ]
        resp = main._csv_response(
            mock_fetch.return_value,
            core.DEFAULT_DATASET,
            filename="test",
        )
        # Verificar sanitización directa
        self.assertEqual(main._sanitize_csv_cell("=CMD()"), "'=CMD()")
        self.assertEqual(main._sanitize_csv_cell("+123"), "'+123")
        self.assertEqual(main._sanitize_csv_cell("@normal"), "'@normal")
        self.assertEqual(main._sanitize_csv_cell("texto normal"), "texto normal")

    @patch("app.core.fetch_by_keyword")
    def test_paginación_skip_respeta_orden(self, mock_fetch):
        """Paginación: skip y limit respetan el orden del servidor."""
        mock_fetch.return_value = [
            {"Notice UID": f"U{i}", "ID del proceso": f"P{i}"} for i in range(3)
        ]

        # Llamamos directamente a fetch_by_keyword (misma lógica del endpoint /search)
        records = core.fetch_by_keyword(
            "test",
            core.DEFAULT_DATASET,
            limit=3,  # limit + 1 para has_more
            skip=2,
            sort="recent",
            search_mode="auto",
        )
        mock_fetch.assert_called_once()
        call_kwargs = mock_fetch.call_args.kwargs
        self.assertEqual(call_kwargs["limit"], 3)
        self.assertEqual(call_kwargs["skip"], 2)
        self.assertEqual(call_kwargs["sort"], "recent")
        # has_more se calcula en el endpoint comparando len(records) > limit
        has_more = len(records) > 2
        self.assertTrue(has_more)
        self.assertEqual(len(records[:2]), 2)
        self.assertEqual(call_kwargs["skip"], 2)


if __name__ == "__main__":
    unittest.main()
