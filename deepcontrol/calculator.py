"""DeepControl: módulo de cálculos.

Deriva las estadísticas (saldo, gasto medio, días restantes, proyecciones)
a partir de los registros guardados. No depende de la interfaz gráfica.
"""

from datetime import date, datetime, timedelta

# Días que se proyectan en la pestaña "Proyecciones".
DIAS_PROYECCION = 14
# Ventana (en días) para calcular el ritmo real de gasto.
DIAS_VENTANA = 7


def _fl(r, clave, por_defecto=0.0):
    """Convierte de forma segura un campo numérico a float."""
    try:
        return float(r.get(clave, por_defecto))
    except (TypeError, ValueError):
        return por_defecto


def _int(r, clave, por_defecto=0):
    """Convierte de forma segura un campo numérico a int."""
    try:
        return int(r.get(clave, por_defecto))
    except (TypeError, ValueError):
        return por_defecto


def total_spent(records):
    """Suma el costo de todos los registros."""
    return sum(_fl(r, "costo") for r in records)


def total_requests(records):
    """Suma el total de peticiones registradas."""
    return sum(_int(r, "requests") for r in records)


def total_tokens(records):
    """Suma el total de tokens registrados.

    Soporta registros nuevos (tokens_in/out + caché) y antiguos que solo
    guardan el campo 'tokens'."""
    total = 0
    for r in records:
        tok = r.get("tokens")
        if tok is None:
            tok = (_fl(r, "tokens_in") + _fl(r, "tokens_out")
                   + _fl(r, "cache_hit") + _fl(r, "cache_miss"))
        total += int(tok)
    return total


def current_balance(data):
    """Saldo actual = saldo inicial menos lo gastado."""
    inicial = _fl(data["settings"], "initial_balance")
    return inicial - total_spent(data["records"])


def cost_per_request(records):
    """Costo promedio por petición."""
    reqs = total_requests(records)
    if reqs <= 0:
        return 0.0
    return total_spent(records) / reqs


def tokens_per_request(records):
    """Tokens promedio por petición."""
    reqs = total_requests(records)
    if reqs <= 0:
        return 0.0
    return total_tokens(records) / reqs


def days_since_start(data):
    """Número de días desde el primer registro (mínimo 1). Devuelve 0 si
    todavía no hay registros."""
    fechas = [r.get("fecha") for r in data["records"] if r.get("fecha")]
    if not fechas:
        return 0
    primera = min(datetime.strptime(f, "%Y-%m-%d").date() for f in fechas)
    return max((date.today() - primera).days, 1)


def daily_spend_by_date(records):
    """Devuelve un dict {fecha: costo_total} ordenado por fecha, listo
    para la gráfica de barras."""
    por_fecha = {}
    for r in records:
        fecha = r.get("fecha", "")
        if not fecha:
            continue
        por_fecha[fecha] = por_fecha.get(fecha, 0.0) + _fl(r, "costo")
    return dict(sorted(por_fecha.items()))


def spend_series(records, dias):
    """Devuelve (fechas, gastos) para los últimos 'dias' días, rellenando
    con 0.0 los días sin registros. Útil para Chart.js."""
    hoy = date.today()
    por_fecha = daily_spend_by_date(records)
    fechas = []
    gastos = []
    for i in range(dias - 1, -1, -1):
        f = hoy - timedelta(days=i)
        iso = f.isoformat()
        fechas.append(iso)
        gastos.append(por_fecha.get(iso, 0.0))
    return fechas, gastos


def avg_daily_spend(data):
    """Gasto promedio por día desde el primer registro."""
    dias = days_since_start(data)
    if dias <= 0:
        return 0.0
    return total_spent(data["records"]) / dias


def avg_daily_spend_recent(data, dias=DIAS_VENTANA):
    """Gasto promedio diario basado en los últimos 'dias' días con datos.

    Usa los datos reales de la ventana (7 días por defecto) en lugar de
    estimaciones. Si no hay registros en la ventana devuelve 0.0.
    """
    hoy = date.today()
    inicio = hoy - timedelta(days=dias - 1)
    por_fecha = daily_spend_by_date(data["records"])

    total = 0.0
    n = 0
    for fecha, gasto in por_fecha.items():
        try:
            f = datetime.strptime(fecha, "%Y-%m-%d").date()
        except ValueError:
            continue
        if inicio <= f <= hoy:
            total += gasto
            n += 1
    if n == 0:
        return 0.0
    return total / n


def _rate_recent(data, funcion_total, dias=DIAS_VENTANA):
    """Promedio diario (peticiones o tokens) en la ventana reciente."""
    hoy = date.today()
    inicio = hoy - timedelta(days=dias - 1)
    total = 0.0
    n = 0
    for r in data["records"]:
        try:
            f = datetime.strptime(r.get("fecha", ""), "%Y-%m-%d").date()
        except ValueError:
            continue
        if inicio <= f <= hoy:
            total += funcion_total([r])
            n += 1
    if n == 0:
        return 0.0
    return total / n


def requests_per_day_recent(data, dias=DIAS_VENTANA):
    """Peticiones promedio diarias en la ventana reciente."""
    return _rate_recent(data, total_requests, dias)


def tokens_per_day_recent(data, dias=DIAS_VENTANA):
    """Tokens promedio diarios en la ventana reciente."""
    return _rate_recent(data, total_tokens, dias)


def requests_per_day(data):
    """Peticiones promedio por día desde el primer registro."""
    dias = days_since_start(data)
    if dias <= 0:
        return 0.0
    return total_requests(data["records"]) / dias


def tokens_per_day(data):
    """Tokens promedio por día desde el primer registro."""
    dias = days_since_start(data)
    if dias <= 0:
        return 0.0
    return total_tokens(data["records"]) / dias


def days_remaining(data):
    """Días de saldo restantes al ritmo actual (últimos 7 días).
    Devuelve None si no hay gasto registrado."""
    saldo = current_balance(data)
    gasto_diario = avg_daily_spend_recent(data)
    if gasto_diario <= 0:
        return None
    return saldo / gasto_diario


def projection(data, dias=DIAS_PROYECCION):
    """Proyección a 'dias' manteniendo el ritmo de los últimos 7 días.

    Devuelve un dict con el gasto estimado, el saldo proyectado y la
    cantidad estimada de peticiones y tokens dentro de 'dias' días.
    """
    gasto_diario = avg_daily_spend_recent(data)
    saldo = current_balance(data)
    return {
        "gasto_estimado": gasto_diario * dias,
        "saldo_proyectado": saldo - gasto_diario * dias,
        "requests_estimados": total_requests(data["records"])
        + int(requests_per_day_recent(data) * dias),
        "tokens_estimados": total_tokens(data["records"])
        + int(tokens_per_day_recent(data) * dias),
    }


def estimate_cost(data, tokens_input, tokens_output):
    """Estima el costo de un registro a partir de los tokens de entrada y
    salida usando los precios del modelo seleccionado."""
    precios = data["settings"].get("prices", {})
    precio_in = _fl(precios, "input_per_million", 0.0)
    precio_out = _fl(precios, "output_per_million", 0.0)
    return (tokens_input / 1_000_000 * precio_in) + (tokens_output / 1_000_000 * precio_out)
