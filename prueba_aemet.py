import os, requests
from dotenv import load_dotenv

load_dotenv()
headers = {"api_key": os.getenv("AEMET_API_KEY")}
url = ("https://opendata.aemet.es/opendata/api/valores/climatologicos/diarios/datos/"
       "fechaini/2024-01-01T00:00:00UTC/fechafin/2024-01-31T23:59:59UTC/estacion/5270B")

r1 = requests.get(url, headers=headers, timeout=30)
print("Paso 1 - codigo HTTP:", r1.status_code)
meta = r1.json()
print("Paso 1 - respuesta:", meta.get("estado"), meta.get("descripcion"))

if meta.get("datos"):
    r2 = requests.get(meta["datos"], timeout=60)
    r2.encoding = "latin-1"
    datos = r2.json()
    print("Paso 2 - dias recibidos:", len(datos))
    print("Primer dia:", datos[0])
