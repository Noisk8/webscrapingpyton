from datetime import datetime
import os
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse
import re

import requests

# --- Sesión HTTP compartida ---

_SESSION = requests.Session()
_SESSION.headers.update({"User-Agent": "AnalizadorSECOP/1.0"})

# --- Configuración de datasets ---

DATASETS: Dict[str, Dict[str, Any]] = {
    "SECOP II - Procesos (p6dx-8zbt)": {
        "id": "p6dx-8zbt",
        "fields": [
            "Notice UID",
            "ID del proceso",
            "Referencia",
            "Entidad contratante",
            "NIT entidad",
            "Orden entidad",
            "Estado del procedimiento",
            "Fase",
            "Adjudicado",
            "Proveedor adjudicado",
            "NIT proveedor",
            "Modalidad de contratación",
            "Justificación modalidad",
            "Tipo de contrato",
            "Categoría principal",
            "Objeto / descripción",
            "Descripción del contrato",
            "Valor del contrato",
            "Presupuesto base",
            "Proveedores invitados",
            "Proveedores únicos con oferta",
            "Respuestas al procedimiento",
            "Duración",
            "Ubicación",
            "Fecha de publicación",
            "Fecha de adjudicación",
            "URL proceso",
        ],
        "currency_fields": {"Valor del contrato", "Presupuesto base"},
        "select_columns": [
            "id_del_proceso",
            "referencia_del_proceso",
            "entidad",
            "nit_entidad",
            "ordenentidad",
            "estado_del_procedimiento",
            "estado_resumen",
            "fase",
            "adjudicado",
            "nombre_del_proveedor",
            "nombre_del_adjudicador",
            "nit_del_proveedor_adjudicado",
            "modalidad_de_contratacion",
            "justificaci_n_modalidad_de",
            "tipo_de_contrato",
            "codigo_principal_de_categoria",
            "nombre_del_procedimiento",
            "descripci_n_del_procedimiento",
            "valor_total_adjudicacion",
            "precio_base",
            "proveedores_invitados",
            "proveedores_unicos_con",
            "respuestas_al_procedimiento",
            "duracion",
            "unidad_de_duracion",
            "departamento_entidad",
            "ciudad_entidad",
            "fecha_de_publicacion_del",
            "fecha_adjudicacion",
            "urlproceso",
        ],
        "type": "procesos",
    },
    "SECOP II - Contratos electrónicos (jbjy-vk9h)": {
        "id": "jbjy-vk9h",
        "fields": [
            "Notice UID",
            "ID del proceso",
            "ID del contrato",
            "Referencia",
            "Entidad contratante",
            "NIT entidad",
            "Sector",
            "Rama",
            "Orden",
            "Estado del contrato",
            "Adjudicado",
            "Proveedor adjudicado",
            "NIT proveedor",
            "Es PyME",
            "Modalidad de contratación",
            "Tipo de contrato",
            "Objeto / descripción",
            "Descripción del contrato",
            "Valor del contrato",
            "Valor facturado",
            "Valor pagado",
            "Valor pendiente de pago",
            "Valor pago adelantado",
            "Origen de recursos",
            "Duración",
            "Días adicionados",
            "Prorrogable",
            "Supervisor",
            "Ordenador del gasto",
            "Ubicación",
            "Fecha de firma",
            "Fecha de inicio",
            "Fecha de fin",
            "URL proceso",
        ],
        "currency_fields": {
            "Valor del contrato",
            "Valor facturado",
            "Valor pagado",
            "Valor pendiente de pago",
            "Valor pago adelantado",
        },
        "select_columns": [
            "proceso_de_compra",
            "id_contrato",
            "referencia_del_contrato",
            "nombre_entidad",
            "nit_entidad",
            "sector",
            "rama",
            "orden",
            "estado_contrato",
            "proveedor_adjudicado",
            "documento_proveedor",
            "es_pyme",
            "modalidad_de_contratacion",
            "tipo_de_contrato",
            "objeto_del_contrato",
            "descripcion_del_proceso",
            "valor_del_contrato",
            "valor_facturado",
            "valor_pagado",
            "valor_pendiente_de_pago",
            "valor_de_pago_adelantado",
            "origen_de_los_recursos",
            "duraci_n_del_contrato",
            "dias_adicionados",
            "el_contrato_puede_ser_prorrogado",
            "nombre_supervisor",
            "nombre_ordenador_del_gasto",
            "departamento",
            "ciudad",
            "fecha_de_firma",
            "fecha_de_inicio_del_contrato",
            "fecha_de_fin_del_contrato",
            "urlproceso",
        ],
        "type": "contratos",
    },
}

