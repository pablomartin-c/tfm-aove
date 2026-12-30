# tfm-aove — Ingesta y preparación de datos para el modelo de precio del AOVE

**TFM · Máster en Big Data & Business Analytics**
Responsable de este módulo: Pablo · Última actualización: 19/10/2026 (fuentes v2, pasos 21-25)

> La carpeta se llamaba `API_AEMET` hasta el 19/10/2026; desde entonces es `tfm-aove`.
> Las menciones a `API_AEMET` en la bitácora (sección 3) se refieren a la misma carpeta.

Este proyecto descarga, limpia y une las fuentes del modelo predictivo del precio del AOVE
en origen (horizonte de 4 a 8 semanas), siguiendo la arquitectura Bronze → Silver → Gold:
clima de AEMET, precio en origen de España, Italia y Grecia (Comisión Europea), existencias
y flujos mensuales (MAPA/AICA, SIMO), producción por país (Comisión Europea), balance
mundial (COI) e IPC (INE). El resultado es la tabla maestra semanal
`datos/gold/dataset_modelo_semanal_v2.csv` (sección 4.10).

---

## 1. Reproducir el entorno desde cero (Windows / PowerShell)

Pasos para que cualquier miembro del equipo tenga el mismo entorno:

```powershell
# 1. Situarse en la carpeta del proyecto
cd ([Environment]::GetFolderPath("Desktop") + "\tfm-aove")

# 2. Crear y activar el entorno virtual
python -m venv .venv
.\.venv\Scripts\Activate.ps1
#   Si da error de "ejecución de scripts deshabilitada":
#   Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned

# 3. Instalar las dependencias fijadas
pip install -r requirements.txt

# 4. Guardar la API key personal en .env (sin que quede en el historial)
$k = Read-Host "Pega tu clave"
Set-Content .env "AEMET_API_KEY=$($k.Trim())" -Encoding ascii

# 5. Comprobar que la clave se lee correctamente
python -c "from dotenv import load_dotenv; import os; load_dotenv(); k=os.getenv('AEMET_API_KEY'); print('OK, longitud:', len(k) if k else 'NO ENCONTRADA')"
```

La API key es **personal**. Cada miembro del equipo la solicita en
https://opendata.aemet.es/centrodedescargas/altaUsuario y **nunca** la sube a Git ni la comparte.

### Versiones de referencia

| Componente | Versión |
|---|---|
| Python | 3.14.7 |
| pandas | 3.0.6 |
| numpy | 2.5.3 |
| requests | 2.34.2 |
| python-dotenv | 1.2.3 |
| openpyxl | 3.1.5 (lectura de Excel, paso 17) |
| xlrd | 2.0.1 (lectura del `.xls` antiguo del COI, paso 23) |
| pdftotext (Poppler) | opcional: solo para releer los PDF de AICA 2016-2020 (paso 22) |
| Git | 2.55.0 |

---

## 2. Estructura del proyecto

