"""Paso 27 (Y2): qué series de aceite trae el panel de consumo (total nacional) y desde cuándo."""
import csv
from pathlib import Path
import pandas as pd

RAIZ = Path(__file__).parent
f = RAIZ / "datos" / "silver" / "panel_consumo_hogares_consolidado_1999_2026.csv"
with open(f, encoding="utf-8-sig") as fh:
    sep = csv.Sniffer().sniff(fh.readline()).delimiter

df = pd.read_csv(f, sep=sep, encoding="utf-8-sig", parse_dates=["Fecha"],
                 usecols=["Fecha", "Producto", "Segmentacion", "PRECIO MEDIO kg"])
seg = df["Segmentacion"].astype(str)
print("Segmentaciones con TOTAL o ESPAÑA:", sorted(seg[seg.str.contains("TOTAL|ESPA", case=False)].unique()))
nac = df[seg.str.upper().str.contains("ESPA")]
ac = nac[nac["Producto"].str.contains("ACEITE|OLIVA|VIRGEN|A[.]O", case=False, na=False)]

res = ac.groupby("Producto").agg(desde=("Fecha", "min"), hasta=("Fecha", "max"),
                                 meses=("Fecha", "nunique"), precio_medio=("PRECIO MEDIO kg", "mean"))
res["meses_teoricos"] = ((res["hasta"].dt.year - res["desde"].dt.year) * 12
                         + res["hasta"].dt.month - res["desde"].dt.month + 1)
res["huecos"] = res["meses_teoricos"] - res["meses"]
res = res.sort_values("desde")
pd.set_option("display.width", 200)
print(res.round(2).to_string())
res.to_csv(RAIZ / "datos" / "auditoria_panel_aceites.csv", sep=";", encoding="utf-8-sig")
print("\nGuardado en datos/auditoria_panel_aceites.csv")
