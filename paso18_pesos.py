import pandas as pd
from src.aica_pesos import calcular_pesos
from src.aemet_connector import clima_semanal

pesos, detalle, cobertura = calcular_pesos()
pd.set_option("display.width", 200)
print("Cuota de cada provincia (% sobre el total nacional) y peso final:\n")
print((detalle * 100).round(1).to_string())
print("\n% de la produccion nacional cubierta por la red, por campana:")
print((cobertura * 100).round(1).to_string())

print("\nReconsolidando el indice semanal con los pesos...")
diario = pd.read_csv("datos/silver/clima_diario.csv", parse_dates=["fecha"])
nacional, _ = clima_semanal(diario)
print("Semanas:", len(nacional), "| nulos:", int(nacional.isna().any(axis=1).sum()))
