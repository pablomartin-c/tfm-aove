import pandas as pd
from src.aemet_connector import descargar_historico, ESTACIONES

df = descargar_historico("2024-01-01", "2024-12-31")

resumen = (df.groupby(["provincia", "estacion"])
             .agg(dias=("fecha", "count"),
                  pct_temp=("temp_media", lambda s: round(100 * s.notna().mean(), 1)),
                  pct_lluvia=("precipitacion", lambda s: round(100 * s.notna().mean(), 1)))
             .reset_index())
print("\n=== COMPLETITUD 2024 (366 dias posibles) ===")
print(resumen.to_string(index=False))

faltan = set(n for n, _ in ESTACIONES.values()) - set(resumen["estacion"])
print("\nEstaciones SIN datos:", faltan if faltan else "ninguna")
