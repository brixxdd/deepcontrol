"""DeepControl · app de escritorio (Python + HTML/CSS/JS con Eel).

El backend expone funciones a la interfaz web mediante @eel.expose.
Toda la lógica de datos vive en el paquete 'deepcontrol' (storage,
calculator y api).

Uso:
    python main.py
o con el lanzador 'deepcontrol'.
"""

import os
import shutil
import sys
from datetime import date, datetime, timedelta


def is_frozen():
    """True si la app corre empaquetada con PyInstaller."""
    return getattr(sys, "frozen", False)


def resource_path(relativa):
    """Devuelve la ruta correcta a un recurso (web/, etc.) tanto en
    desarrollo como empaquetado con PyInstaller (sys._MEIPASS)."""
    base = sys._MEIPASS if is_frozen() else os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, relativa)


# Permite importar el paquete 'deepcontrol' desde cualquier directorio.
sys.path.insert(0, resource_path(""))

# Salida con buffer por línea para que los print() se vean al instante
# (importante tras os.execv, que descarta el buffer sin vaciar).
try:
    sys.stdout.reconfigure(line_buffering=True)
    sys.stderr.reconfigure(line_buffering=True)
except Exception:
    pass

# Re-ejecución con el virtualenv: solo útil en desarrollo; en el binario
# empaquetado 'eel' va incluido por PyInstaller y no hace falta.
if not is_frozen():
    _PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))

    def _buscar_venv_python():
        """Ubica el python del virtualenv sin depender de la variable HOME."""
        candidatos = [
            os.path.join(os.path.dirname(_PROJECT_DIR), ".deepcontrol-venv", "bin", "python"),
            os.path.join(os.path.expanduser("~"), ".deepcontrol-venv", "bin", "python"),
        ]
        for c in candidatos:
            if os.path.exists(c):
                return c
        return candidatos[0]

    VENV_PY = _buscar_venv_python()
    VENV_DIR = os.path.dirname(os.path.dirname(VENV_PY))
    try:
        import eel  # noqa: F401
    except ImportError:
        # En un virtualenv el binario 'python' suele ser un symlink al python
        # del sistema, por lo que se compara sys.prefix (no el ejecutable).
        if (os.path.exists(VENV_PY)
                and os.path.abspath(sys.prefix) != os.path.abspath(VENV_DIR)):
            print("[DeepControl] Reejecutando con el virtualenv…")
            os.execv(VENV_PY, [VENV_PY] + sys.argv)
        print("[DeepControl] ERROR: 'eel' no está instalado.")
        print("  Crea el entorno e instala dependencias con:")
        print("    python -m venv ~/.deepcontrol-venv")
        print("    ~/.deepcontrol-venv/bin/pip install -r requirements.txt")
        sys.exit(1)

import eel  # noqa: E402
from deepcontrol import api, calculator, storage  # noqa: E402

# Directorio del frontend: funciona en desarrollo y empaquetado.
WEB_DIR = resource_path("web")
eel.init(WEB_DIR)

DIAS_SYNC = 30


# ----------------------------------------------------------------------
# Utilidades del backend
# ----------------------------------------------------------------------
def _ok(**kwargs):
    """Respuesta de éxito para la interfaz web."""
    return {"ok": True, **kwargs}


def _err(mensaje):
    """Respuesta de error para la interfaz web."""
    return {"ok": False, "error": str(mensaje)}


def _redondear(valor, decimales=2):
    """Redondea un número a N decimales (2 por defecto)."""
    try:
        return round(float(valor), decimales)
    except (TypeError, ValueError):
        return 0.0


def _precios(data):
    """Devuelve los precios configurados."""
    return data["settings"].get("prices", {})