```
tfm-aove/
├── .env                       ← API key personal (NO se sube: está en .gitignore)
├── .gitignore                 ← excluye .env y .venv/
├── .venv/                     ← entorno virtual (cada uno genera el suyo)
├── requirements.txt           ← dependencias con versión fijada
├── README.md                  ← este documento
├── src/
│   ├── __init__.py
│   ├── aemet_connector.py     ← descarga, limpieza y agregación semanal
│   ├── aica_pesos.py          ← pesos de producción por provincia (informes de cierre MAPA/AICA)
│   ├── precio_connector.py    ← precio semanal en origen (API CE): España, Italia y Grecia
│   ├── simo_connector.py      ← balance mensual SIMO: existencias, producción, salidas (MAPA/AICA)
│   ├── ce_produccion.py       ← producción mensual y existencias de campaña por país (API CE)
│   ├── coi_connector.py       ← balance mundial por campaña (COI)
│   ├── ine_ipc.py             ← IPC general y de aceites vegetales (API INE)
│   └── gold.py                ← tablas maestras semanales v1 (precio + clima) y v2 (todas)
├── datos/
│   ├── estaciones_andalucia.csv      ← inventario AEMET filtrado (Jaén, Córdoba, Sevilla)
│   ├── estaciones_resto_espana.csv   ← inventario AEMET del resto de provincias olivareras
│   ├── raw/aemet_raw/         ← datos tal como llegan de AEMET (un CSV por estación)
│   ├── raw/aica/              ← informes de cierre de campaña del MAPA (Excel, fuente SIMO/AICA)
│   ├── raw/precios_ce/        ← respuestas de la API de precios de la CE (ES por año; IT y EL;
│   │                             *_fronteras*: semanas que cruzan el corte de cada descarga)
│   ├── raw/precio_mapa/       ← serie de precios del MAPA recopilada a mano (para validar)
│   ├── raw/simo/              ← PDF AICA de septiembre 2017-2020, informe mensual y avance (MAPA)
│   ├── raw/ce_produccion/     ← respuestas de la API de producción de la CE
│   ├── raw/coi/               ← balances del COI (HO-W.xls, HO-CE.xls, statistics.xlsx)
│   ├── raw/ine/               ← series del IPC (API INE)
│   ├── raw/aforos/            ← aforos 2026/27 (MAPA y Junta de Andalucía), solo consulta
│   ├── auditoria_completitud.csv     ← % de días con dato por estación y año (paso 15)
│   ├── silver/
│   │   ├── clima_diario.csv              ← diario limpio, todas las estaciones
│   │   ├── clima_semanal.csv             ← índice nacional semanal ponderado
│   │   ├── clima_semanal_provincias.csv  ← detalle semanal por provincia
│   │   ├── produccion_provincias_aica.csv← producción por provincia y campaña (t)
│   │   ├── pesos_provincias.csv          ← cuotas por campaña, cuota media y peso final
│   │   ├── precio_semanal.csv            ← precio AOVE, virgen y lampante (€/kg) por semana
│   │   ├── precio_semanal_ue.csv         ← AOVE Italia (media y Bari) y Grecia (media y Chania)
│   │   ├── balance_simo_mensual.csv      ← existencias y flujos mensuales (miles de t)
│   │   ├── produccion_ue_mensual.csv     ← producción mensual ES/IT/EL/PT (miles de t)
│   │   ├── existencias_ue_anual.csv      ← existencias a 30/09 y producción por campaña
│   │   ├── coi_balance_campana.csv       ← producción/consumo/comercio mundial por campaña
│   │   └── ipc_mensual.csv               ← IPC general y aceites vegetales
│   └── gold/
│       ├── dataset_modelo_semanal.csv    ← tabla maestra v1 (para Python)
│       ├── dataset_modelo_semanal.xlsx   ← la misma tabla, para abrir en Excel
│       ├── dataset_modelo_semanal_v2.csv ← tabla maestra v2 (47 columnas, sección 4.10)
│       └── dataset_modelo_semanal_v2.xlsx
├── prueba_aemet.py            ← prueba de conexión (paso 8)
├── paso10_estaciones.py       ← inventario Andalucía (paso 10)
├── paso11_estaciones_espana.py← inventario resto de España (paso 11)
├── paso13_piloto.py           ← descarga piloto 2024 + control de completitud (paso 13)
├── paso14_historico.py        ← descarga histórica 2006–hoy, reanudable (paso 14)
├── paso15_auditoria.py        ← completitud por estación y año (paso 15)
├── paso16_validacion.py       ← validación del índice sin saltos (paso 16)
├── paso18_pesos.py            ← pesos AICA + reconsolidación (paso 18)
├── paso19_precios.py          ← descarga y validación del precio (paso 19)
├── paso20_gold.py             ← construcción de la tabla maestra (paso 20)
├── paso21_fuentes_v2.py       ← Silver de las fuentes nuevas + tabla maestra v2 (pasos 21-24)
├── paso26_revision_mercados_ce.py ← diagnóstico de los mercados de la CE (paso 26)
└── ver_semana.py              ← desglose por provincia de una semana (sección 4.9)
```

**Por qué separar raw y silver:** `raw` guarda los datos tal como llegan de AEMET y nunca se
modifica. `silver` contiene los datos limpios. Si cambia algún criterio de limpieza, se
reprocesa desde `raw` sin volver a descargar nada.

---

## 3. Bitácora del proceso

