"""
src/aemet_connector.py — Ingesta de clima diario AEMET y agregación semanal.

Uso típico (desde notebooks/01_aemet_ingesta.ipynb):
    from src.aemet_connector import descargar_historico, clima_semanal
    df_diario = descargar_historico("2015-01-01", "2025-12-31")
    df_nac, df_prov = clima_semanal(df_diario, pesos=None)
"""
import os
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.getenv("AEMET_API_KEY")
BASE_URL = "https://opendata.aemet.es/opendata/api"
HEADERS = {"api_key": API_KEY, "cache-control": "no-cache"}

RAW_DIR = Path("datos/raw/aemet_raw")
SILVER_DIR = Path("datos/silver")

# Red de estaciones: código AEMET -> (nombre, provincia)
# Verificadas en el inventario AEMET (datos/estaciones_*.csv).
# Criterio: estación principal por provincia + comarcas olivareras; sin sierra (>900 m).
ESTACIONES = {
    # --- Andalucía ---
    "5270B": ("Jaen", "JAEN"),                     # principal
    "5164B": ("Baeza", "JAEN"),                    # La Loma (Úbeda-Baeza)
    "5298X": ("Andujar", "JAEN"),                  # Campiña, valle del Guadalquivir
    "5402":  ("Cordoba_aeropuerto", "CORDOBA"),    # principal
    "5412X": ("Priego_de_Cordoba", "CORDOBA"),     # Subbética
    "5427X": ("Dona_Mencia", "CORDOBA"),           # Subbética / Campiña sur
    "5783":  ("Sevilla_aeropuerto", "SEVILLA"),    # principal
    "5998X": ("Osuna", "SEVILLA"),                 # Campiña / Sierra Sur
    "5612X": ("Lora_de_Estepa", "SEVILLA"),        # comarca de Estepa
    "5530E": ("Granada_aeropuerto", "GRANADA"),    # principal (Vega / Poniente)
    "5582A": ("Loja", "GRANADA"),                  # Poniente granadino
    "6106X": ("Antequera", "MALAGA"),              # Norte de Málaga (olivar)
    # --- Castilla-La Mancha ---
    "4121":  ("Ciudad_Real", "CIUDAD REAL"),       # principal (Campo de Calatrava)
    "3260B": ("Toledo", "TOLEDO"),                 # principal (Montes de Toledo)
    # --- Extremadura ---
    "4452":  ("Badajoz_aeropuerto", "BADAJOZ"),    # principal
    "4436Y": ("Almendralejo", "BADAJOZ"),          # Tierra de Barros
    # --- Cataluña ---
    "9775X": ("El_Soleras", "LLEIDA"),             # Les Garrigues (DOP)
    "9981A": ("Tortosa", "TARRAGONA"),             # Baix Ebre / Terres de l'Ebre
}

VARIABLES = {
    "fecha": "fecha",
    "indicativo": "estacion_id",
    "tmed": "temp_media",
    "tmax": "temp_max",
    "tmin": "temp_min",
    "prec": "precipitacion",
    "velmedia": "viento_medio",
    "sol": "horas_sol",
    "hrMedia": "humedad_media",
}


# ---------------------------------------------------------------- conexión
def aemet_get(endpoint, reintentos=5, pausa=3):
    """Petición en dos pasos (endpoint -> URL 'datos') con reintentos ante 429/5xx."""
    if not API_KEY:
        raise RuntimeError("Falta AEMET_API_KEY en el .env")
    for intento in range(1, reintentos + 1):
        try:
            r1 = requests.get(BASE_URL + endpoint, headers=HEADERS, timeout=30)
            if r1.status_code == 429:  # límite de peticiones por minuto
                time.sleep(pausa * intento * 5)
                continue
            r1.raise_for_status()
            meta = r1.json()
            if meta.get("estado") == 404:  # "No hay datos que satisfagan esos criterios"
                return None
            url_datos = meta.get("datos")
            if not url_datos:
                print("  Respuesta sin datos:", meta)
                return None
            r2 = requests.get(url_datos, timeout=60)
            r2.raise_for_status()
            r2.encoding = "latin-1"  # AEMET sirve ISO-8859-15
            return r2.json()
        except (requests.RequestException, ValueError) as e:
            print(f"  Intento {intento}/{reintentos} fallido: {e}")
            time.sleep(pausa * intento)
    return None


def inventario_estaciones():
    """Listado de estaciones (para comprobar códigos). Filtra por provincia en pandas."""
    datos = aemet_get("/valores/climatologicos/inventarioestaciones/todasestaciones")
    return pd.DataFrame(datos)


