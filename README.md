# DeepControl

App de escritorio para controlar el gasto de la API de DeepSeek, con interfaz
**liquid glass** (glassmorphism) construida con Python + Eel (HTML/CSS/JS).

Muestra el **saldo real** de la cuenta, sincroniza el historial de consumo y
calcula proyecciones a partir del uso de los últimos 7 días.

## Características

- **Dashboard**: saldo real (API), gasto total, requests y tokens totales,
  gráfico de barras de los últimos 7 días e indicador de saldo crítico.
- **Registrar**: formulario manual (fecha, modelo, tokens in/out, cache hit/miss,
  costo auto-estimado) y **sincronización con la API** (sin duplicados, sin
  sobrescribir registros manuales).
- **Proyecciones**: gasto promedio diario (últimos 7 días), días restantes con
  semáforo (verde >30, amarillo 10-30, rojo <10) y tendencia de 30 días.
- **Configuración**: API Key (oculta, con toggle para verla), saldo inicial,
  modelo por defecto (Flash/Pro/Vision Exp), precios editables, verificación de
  conexión, exportación de respaldo y borrado de datos.
- **Multiplataforma**: Linux y Windows (datos en `~/.deepcontrol` o
  `%APPDATA%/DeepControl`, respetando las rutas de cada sistema).

## Requisitos

- Python 3.10+
- Un navegador Chromium (Brave, Chrome, Edge) o el navegador por defecto.
- Una API Key de [DeepSeek](https://platform.deepseek.com/).

## Ejecutar desde el código

```bash
python -m venv .venv-build
source .venv-build/bin/activate      # Windows: .venv-build\Scripts\activate
pip install -r requirements.txt
python main.py
```

> En la primera ejecución se pide la API Key. **Nunca se distribuye una key
> hardcodeada**: cada usuario guarda la suya en su propia carpeta de datos.

## Empaquetar con PyInstaller

```bash
./build.sh      # Linux  -> dist/DeepControl
build.bat       # Windows -> dist\DeepControl.exe
```

El ejecutable es autocontenido (onefile) y no incluye los datos locales del
usuario, por lo que se puede compartir con seguridad.

## Estructura

```
deepcontrol/
├── main.py              # Backend (Eel) + funciones expuestas al frontend
├── deepcontrol.spec     # Configuración de PyInstaller
├── build.sh / build.bat # Scripts de empaquetado
├── web/                 # Frontend (HTML/CSS/JS)
│   ├── index.html
│   ├── css/style.css
│   └── js/app.js
└── deepcontrol/         # Lógica (storage, calculator, api)
```

## Notas sobre la API

- **Saldo**: `GET https://api.deepseek.com/user/balance` (con fallback a
  `/v1/billing/balance`).
- **Uso**: `GET https://api.deepseek.com/v1/billing/usage` — actualmente este
  endpoint no existe en la API pública de DeepSeek (devuelve 404); la app lo
  maneja con un aviso y sigue funcionando en modo manual.