| Paso | Qué se hizo | Justificación | Resultado |
|---|---|---|---|
| 1–2 | Comprobar Python, Node, Git y Claude Code | Saber qué herramientas había antes de instalar nada | Python 3.14.7, Git 2.55.0 y Claude Code instalados. Node no hace falta |
| 3 | Situar la terminal en `API_AEMET` (hoy `tfm-aove`) | Que todo el trabajo quede dentro de la carpeta del proyecto | OK (la carpeta está en el escritorio de OneDrive) |
| 4 | Crear y activar el venv `.venv` | Aislar las dependencias del proyecto, como acordó el equipo | OK |
| 5 | `pip install requests pandas python-dotenv` + `pip freeze > requirements.txt` | Librerías mínimas y versiones fijadas para que sea reproducible | OK |
| 6 | Solicitar la API key de AEMET | AEMET exige usuario identificado y controla el ritmo de peticiones | OK |
| 7 | Guardar la clave en `.env` y crear `.gitignore` | La clave no se escribe en el código ni se sube a Git | **Incidencia:** el `.env` creado con el Bloc de notas quedó vacío. Se reescribió desde PowerShell con `-Encoding ascii` (en UTF-8, PowerShell 5 añade un BOM y dotenv no encuentra la variable) |
| 8 | Prueba mínima: Jaén (5270B), enero de 2024 | Validar la clave y la conexión antes de descargas grandes | HTTP 200, 31 días recibidos |
| 9 | Crear `src/` y `datos/` y colocar el conector | Estructura raw/silver/gold del proyecto | OK |
| 10 | Inventario de estaciones de Jaén, Córdoba y Sevilla | Verificar los códigos del documento original | 45 estaciones. **El código de Úbeda (5275X) no existe** |
| 11 | Ampliar a toda España (Granada, Málaga, Ciudad Real, Toledo, Badajoz, Lleida, Tarragona) | El precio en origen es nacional, así que el clima debe representar la producción española y no solo 3 provincias | 137 estaciones adicionales |
| 12 | Selección de la red definitiva: 18 estaciones en 12 provincias | Ver sección 4 | Conector actualizado |
| 13 | Descarga piloto de 2024 + control de completitud | Detectar estaciones con huecos antes de la descarga histórica | 18/18 estaciones con datos. 17 con ≥ 92 % de temperatura y lluvia. Loja: 80 % en temperatura; se mantiene porque sus huecos los cubre Granada aeropuerto en la media provincial. Hubo 4 cortes de conexión (error 10054) que resolvió el reintento automático |
| 14 | Descarga histórica 2006–hoy, reanudable estación a estación | Periodo fijado por el equipo (desde 2006). Cubre la serie de precios prevista (2010–2025) con margen para los retardos climáticos y añade campañas extremas anteriores | 126.459 filas diarias (01/01/2006 → 21/09/2026), el 93 % del máximo teórico (18 estaciones × 7.569 días). 1.081 semanas en el índice nacional |
| 15 | Auditoría de completitud por estación y año (`datos/auditoria_completitud.csv`) | Localizar estaciones que empiezan más tarde de 2006 o tienen años con huecos largos antes de modelar | 10 estaciones con ≥ 97 % todos los años (una principal por provincia, salvo Málaga y Lleida). Entradas tardías: Almendralejo (2008), Priego (2008), Osuna (2008), El Soleràs (2009, **Lleida sin dato 2006–2009**), Baeza (2014). Huecos largos: Loja (2008-09, 2020-21), Antequera (2008, **Málaga sin dato ese año**), Andújar (2007-09, 2018). **Riesgo detectado:** con la media simple, cada entrada o salida de una estación provoca un salto de nivel artificial en su provincia (p. ej. Baeza, a 771 m, habría enfriado Jaén en 2014) |
| 16 | Agregación por climatología + anomalía, reconsolidación y validación (`paso16_validacion.py`) | Eliminar los saltos artificiales sin descartar estaciones ni rellenar datos inventados | **Validado.** Sin saltos en Jaén en 2014 (entrada de Baeza) ni en Sevilla o Córdoba en 2008. Coincide con la climatología real: 2022 es el año más cálido de la serie, hay tendencia de calentamiento, 2010 es el año más lluvioso y 2017 y 2023 están entre los más secos. 0 semanas con nulos en el índice nacional. Las medias anuales atípicas de Málaga (2017) y Lleida (2009) se deben a años incompletos, sin invierno, y no afectan a los datos semanales. 2026 es un año parcial |
| 17 | Descarga de los informes de cierre de campaña del MAPA (Excel, SIMO/AICA) 2020/21–2024/25 e instalación de `openpyxl` | AICA no publica una descarga propia por provincia; los informes de cierre del MAPA la incluyen (hoja «07_ALMAZARAS.ACEITE PRODUCIDO», columna TOTAL, en toneladas). El archivo «septiembre AAAA» corresponde a la campaña (AAAA-1)/AAAA | Lector validado con el cierre 2023/24: el total leído coincide con el nacional (855.576,7 t). Ese año, en sequía, Jaén fue solo el 24,2 % |
| 18 | Cálculo de los pesos y reconsolidación del índice con ellos (`paso18_pesos.py`) | Ponderar el clima de cada provincia por su importancia productiva | Pesos finales: Jaén 36,1 %, Córdoba 22,0 %, Sevilla 10,8 %, Granada 9,1 %, Badajoz 5,8 %, Ciudad Real 5,6 %, Málaga 4,1 %, Toledo 3,9 %, Tarragona 1,7 %, Lleida 0,9 %. La red cubre entre el 85,7 % y el 94,3 % de la producción nacional según la campaña. Índice reconsolidado: 1.081 semanas, 0 nulos |
| 19 | Nueva fuente de precio: API pública de la Comisión Europea (Agri-food data portal) | La serie del MAPA recopilada a mano tenía muy pocas semanas (una por año hasta 2025 y huecos) y el histórico de POOLred es de pago. La CE publica gratis el precio medio nacional semanal de España, comunicado por el MAPA, desde al menos 2006. **Incidencia:** desde 2010 la API devuelve más de 1.700 registros al año (varios mercados) y el servidor responde con error 500 en algunos años (2016). Se añadió un troceo automático: si una petición falla, el periodo se parte en mitades, hasta tramos de 7 días | 1.059 semanas con precio (08/01/2006 → 20/09/2026); faltan 22 (≈ 2 %, casi siempre 1 semana suelta por año). **Validación:** 51 de las 52 semanas del CSV del MAPA coinciden, con una diferencia máxima de 0,03 €/kg (probable revisión posterior). Las medias por campaña encajan con la historia del mercado: mínimos de ≈ 1,9 €/kg en 2011/12 y máximo de 8,0 €/kg de media en 2023/24. La API trae además precios por provincia (Jaén, Córdoba, Sevilla, Granada, Málaga, Badajoz, Toledo, Tarragona) y otros productos (refinado, orujo) |
| 20 | Tabla maestra semanal v1 (gold): precio + clima nacional (`paso20_gold.py`) | Unir la variable objetivo y el clima en una sola tabla semanal lista para modelar | 1.081 semanas × 16 columnas (08/01/2006 → 20/09/2026), **0 nulos**. Las 22 semanas sin precio eran huecos de 1-2 semanas y se interpolaron (marcadas en `precio_interpolado`). Correlación del precio con el clima de la misma semana ≈ 0, como se esperaba: el clima actúa con meses de retraso a través de la cosecha. El 0,17 de `horas_sol` probablemente es una tendencia compartida (las dos series suben con los años) y no una relación causal |
| 21 | Revisión de los huecos de Y1 y precios de Italia y Grecia (`precio_connector.py`) | **Causa de los 22 huecos encontrada:** la API solo devuelve semanas con `beginDate` ≥ inicio y `endDate` ≤ fin de la consulta, así que la semana que cruza el 1 de enero (o el corte del troceo) se perdía. Se descargan ventanas del 22/12 al 10/01 de cada año y las mitades del troceo se solapan 7 días. Italia y Grecia (código **EL**, no GR) dan el precio de los competidores: media nacional y los mercados de referencia del COI, Bari y Chania | Y1: **1.081 semanas** (08/01/2006 → 11/10/2026); quedan **3 huecos** (02/10/2011, 05/12/2021, 23/01/2022), que tampoco existen en la API. Las 1.059 semanas anteriores no cambian (diferencia 0,00). Validación con el MAPA: 52 de 52 semanas, diferencia máxima 0,03 €/kg. Italia: 101 semanas sin dato (sobre todo agosto y Navidad, sin cotización); Grecia: 58 |
| 22 | Balance mensual SIMO (`simo_connector.py`) | Las existencias son la explicativa de oferta más directa. Los informes de cierre que ya teníamos (paso 17) traen en la hoja «01_BALANCE EXISTENCIAS FÍSICAS» el balance mensual completo; las campañas 2016/17-2019/20 salen de los PDF de septiembre de «Datos de producción, movimiento y existencias (AICA)», y 2025/26 del informe mensual de agosto y del avance de septiembre de 2026 | **120 meses sin huecos** (10/2016 → 09/2026). Cuadre existencias iniciales + producción + importaciones − mercado − exportaciones = existencias finales: descuadre máximo 0,02 miles de t; enlace entre meses ≤ 0,8 miles de t. Las existencias a 30/09/2026 (356,9 miles de t) coinciden con las de la CE (356,91) |
| 23 | Producción y existencias por país (API CE), balance mundial (COI) e IPC (INE) | Oferta de los competidores y del mundo, y el deflactor. La API de la CE solo da existencias anuales; el COI publica el último dato revisado. El IPC se toma de la API del INE (tablas 76125 y 76128, ECOICOP v2) | CE: producción mensual desde 2009/10 (IT) y 2010/11 (ES), existencias a 30/09 desde 2012/13 (IT) y 2013/14 (ES); coinciden con SIMO (2018/19: 755,3 en ambas). COI: 36 campañas (1990/91 → previsión 2025/26). IPC: 297 meses (01/2002 → 09/2026) |
| 24 | Tabla maestra semanal v2 (`paso21_fuentes_v2.py`, `construir_gold_v2`) | Unir todas las fuentes sin fuga de información: cada dato no semanal entra el domingo siguiente a su fecha de publicación (`merge_asof` hacia atrás) y se guarda en una columna `ref_*` el periodo al que se refiere, para poder auditarlo | **1.084 semanas × 47 columnas** (08/01/2006 → 11/10/2026). Calendario continuo, 0 duplicados, 0 nulos en Y1 (3 interpoladas). Control de fuga: 0 filas con un periodo de referencia posterior a la semana. El clima llega hasta el 20/09/2026: las 3 últimas semanas quedan sin clima hasta ejecutar `python paso21_fuentes_v2.py --clima` |
| 25 | Cambio de nombre de la carpeta: `API_AEMET` → `tfm-aove` | El proyecto ya no es solo la ingesta de AEMET, sino todo el pipeline de datos del TFM | Los conectores de `src/` usan rutas relativas a la carpeta del proyecto (`datos/...`), así que el código no cambia; los scripts se ejecutan desde la raíz de `tfm-aove`. El entorno virtual sí guarda la ruta antigua: hay que regenerarlo (sección 1, paso 2) |
| 26 | Revisión de los mercados internacionales de la API de la CE (`paso26_revision_mercados_ce.py`) | Confirmar de dónde salen los precios de Italia y Grecia y por qué se usan Bari y Chania | Los cuatro precios internacionales salen de la API de la Comisión Europea (`MERCADOS_UE` en `src/precio_connector.py`), no del COI. Bari (ITF42) y Chania son los mercados de referencia que sigue el COI junto con Jaén. Portugal se revisó y no se integra. **La tabla maestra v2 no cambia** |

