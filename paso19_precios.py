import pandas as pd
from src.precio_connector import descargar_precios, precio_semanal, semanas_faltantes

print("Descargando precios (Comision Europea)...")
raw = descargar_precios(2006)
print("\nMercados:", raw["market"].unique().tolist())
print("Productos:", raw["product"].unique().tolist())

df = precio_semanal(raw)
falt = semanas_faltantes(df)
print(f"\nSerie: {df['semana_fin'].min().date()} -> {df['semana_fin'].max().date()} | {len(df)} semanas")
print(f"Semanas sin precio AOVE: {len(falt)}")
if len(falt):
    print(pd.Series(falt.year).value_counts().sort_index().to_string())

print("\nPrecio medio AOVE por campana (EUR/kg):")
print(df.groupby("campana")["precio_aove"].agg(["mean", "min", "max"]).round(2).to_string())

# Validacion con la serie del MAPA recopilada a mano
mapa = pd.read_csv("datos/raw/precio_mapa/precio_aove_semanal.csv", parse_dates=["Fecha"])
comp = mapa.merge(df, left_on="Fecha", right_on="semana_ini", how="inner")
comp["dif"] = (comp["precio_aove"] - comp["Precio_AOVE_EUR_kg"]).round(4)
print(f"\nValidacion con MAPA: {len(comp)} semanas coinciden de {len(mapa)}")
print(comp[["Fecha", "Precio_AOVE_EUR_kg", "precio_aove", "dif"]].head(10).to_string(index=False))
print("Diferencia absoluta maxima:", comp["dif"].abs().max())