def _estimar_costo(precios, tin, tout, chit, cmiss):
    """Estima el costo en USD a partir de los tokens y precios dados."""
    return (
        tin / 1_000_000 * precios.get("input_per_million", 0.0)
        + tout / 1_000_000 * precios.get("output_per_million", 0.0)
        + chit / 1_000_000 * precios.get("cache_hit_per_million", 0.0)
        + cmiss / 1_000_000 * precios.get("cache_miss_per_million", 0.0)
    )


def _proyecciones(data):
    """Construye el dict de proyecciones para la interfaz."""
    dias = calculator.days_remaining(data)
    proy = calculator.projection(data)
    return {
        "avg_daily": _redondear(calculator.avg_daily_spend_recent(data)),
        "days_remaining": None if dias is None else _redondear(dias, 1),
        "spent_14": _redondear(proy["gasto_estimado"]),
        "balance_14": _redondear(proy["saldo_proyectado"]),
        "requests_14": int(proy["requests_estimados"]),
        "tokens_14": int(proy["tokens_estimados"]),
    }


# ----------------------------------------------------------------------
# Funciones expuestas a la interfaz (eel)
# ----------------------------------------------------------------------
@eel.expose
def py_get_dashboard():
    """Devuelve las métricas, registros, proyecciones y gráficos."""
    try:
        data = storage.load_data()
        records = data["records"]
        bar_fechas, bar_gastos = calculator.spend_series(records, 7)
        line_fechas, line_gastos = calculator.spend_series(records, 30)
        return _ok(
            settings=data["settings"],
            records=records,
            balance=_redondear(calculator.current_balance(data)),
            total_spent=_redondear(calculator.total_spent(records)),
            total_requests=int(calculator.total_requests(records)),
            total_tokens=int(calculator.total_tokens(records)),
            last_sync=data["settings"].get("last_sync"),
            projections=_proyecciones(data),
            charts={
                "bar_fechas": bar_fechas,
                "bar_gastos": [_redondear(x, 4) for x in bar_gastos],
                "line_fechas": line_fechas,
                "line_gastos": [_redondear(x, 4) for x in line_gastos],
            },
        )
    except Exception as e:  # pragma: no cover
        return _err(e)


@eel.expose
def py_get_balance():
    """Consulta el saldo real de la API de DeepSeek."""
    try:
        data = storage.load_data()
        saldo = api.get_balance(data["settings"].get("api_key", ""))
        return _ok(balance=_redondear(saldo))
    except api.ApiError as e:
        return _err(e)


@eel.expose
def py_verify_api():
    """Prueba la API Key consultando el saldo (mismo mecanismo)."""
    return py_get_balance()


@eel.expose
def py_save_api_key(api_key):
    """Guarda la API Key en el JSON."""
    try:
        data = storage.load_data()
        data["settings"]["api_key"] = (api_key or "").strip()
        storage.save_data(data)
        return _ok()
    except Exception as e:
        return _err(e)


@eel.expose
def py_save_settings(payload):
    """Guarda saldo inicial, modelo por defecto y precios."""
    try:
        data = storage.load_data()
        p = payload or {}

        inicial = float(p.get("initial_balance"))
        if inicial < 0:
            return _err("El saldo inicial no puede ser negativo.")

        precios = {}
        for clave in ("input_per_million", "output_per_million",
                      "cache_hit_per_million", "cache_miss_per_million"):
            precios[clave] = float(p.get(clave, 0.0))

        data["settings"]["initial_balance"] = inicial
        data["settings"]["model"] = p.get("model", "Flash")
        data["settings"]["prices"] = precios
        if p.get("api_key") is not None:
            data["settings"]["api_key"] = str(p["api_key"]).strip()
        if p.get("auto_sync") is not None:
            data["settings"]["auto_sync"] = bool(p["auto_sync"])
        storage.save_data(data)
        return _ok()
    except ValueError:
        return _err("Revisa los valores numéricos.")
    except Exception as e:
        return _err(e)


