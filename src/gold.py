"""
src/gold.py — Tabla maestra semanal (capa gold): precio en origen + clima nacional.

Uso:
    from src.gold import construir_gold
    gold = construir_gold()
"""
from pathlib import Path

import pandas as pd

SILVER_DIR = Path("datos/silver")
GOLD_DIR = Path("datos/gold")
PRECIOS = ["precio_aove", "precio_virgen", "precio_lampante"]


def construir_gold(max_hueco=2, guardar=True):
    """
    1) Rejilla semanal completa (domingos) entre la primera y la última semana con precio.
    2) Precio: huecos de hasta `max_hueco` semanas seguidas se rellenan por interpolación
       lineal y se marcan en `precio_interpolado`; los huecos más largos se dejan en NaN.
    3) Se une el clima nacional semanal (misma semana, cierre en domingo).
    No se crean aquí retardos ni variables del modelo: eso va en la fase de modelado.
    """
    precio = pd.read_csv(SILVER_DIR / "precio_semanal.csv", parse_dates=["semana_fin", "semana_ini"])
    clima = pd.read_csv(SILVER_DIR / "clima_semanal.csv", parse_dates=["semana_fin"])

    rejilla = pd.DataFrame({"semana_fin": pd.date_range(precio["semana_fin"].min(),
                                                        precio["semana_fin"].max(), freq="W-SUN")})
    df = rejilla.merge(precio, on="semana_fin", how="left")
    df["semana_ini"] = df["semana_fin"] - pd.Timedelta(days=6)

    faltaba = df["precio_aove"].isna()
    # longitud de cada racha de semanas sin precio -> solo se rellenan rachas cortas
    racha_id = (faltaba != faltaba.shift()).cumsum()
    largo = faltaba.groupby(racha_id).transform("sum")
    rellenable = faltaba & (largo <= max_hueco)
    for col in PRECIOS:
        if col in df:
            interp = df[col].interpolate(method="linear", limit_area="inside")
            df.loc[rellenable, col] = interp[rellenable]
    df["precio_interpolado"] = rellenable & df["precio_aove"].notna()
    df["spread_aove_lampante"] = df["precio_aove"] - df["precio_lampante"]
    df["campana"] = df["campana"].ffill()

    df = df.merge(clima.drop(columns=["n_provincias"], errors="ignore"), on="semana_fin", how="left")

    num = df.select_dtypes("number").columns
    df[num] = df[num].round(4)

    if guardar:
        GOLD_DIR.mkdir(parents=True, exist_ok=True)
        # CSV estándar (punto decimal) para Python/pandas
        df.to_csv(GOLD_DIR / "dataset_modelo_semanal.csv", index=False)
        # copia para abrir en Excel en español (evita que el punto se lea como separador de miles)
        df.to_excel(GOLD_DIR / "dataset_modelo_semanal.xlsx", index=False)
    return df


# --------------------------------------------------------------------------------------
# Gold v2: precio + clima + oferta (existencias, producción), competidores, mundo e IPC
# --------------------------------------------------------------------------------------
# Fuentes no semanales que se unen por fecha de publicación (merge_asof hacia atrás).
# fichero silver -> (columnas que entran en gold, prefijo de la columna de trazabilidad)
FUENTES_PUBLICACION = {
    "balance_simo_mensual.csv": ({"existencias_finales": "existencias_kt",
                                  "produccion": "produccion_mes_kt",
                                  "importaciones": "importaciones_mes_kt",
                                  "mercado_interior": "mercado_interior_mes_kt",
                                  "exportaciones": "exportaciones_mes_kt"}, "ref_simo"),
    "produccion_ue_mensual.csv": ({"prod_es_kt": "prod_ce_es_kt", "prod_it_kt": "prod_ce_it_kt",
                                   "prod_el_kt": "prod_ce_el_kt", "prod_pt_kt": "prod_ce_pt_kt"},
                                  "ref_ce_prod"),
    "existencias_ue_anual.csv": ({"existencias_fin_es_kt": "existencias_fin_campana_es_kt",
                                  "existencias_fin_it_kt": "existencias_fin_campana_it_kt",
                                  "existencias_fin_el_kt": "existencias_fin_campana_el_kt"},
                                 "ref_ce_exist"),
    "coi_balance_campana.csv": ({"prod_mundial_kt": "prod_mundial_kt",
                                 "consumo_mundial_kt": "consumo_mundial_kt",
                                 "export_mundial_kt": "export_mundial_kt",
                                 "prod_coi_it_kt": "prod_coi_it_kt", "prod_coi_el_kt": "prod_coi_el_kt",
                                 "prod_coi_tn_kt": "prod_coi_tn_kt", "prod_coi_tr_kt": "prod_coi_tr_kt"},
                                "ref_coi"),
    "ipc_mensual.csv": ({"ipc_general": "ipc_general",
                         "ipc_aceites_vegetales": "ipc_aceites_vegetales"}, "ref_ipc"),
}


