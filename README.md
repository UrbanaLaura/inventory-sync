# Dashboard de Inventario Multi-Fuente

Dashboard de **solo lectura** que conecta Shopify, Holded y Google Sheets para detectar y analizar discrepancias de inventario. El sistema **nunca modifica datos** en ninguna fuente.

---

## Instalación

```bash
cd inventory-sync
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

---

## Configuración

```bash
cp .env.example .env
```

Edita `.env` con tus credenciales:

### Shopify
1. En tu tienda Shopify ve a **Configuración → Apps → Desarrollar apps**
2. Crea una app privada con acceso de lectura a `Products` e `Inventory`
3. Copia el **Admin API access token** como `SHOPIFY_ACCESS_TOKEN`
4. El nombre de la tienda es lo que va antes de `.myshopify.com`
5. Para el `SHOPIFY_LOCATION_ID`: llama a `GET /admin/api/2024-01/locations.json` con tu token

### Holded
1. En Holded ve a **Configuración → Integraciones → API**
2. Genera una API key y cópiala como `HOLDED_API_KEY`

### Google Sheets
1. Crea un proyecto en [Google Cloud Console](https://console.cloud.google.com)
2. Activa la **Google Sheets API**
3. Crea una **Cuenta de Servicio** y descarga el JSON de credenciales
4. Guarda el JSON como `credentials.json` en la carpeta del proyecto
5. En tu hoja de cálculo, comparte el documento con el email de la cuenta de servicio (solo lectura)
6. Copia el ID de la hoja (parte larga de la URL) como `GOOGLE_SPREADSHEET_ID`

**Formato esperado de la hoja:**
| A: SKU | B: Nombre | C: Cantidad |
|--------|-----------|-------------|
| PRD-001 | Camiseta azul | 25 |

---

## Arrancar el servidor

```bash
source .venv/bin/activate
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Abre `http://localhost:8000` en tu navegador.

---

## Uso

### Dashboard principal (`/`)
- Estado de conexión de cada fuente
- Número de discrepancias activas
- Últimos análisis realizados

### Discrepancias (`/discrepancies`)
- Tabla comparativa con stock de cada fuente por SKU
- Delta (diferencia) resaltada por gravedad
- Recomendación inteligente de causa y solución
- Filtros por fuente, estado y delta mínimo

### Detalle de producto (`/products/{SKU}`)
- Stock actual en las 3 fuentes
- Historial de lecturas
- Recomendaciones específicas

### Historial (`/history`)
- Registro de todos los análisis realizados
- Estado por fuente (OK / Error)
- Errores detallados si los hay

### Sincronizar manualmente
- Botón **Sincronizar ahora** en la barra de navegación
- También disponible via API: `POST /sync`

---

## Sincronización automática

El análisis se ejecuta automáticamente cada día a la hora configurada en `.env`:
```
SYNC_CRON_HOUR=3     # 3:00 AM
SYNC_CRON_MINUTE=0
```

Si se detectan discrepancias nuevas, se envía automáticamente un email a los destinatarios configurados.

---

## Estructura del proyecto

```
inventory-sync/
├── main.py              # App FastAPI + lifespan
├── config.py            # Configuración desde .env
├── database.py          # Modelos SQLAlchemy (SQLite)
├── scheduler.py         # Análisis automático diario
├── notifier.py          # Alertas por email
├── connectors/          # Lectura de fuentes (solo fetch)
│   ├── shopify.py
│   ├── holded.py
│   └── google_sheets.py
├── engine/              # Motor de análisis
│   ├── orchestrator.py  # Coordinación del ciclo completo
│   ├── analyzer.py      # Detección de discrepancias
│   └── recommender.py   # Recomendaciones inteligentes
├── routes/              # Endpoints FastAPI
├── templates/           # UI con Bootstrap 5
├── .env.example         # Variables de entorno documentadas
└── inventory.db         # Base de datos SQLite (se crea automáticamente)
```