---

## 4. Decisiones metodológicas

### 4.1 Red de estaciones

**Criterios de selección:**
1. Una estación principal por provincia (aeropuerto o capital). Son las mejor mantenidas y las que menos huecos tienen.
2. Estaciones adicionales en comarcas olivareras de las provincias de mayor producción.
3. Se excluyen estaciones de sierra o alta montaña (más de 900 m) y de costa, porque su clima no representa al olivar productivo.
4. Más estaciones en las provincias que más producen: Jaén, Córdoba y Sevilla tienen 3; Granada y Badajoz, 2; el resto, 1.

| Provincia | Código | Estación | Comarca / motivo |
|---|---|---|---|
| Jaén | 5270B | Jaén | Principal |
| Jaén | 5164B | Baeza | La Loma (sustituye a Úbeda, que no existe en el inventario) |
| Jaén | 5298X | Andújar | Campiña, valle del Guadalquivir |
| Córdoba | 5402 | Córdoba aeropuerto | Principal |
| Córdoba | 5412X | Priego de Córdoba | Subbética |
| Córdoba | 5427X | Doña Mencía | Subbética / Campiña sur |
| Sevilla | 5783 | Sevilla aeropuerto | Principal |
| Sevilla | 5998X | Osuna | Campiña / Sierra Sur |
| Sevilla | 5612X | Lora de Estepa | Comarca de Estepa |
| Granada | 5530E | Granada aeropuerto | Principal (Vega / Poniente) |
| Granada | 5582A | Loja | Poniente granadino |
| Málaga | 6106X | Antequera | Norte de Málaga, donde está el olivar malagueño |
| Ciudad Real | 4121 | Ciudad Real | Campo de Calatrava |
| Toledo | 3260B | Toledo | Montes de Toledo |
| Badajoz | 4452 | Badajoz aeropuerto | Principal |
| Badajoz | 4436Y | Almendralejo | Tierra de Barros |
| Lleida | 9775X | El Soleràs | Les Garrigues |
| Tarragona | 9981A | Tortosa (Roquetes) | Terres de l'Ebre |

