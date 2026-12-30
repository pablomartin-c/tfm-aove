from datetime import date
from pathlib import Path
import pandas as pd
from src.aemet_connector import (ESTACIONES, descargar_estacion, limpiar_clima,
                                 clima_semanal, RAW_DIR, SILVER_DIR)

INICIO, FIN = "2006-01-01", str(date.today())
RAW_DIR.mkdir(parents=True, exist_ok=True)

for i, (codigo, (nombre, prov)) in enumerate(ESTACIONES.items(), 1):
    destino = RAW_DIR / f"{codigo}_historico.csv"
    if destino.exists():
        print(f"[{i}/18] {nombre}: ya descargada, se salta")
        continue
    print(f"[{i}/18] Descargando {nombre} ({prov})...")
    raw = descargar_estacion(codigo, INICIO, FIN)
    raw.to_csv(destino, index=False)

print("\nConsolidando...")
diario = pd.concat([limpiar_clima(pd.read_csv(f, dtype=str))
                    for f in RAW_DIR.glob("*_historico.csv")], ignore_index=True)
diario = diario.drop_duplicates(["fecha", "estacion_id"]).sort_values(["estacion_id", "fecha"])
diario.to_csv(SILVER_DIR / "clima_diario.csv", index=False)
nacional, por_prov = clima_semanal(diario)

print(f"Diario: {len(diario):,} filas | {diario['fecha'].min().date()} -> {diario['fecha'].max().date()}")
print(f"Semanal nacional: {len(nacional)} semanas")
