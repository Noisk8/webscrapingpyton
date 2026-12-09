# Analizador SECOP (Datos Abiertos)

Proyecto con dos formas de uso:

- **API web (FastAPI)** lista para desplegar en Fly.io (`app/main.py`, `Dockerfile`, `fly.toml`).
- **App de escritorio Tkinter** (archivo original `analisis.py`, no se usa en Fly pero sigue en el repo).

El núcleo de lógica de negocio está en `app/core.py`, compartido por la API y reutilizable por las aplicaciones de escritorio.

---

## Ejecutar la API + UI web localmente

1. (Opcional) crea un entorno virtual:

```bash
python -m venv .venv
```

y actívalo.

```bash
source .venv/bin/activate
```

*(En Windows: `.venv\Scripts\activate`)*

2. Instala dependencias:

```bash
pip install -r requirements.txt
pytest  # opcional, para ejecutar la suite de pruebas
```

3. Arranca la API + UI:

```bash
uvicorn app.main:app --reload --port 8080
```

4. Abre `http://localhost:8080` para usar la interfaz web.

La documentación interactiva de la API está en `http://localhost:8080/docs`.

---

## Ejecutar la suite de pruebas

```bash
pip install pytest
python -m pytest tests/test_secop.py -v
```

42 pruebas cubren: normalización de procesos/contratos/proveedores, extracción de noticeUID, búsqueda por palabra clave, filtros del servidor, paginación, exportación CSV, protección contra fórmulas de Excel, manejo de errores (timeout, rate limit, HTTP error), modos SODA2/SODA3 con y sin token, y casos de regresión (valor cero, solo presupuesto, UID con prefijo común, varios contratos por aviso, proveedor ausente).

---

## Endpoints principales

| Método | Endpoint | Descripción |
|--------|----------|-------------|
| `GET` | `/` | UI web estática |
| `GET` | `/health` | Estado del servicio |
| `GET` | `/api` | Información de endpoints |
| `GET` | `/meta/datasets` | Datasets disponibles |
| `GET` | `/meta/fields` | Campos disponibles por dataset |
| `POST` | `/lookup` | Body `{"url": "...", "dataset": "...", "contract_id": "..."}` |
| `GET` | `/search?term=...&dataset=...&limit=25&skip=0` | Búsqueda con filtros y paginación |
| `GET` | `/proveedor/{nit}` | Ficha de proveedor por NIT (dataset qmzu-gj57) |
| `GET` | `/export/csv` | Exportar búsqueda a CSV |
| `POST` | `/export/csv` | Exportar consulta por URL a CSV |

---

## Datasets consultados

| Dataset | ID | Tipo | Descripción |
|---------|-----|------|-------------|
| SECOP II - Procesos | `p6dx-8zbt` | procesos | Procesos de contratación SECOP II |
| SECOP II - Contratos electrónicos | `jbjy-vk9h` | contratos | Contratos electrónicos SECOP II |
| SECOP II - Proveedores Registrados | `qmzu-gj57` | proveedores | Ficha de proveedores registrados |

