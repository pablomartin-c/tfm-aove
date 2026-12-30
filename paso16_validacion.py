import pandas as pd

prov = pd.read_csv("datos/silver/clima_semanal_provincias.csv", parse_dates=["semana_fin"])
nac = pd.read_csv("datos/silver/clima_semanal.csv", parse_dates=["semana_fin"])
prov["anio"] = prov["semana_fin"].dt.year
nac["anio"] = nac["semana_fin"].dt.year

pd.set_option("display.width", 250)
t = prov.pivot_table(index="provincia", columns="anio", values="temp_media").round(1)
t.columns = [str(c)[2:] for c in t.columns]
print("Temperatura media anual por provincia (C):\n")
print(t.to_string())

print("\nIndice nacional - temperatura media anual y lluvia anual:")
r = nac.groupby("anio").agg(temp=("temp_media", "mean"), lluvia_mm=("precipitacion", "sum"),
                            min_provincias=("n_provincias", "min")).round(1)
print(r.T.to_string())
print("\nSemanas con algun nulo en el indice nacional:", int(nac.isna().any(axis=1).sum()))
