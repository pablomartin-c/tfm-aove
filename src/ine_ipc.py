"""
src/ine_ipc.py — IPC mensual del INE (API JSON wstempus, ECOICOP v2).

Series:
  - IPC290751  Nacional. Índice general. Índice            (tabla 76125) -> deflactor
  - IPC291663  Nacional. Aceites vegetales. Índice         (tabla 76128) -> contraste de Y2
Bronze: datos/raw/ine/ine_ipc_general_aceites.json (respuesta de la API, series completas).
Silver: datos/silver/ipc_mensual.csv: mes, ipc_general, ipc_aceites_vegetales,
        periodo_ref, fecha_publicacion

Fecha de publicación: el INE publica el IPC definitivo del mes M hacia mediados de M+1;
se usa fin de M + 15 días.
"""
import json
from pathlib import Path

import pandas as pd
import requests

URL = "https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/{}?nult=400&tip=A"
RAW = Path("datos/raw/ine/ine_ipc_general_aceites.json")
SILVER_DIR = Path("datos/silver")
SERIES = {"IPC290751": "ipc_general", "IPC291663": "ipc_aceites_vegetales"}


def descargar():
    sel = []
    for tabla in (76125, 76128):
        datos = requests.get(URL.format(tabla), timeout=120).json()
        sel += [s for s in datos if s["COD"] in SERIES]
    RAW.parent.mkdir(parents=True, exist_ok=True)
    RAW.write_text(json.dumps(sel, ensure_ascii=False), encoding="utf-8")


def ipc_mensual(guardar=True):
    series = json.loads(RAW.read_text(encoding="utf-8"))
    cols = {}
    for s in series:
        if s["COD"] not in SERIES:
            continue
        idx = pd.to_datetime([d["Fecha"][:10] for d in s["Data"]])
        cols[SERIES[s["COD"]]] = pd.Series([d["Valor"] for d in s["Data"]], index=idx)
    t = pd.DataFrame(cols).sort_index().rename_axis("mes").reset_index()
    t["periodo_ref"] = t["mes"].dt.strftime("%Y-%m")
    t["fecha_publicacion"] = t["mes"] + pd.offsets.MonthEnd(0) + pd.Timedelta(days=15)
    if guardar:
        SILVER_DIR.mkdir(parents=True, exist_ok=True)
        t.to_csv(SILVER_DIR / "ipc_mensual.csv", index=False)
    return t