Confirmada con el piloto de 2024 (paso 13): todas las estaciones devuelven datos.

### 4.2 Variables climáticas

| Variable AEMET | Nombre en el dataset | Agregación semanal |
|---|---|---|
| `tmed` | `temp_media` | media |
| `tmax` | `temp_max` | máximo |
| `tmin` | `temp_min` | mínimo |
| `prec` | `precipitacion` | suma (mm) |
| `sol` | `horas_sol` | suma (horas) |
| `hrMedia` | `humedad_media` | media (%) |
| derivada | `dias_helada` | nº de días con `tmin` < 0 °C |
| derivada | `dias_calor` | nº de días con `tmax` > 35 °C |

- `horas_sol` y `humedad_media` no estaban en el documento original. Se añadieron al comprobar que AEMET las devuelve (paso 8) y porque influyen en la floración y en el cuajado del fruto.
- `dias_helada` y `dias_calor` recogen los fenómenos extremos, que afectan más a la cosecha que la temperatura media.

### 4.3 Limpieza

- AEMET devuelve los números como texto con coma decimal. Se convierten a número y cualquier valor no numérico pasa a nulo.
- `Ip` (precipitación inapreciable, menos de 0,1 mm) se convierte en **0,0 mm**.
- Los valores `Acum` y `Varias` pasan a nulo.
- La respuesta de AEMET se lee con codificación `latin-1` para que las tildes salgan bien.

### 4.4 Agregación semanal y nacional (climatología + anomalía)

Se hace en tres niveles:
1. **Estación → semana.** Una semana de una estación se descarta si tiene menos de 5 días válidos.
2. **Estaciones → provincia.**
3. **Provincias → índice nacional**, ponderado por la cuota de producción de cada provincia.

**Problema de la media simple.** Las estaciones no cubren todas el mismo periodo (paso 15).
Si se hace la media de "las que haya" cada semana, cuando una estación entra o sale de la serie
el valor de su provincia salta de golpe aunque el clima no haya cambiado. Por ejemplo, Baeza (771 m,
más fría) entra en 2014 y habría bajado la temperatura de Jaén de forma artificial. El modelo
interpretaría ese salto como una señal climática que no existe.

**Solución: climatología + anomalía** (el método habitual para combinar series de estaciones incompletas):
- *Climatología* de cada estación: su valor medio en cada semana del año (semanas ISO 1–52) en todo su periodo.
- *Anomalía*: cuánto se aparta una semana concreta de esa climatología.
- *Valor de la provincia* = climatología media de **todas** sus estaciones (fija en el tiempo) + media de las anomalías de las estaciones **con dato** esa semana.

El nivel de la provincia no depende de qué estaciones haya disponibles, y cada estación aporta
su información sobre si esa semana fue más cálida, seca o lluviosa de lo normal. El mismo método
se aplica al pasar de provincias al índice nacional: Lleida (sin dato hasta 2009) y Málaga (sin
dato en 2008) no desplazan el índice cuando faltan. No se inventan ni se rellenan datos diarios.

Límites físicos tras recomponer: lluvia, horas de sol y días de helada o calor ≥ 0; días ≤ 7; humedad entre 0 y 100.
Validado con datos simulados: una estación 3 °C más fría que entra a mitad de la serie no altera el nivel medio de su provincia.

### 4.6 Pesos de producción por provincia

