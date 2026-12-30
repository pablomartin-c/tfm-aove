"""
src/gold_mensual.py — Tabla maestra mensual (capa gold): Y1 mensual + Y2 (panel de consumo)
+ girasol, IPC, SIMO y clima mensual. Reutiliza rutas y fuentes de src/gold.py.

Uso:
    from src.gold_mensual import construir_gold_mensual, validar_gold_mensual
    gold = construir_gold_mensual()
"""
import pandas as pd

from src.gold import FUENTES_PUBLICACION, GOLD_DIR, SILVER_DIR

# Agregación al mes de las columnas de la gold semanal v2. Una semana pertenece al mes en el
# que cae su domingo (semana_fin), igual que en el resto del proyecto.
AGREGACION_MENSUAL = {
    "precio_aove": ("precio_aove_origen_mes", "mean"),
    "precio_virgen": ("precio_virgen_mes", "mean"),
    "precio_lampante": ("precio_lampante_mes", "mean"),
    "temp_media": ("temp_media", "mean"),
    "temp_max": ("temp_max", "max"),
    "temp_min": ("temp_min", "min"),
    "precipitacion": ("precipitacion", "sum"),
    "horas_sol": ("horas_sol", "sum"),
    "humedad_media": ("humedad_media", "mean"),
    "dias_helada": ("dias_helada", "sum"),
    "dias_calor": ("dias_calor", "sum"),
}
# Columnas del panel que son variable objetivo o contraste: van en la fila de su mes de referencia
# (igual que Y1 en la semanal). El desfase de publicación se aplica en el modelado (Y2-D04).
PANEL_POR_MES = ["precio_consumo_aove", "penetracion_aove", "y2_serie_origen",
                 "precio_consumo_total_oliva"]
# Explicativas del panel: entran por fecha de publicación (fin de M+3).
PANEL_POR_PUBLICACION = {"precio_girasol_consumo": "precio_girasol_consumo"}
# Fuentes mensuales que se unen por fecha de publicación (mismas reglas que la semanal v2).
FUENTES_PUBLICACION_MENSUAL = {k: FUENTES_PUBLICACION[k]
                               for k in ("ipc_mensual.csv", "balance_simo_mensual.csv")}


def _campana_mes(mes):
    """Campaña oleícola octubre-septiembre (p. ej. 2006/07)."""
    ini = mes.year if mes.month >= 10 else mes.year - 1
    return f"{ini}/{str(ini + 1)[-2:]}"


def _unir_por_publicacion_mensual(base, f, columnas, col_ref):
    """
    Un dato está disponible en el mes t si se publicó como tarde el último día de t
    (fecha_publicacion <= mes). Se mantiene hasta el siguiente dato publicado; antes del inicio
    de la fuente queda NaN. Equivale a _unir_por_publicacion de la semanal, con el mes como corte.
    """
    presentes = {k: v for k, v in columnas.items() if k in f.columns}
    f = f.rename(columns=presentes).rename(columns={"periodo_ref": col_ref})
    f = f.sort_values("fecha_publicacion")[["fecha_publicacion", col_ref] + list(presentes.values())]
    f = f.drop_duplicates("fecha_publicacion", keep="last")
    out = pd.merge_asof(base.sort_values("mes"), f, left_on="mes", right_on="fecha_publicacion",
                        direction="backward")
    return out.drop(columns="fecha_publicacion")