def _unir_por_publicacion(base, fichero, columnas, col_ref):
    """
    Cada dato entra el primer domingo POSTERIOR a su fecha de publicación y se mantiene
    hasta el siguiente dato publicado. Nunca se rellena hacia atrás (antes del inicio de la
    fuente queda NaN). Es la regla 1 + 4 de la arquitectura (sin fuga de información).
    """
    f = pd.read_csv(SILVER_DIR / fichero, parse_dates=["fecha_publicacion"])
    presentes = {k: v for k, v in columnas.items() if k in f.columns}
    f = f.rename(columns=presentes).rename(columns={"periodo_ref": col_ref})
    f["semana_fin"] = f["fecha_publicacion"] + pd.offsets.Week(weekday=6)
    f = f.sort_values("semana_fin")[["semana_fin", col_ref] + list(presentes.values())]
    f = f.drop_duplicates("semana_fin", keep="last")
    return pd.merge_asof(base.sort_values("semana_fin"), f, on="semana_fin", direction="backward")


def construir_gold_v2(max_hueco=2, guardar=True):
    """
    Tabla maestra semanal v2 = v1 (Y1 + clima) + precios de Italia y Grecia (misma semana)
    + fuentes mensuales y de campaña unidas por fecha de publicación.
    Sigue sin crear retardos ni variables derivadas (eso va en el modelado).
    """
    df = construir_gold(max_hueco=max_hueco, guardar=False)
    df["clima_disponible"] = df["temp_media"].notna()

    ue = pd.read_csv(SILVER_DIR / "precio_semanal_ue.csv", parse_dates=["semana_fin"])
    df = df.merge(ue, on="semana_fin", how="left")

    for fichero, (columnas, col_ref) in FUENTES_PUBLICACION.items():
        if (SILVER_DIR / fichero).exists():
            df = _unir_por_publicacion(df, fichero, columnas, col_ref)

    num = df.select_dtypes("number").columns
    df[num] = df[num].round(4)
    if guardar:
        GOLD_DIR.mkdir(parents=True, exist_ok=True)
        df.to_csv(GOLD_DIR / "dataset_modelo_semanal_v2.csv", index=False)
        df.to_excel(GOLD_DIR / "dataset_modelo_semanal_v2.xlsx", index=False)
    return df


def validar_gold(df):
    """Controles de la matriz de aceptación para Gold (apartado 2.2.3)."""
    semanas = pd.date_range(df["semana_fin"].min(), df["semana_fin"].max(), freq="W-SUN")
    refs = [c for c in df.columns if c.startswith("ref_")]
    fuga = {}
    for c in refs:
        # el periodo de referencia nunca puede ser posterior a la semana en la que se usa
        per = pd.to_datetime(df[c].where(df[c].str.len() == 7), format="%Y-%m", errors="coerce")
        fuga[c] = int((per > df["semana_fin"]).sum())
    return {
        "semanas": len(df),
        "calendario_continuo": len(semanas) == len(df) and (semanas == df["semana_fin"]).all(),
        "duplicados": int(df["semana_fin"].duplicated().sum()),
        "nulos_y1": int(df["precio_aove"].isna().sum()),
        "interpoladas_y1": int(df["precio_interpolado"].sum()),
        "periodos_ref_posteriores_a_la_semana": fuga,
        "precios_no_positivos": int((df.filter(like="precio_").select_dtypes("number") <= 0).sum().sum()),
        "inicio_por_columna": {c: str(df.loc[df[c].notna(), "semana_fin"].min().date())
                               for c in df.columns if df[c].isna().any()},
    }