- **Fuente:** informes de cierre de campaña del MAPA (sistema SIMO, gestionado por AICA), hoja «ACEITE PRODUCIDO», producción total de aceite por provincia (t).
- **Campañas:** 2020/21 a 2024/25, las disponibles en Excel.
- **Cálculo:** (1) cuota de cada provincia sobre el total nacional en cada campaña; (2) media de las cuotas de las 5 campañas; (3) se restringe a las 10 provincias de la red y se renormaliza para que sumen 1.
- **Por qué la media de varias campañas:** la cuota de cada provincia varía mucho por la vecería y las sequías. Jaén, por ejemplo, osciló entre el 24,2 % (2023/24, sequía) y el 39,6 % (2024/25), con una media del 32,5 %. La media refleja la importancia estructural de cada provincia.
- **Cobertura:** la red cubre entre el 85,7 % y el 94,3 % de la producción nacional según la campaña. Las provincias sin estación (Huelva, Cádiz, Almería, Cáceres, Albacete, Aragón, Comunidad Valenciana, etc.) se reparten proporcionalmente entre las demás al renormalizar.
- **Uso:** `clima_semanal()` carga automáticamente `datos/silver/pesos_provincias.csv` si existe (`pesos="auto"`). Si no existe, todas las provincias pesan igual.
- **Limitación:** se aplican los mismos pesos a toda la serie (2006–hoy), aunque Castilla-La Mancha y Extremadura han ganado cuota con el olivar intensivo. Se comprobará con un análisis de sensibilidad (ver Pendiente).

### 4.7 Fuente del precio (variable objetivo)

| Opción | Problema |
|---|---|
| MAPA (recopilación manual) | Solo una semana por año hasta 2025, y semanas sueltas después |
| POOLred | El histórico es de pago |
| **API de la Comisión Europea (elegida)** | Gratuita, semanal, desde al menos 2006, con virgen extra, virgen y lampante |

- **Qué es:** el precio medio nacional de España que el MAPA comunica cada semana a la Comisión Europea (DG AGRI) y que esta publica en su Agri-food data portal. Viene en €/100 kg y se convierte a €/kg.
- **Semana:** de lunes (`beginDate`) a domingo (`endDate`). Se indexa por el domingo (`semana_fin`), igual que el clima (`freq="W-SUN"`), así que **no hace falta ningún ajuste de alineación**.
- **Mercados:** si en una semana hay varios mercados (Jaén, Córdoba…), se usa el «Average national price»; si no existe, la media de los mercados.
- **Validación:** se compara con las semanas de la serie del MAPA recopilada a mano (paso 19).

### 4.8 Tabla maestra semanal (gold)

- **Archivos:** `datos/gold/dataset_modelo_semanal.csv` (para Python: separador coma y punto decimal) y `dataset_modelo_semanal.xlsx` (para consultarla en Excel). Una fila por semana (cierre en domingo), desde la primera hasta la última semana con precio. Valores redondeados a 4 decimales.
- **Aviso:** no abras el `.csv` con doble clic en un Excel en español. Excel toma el punto como separador de miles y muestra cifras absurdas (4.1708 → 41.708). Los datos no están mal; para mirarlos en Excel usa el `.xlsx`.
- **Contenido:** precios (€/kg) de virgen extra, virgen y lampante, spread virgen extra–lampante, campaña, y las 8 variables del clima nacional ponderado.
- **Huecos de precio:** los huecos de 1-2 semanas seguidas se rellenan por interpolación lineal y quedan marcados en `precio_interpolado`, para poder excluirlos en la evaluación. Los huecos más largos se dejan vacíos. No se rellena nunca con datos posteriores a la semana que falta, salvo en esa interpolación entre dos valores conocidos de la propia serie objetivo.
- **Qué no incluye:** los retardos y las variables derivadas del modelo (medias móviles, lluvia acumulada de la campaña, etc.) se crean en la fase de modelado, respetando la separación entre entrenamiento y test.

### 4.9 Cómo leer la tabla maestra: de dónde sale cada valor de clima

Las variables de clima de la tabla **no son de una estación concreta**. Cada fila combina las 18 estaciones de la red en un único valor nacional: el clima "típico" del olivar español esa semana, ponderado por lo que produce cada provincia. Se calcula en tres niveles:

**Nivel 1 – Cada estación, por semanas.** Los datos diarios de AEMET se resumen de lunes a domingo:
- `temp_media`: media de los 7 días.
- `temp_max`: la máxima más alta de la semana. `temp_min`: la mínima más baja.
- `precipitacion` y `horas_sol`: la suma de la semana.
- `dias_helada` y `dias_calor`: cuántos días bajó de 0 °C o pasó de 35 °C.

**Nivel 2 – Estaciones → provincia.** Media de las estaciones de cada provincia (por ejemplo, Jaén = media de Jaén capital, Baeza y Andújar). Resultado: 10 valores, uno por provincia.

**Nivel 3 – Provincias → España.** Media de las 10 provincias ponderada por su producción de aceite (pesos AICA, sección 4.6): Jaén 36,1 %, Córdoba 22,0 %, Sevilla 10,8 %… Lleida 0,9 %.

**Ejemplo ilustrativo (valores inventados).** Si una semana Jaén tuvo 10 °C de media, Córdoba 12 °C y el resto de provincias 11 °C:

> 10 × 0,361 + 12 × 0,220 + 11 × (resto de pesos) ≈ 10,7 °C

Jaén "arrastra" el resultado hacia su valor porque es la que más produce, que es justo lo buscado: el índice refleja el clima que afecta a la mayor parte de la cosecha.

**Cuando falta alguna estación** (Baeza antes de 2014, por ejemplo), se aplica el ajuste de climatología + anomalía (sección 4.4): la provincia se calcula con las estaciones que sí tienen dato, corregidas para que la ausencia de una no desplace el nivel. Si todas tienen dato, el resultado es exactamente la media ponderada.