@eel.expose
def py_estimate_cost(payload):
    """Estima el costo de un registro según los precios actuales."""
    try:
        p = payload or {}
        data = storage.load_data()
        costo = _estimar_costo(
            _precios(data),
            float(p.get("tokens_in", 0)),
            float(p.get("tokens_out", 0)),
            float(p.get("cache_hit", 0)),
            float(p.get("cache_miss", 0)),
        )
        return _ok(costo=_redondear(costo, 6))
    except Exception as e:
        return _err(e)


@eel.expose
def py_add_record(payload):
    """Guarda un registro manual con la estructura estándar."""
    try:
        p = payload or {}
        fecha = str(p.get("fecha", "")).strip()
        date.fromisoformat(fecha)  # valida AAAA-MM-DD

        tin = float(p.get("tokens_in", 0))
        tout = float(p.get("tokens_out", 0))
        chit = float(p.get("cache_hit", 0))
        cmiss = float(p.get("cache_miss", 0))
        requests = int(float(p.get("requests", 0) or 0))
        modelo = p.get("modelo", "").strip() or "Flash"

        if min(tin, tout, chit, cmiss, requests) < 0:
            return _err("Los valores no pueden ser negativos.")

        data = storage.load_data()
        # Costo: si viene vacío, se estima automáticamente con los precios.
        costo_raw = p.get("costo", "")
        if costo_raw in (None, ""):
            costo = _estimar_costo(_precios(data), tin, tout, chit, cmiss)
        else:
            costo = float(costo_raw)
            if costo < 0:
                return _err("El costo no puede ser negativo.")

        record = {
            "fecha": fecha,
            "modelo": modelo,
            "tokens_in": tin,
            "tokens_out": tout,
            "cache_hit": chit,
            "cache_miss": cmiss,
            "requests": requests,
            "costo": costo,
            "tokens": tin + tout + chit + cmiss,
            "source": "manual",
        }
        data["records"].append(record)
        storage.save_data(data)
        return _ok(record=record)
    except ValueError:
        return _err("Revisa los datos: fecha AAAA-MM-DD y números válidos.")
    except Exception as e:
        return _err(e)


@eel.expose
def py_delete_record(payload):
    """Elimina un registro según fecha + modelo + origen."""
    try:
        p = payload or {}
        data = storage.load_data()
        antes = len(data["records"])
        data["records"] = [
            r for r in data["records"]
            if not (r.get("fecha") == p.get("fecha")
                    and r.get("modelo") == p.get("modelo")
                    and r.get("source") == p.get("source"))
        ]
        storage.save_data(data)
        return _ok(deleted=antes - len(data["records"]))
    except Exception as e:
        return _err(e)


@eel.expose
def get_usage_history(api_key="", days=30):
    """Obtiene el historial de consumo real de los últimos 'days' días.

    Si 'api_key' está vacío, usa la guardada en el JSON. Maneja errores
    de API Key inválida, sin conexión y endpoints inexistentes."""
    try:
        data = storage.load_data()
        clave = api_key or data["settings"].get("api_key", "")
        hoy = date.today()
        inicio = hoy - timedelta(days=max(int(days), 1) - 1)

        registros = api.get_usage(clave, inicio.isoformat(), hoy.isoformat())
        return _ok(records=registros)
    except api.ApiError as e:
        return _err(e)
    except Exception as e:
        return _err(e)