PROVEEDORES_DATASET_ID = "qmzu-gj57"
PROVEEDOR_SELECT_COLUMNS = [
    "nit",
    "nombre",
    "esta_activa",
    "tipo_empresa",
    "tama_o_entidad",
    "espyme",
    "nombre_representante_legal",
    "descripcion_categoria_principal",
    "correo",
    "telefono",
    "sitio_web",
    "direccion",
    "departamento",
    "municipio",
    "ubicacion",
    "pais",
    "fecha_creacion",
]
PROVEEDOR_FIELDS = [
    "NIT",
    "Nombre",
    "Estado activo",
    "Tipo de empresa",
    "Tamaño entidad",
    "Es PyME",
    "Representante legal",
    "Categoría principal",
    "Correo",
    "Teléfono",
    "Sitio web",
    "Dirección",
    "Departamento",
    "Municipio",
    "Ubicación",
    "País",
    "Fecha de creación",
]
DEFAULT_DATASET = list(DATASETS.keys())[0]


# --- Utilidades de normalización ---


def _escape_soql_like(value: str) -> str:
    """Escapa comillas simples y comodines para uso seguro en SoQL LIKE."""
    escaped = value.replace("\\", "\\\\").replace("'", "''")
    return escaped.replace("%", "\\%").replace("_", "\\_")


def _extract_urlproceso(row: dict) -> Optional[str]:
    raw = row.get("urlproceso")
    if isinstance(raw, dict):
        return raw.get("url")
    if isinstance(raw, str):
        return raw
    return None


def _clean_record(record: dict) -> dict:
    """Normaliza espacios y valores vacíos en un registro."""
    for k, v in record.items():
        if isinstance(v, str):
            record[k] = v.strip()
        if record[k] in ("", None, "NULL", "null"):
            record[k] = "No disponible"
    return record


def get_notice_uid(url: str) -> Optional[str]:
    """Extrae noticeUID de la URL SECOP."""
    parsed = urlparse(url.strip())
    params = parse_qs(parsed.query)
    for key in ("noticeUID", "noticeUid", "noticeuid", "NoticeUID"):
        if params.get(key):
            uid = params[key][0].strip()
            if uid:
                return uid
    return None


def pick_first(row: dict, *keys) -> Optional[str]:
    """Devuelve el primer valor no vacío de las claves indicadas."""
    for k in keys:
        val = row.get(k)
        if val not in (None, "", "NULL", "null"):
            return val
    return None


def format_plazo(row: dict) -> Optional[str]:
    duracion = row.get("duracion")
    unidad = row.get("unidad_de_duracion")
    if duracion and unidad:
        return f"{duracion} {unidad}"
    if duracion:
        return str(duracion)
    return None


def _format_city_department(row: dict, city_key: str, dep_key: str) -> Optional[str]:
    dep = row.get(dep_key)
    ciudad = row.get(city_key)
    parts = [p for p in [ciudad, dep] if p]
    return ", ".join(parts) if parts else None


def format_ubicacion(row: dict) -> Optional[str]:
    return _format_city_department(row, "ciudad_entidad", "departamento_entidad")


def format_ubicacion_contrato(row: dict) -> Optional[str]:
    return _format_city_department(row, "ciudad", "departamento")