**Las 16 columnas de la tabla:**

| Columna | Qué es |
|---|---|
| `semana_fin` / `semana_ini` | Domingo y lunes de la semana. Cada fila es una semana. |
| `precio_aove` | Precio medio nacional en origen del virgen extra (€/kg). **Variable objetivo.** |
| `precio_virgen`, `precio_lampante` | Precio de las otras dos calidades (€/kg). |
| `spread_aove_lampante` | Diferencia de precio entre virgen extra y lampante (€/kg). |
| `campana` | Campaña oleícola (octubre a septiembre). |
| `precio_interpolado` | `True` si el precio de esa semana faltaba y se rellenó (22 semanas). |
| `temp_media` | Temperatura media de la semana en el olivar español (°C). |
| `temp_max` | La máxima más alta de la semana, promediada entre zonas (°C). |
| `temp_min` | La mínima más baja de la semana, promediada entre zonas (°C). |
| `precipitacion` | Lluvia de la semana (mm), media ponderada entre zonas. |
| `horas_sol` | Horas de sol de la semana. |
| `humedad_media` | Humedad relativa media (%). |
| `dias_helada` | Días de la semana con mínima bajo 0 °C (de 0 a 7). |
| `dias_calor` | Días de la semana con máxima por encima de 35 °C (de 0 a 7). |

**Por qué `dias_calor` o `dias_helada` pueden tener decimales** (por ejemplo, 2,61): son medias entre zonas. Si una semana Sevilla tuvo 5 días de más de 35 °C y Jaén 1, el valor nacional ponderado queda entre ambos. Se lee como "días de calor extremo que sufrió, de media, el olivar español esa semana".

**Comprobarlo con los datos reales.** El desglose por provincia está en `datos/silver/clima_semanal_provincias.csv`. El script `ver_semana.py` coge una semana, muestra el valor y el peso de cada provincia, y comprueba que la media ponderada coincide con el valor de la tabla maestra (para cambiar la semana, edita la variable `SEMANA`, que debe ser un domingo):

```python
import pandas as pd
SEMANA = "2023-07-16"   # cambia la fecha (debe ser un domingo)

prov = pd.read_csv("datos/silver/clima_semanal_provincias.csv", parse_dates=["semana_fin"])
pesos = pd.read_csv("datos/silver/pesos_provincias.csv", encoding="utf-8-sig")[["provincia", "peso"]]
gold = pd.read_csv("datos/gold/dataset_modelo_semanal.csv", parse_dates=["semana_fin"])

s = prov[prov["semana_fin"] == SEMANA].merge(pesos, on="provincia")
print(s[["provincia", "n_estaciones", "peso", "temp_media", "precipitacion", "dias_calor"]]
      .sort_values("peso", ascending=False).round(3).to_string(index=False))
calc = (s["temp_media"] * s["peso"]).sum() / s["peso"].sum()
tabla = gold.loc[gold["semana_fin"] == SEMANA, "temp_media"].iloc[0]
print(f"\nMedia ponderada calculada a mano: {calc:.2f} C  |  Valor en la tabla maestra: {tabla:.2f} C")
```

### 4.5 Correcciones respecto al documento original

| Problema del documento original | Solución aplicada |
|---|---|
| Pedía varios años en una sola llamada, que AEMET rechaza | La descarga se parte en tramos de 180 días, con reintentos ante errores 429 y 5xx |
| La lluvia se sumaba entre todas las estaciones | Agregación en niveles (4.4) |
| Media simple de las estaciones disponibles, con saltos cuando una entra o sale | Climatología + anomalía (4.4) |
| La actualización añadía datos diarios a un CSV semanal | Se actualiza el diario de silver y el semanal se recalcula a partir de él |
| Código de Úbeda 5275X | No existe en el inventario; se sustituye por Baeza (5164B) |
| Solo 3 provincias andaluzas | Red nacional de 12 provincias, ponderada por producción |

### 4.10 Tabla maestra semanal v2 (gold)

**Cómo se regenera** (desde Bronze, sin internet):

```powershell
pip install -r requirements.txt          # añade xlrd para el .xls del COI
python paso21_fuentes_v2.py              # Silver de todas las fuentes + gold v2 + controles
python paso21_fuentes_v2.py --clima      # además, trae de AEMET los últimos 45 días
python paso21_fuentes_v2.py --descargar  # además, refresca las APIs de la CE y el INE
python paso26_revision_mercados_ce.py --rapido   # diagnóstico de los mercados de la CE (no toca la tabla maestra)
```

Los informes del MAPA (avance e informe mensual) y los Excel del COI no tienen API: se
descargan a mano a `datos/raw/simo/` y `datos/raw/coi/` y el conector usa el más reciente.

**Regla de unión.** Las fuentes semanales (Y1, clima, precios de Italia y Grecia) se unen por
la misma semana. Las demás se unen por **fecha de publicación**: el dato entra el domingo
siguiente a esa fecha y se mantiene hasta el siguiente (`merge_asof` hacia atrás). Antes del
inicio de cada fuente queda NaN; nunca se rellena hacia atrás.