@eel.expose
def py_save_usage(records):
    """Guarda en el JSON los registros traídos de la API.

    Evita duplicados: si ya existe un registro de la API con la misma
    fecha y modelo, lo actualiza; si no, lo añade. Nunca sobrescribe ni
    borra los registros manuales (source='manual')."""
    try:
        data = storage.load_data()
        registros = records or []
        hoy = date.today()

        for reg in registros:
            fecha = reg.get("fecha") or hoy.isoformat()
            modelo = reg.get("modelo", "")
            reemplazado = False
            for i, local in enumerate(data["records"]):
                if (local.get("fecha") == fecha
                        and local.get("modelo") == modelo
                        and local.get("source") == "api"):
                    data["records"][i] = dict(reg, fecha=fecha, source="api")
                    reemplazado = True
                    break
            if not reemplazado:
                data["records"].append(dict(reg, fecha=fecha, source="api"))

        data["settings"]["last_sync"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        storage.save_data(data)
        return _ok(count=len(registros))
    except Exception as e:
        return _err(e)


@eel.expose
def py_sync():
    """Sincroniza los últimos 30 días desde la API y guarda los datos."""
    res = get_usage_history("", DIAS_SYNC)
    if not res["ok"]:
        return res
    return py_save_usage(res["records"])


@eel.expose
def py_export_data():
    """Exporta los datos actuales como copia de seguridad."""
    try:
        ruta = storage.export_backup()
        if not ruta:
            return _err("No hay datos que exportar.")
        return _ok(path=ruta)
    except Exception as e:
        return _err(e)


@eel.expose
def py_clear_data():
    """Borra todos los datos y registros."""
    try:
        storage.clear_data()
        return _ok()
    except Exception as e:
        return _err(e)


# ----------------------------------------------------------------------
# Arranque de la aplicación
# ----------------------------------------------------------------------
def _browser_profile_dir():
    """Directorio de perfil del navegador, portable entre SO.

    Evita que la app se delegue a una instancia de Brave/Chrome/Edge ya
    abierta y no aparezca ninguna ventana."""
    if os.name == "nt":
        base = (os.environ.get("LOCALAPPDATA")
                or os.environ.get("APPDATA")
                or os.path.expanduser("~"))
        return os.path.join(base, "DeepControl", "browser")
    return os.path.join(os.path.expanduser("~"), ".cache", "deepcontrol", "browser")


def _configurar_navegador():
    """Devuelve el modo de Eel según el sistema operativo.

    - Windows: 'edge' (Microsoft Edge viene preinstalado).
    - Linux/macOS: 'chrome' registrando Brave/Chrome/Chromium.
    - Si no hay navegador compatible, 'default' (el del sistema)."""
    try:
        if os.name == "nt":
            # Edge es el navegador por defecto de Windows.
            print("[DeepControl] Windows detectado; usando Microsoft Edge.")
            return "edge"

        for nombre in ("brave", "google-chrome", "chromium", "chromium-browser"):
            ruta = shutil.which(nombre)
            if ruta:
                eel.browsers.set_path("chrome", ruta)
                print(f"[DeepControl] Navegador en modo ventana: {nombre} ({ruta})")
                return "chrome"
    except Exception as e:
        print(f"[DeepControl] No se pudo registrar navegador Chromium: {e}")
    print("[DeepControl] Sin navegador compatible; usando mode=default.")
    return "default"


def main():
    """Inicia la interfaz web con Eel en modo ventana."""
    modo = _configurar_navegador()
    perfil_browser = _browser_profile_dir()
    try:
        os.makedirs(perfil_browser, exist_ok=True)
    except Exception:
        perfil_browser = "/tmp/deepcontrol-browser"

    args = {
        "host": "127.0.0.1",
        "port": 8080,              # puerto fijo para evitar conflictos
        "size": (1200, 800),
        "shutdown_delay": 0.5,
        "cmdline_args": [
            f"--user-data-dir={perfil_browser}",
            "--no-first-run",
            "--no-default-browser-check",
        ],
    }
    try:
        print(f"[DeepControl] Iniciando servidor en "
              f"http://127.0.0.1:{args['port']}/")
        print("[DeepControl] Cierra la ventana (o Ctrl+C en la terminal) "
              "para salir.")
        eel.start("index.html", mode=modo, **args)
    except Exception as e:
        print(f"[DeepControl] Error al iniciar en modo '{modo}': {e}")
        if modo != "default":
            print("[DeepControl] Reintentando con mode=default…")
            eel.start("index.html", mode="default", **args)
        else:
            raise


if __name__ == "__main__":
    main()