def normalize_proceso(row: dict, notice_uid: str) -> dict:
    """Mapea el registro crudo de Datos Abiertos a campos legibles (procesos).

    - ``Valor del contrato`` refleja exclusivamente ``valor_total_adjudicacion``.
      Si el proceso no está adjudicado, el campo queda como ``No disponible``
      (no se rellena con el presupuesto base).
    - ``Presupuesto base`` refleja exclusivamente ``precio_base`` y siempre se
      conserva, incluso cuando vale 0.
    """
    objeto = pick_first(row, "nombre_del_procedimiento", "descripci_n_del_procedimiento")
    descripcion = pick_first(row, "descripci_n_del_procedimiento", "nombre_del_procedimiento")
    return {
        "Notice UID": notice_uid,
        "ID del proceso": row.get("id_del_proceso"),
        "Referencia": row.get("referencia_del_proceso"),
        "Entidad contratante": row.get("entidad"),
        "NIT entidad": row.get("nit_entidad"),
        "Orden entidad": row.get("ordenentidad"),
        "Estado del procedimiento": pick_first(
            row, "estado_del_procedimiento", "estado_resumen"
        ),
        "Fase": row.get("fase"),
        "Adjudicado": row.get("adjudicado"),
        "Proveedor adjudicado": pick_first(
            row, "nombre_del_proveedor", "nombre_del_adjudicador"
        ),
        "NIT proveedor": row.get("nit_del_proveedor_adjudicado"),
        "Modalidad de contratación": row.get("modalidad_de_contratacion"),
        "Justificación modalidad": row.get("justificaci_n_modalidad_de"),
        "Tipo de contrato": row.get("tipo_de_contrato"),
        "Categoría principal": row.get("codigo_principal_de_categoria"),
        "Objeto / descripción": objeto,
        "Descripción del contrato": descripcion,
        "Valor del contrato": row.get("valor_total_adjudicacion"),
        "Presupuesto base": row.get("precio_base"),
        "Proveedores invitados": row.get("proveedores_invitados"),
        "Proveedores únicos con oferta": row.get("proveedores_unicos_con"),
        "Respuestas al procedimiento": row.get("respuestas_al_procedimiento"),
        "Duración": format_plazo(row),
        "Ubicación": format_ubicacion(row),
        "Fecha de publicación": row.get("fecha_de_publicacion_del"),
        "Fecha de adjudicación": row.get("fecha_adjudicacion"),
        "URL proceso": _extract_urlproceso(row),
    }


def normalize_contrato(row: dict, notice_uid: str) -> dict:
    """Normaliza registros del dataset de contratos electrónicos (jbjy-vk9h)."""
    return {
        "Notice UID": notice_uid,
        "ID del proceso": row.get("proceso_de_compra"),
        "ID del contrato": row.get("id_contrato"),
        "Referencia": row.get("referencia_del_contrato"),
        "Entidad contratante": row.get("nombre_entidad"),
        "NIT entidad": row.get("nit_entidad"),
        "Sector": row.get("sector"),
        "Rama": row.get("rama"),
        "Orden": row.get("orden"),
        "Estado del contrato": row.get("estado_contrato"),
        "Adjudicado": row.get("adjudicado") or row.get("estado_contrato"),
        "Proveedor adjudicado": row.get("proveedor_adjudicado"),
        "NIT proveedor": row.get("documento_proveedor"),
        "Es PyME": row.get("es_pyme"),
        "Modalidad de contratación": row.get("modalidad_de_contratacion"),
        "Tipo de contrato": row.get("tipo_de_contrato"),
        "Objeto / descripción": pick_first(
            row, "objeto_del_contrato", "descripcion_del_proceso"
        ),
        "Descripción del contrato": pick_first(
            row, "descripcion_del_proceso", "objeto_del_contrato"
        ),
        "Valor del contrato": row.get("valor_del_contrato"),
        "Valor facturado": row.get("valor_facturado"),
        "Valor pagado": row.get("valor_pagado"),
        "Valor pendiente de pago": row.get("valor_pendiente_de_pago"),
        "Valor pago adelantado": row.get("valor_de_pago_adelantado"),
        "Origen de recursos": row.get("origen_de_los_recursos"),
        "Duración": row.get("duraci_n_del_contrato"),
        "Días adicionados": row.get("dias_adicionados"),
        "Prorrogable": row.get("el_contrato_puede_ser_prorrogado"),
        "Supervisor": row.get("nombre_supervisor"),
        "Ordenador del gasto": row.get("nombre_ordenador_del_gasto"),
        "Ubicación": format_ubicacion_contrato(row),
        "Fecha de firma": row.get("fecha_de_firma"),
        "Fecha de inicio": row.get("fecha_de_inicio_del_contrato"),
        "Fecha de fin": row.get("fecha_de_fin_del_contrato"),
        "URL proceso": _extract_urlproceso(row),
    }


