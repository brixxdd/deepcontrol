"""DeepControl: módulo de almacenamiento de datos.

Se encarga de leer y escribir el archivo JSON en ~/.deepcontrol/data.json
y de definir los valores por defecto (saldo inicial, modelo y precios).
"""

import json
import os
import shutil
from datetime import datetime

# --- Rutas (portables: Windows usa %APPDATA%, Linux ~) --------------------
def _data_dir():
    """Directorio de datos según el sistema operativo."""
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "DeepControl")
    return os.path.join(os.path.expanduser("~"), ".deepcontrol")


DATA_DIR = _data_dir()
DATA_FILE = os.path.join(DATA_DIR, "data.json")

# --- Configuración por defecto -------------------------------------------
# Precios por millón de tokens en USD. Son valores de referencia y se
# pueden editar libremente en la pestaña "Configuración".
MODEL_PRESETS = {
    "Flash": {
        "input_per_million": 0.28,
        "output_per_million": 0.42,
        "cache_hit_per_million": 0.07,
        "cache_miss_per_million": 0.28,
    },
    "Pro": {
        "input_per_million": 0.27,
        "output_per_million": 1.10,
        "cache_hit_per_million": 0.07,
        "cache_miss_per_million": 0.27,
    },
    "Vision Exp": {
        "input_per_million": 0.28,
        "output_per_million": 0.42,
        "cache_hit_per_million": 0.07,
        "cache_miss_per_million": 0.28,
    },
}

DEFAULT_SETTINGS = {
    "initial_balance": None,          # None => aún no configurado
    "model": "Flash",
    "prices": dict(MODEL_PRESETS["Flash"]),
    "api_key": "",                    # clave de la API de DeepSeek
    "last_sync": None,                # marca de tiempo de la última sincronización
    "auto_sync": True,                # sincronizar con la API al abrir la app
}


def _default_data():
    """Devuelve la estructura de datos vacía con los valores por defecto."""
    return {
        "settings": json.loads(json.dumps(DEFAULT_SETTINGS)),
        "records": [],  # cada registro: {fecha, requests, tokens, costo}
    }


def load_data():
    """Carga los datos desde el JSON. Si no existe o está corrupto,
    devuelve la estructura por defecto."""
    if not os.path.exists(DATA_FILE):
        return _default_data()
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return _default_data()

    # Rellena claves que puedan faltar para no romper la aplicación.
    base = _default_data()
    base["settings"].update(data.get("settings", {}))
    base["records"] = data.get("records", [])
    return base


def save_data(data):
    """Guarda los datos en el JSON creando el directorio si hace falta.
    Escribe primero un archivo temporal y luego lo renombra (escritura
    atómica) para evitar corromper los datos ante un corte inesperado."""
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp_file = DATA_FILE + ".tmp"
    with open(tmp_file, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp_file, DATA_FILE)


def export_backup():
    """Copia el JSON actual a un archivo de respaldo con marca de tiempo.
    Devuelve la ruta del respaldo o None si no hay datos guardados."""
    if not os.path.exists(DATA_FILE):
        return None
    os.makedirs(DATA_DIR, exist_ok=True)
    destino = os.path.join(
        DATA_DIR, f"backup-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json")
    shutil.copyfile(DATA_FILE, destino)
    return destino


def clear_data():
    """Borra todos los registros y devuelve la configuración al inicio."""
    data = _default_data()
    save_data(data)
    return data