# ---------------------------------------------------------------- descarga
def _tramos(ini: date, fin: date, dias=180):
    """AEMET limita el rango por petición (~6 meses): partimos en tramos."""
    actual = ini
    while actual <= fin:
        hasta = min(actual + timedelta(days=dias - 1), fin)
        yield actual, hasta
        actual = hasta + timedelta(days=1)


def descargar_estacion(codigo, fecha_ini, fecha_fin):
    ini = pd.to_datetime(fecha_ini).date()
    fin = pd.to_datetime(fecha_fin).date()
    bloques = []
    for a, b in _tramos(ini, fin):
        endpoint = (
            "/valores/climatologicos/diarios/datos/"
            f"fechaini/{a}T00:00:00UTC/fechafin/{b}T23:59:59UTC/estacion/{codigo}"
        )
        datos = aemet_get(endpoint)
        if datos:
            bloques.append(pd.DataFrame(datos))
        print(f"  {codigo} {a}→{b}: {len(datos) if datos else 0} días")
        time.sleep(1.5)  # respetar el límite de la API
    return pd.concat(bloques, ignore_index=True) if bloques else pd.DataFrame()


def limpiar_clima(df):
    df = df[[c for c in VARIABLES if c in df.columns]].rename(columns=VARIABLES).copy()
    for col in ["temp_media", "temp_max", "temp_min", "precipitacion", "viento_medio",
                "horas_sol", "humedad_media"]:
        if col in df.columns:
            s = df[col].astype(str).str.replace(",", ".", regex=False)
            s = s.replace({"Ip": "0.0"})  # precipitación inapreciable (<0.1 mm)
            df[col] = pd.to_numeric(s, errors="coerce")  # "Acum", "Varias", "" -> NaN
    df["fecha"] = pd.to_datetime(df["fecha"])
    df["estacion"] = df["estacion_id"].map(lambda c: ESTACIONES.get(c, (c, None))[0])
    df["provincia"] = df["estacion_id"].map(lambda c: ESTACIONES.get(c, (c, None))[1])
    return df