def _extract_notice_from_row(row: dict) -> str:
    """Intenta extraer noticeUID desde urlproceso.url en la fila."""
    url = _extract_urlproceso(row)
    if not url:
        return "No disponible"
    return get_notice_uid(url) or "No disponible"


def _normalize_row(ds_type: str, row: dict, notice_uid: str) -> dict:
    if ds_type == "procesos":
        record = normalize_proceso(row, notice_uid)
    elif ds_type == "contratos":
        record = normalize_contrato(row, notice_uid)
    else:
        raise ValueError("Tipo de dataset no soportado.")
    return _clean_record(record)


# --- Consultas a Datos Abiertos (SODA2 / SODA3) ---


def _get_app_token() -> Optional[str]:
    """Obtiene el App Token de Socrata/Datos Abiertos si fue configurado."""
    token = (os.getenv("SOCRATA_APP_TOKEN") or os.getenv("DATOS_APP_TOKEN") or "").strip()
    return token or None


def _escape_soql_literal(value: str) -> str:
    """Escapa comillas simples para literales SoQL entre comillas simples."""
    return str(value).replace("'", "''")


SORT_CLAUSES: Dict[str, Dict[str, str]] = {
    "procesos": {
        "default": ":id ASC",
        "recent": "fecha_de_publicacion_del DESC, :id ASC",
        "value_desc": "precio_base DESC, :id ASC",
        "value_asc": "precio_base ASC, :id ASC",
    },
    "contratos": {
        "default": ":id ASC",
        "recent": "fecha_de_firma DESC, :id ASC",
        "value_desc": "valor_del_contrato DESC, :id ASC",
        "value_asc": "valor_del_contrato ASC, :id ASC",
    },
}

FILTER_COLUMNS: Dict[str, Dict[str, str]] = {
    "procesos": {
        "departamento": "departamento_entidad",
        "modalidad": "modalidad_de_contratacion",
        "fecha": "fecha_de_publicacion_del",
        "valor": "precio_base",
    },
    "contratos": {
        "departamento": "departamento",
        "modalidad": "modalidad_de_contratacion",
        "fecha": "fecha_de_firma",
        "valor": "valor_del_contrato",
    },
}


