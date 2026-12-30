"""
Paso 29 (Y2): Silver del panel de consumo (aceites) + tabla maestra mensual + controles.

Requiere en datos/silver/ el CSV del panel (panel_consumo_hogares_consolidado_1999_2026.csv)
y en datos/gold/ la gold semanal v2 (dataset_modelo_semanal_v2.csv).

Uso (desde la raíz de tfm-aove):
    python paso29_gold_mensual.py
"""
import json

import pandas as pd

from src.gold_mensual import construir_gold_mensual, validar_gold_mensual
from src.panel_consumo import construir_silver_panel_aceite

print("1) Silver del panel de consumo (aceites, total nacional)...")
panel = construir_silver_panel_aceite()
print(f"   {len(panel)} meses ({panel['periodo_ref'].min()} → {panel['periodo_ref'].max()}); "
      f"AOVE con dato: {panel['precio_consumo_aove'].notna().sum()}")
print("   Tramos de Y2:", panel.groupby("y2_serie_origen")["periodo_ref"].agg(["min", "max", "count"])
      .to_dict("index"))

print("\n2) Gold mensual...")
gold = construir_gold_mensual()
print(f"   {gold.shape[0]} meses × {gold.shape[1]} columnas → datos/gold/dataset_modelo_mensual.csv")

print("\n3) Controles:")
print(json.dumps(validar_gold_mensual(gold), indent=2, ensure_ascii=False, default=str))

print("\n4) Y1 mensual frente a la semanal (3 meses al azar):")
sem = pd.read_csv("datos/gold/dataset_modelo_semanal_v2.csv", parse_dates=["semana_fin"])
for mes in gold.loc[gold["y1_mes_completo"], "mes"].sample(3, random_state=29):
    semanas = sem[(sem["semana_fin"] + pd.offsets.MonthEnd(0)) == mes]
    print(f"   {mes:%Y-%m}: semanal {semanas['precio_aove'].mean():.4f} "
          f"({len(semanas)} semanas) | mensual {gold.loc[gold['mes'] == mes, 'precio_aove_origen_mes'].iloc[0]:.4f}")

print("\n5) Últimas filas (Y1, Y2 y fecha de publicación):")
print(gold[["mes", "precio_aove_origen_mes", "n_semanas_y1", "precio_consumo_aove", "y2_fecha_pub",
            "precio_girasol_consumo", "ref_panel"]].tail(8).to_string(index=False))
