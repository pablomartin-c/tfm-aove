import pandas as pd
from src.aemet_connector import inventario_estaciones

inv = inventario_estaciones()
provincias = "GRANADA|MALAGA|CIUDAD REAL|TOLEDO|BADAJOZ|TARRAGONA|LLEIDA|LERIDA"
sel = inv[inv["provincia"].str.contains(provincias, case=False, na=False)]
sel = sel[["indicativo", "nombre", "provincia", "altitud"]].sort_values(["provincia", "nombre"])
sel.to_csv("datos/estaciones_resto_espana.csv", index=False, encoding="utf-8-sig")

pd.set_option("display.max_rows", 300)
print(sel.to_string(index=False))
print("\nTotal estaciones:", len(sel))
