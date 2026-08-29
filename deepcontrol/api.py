"""DeepControl: módulo de consulta a la API de facturación de DeepSeek.

Endpoints:
    - Saldo: se intenta primero https://api.deepseek.com/user/balance
      (el oficial) y luego /v1/billing/balance por compatibilidad.
    - Uso:   https://api.deepseek.com/v1/billing/usage?start_date=...&end_date=...

La respuesta de uso admite dos formatos:
    A) Lista plana: [{"date": "...", "model": "...", "input_tokens": ...,
                      "output_tokens": ..., "cache_hit": ...,
                      "cache_miss": ..., "cost": ...}, ...]
    B) Por días/modelos: {"usage": [{"day": "...", "model_usage":
                      {"modelo": {"context_cache_hit_tokens": ...}}}]}

El análisis es defensivo: se intentan varios nombres de campo y se
rellenan con ceros los valores ausentes. Las excepciones de la API se
convierten en ApiError con un 'tipo' ('auth', 'conexion' o 'error').
"""

import requests


class ApiError(Exception):
    """Error de la API. 'tipo' distingue el motivo del fallo."""

    def __init__(self, mensaje, tipo="error"):
        super().__init__(mensaje)
        self.tipo = tipo


def _num(valor):
    """Convierte a float de forma segura (0.0 si falla)."""
    try:
        return float(valor)
    except (TypeError, ValueError):
        return 0.0


def _get_json(api_key, url, params=None):
    """Petición GET con el header de autorización; devuelve el JSON."""
    clave = (api_key or "").strip()
    if not clave:
        raise ApiError("No hay API Key configurada.", "auth")

    print(f"[DeepControl] GET {url} (params={params})")
    try:
        resp = requests.get(
            url,
            params=params,
            headers={"Authorization": f"Bearer {clave}"},
            timeout=15,
        )
    except requests.exceptions.RequestException as e:
        print(f"[DeepControl]   -> ERROR de conexión: {e}")
        raise ApiError(f"Sin conexión con la API: {e}", "conexion")

    print(f"[DeepControl]   -> HTTP {resp.status_code}")
    if resp.status_code in (401, 403):
        raise ApiError("API Key inválida.", "auth")
    if resp.status_code == 404:
        raise ApiError(f"Endpoint no encontrado (HTTP 404): {url}", "error")
    if resp.status_code != 200:
        raise ApiError(f"Error HTTP {resp.status_code}.", "error")

    try:
        return resp.json()
    except ValueError:
        raise ApiError("Respuesta no válida de la API.")


# ----------------------------------------------------------------------
# Saldo
# ----------------------------------------------------------------------
def get_balance(api_key):
    """Devuelve el saldo actual (float) o lanza ApiError.

    Se intenta primero el endpoint indicado por la configuración
    (/v1/billing/balance) y, si no existe, el oficial (/user/balance)."""
    ultimo_error = None
    data = None
    for url in ("https://api.deepseek.com/v1/billing/balance",
                "https://api.deepseek.com/user/balance"):
        try:
            data = _get_json(api_key, url)
            print(f"[DeepControl] Saldo obtenido de: {url}")
            break
        except ApiError as e:
            if e.tipo == "auth":
                raise
            ultimo_error = e
    if data is None:
        raise ultimo_error or ApiError("No se pudo consultar el saldo.")

    # Campo directo: {"balance": 9.84}
    if "balance" in data:
        return _num(data["balance"])
    # Estructura habitual: {"balance_infos": [{"total_balance": "..."}]}
    infos = data.get("balance_infos") or []
    if infos:
        return sum(_num(i.get("total_balance")) for i in infos)
    if "total_balance" in data:
        return _num(data["total_balance"])

    raise ApiError("No se pudo leer el saldo en la respuesta de la API.")