def _parse_iso_date(value: str, field_name: str) -> str:
    cleaned = str(value).strip()
    try:
        datetime.strptime(cleaned, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError(f"Formato inválido para {field_name}; usa YYYY-MM-DD.") from exc
    return cleaned


def _date_plus_one_day(date_str: str) -> str:
    """Devuelve la fecha ISO del día siguiente a `date_str` (YYYY-MM-DD)."""
    dt = datetime.strptime(date_str, "%Y-%m-%d")
    return (dt.replace(hour=0, minute=0, second=0, microsecond=0)
            .fromordinal(dt.toordinal() + 1)
            .strftime("%Y-%m-%d"))


def _build_filter_clauses(ds_type: str, filters: Optional[Dict[str, Any]]) -> List[str]:
    """Construye condiciones SoQL seguras a partir de filtros estructurados.

    Reglas de fechas:
    - ``fecha_desde`` es inclusiva desde el inicio del día (>= T00:00:00).
    - ``fecha_hasta`` es inclusiva hasta el final del día mediante
      ``< (fecha_hasta + 1 día) T00:00:00`` (inicio exclusivo del día siguiente),
      lo que conserva milisegundos y evita perder el último segundo.
    """
    if not filters:
        return []

    cols = FILTER_COLUMNS[ds_type]
    clauses: List[str] = []

    departamento = (filters.get("departamento") or "").strip()
    if departamento:
        clauses.append(
            f"upper({cols['departamento']}) like upper('%{_escape_soql_like(departamento)}%')"
        )

    modalidad = (filters.get("modalidad") or "").strip()
    if modalidad:
        clauses.append(
            f"upper({cols['modalidad']}) like upper('%{_escape_soql_like(modalidad)}%')"
        )

    fecha_desde = (filters.get("fecha_desde") or "").strip()
    fecha_hasta = (filters.get("fecha_hasta") or "").strip()
    if fecha_desde:
        fecha_desde = _parse_iso_date(fecha_desde, "fecha_desde")
        clauses.append(f"{cols['fecha']} >= '{fecha_desde}T00:00:00'")
    if fecha_hasta:
        fecha_hasta = _parse_iso_date(fecha_hasta, "fecha_hasta")
        fecha_hasta_excl = _date_plus_one_day(fecha_hasta)
        clauses.append(f"{cols['fecha']} < '{fecha_hasta_excl}T00:00:00'")
    if fecha_desde and fecha_hasta and fecha_desde > fecha_hasta:
        raise ValueError("'fecha_desde' no puede ser posterior a 'fecha_hasta'.")

    valor_min = filters.get("valor_min")
    valor_max = filters.get("valor_max")
    if valor_min is not None and valor_min != "":
        vmin = float(valor_min)
        if vmin < 0:
            raise ValueError("'valor_min' no puede ser negativo.")
        # Se usa representación decimal completa para preservar precisión
        # en la consulta SoQL (ej. 1234567.00 no se trunca a notación científica).
        clauses.append(f"{cols['valor']} >= {vmin:.2f}")
    else:
        vmin = None

    if valor_max is not None and valor_max != "":
        vmax = float(valor_max)
        if vmax < 0:
            raise ValueError("'valor_max' no puede ser negativo.")
        clauses.append(f"{cols['valor']} <= {vmax:.2f}")
    else:
        vmax = None

    if vmin is not None and vmax is not None and vmin > vmax:
        raise ValueError("'valor_min' no puede ser mayor que 'valor_max'.")

    return clauses


def _query_socrata(
    dataset_id: str,
    *,
    select_columns: Optional[List[str]] = None,
    where_clause: Optional[str] = None,
    exact_filters: Optional[Dict[str, str]] = None,
    q: Optional[str] = None,
    order_by: Optional[str] = None,
    limit: int = 25,
    skip: int = 0,
    timeout: int = 20,
) -> List[dict]:
    """
    Ejecuta una consulta contra Datos Abiertos.
    - Si existe `SOCRATA_APP_TOKEN` (o `DATOS_APP_TOKEN`), usa API v3
      (`/api/v3/views/{id}/query.json`) por POST con respaldo automático a v2.
    - Sin token, usa SODA2 (`/resource/{id}.json`), que no exige autenticación.
    """
    token = _get_app_token()
    headers = {"X-App-Token": token} if token else {}
    select_sql = ", ".join(select_columns) if select_columns else "*"

    def _classify_error(resp, method: str, endpoint: str) -> SocrataError:
        status = resp.status_code
        if status == 429:
            return SocrataRateLimit()
        if status == 408 or status == 504:
            return SocrataTimeout()
        if 400 <= status < 500:
            return SocrataHTTPError(
                f"Error {status} del cliente al consultar {endpoint}", status_code=status
            )
        if 500 <= status < 600:
            return SocrataHTTPError(
                f"Error {status} del servidor de Datos Abiertos", status_code=status
            )
        return SocrataUnexpectedResponse(
            f"Respuesta inesperada ({status}) de {endpoint}"
        )

    def _parse_response(resp, method: str, endpoint: str) -> List[dict]:
        try:
            data = resp.json()
        except (ValueError, KeyError):
            raise SocrataUnexpectedResponse(
                f"No se pudo decodificar la respuesta de {endpoint}"
            )
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and "rows" in data:
            return data["rows"]
        return []

    if token:
        v3_endpoint = f"https://www.datos.gov.co/api/v3/views/{dataset_id}/query.json"
        clauses = []
        if where_clause:
            clauses.append(f"({where_clause})")
        if exact_filters:
            for col, val in exact_filters.items():
                clauses.append(f"{col} = '{_escape_soql_literal(val)}'")

        soql_parts = [f"SELECT {select_sql}"]
        if clauses:
            soql_parts.append(f"WHERE {' AND '.join(clauses)}")
        if order_by:
            soql_parts.append(f"ORDER BY {order_by}")

        body: Dict[str, Any] = {"includeSynthetic": False}
        if not order_by and limit > 0 and skip % limit == 0:
            body["page"] = {"pageNumber": (skip // limit) + 1, "pageSize": int(limit)}
        else:
            soql_parts.append(f"LIMIT {int(limit)}")
            if skip > 0:
                soql_parts.append(f"OFFSET {int(skip)}")
        body["query"] = " ".join(soql_parts)

        try:
            v3_resp = _SESSION.post(
                v3_endpoint,
                headers=headers,
                json=body,
                timeout=timeout,
            )
        except requests.Timeout:
            raise SocrataTimeout()
        except requests.RequestException as req_err:
            raise SocrataHTTPError(str(req_err), status_code=502)

        if v3_resp.status_code not in (401, 403):
            if not v3_resp.ok:
                raise _classify_error(v3_resp, "POST", v3_endpoint)
            data = _parse_response(v3_resp, "POST", v3_endpoint)
            return data

    v2_endpoint = f"https://www.datos.gov.co/resource/{dataset_id}.json"
    params: Dict[str, Any] = {"$limit": int(limit)}
    if select_columns:
        params["$select"] = ",".join(select_columns)
    if q:
        params["$q"] = q
    if order_by:
        params["$order"] = order_by
    if skip > 0:
        params["$offset"] = int(skip)
    if where_clause:
        params["$where"] = where_clause
    if exact_filters:
        params.update(exact_filters)

    try:
        resp = _SESSION.get(v2_endpoint, params=params, headers=headers, timeout=timeout)
    except requests.Timeout:
        raise SocrataTimeout()
    except requests.RequestException as req_err:
        raise SocrataHTTPError(str(req_err), status_code=502)

    if not resp.ok:
        raise _classify_error(resp, "GET", v2_endpoint)

    return _parse_response(resp, "GET", v2_endpoint)


def fetch_from_open_data(
    url: str, dataset_key: str, contract_id: Optional[str] = None
) -> dict:
    """
    Consulta Datos Abiertos con el noticeUID extraído de la URL
    usando el dataset seleccionado.

    - Extrae el noticeUID de la URL solicitada.
    - Consulta SODA con LIKE para capturar todos los registros cuya URL
      contenga ese noticeUID (incluye posibles coincidencias por prefijo).
    - Filtra en servidor comparando el noticeUID extraído de cada fila
      contra el noticeUID solicitado, evitando que un UID con prefijo común
      desplace al correcto.
    - Si varios contratos comparten el mismo aviso (mismo noticeUID), se
      devuelve el primero y se expone ``_multiple_contracts`` con la lista de
      IDs de contrato para que el cliente pueda seleccionar.
    """
    if dataset_key not in DATASETS:
        raise ValueError("Dataset no soportado.")

    notice_uid = get_notice_uid(url)
    if not notice_uid:
        raise ValueError("No se encontró noticeUID en la URL SECOP.")

    ds = DATASETS[dataset_key]
    safe_uid = _escape_soql_like(notice_uid)
    # Pedimos más filas de las necesarias para poder filtrar por coincidencia
    # exacta del noticeUID en el lado del servidor.
    rows = _query_socrata(
        ds["id"],
        select_columns=ds.get("select_columns"),
        where_clause=f"upper(urlproceso.url) like upper('%{safe_uid}%')",
        limit=10,
        timeout=20,
    )

    if not rows:
        raise RuntimeError(
            "No se encontró el proceso/contrato en Datos Abiertos.\n"
            "Asegúrate de que el noticeUID exista o intenta más tarde."
        )

    # Filtrar por coincidencia exacta del noticeUID extraído de la URL de cada fila
    exact_matches: List[dict] = []
    for row in rows:
        row_notice_uid = _extract_notice_from_row(row)
        if row_notice_uid == notice_uid:
            exact_matches.append(row)

    if not exact_matches:
        raise RuntimeError(
            f"No se encontró un registro con noticeUID exactamente '{notice_uid}'.\n"
            "La URL contiene un prefijo compartido por varios avisos; "
            "verifica el noticeUID completo."
        )

    # Si se solicitó un contrato específico, filtrar por ID de contrato
    if contract_id:
        for row in exact_matches:
            row_contract_id = None
            if ds["type"] == "contratos":
                row_contract_id = row.get("id_contrato")
            else:
                row_contract_id = row.get("id_del_proceso")
            if row_contract_id and str(row_contract_id).strip() == contract_id.strip():
                record = _normalize_row(ds["type"], row, notice_uid)
                record["Consultado"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                return record
        raise RuntimeError(
            f"No se encontró el contrato '{contract_id}' dentro del aviso '{notice_uid}'."
        )

    if len(exact_matches) > 1:
        # Múltiples contratos para el mismo aviso: devolver el primero pero
        # exponer los IDs para que el cliente haga la selección.
        contract_ids: List[str] = []
        for row in exact_matches:
            cid = None
            if ds["type"] == "contratos":
                cid = row.get("id_contrato")
            else:
                cid = row.get("id_del_proceso")
            if cid and str(cid) not in contract_ids:
                contract_ids.append(str(cid))

        record = _normalize_row(ds["type"], exact_matches[0], notice_uid)
        record["Consultado"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        record["_multiple_contracts"] = True
        record["_contract_ids"] = contract_ids
        record["_notice_uid"] = notice_uid
        return record

    record = _normalize_row(ds["type"], exact_matches[0], notice_uid)
    record["Consultado"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return record


def _is_identifier_query(term: str) -> bool:
    """Detecta NITs, códigos o referencias que requieren coincidencia por subcadena (LIKE)."""
    return bool(re.fullmatch(r"\d+", term) or re.search(r"[.\-_/:]", term))


def fetch_by_keyword(
    term: Optional[str],
    dataset_key: str,
    limit: int = 25,
    skip: int = 0,
    sort: str = "default",
    search_mode: str = "auto",
    filters: Optional[Dict[str, Any]] = None,
) -> List[dict]:
    """
    Busca por palabra clave y/o filtros estructurados en servidor.
    - `search_mode='auto'` usa búsqueda full-text (`$q`) para texto libre en SODA2 y `LIKE` para códigos/NITs o SODA3.
    - `filters` soporta `departamento`, `modalidad`, `fecha_desde`, `fecha_hasta`, `valor_min`, `valor_max`.
    """
    if dataset_key not in DATASETS:
        raise ValueError("Dataset no soportado.")
    term = (term or "").strip()
    if search_mode not in ("auto", "fulltext", "exact"):
        raise ValueError("Modo de búsqueda no soportado.")

    ds = DATASETS[dataset_key]
    filter_clauses = _build_filter_clauses(ds["type"], filters)
    if not term and not filter_clauses:
        raise ValueError("Debes ingresar una palabra clave o al menos un filtro.")

    sort_map = SORT_CLAUSES[ds["type"]]
    if sort not in sort_map:
        raise ValueError("Criterio de ordenamiento no soportado.")
    order_by = sort_map[sort]

    use_fulltext = False
    where_parts: List[str] = list(filter_clauses)

    if term:
        like_pattern = _escape_soql_like(term)
        if ds["type"] == "procesos":
            cols = [
                "nombre_del_procedimiento",
                "descripci_n_del_procedimiento",
                "entidad",
                "nit_entidad",
                "nombre_del_proveedor",
                "nit_del_proveedor_adjudicado",
                "referencia_del_proceso",
                "id_del_proceso",
            ]
        else:
            cols = [
                "objeto_del_contrato",
                "descripcion_del_proceso",
                "nombre_entidad",
                "nit_entidad",
                "proveedor_adjudicado",
                "documento_proveedor",
                "referencia_del_contrato",
                "id_contrato",
            ]

        like_where = " OR ".join(
            [f"upper({c}) like upper('%{like_pattern}%')" for c in cols]
        )

        use_fulltext = (
            not _get_app_token()
            and (search_mode == "fulltext" or (search_mode == "auto" and not _is_identifier_query(term)))
        )
        if not use_fulltext:
            where_parts.insert(0, f"({like_where})")

    combined_where = " AND ".join(where_parts) if where_parts else None

    rows = _query_socrata(
        ds["id"],
        select_columns=ds.get("select_columns"),
        where_clause=combined_where,
        q=term if use_fulltext else None,
        order_by=order_by,
        limit=limit,
        skip=skip,
        timeout=20,
    )

    if not rows:
        return []

    return [
        _normalize_row(ds["type"], row, _extract_notice_from_row(row))
        for row in rows
    ]


class SocrataError(Exception):
    """Error base para fallos de Datos Abiertos con código de clasificación."""

    def __init__(self, message: str, code: str = "unexpected", status_code: int = 500):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


class SocrataTimeout(SocrataError):
    def __init__(self, message: str = "Tiempo de espera agotado consultando Datos Abiertos."):
        super().__init__(message, code="timeout", status_code=504)


class SocrataRateLimit(SocrataError):
    def __init__(self, message: str = "Límite de solicitudes de Datos Abiertos excedido. Reintenta más tarde."):
        super().__init__(message, code="rate_limit", status_code=429)


class SocrataHTTPError(SocrataError):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message, code="http_error", status_code=status_code)


class SocrataUnexpectedResponse(SocrataError):
    def __init__(self, message: str = "Respuesta inesperada de Datos Abiertos."):
        super().__init__(message, code="unexpected", status_code=502)


def fetch_proveedor_por_nit(nit: str) -> Optional[dict]:
    """
    Consulta Datos Abiertos (SECOP II – Proveedores Registrados)
    por NIT y devuelve la fila cruda.

    Retorna None únicamente cuando la búsqueda se completa sin filas.
    Propaga SocrataError para que el endpoint decida el código HTTP.
    """
    nit_clean = re.sub(r"\D", "", str(nit or ""))
    if not nit_clean:
        return None

    rows = _query_socrata(
        PROVEEDORES_DATASET_ID,
        select_columns=PROVEEDOR_SELECT_COLUMNS,
        exact_filters={"nit": nit_clean},
        limit=1,
        timeout=15,
    )

    if not rows:
        return None

    return rows[0]


def normalize_proveedor(row: dict) -> dict:
    """Mapea el registro crudo del dataset de proveedores (qmzu-gj57) a campos legibles."""
    nombre = pick_first(row, "nombre", "nombre_proveedor", "razon_social", "nombre_razon_social")
    nit = pick_first(row, "nit", "numero_identificacion", "identificacion")
    esta_activa = pick_first(row, "esta_activa")
    tipo_empresa = pick_first(row, "tipo_empresa", "tipo_de_empresa")
    tamano = pick_first(row, "tama_o_entidad")
    es_pyme = pick_first(row, "espyme", "es_pyme", "micro_empresa")
    rep_legal = pick_first(row, "nombre_representante_legal")
    categoria = pick_first(row, "descripcion_categoria_principal")
    correo = pick_first(row, "correo")
    telefono = pick_first(row, "telefono")
    sitio_web = pick_first(row, "sitio_web")
    direccion = pick_first(row, "direccion")
    departamento = pick_first(row, "departamento", "departamento_entidad")
    municipio = pick_first(row, "municipio", "ciudad_entidad", "ciudad")
    ubicacion = pick_first(row, "ubicacion", "ubicaci_n", "direccion")
    pais = pick_first(row, "pais", "pais_residencia")
    fecha_creacion = pick_first(row, "fecha_creacion", "fecha_de_creacion", "fecha_registro")

    return _clean_record({
        "NIT": nit,
        "Nombre": nombre,
        "Estado activo": esta_activa,
        "Tipo de empresa": tipo_empresa,
        "Tamaño entidad": tamano,
        "Es PyME": es_pyme,
        "Representante legal": rep_legal,
        "Categoría principal": categoria,
        "Correo": correo,
        "Teléfono": telefono,
        "Sitio web": sitio_web,
        "Dirección": direccion,
        "Departamento": departamento,
        "Municipio": municipio,
        "Ubicación": ubicacion,
        "País": pais,
        "Fecha de creación": fecha_creacion,
    })
