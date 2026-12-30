"""
paso21_fuentes_v2.py — Silver de las fuentes nuevas + tabla maestra semanal v2.

Por defecto trabaja con lo que ya hay en Bronze (datos/raw), sin llamar a ninguna API.
Para refrescar desde internet: python paso21_fuentes_v2.py --descargar
(los informes del MAPA y los Excel del COI se descargan a mano: ver README, sección 6).
"""
import sys

import pandas as pd

from src import ce_produccion, coi_connector, ine_ipc, simo_connector
from src.gold import construir_gold_v2, validar_gold
from src.precio_connector import (cargar_raw, descargar_precios, precio_semanal,
                                  precio_semanal_ue, semanas_faltantes)

pd.set_option("display.width", 200)

if "--clima" in sys.argv:          # trae los últimos 45 días de AEMET (usa tu API key del .env)
    from src.aemet_connector import actualizar_clima
    actualizar_clima(dias=45)

if "--descargar" in sys.argv:
    for pais in ["ES", "IT", "EL"]:
        descargar_precios(2006, pais=pais)
    ce_produccion.descargar()
    ine_ipc.descargar()

print("1) Precio en origen España (Y1), con las semanas que cruzan el 1 de enero")
y1 = precio_semanal(cargar_raw("ES"))
print(f"   {len(y1)} semanas | {y1['semana_fin'].min().date()} -> {y1['semana_fin'].max().date()}"
      f" | semanas sin precio: {len(semanas_faltantes(y1))}")

print("2) Precio AOVE Italia y Grecia")
ue = precio_semanal_ue()
print("   ", ue.notna().sum().to_dict())

print("3) Balance mensual SIMO (existencias)")
simo = simo_connector.balance_mensual()
print("   ", simo_connector.validar(simo))

print("4) Producción mensual y existencias de campaña (Comisión Europea)")
print("   ", ce_produccion.produccion_mensual().shape, ce_produccion.existencias_anuales().shape)

print("5) Balance mundial COI")
print("   ", coi_connector.balance_campana().shape)

print("6) IPC INE")
print("   ", ine_ipc.ipc_mensual().shape)

print("7) Tabla maestra semanal v2")
g = construir_gold_v2()
for k, v in validar_gold(g).items():
    print(f"   {k}: {v}")
