"""
src/coi_connector.py — Balance mundial del aceite de oliva por campaña (Consejo Oleícola
Internacional, COI).

Bronze (datos/raw/coi/, descargados de https://www.internationaloliveoil.org/what-we-do/statistics/):
  - coi_HO-W.xls        balances mundiales desde 1990/91 (hojas Prod., Imp., Exp., Con.),
                        incluye la previsión de la campaña en curso.
  - coi_statistics.xlsx datos del panel estadístico en formato largo, por país.
Silver: datos/silver/coi_balance_campana.csv (miles de t):
  campana, prod_mundial_kt, consumo_mundial_kt, import_mundial_kt, export_mundial_kt,
  prod_coi_{es,it,el,tn,tr}_kt, periodo_ref, fecha_publicacion

El .xls antiguo se lee convirtiéndolo antes a .xlsx (LibreOffice) o con xlrd si está instalado.

Fecha de publicación: el COI publica una primera previsión en noviembre y la revisa durante
la campaña; aquí se usa el último dato revisado. Para no adelantar información, cada campaña
X/X+1 se considera conocida el 1 de junio de X+1 (cosecha y molturación terminadas).
Limitación declarada: no se reconstruyen las versiones intermedias del COI.
"""
import shutil
import subprocess
import tempfile
from pathlib import Path

import openpyxl
import pandas as pd

RAW_DIR = Path("datos/raw/coi")
SILVER_DIR = Path("datos/silver")
HOJAS = {"Prod.": "prod_mundial_kt", "Imp.": "import_mundial_kt",
         "Exp.": "export_mundial_kt", "Con.": "consumo_mundial_kt"}
PAISES = {"Spain": "es", "Italy": "it", "Greece": "el", "Tunisia": "tn", "Türkiye": "tr"}


def _a_xlsx(ruta_xls):
    destino = Path(tempfile.mkdtemp())
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice is None:
        raise RuntimeError("Hace falta LibreOffice (o pip install xlrd) para leer el .xls del COI")
    subprocess.run([soffice, "--headless", "--convert-to", "xlsx", "--outdir", str(destino),
                    str(ruta_xls)], check=True, capture_output=True)
    return destino / (ruta_xls.stem + ".xlsx")


def _campana_corta(c):
    """'1998/9' o '2003/04' -> '1998/99', '2003/04'"""
    a, b = str(c).strip().split("/")
    return f"{a}/{(str(int(a) + 1))[-2:]}"


def balance_mundial():
    ruta = RAW_DIR / "coi_HO-W.xls"
    convertido = RAW_DIR / "coi_HO-W_convertido.xlsx"      # copia .xlsx del mismo fichero (sin editar)
    try:
        hojas = pd.read_excel(ruta, sheet_name=None, header=None)          # requiere xlrd
        filas_por_hoja = {k: [[None if pd.isna(c) else c for c in fila] for fila in v.values.tolist()]
                          for k, v in hojas.items()}
    except ImportError:
        origen = convertido if convertido.exists() else _a_xlsx(ruta)
        wb = openpyxl.load_workbook(origen, read_only=True, data_only=True)
        filas_por_hoja = {s: list(wb[s].iter_rows(values_only=True)) for s in wb.sheetnames}

    series = {}
    for hoja, col in HOJAS.items():
        filas = filas_por_hoja[next(h for h in filas_por_hoja if h.strip() == hoja.strip())]
        cab = next(r for r in filas if any(str(c).strip() == "1990/91" for c in r if c is not None))
        i0 = [str(c).strip() if c is not None else "" for c in cab].index("1990/91")
        campanas = [_campana_corta(c) for c in cab[i0:] if c not in (None, "") and "/" in str(c)]
        mundo = next(r for r in filas if any("WORLD" in str(c).upper() for c in r[:3] if c))
        valores = [float(v) for v in mundo[i0:i0 + len(campanas)]]
        series[col] = pd.Series(valores, index=campanas)
    return pd.DataFrame(series).rename_axis("campana").reset_index()


def produccion_paises():
    s = pd.read_excel(RAW_DIR / "coi_statistics.xlsx")
    s = s[(s["Product Type"] == "OO") & (s["Indicator"] == "P") & (s["Country"].isin(PAISES))]
    t = s.pivot_table(index="Haverst period", columns="Country", values="Tonnes", aggfunc="sum")
    t.columns = [f"prod_coi_{PAISES[c]}_kt" for c in t.columns]
    return t.rename_axis("campana").reset_index()


def balance_campana(guardar=True):
    t = balance_mundial().merge(produccion_paises(), on="campana", how="left")
    fin = t["campana"].str[:4].astype(int) + 1
    t["periodo_ref"] = t["campana"]
    t["fecha_publicacion"] = pd.to_datetime(dict(year=fin, month=6, day=1))
    if guardar:
        SILVER_DIR.mkdir(parents=True, exist_ok=True)
        t.to_csv(SILVER_DIR / "coi_balance_campana.csv", index=False)
    return t
