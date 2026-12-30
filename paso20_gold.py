import pandas as pd
from src.gold import construir_gold

g = construir_gold()
pd.set_option("display.width", 200)
print(f"Tabla maestra: {len(g)} semanas x {g.shape[1]} columnas")
print(f"Periodo: {g['semana_fin'].min().date()} -> {g['semana_fin'].max().date()}")
print("Semanas con precio interpolado:", int(g["precio_interpolado"].sum()))
print("\nNulos por columna:")
print(g.isna().sum()[lambda s: s > 0].to_string())
print("\nUltimas 5 semanas:")
print(g[["semana_fin", "precio_aove", "precio_lampante", "temp_media", "precipitacion", "dias_calor"]].tail().round(2).to_string(index=False))
print("\nCorrelacion precio AOVE vs clima (misma semana, solo orientativa):")
print(g[["precio_aove", "temp_media", "precipitacion", "horas_sol", "dias_calor", "dias_helada"]].corr()["precio_aove"].round(2).to_string())
