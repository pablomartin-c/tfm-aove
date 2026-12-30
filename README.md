# Oleoradar · Datos para prever el precio del aceite de oliva

Pipeline de datos y análisis exploratorio para anticipar, a 4 y 8 semanas, el precio en origen del aceite de oliva virgen extra (AOVE) en España.

Trabajo Fin de Máster en equipo · Máster en Big Data, Business Analytics & IA (ESIC), 2026. Mi parte: ingesta, limpieza, integración de fuentes, análisis exploratorio y modelos de previsión (Prophet y XGBoost).

Este repositorio contiene los datos y el análisis exploratorio. El código de los modelos aún no está incluido.

![Precio del AOVE en origen](docs/img/precio_aove.png)

## Qué contiene

- **Tabla semanal:** 1.084 semanas (enero de 2006 a octubre de 2026) y 47 columnas, sin semanas repetidas.
- **Tabla mensual:** 250 meses y 34 columnas, con el precio en origen y el precio de consumo.
- **Dos análisis exploratorios** ejecutados, con sus gráficos.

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

Los notebooks funcionan con las tablas incluidas. Para regenerar los datos desde el origen hace falta una clave gratuita de AEMET en `.env` (ver `.env.example`) y seguir la [bitácora de datos](docs/bitacora_datos.md).

## Autor

Pablo Martín Candenas · [Portfolio](https://pablomartin-c.github.io/portfolio/) · [LinkedIn](https://www.linkedin.com/in/pablo-mart%C3%ADn-candenas-17ba18229/)
