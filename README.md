# Oleoradar · Previsión del precio del aceite de oliva

Pipeline de datos, análisis exploratorio y modelos para anticipar el precio del aceite de oliva virgen extra (AOVE) en España: en origen, a 4 y 8 semanas, y en tienda, en el mes en curso y a 3 meses.

Trabajo Fin de Máster en equipo · Máster en Big Data, Business Analytics & IA (ESIC), 2026. Mi parte: ingesta, limpieza, integración de fuentes, análisis exploratorio y modelos de previsión.

**Resultado principal:** a 4 semanas, el modelo reduce un 11,9 % el error frente a suponer que el precio no cambia (MAE de 0,143 frente a 0,162 €/kg, 14 campañas).

![Precio del AOVE en origen](docs/img/precio_aove.png)

## Qué contiene

- **Tabla semanal:** 1.084 semanas (enero de 2006 a octubre de 2026) y 47 columnas, sin semanas repetidas.
- **Tabla mensual:** 250 meses y 34 columnas, con el precio en origen y el precio de consumo.
- **Dos análisis exploratorios** ejecutados, con sus gráficos.
- **Dos notebooks de modelado** ejecutados: [precio en origen](notebooks/modelo_precio_origen.ipynb) y [precio en tienda](notebooks/modelo_precio_consumo.ipynb).

## Modelos y resultados

Comparé referencias simples, ARIMA, Ridge, Elastic Net, Random Forest y XGBoost. Cada campaña se predice entrenando solo con lo que se conocía antes de que empezara.

**Precio en origen (semanal).** Modelo elegido: media de Ridge y Random Forest con 18 variables (precio propio, lampante y variación de Italia y Grecia).

| Horizonte | Periodo | MAE del modelo | MAE de «no cambia» | Menos error | Acierto de dirección |
|---|---|---|---|---|---|
| 4 semanas | 14 campañas | 0,143 €/kg | 0,162 €/kg | 11,9 % | 69 % |
| 4 semanas | 2012/13-2020/21, no usado para elegir modelo | 0,090 €/kg | 0,100 €/kg | 10,8 % | 69 % |
| 8 semanas | 14 campañas | 0,257 €/kg | 0,278 €/kg | 7,3 % | 64 % |

El rango de previsión del 80 % se ensancha cuando el mercado está nervioso. A 4 semanas contiene el precio real el 79 % de las veces.

**Precio en tienda (mensual).** Modelo elegido: Ridge con 8 variables. En el test 2021/22-2025/26 reduce el RMSE frente a «no cambia» un 46,6 % a 3 meses y un 43,6 % en el mes en curso.

![Previsión del precio en tienda](docs/img/prevision_consumo.png)

**Lo que conviene saber**

- El modelo sigue los giros bruscos con retraso: reacciona, pero no los anticipa.
- A 8 semanas la mejora es modesta y la previsión es orientativa.
- XGBoost no superó a los modelos más sencillos, así que no se eligió.
- En tienda, la ventaja sobre una regla simple (la tienda sigue al origen) no es estadísticamente significativa.

## Arquitectura

| Capa | Contenido |
|---|---|
| Bronze (`datos/raw`) | Respuestas de las API e informes, sin modificar |
| Silver (`datos/silver`) | Datos limpios por fuente |
| Gold (`datos/gold`) | Tablas maestras listas para modelar |

Bronze y Silver no se publican por su tamaño.

## Fuentes integradas

| Fuente | Datos |
|---|---|
| Comisión Europea | Precios semanales de España, Italia y Grecia; producción por país |
| AEMET | Clima diario de 18 estaciones en zonas olivareras |
| MAPA / AICA | Existencias, producción y comercio mensual; pesos por provincia |
| MAPA, panel de consumo | Precio de consumo del AOVE y del girasol |
| COI | Balance mundial por campaña |
| INE | IPC general y de aceites vegetales |

## Decisiones técnicas

- **Sin datos del futuro.** Cada dato entra en la tabla cuando se habría publicado, no en el periodo al que se refiere.
- **Clima sin saltos artificiales.** Las estaciones empiezan en años distintos, así que se combinan con climatología y anomalía, no con una media simple.
- **Clima ponderado por producción.** Cada provincia pesa según el aceite que produce.
- **Descarga robusta.** Reintentos, troceo de peticiones y reanudación por estación.

## Qué muestra el análisis

- El precio sigue tendencias largas y no tiene una estacionalidad anual estable.
- La señal más consistente del cambio futuro es la inercia de las últimas 4 semanas.
- Suponer que el precio no cambia tiene un error típico del 5,3 % a 4 semanas y del 8,9 % a 8 semanas. Es el mínimo que un modelo debe superar.

**Limitación conocida:** parte de los datos del COI son estimaciones de la campaña en curso y deben retrasarse una campaña antes de modelar.

## Cómo ejecutarlo

```bash
python -m venv .venv            # activar el entorno después
pip install -r requirements.txt -r requirements-notebooks.txt
jupyter notebook notebooks/
```

Los notebooks funcionan con las tablas incluidas. El de precio en origen es el más lento, porque entrena 14 campañas. Para regenerar los datos desde el origen hace falta una clave gratuita de AEMET en `.env` (ver `.env.example`) y seguir la [bitácora de datos](docs/bitacora_datos.md).

## Autor

Pablo Martín Candenas · [Portfolio](https://pablomartin-c.github.io/portfolio/) · [LinkedIn](https://www.linkedin.com/in/pablo-mart%C3%ADn-candenas-17ba18229/)