# ----------------------------------------------------------------------
# Uso
# ----------------------------------------------------------------------
def _flat_record(item):
    """Convierte un registro plano {date, model, ...} al formato interno."""
    tokens_in = _num(item.get("input_tokens", item.get("tokens_in", 0)))
    tokens_out = _num(item.get("output_tokens", item.get("tokens_out", 0)))
    cache_hit = _num(item.get("cache_hit",
                              item.get("context_cache_hit_tokens", 0)))
    cache_miss = _num(item.get("cache_miss",
                               item.get("context_cache_miss_tokens", 0)))
    costo = _num(item.get("cost",
                          item.get("total_token_cost",
                                   item.get("total_cost", 0))))
    requests = int(_num(item.get("requests",
                                 item.get("request_count",
                                          item.get("total_request_count", 0)))))
    fecha = item.get("date") or item.get("day") or item.get("fecha") or ""
    modelo = item.get("model") or item.get("modelo") or ""
    return {
        "fecha": str(fecha)[:10],
        "modelo": modelo,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "cache_hit": cache_hit,
        "cache_miss": cache_miss,
        "requests": requests,
        "costo": costo,
        "tokens": tokens_in + tokens_out + cache_hit + cache_miss,
        "source": "api",
    }


def _iter_dias(contenido):
    """Devuelve la lista de días contenida en la respuesta de uso."""
    if isinstance(contenido, dict):
        for cont in (contenido.get("usage"), contenido.get("data"),
                     contenido.get("records")):
            if isinstance(cont, list):
                return cont
            if isinstance(cont, dict) and cont:
                return list(cont.values())
    if isinstance(contenido, list):
        return contenido
    return []


def _dia_de(item):
    """Extrae la fecha (AAAA-MM-DD) de un elemento de uso."""
    for k in ("day", "date", "timestamp", "fecha"):
        if item.get(k):
            return str(item[k])[:10]
    return ""


def _modelos_de(item):
    """Extrae el desglose por modelo de un elemento de uso."""
    for k in ("model_usage", "models", "data", "usage"):
        if isinstance(item.get(k), dict):
            return item[k]
    return {}


def _model_record(dia, nombre, m):
    """Construye un registro interno a partir de un desglose por modelo."""
    cache_hit = _num(m.get("context_cache_hit_tokens", m.get("cache_hit", 0)))
    cache_miss = _num(m.get("context_cache_miss_tokens", m.get("cache_miss", 0)))
    tokens_out = _num(m.get("output_tokens", m.get("tokens_out", 0)))
    tokens_in = _num(m.get("input_tokens", m.get("tokens_in", 0)))
    if not tokens_in:
        tokens_in = cache_hit + cache_miss
    costo = _num(m.get("total_token_cost",
                       m.get("total_cost", m.get("cost", 0))))
    requests = int(_num(m.get("requests",
                              m.get("total_request_count", 0))))
    return {
        "fecha": dia,
        "modelo": nombre,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "cache_hit": cache_hit,
        "cache_miss": cache_miss,
        "requests": requests,
        "costo": costo,
        "tokens": tokens_in + tokens_out + cache_hit + cache_miss,
        "source": "api",
    }


def get_usage(api_key, start_date, end_date):
    """Devuelve una lista de registros de uso entre las fechas dadas."""
    data = _get_json(api_key, "https://api.deepseek.com/v1/billing/usage",
                     {"start_date": start_date, "end_date": end_date})

    # Formato A: lista plana de registros.
    if isinstance(data, list):
        registros = [_flat_record(i) for i in data if isinstance(i, dict)]
        print(f"[DeepControl] Uso obtenido: {len(registros)} registros "
              f"({start_date} a {end_date})")
        return registros

    # Formato B: por días y modelos.
    registros = []
    for item in _iter_dias(data):
        dia = _dia_de(item)
        modelos = _modelos_de(item)
        for nombre, m in modelos.items():
            if isinstance(m, dict):
                registros.append(_model_record(dia, nombre, m))
    print(f"[DeepControl] Uso obtenido: {len(registros)} registros "
          f"({start_date} a {end_date})")
    return registros
