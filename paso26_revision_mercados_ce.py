"""
paso26_revision_mercados_ce.py — Qué mercados de aceite de oliva ofrece la API de la Comisión
Europea por Estado miembro y si Portugal tiene una serie de AOVE utilizable.

Contexto (26/10/2026): los precios de Italia y Grecia de la tabla maestra salen de esta API
(src/precio_connector.py, MERCADOS_UE): media nacional + Bari (ITF42) y Chania (GR434). El COI
sigue además Trás-os-Montes (Portugal) cada semana con datos de la CE. Este script comprueba si
la API lo devuelve, con qué nombre de mercado y desde cuándo, ANTES de decidir una gold v3.

No modifica silver ni gold. Guarda:
  - datos/raw/precios_ce/precios_PT_<año>.json   (Bronze, mismo formato que ES/IT/EL)
  - datos/auditoria_mercados_ce.csv               (mercados y productos por país, último año)
  - datos/auditoria_aove_pt.csv                   (cobertura semanal del AOVE de Portugal por mercado)

Uso (desde la raíz de tfm-aove, con el venv activado):
    python paso26_revision_mercados_ce.py            # auditoría + descarga de Portugal 2006-hoy
    python paso26_revision_mercados_ce.py --rapido   # solo la auditoría del último año
"""
import sys
from datetime import date

import pandas as pd

from src.precio_connector import _a_numero, _get, cargar_raw, descargar_precios

AOVE = "Extra virgin olive oil (up to 0.8%)"
PAISES = ["ES", "IT", "EL", "PT", "HR", "FR", "CY", "SI"]


def auditoria_mercados(paises=PAISES, anio=None):
    """Mercados y productos que devuelve la API para cada país en el último año completo."""
    anio = anio or date.today().year - 1
    filas = []
    for pais in paises:
        datos = _get({"memberStateCodes": pais, "beginDate": f"01/01/{anio}",
                      "endDate": f"31/12/{anio}"})
        if not datos:
            print(f"  {pais}: sin datos o error")
            filas.append({"pais": pais, "market": None, "product": None, "n_semanas": 0})
            continue
        df = pd.DataFrame(datos)
        res = (df.groupby(["market", "product"])["endDate"].nunique()
                 .rename("n_semanas").reset_index().assign(pais=pais))
        filas += res.to_dict("records")
        print(f"  {pais}: {df['market'].nunique()} mercados, {df['product'].nunique()} productos")
    tabla = pd.DataFrame(filas)[["pais", "market", "product", "n_semanas"]]
    tabla.to_csv("datos/auditoria_mercados_ce.csv", index=False)
    return tabla


def cobertura_aove(pais="PT"):
    """Cobertura semanal del AOVE por mercado (a partir de lo descargado en Bronze)."""
    raw = cargar_raw(pais)
    if raw.empty:
        return pd.DataFrame()
    df = raw[raw["product"] == AOVE].copy()
    df["semana_fin"] = pd.to_datetime(df["endDate"], dayfirst=True)
    df["precio_eur_kg"] = _a_numero(df["price"]) / 100
    res = (df.groupby("market")
             .agg(primera=("semana_fin", "min"), ultima=("semana_fin", "max"),
                  n_semanas=("semana_fin", "nunique"), precio_medio=("precio_eur_kg", "mean"))
             .reset_index())
    esperadas = ((res["ultima"] - res["primera"]).dt.days // 7 + 1)
    res["%_semanas_con_dato"] = (res["n_semanas"] / esperadas * 100).round(1)
    res.to_csv(f"datos/auditoria_aove_{pais.lower()}.csv", index=False)
    return res


if __name__ == "__main__":
    print("1) Mercados y productos por país (API CE, último año completo)")
    aud = auditoria_mercados()
    print(aud[aud["product"] == AOVE].to_string(index=False))

    if "--rapido" not in sys.argv:
        print("\n2) Descarga de Portugal 2006-hoy (Bronze, reanudable)")
        descargar_precios(2006, pais="PT")
        print("\n3) Cobertura del AOVE de Portugal por mercado")
        print(cobertura_aove("PT").to_string(index=False))
        print("\nCriterio orientativo para integrarlo en gold v3: serie desde ~2010 o antes y "
              "≥ 85 % de semanas con dato (Bari y Chania tienen ~70 %).")
