"""
src/aica_pesos.py — Pesos de producción por provincia a partir de los informes de cierre
de campaña del MAPA (Excel, fuente SIMO/AICA).

Uso:
    from src.aica_pesos import calcular_pesos
    pesos, detalle = calcular_pesos()          # lee datos/raw/aica/*.xlsx
"""
import re
import unicodedata
from pathlib import Path

import pandas as pd

AICA_DIR = Path("datos/raw/aica")
SILVER_DIR = Path("datos/silver")


def _norm(texto):
    """'JAÉN ' -> 'JAEN' (sin tildes, mayúsculas, sin espacios sobrantes)."""
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t).strip().upper()


def _campana(xls, path):
    """Campaña a partir del título de la 1ª hoja ('INFORME CIERRE 23-24') o del nombre del archivo."""
    for texto in [xls.sheet_names[0], path.name]:
        m = re.search(r"(\d{2})\s*[-_/]\s*(\d{2})\b", texto)
        if m and int(m.group(2)) == (int(m.group(1)) + 1) % 100:
            return f"20{m.group(1)}/{m.group(2)}"
    m = re.search(r"septiembre[_\s-]*(\d{4})", path.name, re.I)  # 'septiembre2024' = cierre 2023/24
    if m:
        a = int(m.group(1))
        return f"{a - 1}/{str(a)[-2:]}"
    raise ValueError(f"No se pudo deducir la campaña de {path.name}")


def leer_produccion_provincias(path):
    """Devuelve DataFrame [campana, ccaa, provincia, produccion_t] de un informe de cierre."""
    path = Path(path)
    xls = pd.ExcelFile(path)
    hoja = next((h for h in xls.sheet_names if "ACEITE PRODUCIDO" in _norm(h)), None)
    if hoja is None:
        raise ValueError(f"{path.name}: no hay hoja 'ACEITE PRODUCIDO'")
    raw = pd.read_excel(xls, sheet_name=hoja, header=None)

    # fila de cabecera: la que contiene 'PROVINCIA'
    fila = next(i for i, r in raw.iterrows() if any(_norm(v) == "PROVINCIA" for v in r.values))
    cab = [_norm(v) for v in raw.iloc[fila].values]
    c_ccaa, c_prov, c_tot = cab.index("COMUNIDAD AUTONOMA"), cab.index("PROVINCIA"), cab.index("TOTAL")

    df = raw.iloc[fila + 1:, [c_ccaa, c_prov, c_tot]].copy()
    df.columns = ["ccaa", "provincia", "produccion_t"]
    df["ccaa"] = df["ccaa"].ffill().map(_norm)
    df["provincia"] = df["provincia"].map(lambda v: _norm(v) if pd.notna(v) else None)
    df["produccion_t"] = pd.to_numeric(df["produccion_t"], errors="coerce")
    df = df[df["provincia"].notna() & df["produccion_t"].notna()]
    df = df[~df["provincia"].str.startswith("TOTAL")]          # subtotales por CCAA
    df = df[~df["ccaa"].str.startswith("TOTAL")]               # total nacional
    genericas = df["provincia"].isin(["TODAS", "OTRAS"])       # p. ej. Galicia 'TODAS'
    df.loc[genericas, "provincia"] = df["ccaa"] + " (" + df["provincia"] + ")"
    df.insert(0, "campana", _campana(xls, path))
    return df.reset_index(drop=True)


def calcular_pesos(carpeta=AICA_DIR, provincias=None, guardar=True):
    """
    1) cuota de cada provincia sobre el total nacional, por campaña
    2) media de las cuotas entre campañas
    3) se restringe a las provincias de la red y se renormaliza para que sumen 1
    Devuelve (pesos: dict, detalle: DataFrame).
    """
    if provincias is None:
        from src.aemet_connector import ESTACIONES
        provincias = sorted({p for _, p in ESTACIONES.values()})

    archivos = sorted(Path(carpeta).glob("*.xlsx"))
    if not archivos:
        raise FileNotFoundError(f"No hay .xlsx en {carpeta}")
    prod = pd.concat([leer_produccion_provincias(f) for f in archivos], ignore_index=True)
    if prod.duplicated(["campana", "provincia"]).any():
        raise ValueError("Hay campañas repetidas: revisa que no haya dos archivos de la misma campaña")

    prod["cuota_nacional"] = prod["produccion_t"] / prod.groupby("campana")["produccion_t"].transform("sum")
    tabla = prod.pivot_table(index="provincia", columns="campana", values="cuota_nacional")

    faltan = set(provincias) - set(tabla.index)
    if faltan:
        raise ValueError(f"Provincias de la red sin dato en AICA: {faltan}")

    red = tabla.loc[provincias]
    detalle = red.copy()
    detalle["cuota_media"] = red.mean(axis=1)
    detalle["peso"] = detalle["cuota_media"] / detalle["cuota_media"].sum()
    detalle = detalle.sort_values("peso", ascending=False)
    cobertura = red.sum()  # % de la producción nacional que cubre la red, por campaña

    if guardar:
        SILVER_DIR.mkdir(parents=True, exist_ok=True)
        detalle.to_csv(SILVER_DIR / "pesos_provincias.csv", encoding="utf-8-sig")
        prod.to_csv(SILVER_DIR / "produccion_provincias_aica.csv", index=False, encoding="utf-8-sig")
    return detalle["peso"].to_dict(), detalle, cobertura
