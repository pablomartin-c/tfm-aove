"""
src/precio_connector.py — Precio semanal del aceite de oliva en origen (España)
desde la API pública de la Comisión Europea (Agri-food data portal, DG AGRI).

Fuente: los Estados miembros comunican cada semana a la Comisión sus precios
representativos; para España es el precio medio nacional que publica el MAPA.
Semana de lunes (beginDate) a domingo (endDate) -> encaja con freq="W-SUN" del clima.

Uso:
    from src.precio_connector import descargar_precios, precio_semanal
    raw = descargar_precios(2006, 2026)
    df = precio_semanal(raw)
"""
import json
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

URL = "https://www.ec.europa.eu/agrifood/api/oliveOil/prices"
RAW_DIR = Path("datos/raw/precios_ce")
SILVER_DIR = Path("datos/silver")

PRODUCTOS = {
    "Extra virgin olive oil (up to 0.8%)": "precio_aove",
    "Virgin olive oil (up to 2%)": "precio_virgen",
    "Lampante olive oil (2%)": "precio_lampante",
}


def _get(params, reintentos=3):
    """Una petición con reintentos. Devuelve None si falla (el llamador decide si trocear)."""
    for i in range(1, reintentos + 1):
        try:
            r = requests.get(URL, params=params, timeout=90)
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as e:
            print(f"    Intento {i}/{reintentos} fallido: {str(e)[:80]}")
            time.sleep(3 * i)
    return None


def _descargar_periodo(ini, fin, pais):
    """
    Descarga [ini, fin]. Si el servidor falla (error 500 con respuestas grandes),
    parte el periodo en dos mitades y lo intenta con cada una, hasta tramos de 7 días.
    """
    datos = _get({"memberStateCodes": pais,
                  "beginDate": ini.strftime("%d/%m/%Y"), "endDate": fin.strftime("%d/%m/%Y")})
    if datos is not None:
        return datos
    if (fin - ini).days <= 7:
        raise RuntimeError(f"No se pudo descargar {ini}–{fin} ni en el tramo mínimo")
    mitad = ini + (fin - ini) / 2
    print(f"    Troceando {ini} → {fin}")
    # la API solo devuelve semanas con beginDate >= ini y endDate <= fin: una semana que
    # cruza el corte se perdería. Las dos mitades se solapan 7 días (los duplicados se quitan después)
    return (_descargar_periodo(ini, mitad, pais)
            + _descargar_periodo(mitad - timedelta(days=6), fin, pais))


def descargar_precios(anio_ini=2006, anio_fin=None, pais="ES"):
    """Descarga año a año (reanudable: guarda un JSON por año en datos/raw/precios_ce)."""
    anio_fin = anio_fin or date.today().year
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    registros = []
    for anio in range(anio_ini, anio_fin + 1):
        destino = RAW_DIR / f"precios_{pais}_{anio}.json"
        es_anio_actual = anio == date.today().year
        if destino.exists() and not es_anio_actual:   # el año en curso se refresca siempre
            datos = json.loads(destino.read_text(encoding="utf-8"))
        else:
            datos = _descargar_periodo(date(anio, 1, 1), date(anio, 12, 31), pais)
            destino.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
            time.sleep(1)
        print(f"  {anio}: {len(datos)} registros")
        registros.extend(datos)

    # Semanas que cruzan el 1 de enero: la descarga año a año no las devuelve (beginDate en
    # diciembre y endDate en enero). Eran la mayoría de los 22 huecos de la serie v1.
    frontera = RAW_DIR / f"precios_{pais}_fronteras.json"
    extra = json.loads(frontera.read_text(encoding="utf-8")) if frontera.exists() else []
    hechos = {d["endDate"][-4:] for d in extra}
    for anio in range(anio_ini + 1, anio_fin + 1):
        if str(anio) not in hechos:
            extra += _descargar_periodo(date(anio - 1, 12, 22), date(anio, 1, 10), pais)
    frontera.write_text(json.dumps(extra, ensure_ascii=False), encoding="utf-8")
    registros.extend(extra)
    # también se leen descargas adicionales guardadas en Bronze con el mismo país
    for f in RAW_DIR.glob("precios_fronteras_*.json"):
        registros.extend(d for d in json.loads(f.read_text(encoding="utf-8"))
                         if d.get("memberStateCode") == pais)
    # las semanas que cruzan el límite de un tramo pueden venir dos veces
    return (pd.DataFrame(registros)
              .drop_duplicates(subset=["beginDate", "endDate", "product", "market"])
              .reset_index(drop=True))


