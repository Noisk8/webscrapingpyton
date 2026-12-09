import csv
import io
import re
from pathlib import Path
from typing import Callable, Dict, List, Optional, TypeVar

import requests
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.core import (
    DATASETS,
    DEFAULT_DATASET,
    PROVEEDOR_FIELDS,
    SocrataError,
    SocrataHTTPError,
    SocrataRateLimit,
    SocrataTimeout,
    SocrataUnexpectedResponse,
    fetch_by_keyword,
    fetch_from_open_data,
    fetch_proveedor_por_nit,
    normalize_proveedor,
)

T = TypeVar("T")


class LookupRequest(BaseModel):
    url: str = Field(..., min_length=1, description="URL de detalle SECOP II con noticeUID")
    dataset: str = Field(DEFAULT_DATASET, description="Nombre del dataset a consultar")
    contract_id: Optional[str] = Field(
        None, description="ID de contrato/processo para seleccionar cuando varios comparten el mismo noticeUID"
    )


def _run_open_data(fn: Callable[..., T], *args, **kwargs) -> T:
    """Ejecuta una consulta a Datos Abiertos traduciendo excepciones a HTTPException."""
    try:
        return fn(*args, **kwargs)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve)) from ve
    except SocrataTimeout as se:
        raise HTTPException(
            status_code=se.status_code,
            detail=str(se),
        ) from se
    except SocrataRateLimit as se:
        raise HTTPException(
            status_code=se.status_code,
            detail=str(se),
        ) from se
    except SocrataHTTPError as se:
        raise HTTPException(
            status_code=se.status_code,
            detail=str(se),
        ) from se
    except SocrataUnexpectedResponse as se:
        raise HTTPException(
            status_code=se.status_code,
            detail=str(se),
        ) from se
    except RuntimeError as re_err:
        raise HTTPException(status_code=404, detail=str(re_err)) from re_err
    except requests.RequestException as req_err:
        raise HTTPException(
            status_code=502,
            detail="Error al comunicarse con Datos Abiertos.",
        ) from req_err
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Error interno del servidor.") from exc