| Fuente (Silver) | Columnas en gold | Periodo de referencia | Fecha de publicación usada | Desde (gold) |
|---|---|---|---|---|
| `precio_semanal_ue.csv` | `precio_aove_it`, `precio_aove_bari`, `precio_aove_el`, `precio_aove_chania` (€/kg) | Semana | Misma semana que Y1 | 2006 (Bari y Chania, 2010) |
| `balance_simo_mensual.csv` | `existencias_kt`, `produccion_mes_kt`, `importaciones_mes_kt`, `mercado_interior_mes_kt`, `exportaciones_mes_kt` | Mes (`ref_simo`) | Fin de mes + 15 días (el avance sale hacia el día 11) | 20/11/2016 |
| `produccion_ue_mensual.csv` | `prod_ce_{es,it,el,pt}_kt` | Mes (`ref_ce_prod`) | Fin de mes + 45 días | 12/2009 |
| `existencias_ue_anual.csv` | `existencias_fin_campana_{es,it,el}_kt` | Campaña (`ref_ce_exist`) | 1 de diciembre tras el 30/09 | 12/2013 |
| `coi_balance_campana.csv` | `prod_mundial_kt`, `consumo_mundial_kt`, `export_mundial_kt`, `prod_coi_{it,el,tn,tr}_kt` | Campaña (`ref_coi`) | 1 de junio del segundo año de la campaña | 2006 |
| `ipc_mensual.csv` | `ipc_general`, `ipc_aceites_vegetales` | Mes (`ref_ipc`) | Fin de mes + 15 días | 2006 |

Unidades: precios en €/kg; cantidades en miles de toneladas (`_kt`). `clima_disponible`
marca las semanas con clima. Los precios se guardan en nominal: el deflactado con
`ipc_general`, los logaritmos, los retardos y los acumulados de campaña se calculan en el
modelado.

**Limitaciones declaradas**
- SIMO, CE y COI solo ofrecen el último dato revisado: no se reconstruyen las versiones que se
  conocían en cada momento. Los retardos de publicación son fijos y conservadores.
- Existencias mensuales solo desde la campaña 2016/17 (antes, solo las anuales de la CE desde
  2013/14). Para el modelo con toda la serie se usan las fuentes largas (escalón XGBoost A) y
  las existencias entran en el escalón B.
- Italia y Grecia no cotizan algunas semanas (agosto y Navidad): quedan NaN.
- Fuentes revisadas y no integradas: Eurostat (producción 2014-2025) y MAPA por clases
  (2013-2023) quedan cubiertas por la CE, SIMO y el COI con más frecuencia; FAOSTAT es anual y
  llega con unos 2 años de retraso. Aforos: el aforo nacional del MAPA solo existe desde
  2021/22 (RD 84/2021), demasiado corto para entrenar; el de Andalucía solo se publica en
  gráfico. NDVI pendiente de decisión en tutoría.

---

## 5. Pendiente

- [x] Revisar la completitud del piloto de 2024.
- [x] Periodo histórico: 01/01/2006 hasta hoy (decisión del equipo).
- [x] Descarga histórica completa.
- [x] Revisar la completitud de la serie histórica por estación y año (paso 15).
- [x] Reconsolidar el semanal con climatología + anomalía y validarlo (paso 16).
- [x] Calcular los pesos de producción por provincia con las campañas 2020/21–2024/25 y reconsolidar el índice (paso 18).
- [ ] Análisis de sensibilidad de los pesos: comparar el modelo con pesos AICA, pesos iguales y solo Andalucía. Si los resultados son parecidos, la elección de los pesos no condiciona las conclusiones.
- [ ] (Opcional) Ampliar los pesos a años anteriores con el Anuario de Estadística del MAPA, para recoger el aumento de cuota de Castilla-La Mancha y Extremadura.
- [x] Alinear la semana con la serie de precios: la API de la CE usa semanas de lunes a domingo, igual que el clima.
- [x] Descargar el precio histórico de la CE, validarlo con la serie del MAPA y revisar los huecos (paso 19).
- [x] Construir la tabla maestra semanal v1 (paso 20).
- [ ] (Opcional) Usar los precios provinciales de la CE (Jaén, Córdoba…) como variables adicionales o como contraste.
- [ ] Automatizar la actualización periódica (`actualizar_clima()`). Ya se puede lanzar con `python paso21_fuentes_v2.py --clima`.
- [x] Recuperar las semanas de Y1 perdidas en los cortes de descarga (paso 21): de 22 huecos a 3.
- [x] Integrar existencias (SIMO), producción por país (CE), balance mundial (COI), IPC (INE) y precios de Italia y Grecia en la tabla maestra v2 (pasos 22-24).
- [x] Revisar el origen de los precios internacionales (paso 26): los cuatro (`precio_aove_it`, `precio_aove_bari`, `precio_aove_el`, `precio_aove_chania`) salen de la API de la Comisión Europea (`MERCADOS_UE` en `src/precio_connector.py`), no del COI. Bari (ITF42) y Chania son los mercados de referencia que sigue el COI junto con Jaén. Portugal se revisó y no se integra. La tabla maestra v2 no cambia.
- [ ] Ejecutar `--clima` para completar las semanas desde el 27/09/2026.
- [ ] Gold mensual (Y1 mensual + Y2 + girasol del panel de consumo), si la tutoría mantiene Y2.
- [ ] NDVI (MODIS MOD13Q1 o Sentinel-2), según la decisión de la tutoría.
