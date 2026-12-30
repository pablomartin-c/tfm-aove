import pandas as pd
from src.aemet_connector import inventario_estaciones

inv = inventario_estaciones()
sel = inv[inv["provincia"].isin(["JAEN", "CORDOBA", "SEVILLA"])]
sel = sel[["indicativo", "nombre", "provincia", "altitud"]].sort_values(["provincia", "nombre"])
sel.to_csv("datos/estaciones_andalucia.csv", index=False, encoding="utf-8-sig")

pd.set_option("display.max_rows", 200)
print(sel.to_string(index=False))
print("\nTotal estaciones:", len(sel))
