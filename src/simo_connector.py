"""
src/simo_connector.py — Balance mensual de existencias de aceite de oliva en España
(SIMO, gestionado por el MAPA a través de la AICA).

Fuentes (Bronze):
  - datos/raw/aica/   informes de cierre de campaña (Excel), hoja «01_BALANCE EXISTENCIAS
                      FÍSICAS»: campañas 2020/21 a 2024/25.
  - datos/raw/simo/   * PDF mensuales «Datos de producción, movimientos y existencias» del
                        mes de septiembre (2017-2020): campañas 2016/17 a 2019/20.
                      * Informe mensual (Excel) con datos a agosto de la campaña en curso.
                      * Avance mensual (Excel) más reciente: existencias del último mes.

Salida (Silver): datos/silver/balance_simo_mensual.csv, una fila por mes (miles de t):
  mes, campana, existencias_iniciales, produccion, importaciones, mercado_interior,
  exportaciones, existencias_finales, fuente, periodo_ref, fecha_publicacion

Fecha de publicación: el MAPA publica el avance del mes M hacia el día 10-12 de M+1
(p. ej. datos a 31/10/2025 publicados el 11/11/2025). Se usa un retardo fijo de 15 días
tras el fin de mes. Limitación: los valores históricos son los de cierre de campaña
(revisados), no la primera versión publicada.
"""
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import openpyxl
import pandas as pd

RAW_AICA = Path("datos/raw/aica")
RAW_SIMO = Path("datos/raw/simo")
SILVER_DIR = Path("datos/silver")
RETARDO_PUBLICACION = pd.Timedelta(days=15)

MESES = ["OCTUBRE", "NOVIEMBRE", "DICIEMBRE", "ENERO", "FEBRERO", "MARZO", "ABRIL",
         "MAYO", "JUNIO", "JULIO", "AGOSTO", "SEPTIEMBRE"]
COLS = ["existencias_iniciales", "produccion", "importaciones", "mercado_interior",
        "exportaciones", "existencias_finales"]


def _mes_fecha(campana_ini, nombre_mes):
    """('2020', 'ENERO') -> 2021-01-01 (la campaña empieza en octubre)."""
    i = MESES.index(nombre_mes.strip().upper())
    anio = campana_ini if i < 3 else campana_ini + 1
    mes = (i + 9) % 12 + 1
    return pd.Timestamp(anio, mes, 1)


def _num(x):
    if x is None or (isinstance(x, str) and not x.strip()):
        return np.nan
    return float(x)


def _leer_hoja_balance(ruta, campana_ini, fuente):
    """Hoja 01 de los informes Excel del MAPA (miles de toneladas)."""
    wb = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
    ws = wb["01_BALANCE EXISTENCIAS FÍSICAS"]
    filas = []
    for row in ws.iter_rows(min_row=1, max_row=20, values_only=True):
        celdas = [c for c in row if c is not None]
        if not celdas or not isinstance(celdas[0], str) or celdas[0].strip().upper() not in MESES:
            continue
        vals = [_num(v) for v in celdas[1:]]
        if len(vals) == 6:            # oct-may: con producción
            ei, p, im, mi, ex, ef = vals
        elif len(vals) == 5:          # jun-sep: sin producción
            ei, im, mi, ex, ef = vals
            p = 0.0
        else:                         # mes aún sin datos (solo existencias iniciales)
            continue
        if np.isnan(ef):
            continue
        filas.append({"mes": _mes_fecha(campana_ini, celdas[0]), "existencias_iniciales": ei,
                      "produccion": p, "importaciones": im, "mercado_interior": mi,
                      "exportaciones": ex, "existencias_finales": ef, "fuente": fuente})
    return pd.DataFrame(filas)


def _num_es(s):
    return float(s.replace(".", "").replace(",", "."))