def _sanitize_csv_cell(value: object) -> str:
    """Evita inyección de fórmulas en hojas de cálculo al exportar CSV."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


def _csv_response(
    records: List[dict], dataset_key: str, filename: str = "secop_export"
) -> StreamingResponse:
    """Genera un archivo CSV UTF-8 (con BOM para Excel) a partir de registros normalizados."""
    if not records:
        raise HTTPException(status_code=404, detail="No hay datos para exportar.")

    ds = DATASETS.get(dataset_key, {})
    fields = ds.get("fields") or list(records[0].keys())

    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for rec in records:
        safe_row = {field: _sanitize_csv_cell(rec.get(field, "")) for field in fields}
        writer.writerow(safe_row)

    safe_name = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in filename)
    return StreamingResponse(
        iter([output.getvalue().encode("utf-8")]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}.csv"'},
    )


# --- FastAPI app ---

app = FastAPI(title="Analizador SECOP API", version="1.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/lookup")
def lookup(payload: LookupRequest) -> dict:
    record = _run_open_data(
        fetch_from_open_data, payload.url, payload.dataset,
        contract_id=payload.contract_id,
    )
    return {"dataset": payload.dataset, "record": record}


def _build_filters_dict(
    departamento: Optional[str],
    modalidad: Optional[str],
    fecha_desde: Optional[str],
    fecha_hasta: Optional[str],
    valor_min: Optional[float],
    valor_max: Optional[float],
) -> Dict[str, object]:
    return {
        k: v
        for k, v in {
            "departamento": departamento,
            "modalidad": modalidad,
            "fecha_desde": fecha_desde,
            "fecha_hasta": fecha_hasta,
            "valor_min": valor_min,
            "valor_max": valor_max,
        }.items()
        if v not in (None, "")
    }


@app.get("/search")
def search(
    term: Optional[str] = Query(None, description="Palabra clave a buscar"),
    dataset: str = Query(DEFAULT_DATASET, description="Dataset a usar"),
    limit: int = Query(25, ge=1, le=100, description="Cantidad máxima de resultados"),
    skip: int = Query(0, ge=0, description="Registros a saltar (paginación)"),
    sort: str = Query(
        "default",
        description="Orden en servidor: default, recent, value_desc, value_asc",
    ),
    search_mode: str = Query(
        "auto",
        description="Modo de coincidencia: auto, fulltext, exact",
    ),
    departamento: Optional[str] = Query(None, description="Filtro por departamento"),
    modalidad: Optional[str] = Query(None, description="Filtro por modalidad de contratación"),
    fecha_desde: Optional[str] = Query(None, description="Fecha inicial (YYYY-MM-DD)"),
    fecha_hasta: Optional[str] = Query(None, description="Fecha final (YYYY-MM-DD)"),
    valor_min: Optional[float] = Query(None, ge=0, description="Valor mínimo en COP"),
    valor_max: Optional[float] = Query(None, ge=0, description="Valor máximo en COP"),
) -> dict:
    filters = _build_filters_dict(
        departamento, modalidad, fecha_desde, fecha_hasta, valor_min, valor_max
    )
    # Pedimos uno adicional para saber si existe una página siguiente
    records = _run_open_data(
        fetch_by_keyword,
        term,
        dataset,
        limit + 1,
        skip=skip,
        sort=sort,
        search_mode=search_mode,
        filters=filters or None,
    )
    has_more = len(records) > limit
    records = records[:limit]

    return {
        "dataset": dataset,
        "count": len(records),
        "skip": skip,
        "limit": limit,
        "sort": sort,
        "search_mode": search_mode,
        "filters": filters,
        "has_more": has_more,
        "records": records,
    }


@app.get("/proveedor/{nit}")
def proveedor(nit: str) -> dict:
    nit_clean = re.sub(r"\D", "", str(nit or ""))
    if not nit_clean:
        raise HTTPException(status_code=400, detail="El NIT debe contener dígitos.")
    try:
        row = _run_open_data(fetch_proveedor_por_nit, nit_clean)
    except HTTPException:
        raise
    if not row:
        raise HTTPException(status_code=404, detail="Proveedor no encontrado.")
    return {"nit": nit_clean, "record": normalize_proveedor(row)}


@app.get("/export/csv")
def export_csv_search(
    term: Optional[str] = Query(None, description="Palabra clave a buscar"),
    dataset: str = Query(DEFAULT_DATASET, description="Dataset a usar"),
    limit: int = Query(100, ge=1, le=1000, description="Cantidad máxima de resultados"),
    skip: int = Query(0, ge=0, description="Registros a saltar (paginación)"),
    sort: str = Query(
        "default",
        description="Orden en servidor: default, recent, value_desc, value_asc",
    ),
    search_mode: str = Query(
        "auto",
        description="Modo de coincidencia: auto, fulltext, exact",
    ),
    departamento: Optional[str] = Query(None, description="Filtro por departamento"),
    modalidad: Optional[str] = Query(None, description="Filtro por modalidad de contratación"),
    fecha_desde: Optional[str] = Query(None, description="Fecha inicial (YYYY-MM-DD)"),
    fecha_hasta: Optional[str] = Query(None, description="Fecha final (YYYY-MM-DD)"),
    valor_min: Optional[float] = Query(None, ge=0, description="Valor mínimo en COP"),
    valor_max: Optional[float] = Query(None, ge=0, description="Valor máximo en COP"),
) -> StreamingResponse:
    """Exporta los resultados de una búsqueda por palabra clave y/o filtros a CSV."""
    filters = _build_filters_dict(
        departamento, modalidad, fecha_desde, fecha_hasta, valor_min, valor_max
    )
    records = _run_open_data(
        fetch_by_keyword,
        term,
        dataset,
        limit,
        skip=skip,
        sort=sort,
        search_mode=search_mode,
        filters=filters or None,
    )
    return _csv_response(records, dataset, filename=f"secop_search_{dataset}")


@app.post("/export/csv")
def export_csv_lookup(payload: LookupRequest) -> StreamingResponse:
    """Exporta el resultado de una consulta por URL/noticeUID a CSV."""
    record = _run_open_data(
        fetch_from_open_data, payload.url, payload.dataset,
        contract_id=payload.contract_id,
    )
    return _csv_response([record], payload.dataset, filename=f"secop_lookup_{payload.dataset}")


@app.get("/")
def root() -> FileResponse:
    """Sirve la UI web estática."""
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=500, detail="UI no encontrada.")
    return FileResponse(index_path)


@app.get("/api")
def api_root() -> dict:
    return {
        "message": "API Analizador SECOP (Datos Abiertos)",
        "endpoints": [
            "/lookup",
            "/search",
            "/proveedor/{nit}",
            "/export/csv",
            "/health",
            "/meta/datasets",
            "/meta/fields",
        ],
    }


@app.get("/meta/datasets")
def meta_datasets() -> dict:
    return {
        "default": DEFAULT_DATASET,
        "datasets": [
            {
                "name": name,
                "type": cfg["type"],
                "currency_fields": list(cfg["currency_fields"]),
            }
            for name, cfg in DATASETS.items()
        ],
    }


@app.get("/meta/fields")
def meta_fields() -> dict:
    """Devuelve los campos disponibles (normalizados) por dataset."""
    return {
        "default": DEFAULT_DATASET,
        "datasets": {
            name: {
                "type": cfg["type"],
                "fields": cfg.get("fields", []),
                "currency_fields": list(cfg.get("currency_fields", set())),
            }
            for name, cfg in DATASETS.items()
        },
        "proveedores": {
            "type": "proveedores",
            "fields": PROVEEDOR_FIELDS,
        },
    }
