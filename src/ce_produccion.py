"""
src/ce_produccion.py — Producción mensual y existencias finales de campaña de aceite de oliva
por Estado miembro (ES, IT, EL, PT), desde la API pública de la Comisión Europea
(Agri-food data portal, endpoint /oliveOil/production).

Bronze: datos/raw/ce_produccion/*.json (respuesta tal cual de la API).
Silver:
  - produccion_ue_mensual.csv: mes, campana, prod_es_kt, prod_it_kt, prod_el_kt, prod_pt_kt,
                               periodo_ref, fecha_publicacion
  - existencias_ue_anual.csv:  campana, existencias_fin_es_kt, ..., prod_campana_es_kt, ...,
                               es_estimado_es, periodo_ref, fecha_publicacion

Unidades: miles de toneladas (como las publica la API).
Meses de la API: 'productionMonth' es el nombre del mes y 'marketingYear' la campaña
(oct-sep); el año natural se deduce de la campaña (oct-dic = primer año, ene-sep = segundo).

Fecha de publicación (no viene en la API; retardo fijo, conservador):
  - producción del mes M: fin de M + 45 días (los Estados miembros notifican a mes vencido).
  - existencias finales de campaña (30 de septiembre): 1 de diciembre siguiente.
Limitación: la API solo ofrece el último dato revisado, no las versiones históricas.
"""
import json
import time
from pathlib import Path

import pandas as pd
import requests

URL = "https://api.tech.ec.europa.eu/agrifood/api/oliveOil/production"
RAW_DIR = Path("datos/raw/ce_produccion")
SILVER_DIR = Path("datos/silver")
PAISES = ["ES", "IT", "EL", "PT"]
MESES_EN = ["January", "February", "March", "April", "May", "June", "July", "August",
            "September", "October", "November", "December"]


def descargar(paises=PAISES):
    """Descarga producción mensual y anual (con existencias). Un JSON por granularidad y país."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for gran in ["monthly", "annual"]:
        for p in paises:
            for i in range(3):
                try:
                    r = requests.get(URL, params={"granularity": gran, "memberStateCodes": p}, timeout=90)
                    r.raise_for_status()
                    (RAW_DIR / f"produccion_{gran}_{p}.json").write_text(r.text, encoding="utf-8")
                    break
                except requests.RequestException as e:
                    print(f"  {gran} {p}: intento {i + 1} fallido ({e})")
                    time.sleep(3 * (i + 1))


def _cargar(gran):
    """Lee todos los JSON de Bronze de esa granularidad y quita duplicados."""
    regs = []
    for f in RAW_DIR.glob("*.json"):
        datos = json.loads(f.read_text(encoding="utf-8"))
        if isinstance(datos, dict):                      # formato {"A": [...], "M": [...]}
            datos = datos.get("M" if gran == "monthly" else "A", [])
        regs += [d for d in datos if ("productionMonth" in d) == (gran == "monthly")]
    return pd.DataFrame(regs).drop_duplicates()


def _campana_corta(mk):
    """'2025/26' o '2025/2026' -> '2025/26'"""
    a, b = mk.split("/")
    return f"{a}/{b[-2:]}"


def produccion_mensual(guardar=True):
    df = _cargar("monthly")
    df["campana"] = df["marketingYear"].map(_campana_corta)
    ini = df["campana"].str[:4].astype(int)
    num_mes = df["productionMonth"].map(lambda m: MESES_EN.index(m) + 1)
    anio = ini.where(num_mes >= 10, ini + 1)
    df["mes"] = pd.to_datetime(dict(year=anio, month=num_mes, day=1))
    t = (df.pivot_table(index=["mes", "campana"], columns="memberStateCode",
                        values="monthProductionQuantity", aggfunc="first")
           .rename(columns=lambda c: f"prod_{c.lower()}_kt").reset_index())
    t.columns.name = None
    # la API no publica junio-septiembre (no hay molturación): esos meses son 0, no NaN,
    # para que la tabla gold no arrastre la producción de mayo durante el verano
    meses = pd.date_range(t["mes"].min(), t["mes"].max(), freq="MS")
    t = t.set_index("mes").reindex(meses).rename_axis("mes").reset_index()
    verano = t["mes"].dt.month.isin([6, 7, 8, 9])
    cols = [c for c in t.columns if c.startswith("prod_")]
    t.loc[verano, cols] = t.loc[verano, cols].fillna(0.0)
    ini = t["mes"].dt.year.where(t["mes"].dt.month >= 10, t["mes"].dt.year - 1)
    t["campana"] = ini.astype(str) + "/" + (ini + 1).astype(str).str[-2:]
    t = t.sort_values("mes")
    t["periodo_ref"] = t["mes"].dt.strftime("%Y-%m")
    t["fecha_publicacion"] = t["mes"] + pd.offsets.MonthEnd(0) + pd.Timedelta(days=45)
    if guardar:
        SILVER_DIR.mkdir(parents=True, exist_ok=True)
        t.to_csv(SILVER_DIR / "produccion_ue_mensual.csv", index=False)
    return t


def existencias_anuales(guardar=True):
    df = _cargar("annual")
    df["campana"] = df["marketingYear"].map(_campana_corta)
    w = df.pivot_table(index="campana", columns="memberStateCode",
                       values=["endingStockQuantity", "yearProductionQuantity"], aggfunc="first")
    w.columns = [("existencias_fin_" if v == "endingStockQuantity" else "prod_campana_") + f"{p.lower()}_kt"
                 for v, p in w.columns]
    est = df.pivot_table(index="campana", columns="memberStateCode", values="isEstimated", aggfunc="first")
    est.columns = [f"es_estimado_{p.lower()}" for p in est.columns]
    t = w.join(est).reset_index().sort_values("campana")
    fin = t["campana"].str[:4].astype(int) + 1
    t["periodo_ref"] = t["campana"]
    t["fecha_publicacion"] = pd.to_datetime(dict(year=fin, month=12, day=1))
    if guardar:
        t.to_csv(SILVER_DIR / "existencias_ue_anual.csv", index=False)
    return t