def descargar_historico(fecha_ini, fecha_fin, estaciones=ESTACIONES):
    """Descarga todas las estaciones, guarda raw por estación y el diario limpio en silver."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    SILVER_DIR.mkdir(parents=True, exist_ok=True)
    limpios = []
    for codigo, (nombre, _prov) in estaciones.items():
        print(f"Descargando {nombre} ({codigo})...")
        raw = descargar_estacion(codigo, fecha_ini, fecha_fin)
        if raw.empty:
            print(f"  ⚠ Sin datos para {nombre}")
            continue
        raw.to_csv(RAW_DIR / f"{codigo}_{fecha_ini}_{fecha_fin}.csv", index=False)
        limpios.append(limpiar_clima(raw))
    df = (pd.concat(limpios, ignore_index=True)
            .drop_duplicates(subset=["fecha", "estacion_id"])
            .sort_values(["estacion_id", "fecha"]))
    df.to_csv(SILVER_DIR / "clima_diario.csv", index=False)
    return df


# ---------------------------------------------------------------- semanal
VARS_SEMANA = ["temp_media", "temp_max", "temp_min", "precipitacion", "horas_sol",
               "humedad_media", "dias_helada", "dias_calor"]


LIMITES = {"precipitacion": (0, None), "horas_sol": (0, None), "humedad_media": (0, 100),
           "dias_helada": (0, 7), "dias_calor": (0, 7)}


def _combinar(df, grupo, miembro, pesos=None):
    """
    Combina miembros (estaciones o provincias) en su grupo SIN saltos de nivel
    cuando un miembro entra o sale de la serie (método climatología + anomalía):
      valor_grupo(t) = climatología fija del grupo (semana del año)
                       + media ponderada de las anomalías de los miembros con dato en t
    La climatología de cada miembro es su media por semana ISO en todo su periodo.
    """
    df = df.copy()
    df["_sem"] = df["fecha"].dt.isocalendar().week.astype(int).clip(upper=52)
    df["_w"] = df[miembro].map(pesos).fillna(0.0) if pesos else 1.0
    df = df[df["_w"] > 0]

    clim = df.groupby([miembro, "_sem"])[VARS_SEMANA].transform("mean")
    anom = df[VARS_SEMANA] - clim

    # climatología del grupo: media ponderada de TODOS sus miembros (fija en el tiempo)
    clim_tab = (df.assign(**{v: clim[v] for v in VARS_SEMANA})
                  .groupby([grupo, miembro, "_sem"])[VARS_SEMANA + ["_w"]].first()
                  .reset_index())
    clim_grupo = _media_ponderada(clim_tab, [grupo, "_sem"])

    # anomalía del grupo: solo miembros con dato en esa semana
    anom_df = df[["fecha", grupo, "_sem", "_w"]].join(anom)
    anom_grupo = _media_ponderada(anom_df, ["fecha", grupo, "_sem"])

    out = anom_grupo.merge(clim_grupo, on=[grupo, "_sem"], suffixes=("_anom", "_clim"))
    for v in VARS_SEMANA:
        out[v] = out[f"{v}_clim"] + out[f"{v}_anom"]
        lo, hi = LIMITES.get(v, (None, None))
        out[v] = out[v].clip(lower=lo, upper=hi)
    n = df.groupby(["fecha", grupo]).size().rename("n_miembros").reset_index()
    return out[["fecha", grupo] + VARS_SEMANA].merge(n, on=["fecha", grupo])


def _media_ponderada(df, claves):
    res = None
    for v in VARS_SEMANA:
        t = df[claves + ["_w", v]].dropna(subset=[v])
        t = (t.assign(_wx=t["_w"] * t[v]).groupby(claves)[["_wx", "_w"]].sum())
        col = (t["_wx"] / t["_w"]).rename(v)
        res = col.to_frame() if res is None else res.join(col, how="outer")
    return res.reset_index()


def cargar_pesos(path=None):
    """Lee datos/silver/pesos_provincias.csv (generado por src/aica_pesos.py) -> dict."""
    path = Path(path) if path else SILVER_DIR / "pesos_provincias.csv"
    if not path.exists():
        return None
    df = pd.read_csv(path, encoding="utf-8-sig")
    return dict(zip(df["provincia"], df["peso"]))


def clima_semanal(df_diario, pesos="auto", freq="W-SUN", guardar=True):
    """
    1) estación -> semana (se descartan semanas con < 5 días válidos)
    2) estaciones -> provincia   (climatología + anomalía, pesos iguales)
    3) provincias -> nacional    (climatología + anomalía, ponderado por producción)
    pesos: "auto" -> usa datos/silver/pesos_provincias.csv si existe (si no, iguales);
           dict {"JAEN": 0.40, ...} -> pesos explícitos; None -> todas las provincias pesan igual.
    Devuelve (nacional, por_provincia). Ajustar `freq` al cierre semanal de POOLred.
    """
    if isinstance(pesos, str) and pesos == "auto":
        pesos = cargar_pesos()
        print("Pesos por provincia:", "AICA (pesos_provincias.csv)" if pesos else "iguales")

    por_est = (df_diario.set_index("fecha")
               .groupby(["estacion_id", "provincia"])
               .resample(freq)
               .agg(temp_media=("temp_media", "mean"),
                    temp_max=("temp_max", "max"),
                    temp_min=("temp_min", "min"),
                    precipitacion=("precipitacion", "sum"),
                    horas_sol=("horas_sol", "sum"),
                    humedad_media=("humedad_media", "mean"),
                    dias_helada=("temp_min", lambda s: (s < 0).sum()),
                    dias_calor=("temp_max", lambda s: (s > 35).sum()),
                    dias_validos=("temp_media", "count"))
               .reset_index())
    por_est = por_est[por_est["dias_validos"] >= 5]

    por_prov = _combinar(por_est, "provincia", "estacion_id")
    por_prov = por_prov.rename(columns={"n_miembros": "n_estaciones"})

    nacional = _combinar(por_prov.assign(pais="ESPANA"), "pais", "provincia", pesos)
    nacional = (nacional.drop(columns="pais")
                .rename(columns={"n_miembros": "n_provincias", "fecha": "semana_fin"}))
    por_prov = por_prov.rename(columns={"fecha": "semana_fin"})

    if guardar:
        SILVER_DIR.mkdir(parents=True, exist_ok=True)
        nacional.to_csv(SILVER_DIR / "clima_semanal.csv", index=False)
        por_prov.to_csv(SILVER_DIR / "clima_semanal_provincias.csv", index=False)
    return nacional, por_prov


# ---------------------------------------------------------------- actualización
def actualizar_clima(dias=30):
    """Añade los últimos días al diario de silver y recalcula el semanal."""
    path = SILVER_DIR / "clima_diario.csv"
    existente = pd.read_csv(path, parse_dates=["fecha"])
    hoy = datetime.now().date()
    nuevos = [limpiar_clima(d) for c in ESTACIONES
              if not (d := descargar_estacion(c, hoy - timedelta(days=dias), hoy)).empty]
    if not nuevos:
        print("Sin datos nuevos")
        return existente
    df = (pd.concat([existente, *nuevos], ignore_index=True)
            .drop_duplicates(subset=["fecha", "estacion_id"], keep="last")
            .sort_values(["estacion_id", "fecha"]))
    df.to_csv(path, index=False)
    clima_semanal(df)
    return df
