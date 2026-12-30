"""Paso 27b (Y2): ¿hay salto en el cambio de nombre de 01/2013 (AOVE) y de 01/2024 (total oliva)?"""
import csv
from pathlib import Path
import numpy as np
import pandas as pd

RAIZ = Path(__file__).parent
f = RAIZ / "datos" / "silver" / "panel_consumo_hogares_consolidado_1999_2026.csv"
with open(f, encoding="utf-8-sig") as fh:
    sep = csv.Sniffer().sniff(fh.readline()).delimiter
df = pd.read_csv(f, sep=sep, encoding="utf-8-sig", parse_dates=["Fecha"],
                 usecols=["Fecha", "Producto", "Segmentacion", "PENETRACION (%)", "PRECIO MEDIO kg"])
df = df[df["Segmentacion"] == "Total España"]

SERIES = {"AOVE (Y2)": ["A.O.VIRGEN EXTRA", "A.O VIRGEN EXTRA"],
          "Total aceites de oliva (contraste)": ["ACEITE DE OLIVA", "TOTAL ACEITES DE OLIVA", "TOTAL ACEITES OLIVA"]}
for nombre, prods in SERIES.items():
    s = df[df["Producto"].isin(prods)].set_index("Fecha").sort_index()
    dl = np.log(s["PRECIO MEDIO kg"]).diff()
    print(f"\n=== {nombre} ===  (desv. típica de la variación mensual del precio: {dl.std():.4f})")
    for corte in ["2013-01-01", "2024-01-01"]:
        c = pd.Timestamp(corte)
        if c not in s.index:
            continue
        print(f"\n-- Corte {corte[:7]}: variación log del precio = {dl.loc[c]:.4f} "
              f"({dl.loc[c] / dl.std():.1f} desviaciones típicas)")
        print(s.loc[c - pd.DateOffset(months=3): c + pd.DateOffset(months=2),
                    ["Producto", "PENETRACION (%)", "PRECIO MEDIO kg"]].round(2).to_string())