def cargar_raw(pais):
    """Lee de Bronze todas las descargas de un país (sin llamar a la API)."""
    registros = []
    for f in sorted(RAW_DIR.glob("precios_*.json")):
        registros.extend(d for d in json.loads(f.read_text(encoding="utf-8"))
                         if d.get("memberStateCode") == pais)
    return (pd.DataFrame(registros)
              .drop_duplicates(subset=["beginDate", "endDate", "product", "market"])
              .reset_index(drop=True))


# Precios de los competidores (explicativas): Italia y Grecia, AOVE en €/kg.
MERCADOS_UE = {
    "IT": {"Average national price": "precio_aove_it", "Bari (ITF42)": "precio_aove_bari"},
    "EL": {"Average national price": "precio_aove_el", "Χανιά (GR434)": "precio_aove_chania"},
}


def precio_semanal_ue(guardar=True):
    """
    Tabla semanal (semana_fin, domingo) con el AOVE de Italia y Grecia: media nacional y
    mercado de referencia (Bari y Chania, los que sigue el COI). Si en una semana no hay
    media nacional, se usa la media de los mercados del país.
    """
    partes = []
    for pais, mercados in MERCADOS_UE.items():
        raw = cargar_raw(pais)
        df = raw[raw["product"] == "Extra virgin olive oil (up to 0.8%)"].copy()
        df["precio_eur_kg"] = _a_numero(df["price"]) / 100
        df["semana_fin"] = pd.to_datetime(df["endDate"], dayfirst=True)
        nac, ref = list(mercados.values())
        media_mercados = df.groupby("semana_fin")["precio_eur_kg"].mean()
        nacional = (df[df["market"] == "Average national price"]
                    .groupby("semana_fin")["precio_eur_kg"].mean())
        referencia = (df[df["market"] == list(mercados)[1]]
                      .groupby("semana_fin")["precio_eur_kg"].mean())
        partes.append(pd.DataFrame({nac: nacional.reindex(media_mercados.index)
                                    .fillna(media_mercados), ref: referencia}))
    tabla = (pd.concat(partes, axis=1).sort_index().rename_axis("semana_fin").reset_index())
    if guardar:
        SILVER_DIR.mkdir(parents=True, exist_ok=True)
        tabla.to_csv(SILVER_DIR / "precio_semanal_ue.csv", index=False)
    return tabla


def _a_numero(serie):
    """'€1,012.50' -> 1012.5"""
    return pd.to_numeric(serie.astype(str).str.replace("€", "", regex=False)
                         .str.replace(",", "", regex=False).str.strip(), errors="coerce")


def precio_semanal(raw, guardar=True):
    """
    Tabla semanal: semana_fin (domingo), semana_ini (lunes), campana y precios en €/kg
    de virgen extra, virgen y lampante. Si hay varios mercados en una semana se usa el
    'Average national price'; si no existe, la media de los mercados.
    """
    df = raw[raw["product"].isin(PRODUCTOS)].copy()
    df["precio_eur_kg"] = _a_numero(df["price"]) / 100          # €/100kg -> €/kg
    df["semana_ini"] = pd.to_datetime(df["beginDate"], dayfirst=True)
    df["semana_fin"] = pd.to_datetime(df["endDate"], dayfirst=True)
    df["variable"] = df["product"].map(PRODUCTOS)

    nacional = df["market"].str.contains("national", case=False, na=False)
    tiene_nac = nacional.groupby([df["semana_fin"], df["variable"]]).transform("any")
    df = df[nacional | ~tiene_nac]

    tabla = (df.pivot_table(index=["semana_fin", "semana_ini"], columns="variable",
                            values="precio_eur_kg", aggfunc="mean")
               .reset_index().sort_values("semana_fin"))
    campana = df.groupby("semana_fin")["marketingYear"].first()
    tabla["campana"] = tabla["semana_fin"].map(campana)
    tabla["spread_aove_lampante"] = tabla["precio_aove"] - tabla["precio_lampante"]
    tabla.columns.name = None

    if guardar:
        SILVER_DIR.mkdir(parents=True, exist_ok=True)
        tabla.to_csv(SILVER_DIR / "precio_semanal.csv", index=False)
    return tabla


def semanas_faltantes(tabla, col="precio_aove"):
    """Semanas (domingos) sin precio entre la primera y la última observación."""
    s = tabla.set_index("semana_fin")[col].dropna()
    todas = pd.date_range(s.index.min(), s.index.max(), freq="W-SUN")
    return todas.difference(s.index)