def construir_gold_mensual(guardar=True):
    """
    Tabla maestra mensual (Y1 mensual + Y2). Se construye desde la gold semanal v2 y el Silver
    del panel (src/panel_consumo.py). Índice: `mes` = último día del mes (freq="ME").
    No se crean retardos ni variables derivadas (eso va en el modelado).
    """
    sem = pd.read_csv(GOLD_DIR / "dataset_modelo_semanal_v2.csv", parse_dates=["semana_fin"])
    sem["mes"] = sem["semana_fin"] + pd.offsets.MonthEnd(0)

    # 1) Agregación al mes de Y1, virgen, lampante y clima
    cols = {k: v for k, v in AGREGACION_MENSUAL.items() if k in sem.columns}
    g = sem.groupby("mes")
    # suma con min_count=1: un mes sin ningún dato queda NaN, no 0
    df = pd.DataFrame({nuevo: g[orig].sum(min_count=1) if func == "sum" else g[orig].agg(func)
                       for orig, (nuevo, func) in cols.items()})
    df["n_semanas_y1"] = g["precio_aove"].count()
    df["n_semanas_interpoladas"] = g["precio_interpolado"].sum().astype(int)
    if "clima_disponible" in sem.columns:
        df["n_semanas_clima"] = g["clima_disponible"].sum().astype(int)
    df = df.reset_index()

    # Rejilla mensual continua y campaña
    rejilla = pd.DataFrame({"mes": pd.date_range(df["mes"].min(), df["mes"].max(), freq="ME")})
    df = rejilla.merge(df, on="mes", how="left")
    df.insert(1, "campana", df["mes"].map(_campana_mes))
    # El último mes puede estar incompleto (la semanal termina a mitad de mes)
    domingos = df["mes"].map(lambda m: len(pd.date_range(m.replace(day=1), m, freq="W-SUN")))
    df["y1_mes_completo"] = df["n_semanas_y1"].eq(domingos)

    # 2) Panel de consumo: Y2 y contraste por mes de referencia; girasol por publicación
    panel = pd.read_csv(SILVER_DIR / "panel_consumo_aceite_mensual.csv",
                        parse_dates=["mes", "fecha_publicacion"])
    df = df.merge(panel[["mes"] + PANEL_POR_MES + ["fecha_publicacion"]]
                  .rename(columns={"fecha_publicacion": "y2_fecha_pub"}), on="mes", how="left")
    df["ruptura_2013"] = (df["mes"] >= "2013-01-01").astype(int)
    df = _unir_por_publicacion_mensual(df, panel, PANEL_POR_PUBLICACION, "ref_panel")

    # 3) IPC y SIMO por fecha de publicación
    for fichero, (columnas, col_ref) in FUENTES_PUBLICACION_MENSUAL.items():
        if (SILVER_DIR / fichero).exists():
            f = pd.read_csv(SILVER_DIR / fichero, parse_dates=["fecha_publicacion"])
            df = _unir_por_publicacion_mensual(df, f, columnas, col_ref)

    num = df.select_dtypes("number").columns
    df[num] = df[num].round(4)
    if guardar:
        GOLD_DIR.mkdir(parents=True, exist_ok=True)
        df.to_csv(GOLD_DIR / "dataset_modelo_mensual.csv", index=False)
        df.to_excel(GOLD_DIR / "dataset_modelo_mensual.xlsx", index=False)
    return df


def validar_gold_mensual(df):
    """Controles de la Gold mensual (documentación de Y2, sección 4.3)."""
    meses = pd.date_range(df["mes"].min(), df["mes"].max(), freq="ME")
    fuga = {}
    for c in [c for c in df.columns if c.startswith("ref_")]:
        per = pd.to_datetime(df[c].where(df[c].astype(str).str.len() == 7), format="%Y-%m",
                             errors="coerce") + pd.offsets.MonthEnd(0)
        fuga[c] = int((per > df["mes"]).sum())
    y2 = df["precio_consumo_aove"].notna()
    esperada = df["mes"] + pd.offsets.MonthEnd(3)
    return {
        "meses": len(df),
        "desde_hasta": f'{df["mes"].min():%Y-%m} → {df["mes"].max():%Y-%m}',
        "calendario_continuo": bool(len(meses) == len(df) and (meses == df["mes"]).all()),
        "duplicados": int(df["mes"].duplicated().sum()),
        "meses_y1": int(df["precio_aove_origen_mes"].notna().sum()),
        "meses_y1_incompletos": df.loc[~df["y1_mes_completo"], "mes"].dt.strftime("%Y-%m").tolist(),
        "meses_y2": int(y2.sum()),
        "y2_desde_hasta": f'{df.loc[y2, "mes"].min():%Y-%m} → {df.loc[y2, "mes"].max():%Y-%m}',
        "huecos_y2_dentro_del_rango": int(df.loc[df.loc[y2].index.min():df.loc[y2].index.max(),
                                                 "precio_consumo_aove"].isna().sum()),
        "y2_fecha_pub_correcta": bool((df.loc[y2, "y2_fecha_pub"] == esperada[y2]).all()),
        "periodos_ref_posteriores_al_mes": fuga,
        "precios_no_positivos": int((df.filter(like="precio_").select_dtypes("number") <= 0)
                                    .sum().sum()),
        "inicio_por_columna": {c: f'{df.loc[df[c].notna(), "mes"].min():%Y-%m}'
                               for c in df.columns if df[c].isna().any() and df[c].notna().any()},
    }
