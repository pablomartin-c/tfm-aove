import pandas as pd

df = pd.read_csv("datos/silver/clima_diario.csv", parse_dates=["fecha"])
df["anio"] = df["fecha"].dt.year

# % de dias del anio con temperatura media valida, por estacion
dias_anio = df.groupby("anio")["fecha"].agg(lambda s: s.dt.normalize().nunique()).rename("dias_anio")
tabla = (df.dropna(subset=["temp_media"])
           .groupby(["estacion", "anio"]).size()
           .unstack("anio").fillna(0))
tabla = (tabla.div(dias_anio, axis=1) * 100).round(0).astype(int)
tabla.to_csv("datos/auditoria_completitud.csv", encoding="utf-8-sig")

pd.set_option("display.width", 250)
tabla.columns = [str(c)[2:] for c in tabla.columns]   # 2006 -> 06 para que quepa
print("% de dias con temperatura valida (filas: estacion, columnas: anio)\n")
print(tabla.to_string())

print("\nPrimer y ultimo dato por estacion:")
print(df.groupby("estacion")["fecha"].agg(["min", "max"]).to_string())