def _leer_pdf_aica(ruta):
    """
    PDF de septiembre (2017-2020), tabla «1.1 BALANCE EXISTENCIAS FÍSICAS».
    Las filas de junio a septiembre no tienen producción. En septiembre el PDF junta
    mercado interior y exportaciones en una sola columna: se reparten con las tablas
    de detalle del mismo PDF (exportaciones y mercado interior aparente).
    """
    txt = subprocess.run(["pdftotext", "-layout", str(ruta), "-"],
                         capture_output=True, text=True, check=True).stdout
    campana_ini = int(re.search(r"CAMPAÑA\s+(\d{4})/\d{2}", txt).group(1))
    bloque = txt.split("1.1 BALANCE EXISTENCIAS")[1].split("DATOS PROVISIONALES")[0]
    num = r"-?\d{1,3}(?:\.\d{3})*,\d"
    filas = []
    for linea in bloque.splitlines():
        m = re.match(r"\s*([A-ZÁÉÍÓÚ]+)\s+(.*)", linea)
        if not m or m.group(1) not in MESES:
            continue
        vals = [_num_es(v) for v in re.findall(num, m.group(2))]
        fila = {"mes": _mes_fecha(campana_ini, m.group(1)), "fuente": ruta.name}
        if len(vals) == 6:
            fila.update(dict(zip(COLS, vals)))
        elif len(vals) == 5:
            fila.update(dict(zip(["existencias_iniciales", "importaciones", "mercado_interior",
                                  "exportaciones", "existencias_finales"], vals)), produccion=0.0)
        elif len(vals) == 4:      # septiembre: mercado + exportaciones juntos
            fila.update(existencias_iniciales=vals[0], produccion=0.0, importaciones=vals[1],
                        existencias_finales=vals[3], _salidas=vals[2])
        else:
            continue
        filas.append(fila)
    df = pd.DataFrame(filas)

    # reparto de septiembre con las tablas de detalle (última fila SEPTIEMBRE de cada tabla)
    if "_salidas" in df:
        sep = df["_salidas"].notna()
        exp = re.findall(r"\n\s*SEPTIEMBRE\s+(" + num + r")\s*\n", txt.split("DATOS PROVISIONALES")[1])
        mi = re.findall(r"\n\s*SEPTIEMBRE\s+" + num + r"\s+" + num + r"\s+(" + num + r")\s*\n", txt)
        if exp and mi:
            df.loc[sep, "exportaciones"] = _num_es(exp[0])
            df.loc[sep, "mercado_interior"] = _num_es(mi[0])
        df = df.drop(columns="_salidas")
    return df


def _leer_avance(ruta):
    """
    Avance mensual (Excel): existencias finales del último mes = almazaras +
    envasadores/operadores/refinerías (graneles + envasado) + Patrimonio Comunal Olivarero.
    Solo se usa para el mes que aún no tiene informe mensual.
    """
    wb = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
    ws = wb["ACEITE OLIVA RESUMEN NACIONAL"]
    filas = [[c for c in r if c is not None] for r in ws.iter_rows(values_only=True)]
    fecha = next(r[0] for r in filas if r and isinstance(r[0], str) and r[0].startswith("Datos a"))
    dia, mes_txt, anio = re.search(r"(\d+) de (\w+) de (\d{4})", fecha).groups()
    mes_txt = mes_txt.upper()
    campana_ini = int(anio) if MESES.index(mes_txt) < 3 else int(anio) - 1

    def valor(etiqueta, pos=1):
        for r in filas:
            if r and isinstance(r[0], str) and r[0].strip().startswith(etiqueta):
                return float(r[pos])
        return np.nan

    almazara = valor("Existencias")
    total_env = next(r for r in filas if r and r[0] == "TOTAL")
    envasadores = float(total_env[1]) + float(total_env[2])
    patrimonio = valor("Aceite de Oliva declarado por Fundación")
    prod_mes = valor("Producción", 2)
    ef = (almazara + envasadores + patrimonio) / 1000          # t -> miles de t
    return pd.DataFrame([{"mes": _mes_fecha(campana_ini, mes_txt), "produccion": prod_mes / 1000,
                          "existencias_finales": ef, "fuente": ruta.name}])


def _campana(mes):
    ini = mes.year if mes.month >= 10 else mes.year - 1
    return f"{ini}/{str(ini + 1)[-2:]}"