Referencia documental: [dev.socrata.com/p6dx-8zbt](https://dev.socrata.com/foundry/www.datos.gov.co/p6dx-8zbt)

---

## Significado de montos y fechas

### Procesos (p6dx-8zbt)

- **Presupuesto base**: valor del precio base del proceso (`precio_base`). Siempre se conserva, incluso cuando vale 0.
- **Valor del contrato**: valor total adjudicado (`valor_total_adjudicacion`). Si el proceso no está adjudicado, este campo es `No disponible` (no se rellena con el presupuesto base).
- **Fecha de publicación**: fecha inicial de publicación del aviso.
- **Fecha de adjudicación**: fecha en que se adjudicó el proceso.

### Contratos electrónicos (jbjy-vk9h)

- **Valor del contrato**: valor contractual (`valor_del_contrato`) de la fuente.
- **Valor facturado / pagado / pendiente de pago / adelantado**: desglose de pagos.
- **Fecha de firma**: fecha de firma del contrato (criterio propio de contratos, distinto a fecha de publicación de procesos).
- **Fecha de inicio / fin**: vigencia del contrato.

### Proveedores (qmzu-gj57)

- **NIT**: número de identificación tributaria.
- **Nombre**: razón social o nombre del proveedor.
- **Estado activo**: si el proveedor está activo en el registro.
- **Tipo de empresa / Es PyME / Tamaño entidad**: clasificación del proveedor.
- **Fecha de creación**: fecha de registro en SECOP II.

---

## Modos de búsqueda

El endpoint `/search` soporta tres modos de coincidencia (`search_mode`):

| Modo | Comportamiento | Cuándo usarlo |
|------|---------------|---------------|
| `auto` (default) | Búsqueda full-text (`$q`) para texto libre; `LIKE` para códigos/NITs o cuando hay token de Socrata. | Búsquedas generales por objeto, entidad, proveedor. |
| `exact` | Coincidencia por subcadena (`LIKE '%termino%'`) en los campos de texto. | Búsqueda de códigos, referencias, NITs. |
| `fulltext` | Búsqueda full-text forzada mediante `$q` en SODA2. | Texto libre cuando se tiene token y se quiere relevancia. |

### Filtros avanzados (servidor)

Se pueden combinar con o sin palabra clave:

- `departamento`: filtra por departamento de la entidad (coincidencia parcial).
- `modalidad`: filtra por modalidad de contratación (coincidencia parcial).
- `fecha_desde`: fecha inicial inclusiva (>= inicio del día).
- `fecha_hasta`: fecha final inclusiva mediante inicio exclusivo del día siguiente (`< fecha_hasta + 1 día`), lo que conserva milisegundos.
- `valor_min` / `valor_max`: filtro por valor con precisión decimal (en COP).

Ejemplo:

```bash
curl "/search?term=salud&departamento=Antioquia&valor_min=1000000&valor_max=50000000&fecha_hasta=2026-06-30"
```

### Paginación

Los endpoints `/search` y `/export/csv` aceptan `limit` y `skip`. La respuesta incluye `has_more` para saber si hay una página siguiente.

---

## Alcance de las exportaciones

### CSV (`/export/csv`)

- Descarga los registros de la consulta actual con los mismos parámetros (`term`, `dataset`, `limit`, `skip`, filtros, orden).
- El orden de las filas coincide con el orden aplicado por el servidor.
- Codificación UTF-8 con BOM para compatibilidad con Excel.
- Protección contra inyección de fórmulas: celdas que empiezan con `=`, `+`, `-`, `@` o tabulación se anteponen con comilla simple (`'`).

### JSON (vista web)

- Descarga los registros de la vista actual del navegador (misma colección y orden que se muestran en pantalla).
- No pasa por el servidor; usa los datos ya cargados en el cliente.

---

## Despliegue en Fly.io

Hay dos caminos: usando la UI de Fly o la CLI. El archivo `fly.toml` ya está incluido y usa el puerto 8080.

### Con la CLI (Machines)

1. Instala flyctl: `curl -L https://fly.io/install.sh | sh`
2. Autentica: `flyctl auth login`
3. El `fly.toml` ya apunta a `app = "webscrapingpyton-api"` (cámbialo a otro nombre único si necesario).
4. Crea la app como Machines (si no existe): `flyctl apps create webscrapingpyton-api --machines --org personal`
5. Despliega: `flyctl deploy --remote-only --app webscrapingpyton-api`

### Con la UI (screenshot)

- Deja `Current Working Directory` vacío (usa la raíz).
- `Config path`: déjalo vacío (usa `fly.toml`).
- App name: usa uno único en Fly.
- Asegúrate de crearla como **Machines**. Luego Deploy.

### GitHub Actions

- `.github/workflows/build.yml`: pruebas → build (Linux/Windows) → release (solo tags `v*`). Un fallo de pruebas detiene el pipeline antes de construir o publicar.
- `.github/workflows/deploy-fly.yml`: pruebas → deploy a Fly.io. Un fallo de pruebas impide el despliegue.
- Requiere el secreto `FLY_API_TOKEN` en el repo (`flyctl auth token`).

---

## Despliegue de binarios (opcional, desktop)

- Genera ejecutables PyInstaller para Linux y Windows a partir de `analisis.py`.
- Los artifacts se suben como release cuando hay tag `v*`.

---

## Variables de entorno opcionales

| Variable | Descripción |
|----------|-------------|
| `SOCRATA_APP_TOKEN` o `DATOS_APP_TOKEN` | App Token de Socrata/Datos Abiertos. Si se define, se usa SODA3 (POST `/api/v3/views/{id}/query.json`) con `X-App-Token` y respaldo automático a SODA2. Sin token, se usa SODA2 directamente (`GET /resource/{id}.json`). El token nunca se expone en las respuestas de la API. |

---

## Aplicación de escritorio Tkinter

Ejecutar directamente:

```bash
python analisis.py
```

No requiere servidor ni dependencias adicionales más allá de Python y Tkinter. Consulta los mismos datasets de Datos Abiertos que la API web.

---

## Despliegue a producción

Queda fuera de este encargo.
