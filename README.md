# PARQIVO · datos en directo

Grabadora automática de datos públicos del Ayuntamiento de Madrid para el piloto de PARQIVO (Recoletos, Castellana y Goya).

Cada 5 minutos, GitHub Actions ejecuta `grabadora/recoger.py`, que guarda:

| Dato | Origen | Dónde se guarda |
|---|---|---|
| Tráfico de 108 medidores cercanos | informo.madrid.es · `pm.xml` | `data/directo/trafico/AAAA-MM-DD.csv` |
| Obras y cortes a menos de 1,5 km | informo.madrid.es · `incid_aytomadrid.xml` | `data/directo/incidencias/AAAA-MM.csv` |
| Protocolo de contaminación | mismo fichero de incidencias | `data/directo/protocolo.csv` |
| Fotos de las 6 cámaras más cercanas (cada 15 min, en gris y pequeñas) | informo.madrid.es · cámaras | `data/camaras/AAAA-MM-DD/` |
| Resumen para el terminal | — | `data/ultimo.json` |

El terminal (`index.html`) se publica con GitHub Pages y lee `data/ultimo.json` cada vez que se abre, así que los datos fluyen solos.

Web del terminal: https://artgusa.github.io/-parqivo-datos/

Datos: Ayuntamiento de Madrid, licencia CC BY 4.0.