def balance_mensual(guardar=True):
    partes = []
    # 1) PDF AICA (2016/17 - 2019/20). Leerlos requiere pdftotext (Poppler); si no está
    #    instalado se usa la extracción ya guardada junto a los PDF (mismos valores).
    cache = RAW_SIMO / "aica_2016_2020_extraido.csv"
    pdfs = sorted(RAW_SIMO.glob("aica_*sep*.pdf"))
    if pdfs and shutil.which("pdftotext"):
        extraido = pd.concat([_leer_pdf_aica(p) for p in pdfs], ignore_index=True)
        extraido.to_csv(cache, index=False)
        partes.append(extraido)
    elif cache.exists():
        partes.append(pd.read_csv(cache, parse_dates=["mes"]))
    # 2) informes de cierre Excel (2020/21 - 2024/25)
    for xl in sorted(RAW_AICA.glob("*.xlsx")):
        wb = openpyxl.load_workbook(xl, read_only=True)
        titulo = wb.sheetnames[0]                       # 'INFORME CIERRE 20-21' / 'INFORME CAMPAÑA 24-25'
        ini = 2000 + int(re.search(r"(\d{2})-\d{2}", titulo).group(1))
        partes.append(_leer_hoja_balance(xl, ini, xl.name))
    # 3) informes mensuales de la campaña en curso (el más reciente manda)
    for xl in sorted(RAW_SIMO.glob("informe-mensual-*.xlsx")):
        wb = openpyxl.load_workbook(xl, read_only=True, data_only=True)
        txt = " ".join(str(c) for r in wb[wb.sheetnames[0]].iter_rows(values_only=True) for c in r if c)
        ini = int(re.search(r"CAMPAÑA (\d{4})/\d{2}", txt).group(1))
        partes.append(_leer_hoja_balance(xl, ini, xl.name))
    # 4) avance más reciente (solo meses que no estén ya)
    df = pd.concat(partes, ignore_index=True)
    for xl in sorted(RAW_SIMO.glob("avance-*.xlsx")):
        av = _leer_avance(xl)
        if av["mes"].iloc[0] not in set(df["mes"]):
            df = pd.concat([df, av], ignore_index=True)

    # si un mes aparece en varias fuentes, manda la última (informe de cierre > mensual)
    df = df.drop_duplicates("mes", keep="last").sort_values("mes").reset_index(drop=True)
    # el avance no trae existencias iniciales: son las finales del mes anterior
    df["existencias_iniciales"] = df["existencias_iniciales"].fillna(df["existencias_finales"].shift())
    df["campana"] = df["mes"].map(_campana)
    df["periodo_ref"] = df["mes"].dt.strftime("%Y-%m")
    df["fecha_publicacion"] = df["mes"] + pd.offsets.MonthEnd(0) + RETARDO_PUBLICACION
    df = df[["mes", "campana"] + COLS + ["fuente", "periodo_ref", "fecha_publicacion"]]

    if guardar:
        SILVER_DIR.mkdir(parents=True, exist_ok=True)
        df[COLS] = df[COLS].round(3)
        df.to_csv(SILVER_DIR / "balance_simo_mensual.csv", index=False)
    return df


def validar(df):
    """Controles: continuidad mensual y cuadre EI + P + I - MI - X = EF (±1 kt)."""
    meses = pd.date_range(df["mes"].min(), df["mes"].max(), freq="MS")
    huecos = meses.difference(df["mes"])
    c = df.dropna(subset=COLS)
    cuadre = (c["existencias_iniciales"] + c["produccion"] + c["importaciones"]
              - c["mercado_interior"] - c["exportaciones"] - c["existencias_finales"]).abs()
    enlace = (df["existencias_iniciales"] - df["existencias_finales"].shift()).abs()
    return {"meses": len(df), "huecos": list(huecos.strftime("%Y-%m")),
            "max_descuadre_kt": round(float(cuadre.max()), 2),
            "max_salto_enlace_kt": round(float(enlace.max()), 2)}
