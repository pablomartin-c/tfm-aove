"""
src/panel_consumo.py — Panel de Consumo Alimentario en hogares (MAPA): Silver de aceites para Y2.

Lee el CSV consolidado del panel (ETL del equipo, 187 MB, todos los productos y canales) y guarda un
Silver pequeño con lo que usa el modelo, solo total nacional:
    - precio_consumo_aove          Y2: AOVE en consumo (€/l)                         (decisión Y2-D01)
    - penetracion_aove             penetración del AOVE (%)
    - y2_serie_origen              nombre del producto en el panel en cada tramo     (Y2-D02)
    - precio_consumo_total_oliva   total de aceites de oliva (€/l), serie de contraste
    - precio_girasol_consumo       girasol (€/l), sustitutivo
    - periodo_ref, fecha_publicacion   el mes M se considera publicado a fin de M+3 (Y2-D04)

Uso:
    from src.panel_consumo import construir_silver_panel_aceite
    panel = construir_silver_panel_aceite()
"""
import csv
from pathlib import Path

import pandas as pd

SILVER_DIR = Path("datos/silver")
FICHERO_PANEL = "panel_consumo_hogares_consolidado_1999_2026.csv"
FICHERO_SALIDA = "panel_consumo_aceite_mensual.csv"

# Retraso de publicación del panel (Y2-D04): el mes M se conoce el último día de M+3.
# El calendario oficial dice fin de M+1, pero la publicación real observada es de 2-3 meses.
RETRASO_PUBLICACION_MESES = 3

# Nombre de cada serie en el panel; cambia de nombre en 01/2013 y 01/2024 sin solaparse (paso 27).
SERIES = {
    "precio_consumo_aove": ["A.O.VIRGEN EXTRA", "A.O VIRGEN EXTRA"],
    "precio_consumo_total_oliva": ["ACEITE DE OLIVA", "TOTAL ACEITES DE OLIVA", "TOTAL ACEITES OLIVA"],
    "precio_girasol_consumo": ["ACEITE DE GIRASOL"],
}
COL_PRECIO = "PRECIO MEDIO kg"      # €/kilo o litro; el aceite se mide en litros
COL_PENETRACION = "PENETRACION (%)"
TOTAL_NACIONAL = "Total España"


def _leer_panel(ruta):
    with open(ruta, encoding="utf-8-sig") as fh:
        sep = csv.Sniffer().sniff(fh.readline()).delimiter
    df = pd.read_csv(ruta, sep=sep, encoding="utf-8-sig", parse_dates=["Fecha"],
                     usecols=["Fecha", "Producto", "Segmentacion", COL_PENETRACION, COL_PRECIO])
    df = df[df["Segmentacion"].astype(str).str.strip() == TOTAL_NACIONAL].copy()
    df["Producto"] = df["Producto"].astype(str).str.strip()
    return df


def _serie(panel, nombres, col):
    """Une los tramos de una serie. Falla si dos nombres tienen dato el mismo mes (solape)."""
    s = panel[panel["Producto"].isin(nombres)]
    solape = s.groupby("Fecha")["Producto"].nunique()
    if (solape > 1).any():
        raise ValueError(f"Meses con más de un nombre para {nombres}: {list(solape[solape > 1].index)}")
    return s.groupby("Fecha").agg(valor=(col, "first"), producto=("Producto", "first"))


def construir_silver_panel_aceite(guardar=True):
    panel = _leer_panel(SILVER_DIR / FICHERO_PANEL)

    partes = []
    for nombre, productos in SERIES.items():
        s = _serie(panel, productos, COL_PRECIO).rename(columns={"valor": nombre})
        if nombre == "precio_consumo_aove":
            s = s.rename(columns={"producto": "y2_serie_origen"})
            s["penetracion_aove"] = _serie(panel, productos, COL_PENETRACION)["valor"]
        else:
            s = s.drop(columns="producto")
        partes.append(s)
    df = pd.concat(partes, axis=1).sort_index().reset_index()

    # Índice mensual = último día del mes (equivalente mensual del domingo de la semanal)
    df["mes"] = df["Fecha"] + pd.offsets.MonthEnd(0)
    df["periodo_ref"] = df["mes"].dt.strftime("%Y-%m")
    df["fecha_publicacion"] = df["mes"] + pd.offsets.MonthEnd(RETRASO_PUBLICACION_MESES)
    df = df.drop(columns="Fecha")[["mes", "periodo_ref", "fecha_publicacion",
                                   "precio_consumo_aove", "penetracion_aove", "y2_serie_origen",
                                   "precio_consumo_total_oliva", "precio_girasol_consumo"]]

    if guardar:
        df.to_csv(SILVER_DIR / FICHERO_SALIDA, index=False)
    return df
