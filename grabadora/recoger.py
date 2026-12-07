"""PARQIVO · grabadora de datos en directo.

Cada vez que se ejecuta (GitHub Actions, cada 5 minutos):
  1. Tráfico: lee pm.xml del Ayuntamiento y guarda los medidores cercanos a la zona.
  2. Incidencias: lee incid_aytomadrid.xml y guarda las obras/cortes cercanos y el escenario del protocolo de contaminación.
  3. Cámaras: cada 15 minutos guarda una foto pequeña de las cámaras más cercanas.
  4. Escribe data/ultimo.json, el resumen que lee el terminal.
Si una parte falla, la apunta y sigue con las demás.
"""
import csv, io, json, math, os, sys, time, traceback
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
import sys

RAIZ = Path(__file__).resolve().parent.parent
if (RAIZ / "grabadora" / "PAUSA").exists():
    print("Grabadora en pausa"); sys.exit(0)
CFG = json.loads((RAIZ / "grabadora" / "config.json").read_text(encoding="utf-8"))
DATA = RAIZ / "data"
DIR = DATA / "directo"
MAD = ZoneInfo("Europe/Madrid")
AHORA = datetime.now(MAD).replace(second=0, microsecond=0)
TS = AHORA.strftime("%Y-%m-%d %H:%M")
HOY = AHORA.strftime("%Y-%m-%d")
S = requests.Session()
S.headers["User-Agent"] = "PARQIVO-grabadora/1.0 (piloto de investigacion)"
LOG = []


def apuntar(parte, ok, detalle=""):
    LOG.append({"parte": parte, "ok": ok, "detalle": str(detalle)[:300]})
    print(("OK " if ok else "ERROR ") + parte, detalle)


# Mismo dato publicado en el portal oficial de datos abiertos (por si informo falla)
ALT = {
    "https://informo.madrid.es/informo/tmadrid/pm.xml":
        ["https://datos.madrid.es/egob/catalogo/202087-0-trafico-intensidad.xml"],
    "https://informo.madrid.es/informo/tmadrid/incid_aytomadrid.xml":
        ["https://datos.madrid.es/egob/catalogo/202062-0-trafico-incidencias-viapublica.xml"],
}


def bajar(url, intentos=3):
    ultimo = None
    for u in [url] + ALT.get(url, []):
        try:
            return _bajar(u, intentos)
        except Exception as e:
            ultimo = e
    raise ultimo


def _bajar(url, intentos=3):
    for i in range(intentos):
        try:
            r = S.get(url, timeout=40)
            r.raise_for_status()
            return r.content
        except Exception:
            if i == intentos - 1:
                raise
            time.sleep(4)


def dist_m(lat, lon):
    la0, lo0 = map(math.radians, CFG["centro"])
    la, lo = math.radians(lat), math.radians(lon)
    a = math.sin((la - la0) / 2) ** 2 + math.cos(la0) * math.cos(la) * math.sin((lo - lo0) / 2) ** 2
    return 6371000 * 2 * math.asin(math.sqrt(a))


def filas_xml(cont, etiqueta):
    raiz = ET.fromstring(cont)
    for e in raiz.iter():
        if e.tag.split("}")[-1].lower() == etiqueta:
            yield {h.tag.split("}")[-1]: (h.text or "").strip() for h in e}


def num(x):
    try:
        return float(str(x).replace(",", "."))
    except ValueError:
        return None


def anexar(ruta, cabecera, filas):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    nuevo = not ruta.exists()
    with open(ruta, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if nuevo:
            w.writerow(cabecera)
        w.writerows(filas)


# ---------------------------------------------------------------- 1. tráfico
def trafico():
    ids = {m["id"] for m in CFG["medidores"]}
    filas = []
    for r in filas_xml(bajar(CFG["urls"]["trafico"]), "pm"):
        if r.get("idelem") in ids:
            filas.append([TS, r["idelem"], r.get("intensidad", ""), r.get("ocupacion", ""), r.get("carga", ""),
                          r.get("nivelServicio", ""), r.get("error", "")])
    if not filas:
        raise RuntimeError("pm.xml no trae ningún medidor de la zona")
    anexar(DIR / "trafico" / f"{HOY}.csv", ["fecha_hora", "id", "intensidad", "ocupacion", "carga", "nivel_servicio", "error"], filas)
    apuntar("trafico", True, f"{len(filas)} medidores")


# ---------------------------------------------------------------- 2. incidencias + protocolo
def incidencias():
    cont = bajar(CFG["urls"]["incidencias"])
    activas, proto = [], None
    for r in filas_xml(cont, "incidencia"):
        la, lo = num(r.get("latitud")), num(r.get("longitud"))
        esc = r.get("escenario_contaminacion", "")
        if r.get("es_contaminacion", "").upper() == "S" or esc:
            proto = {"escenario": esc, "descripcion": r.get("descripcion_escenario", ""), "medidas": r.get("medidas_escenario", ""),
                     "excepciones": r.get("excepciones_escenario", ""), "fecha": r.get("fecha_escenario_contaminacion", "")}
        if la is None or lo is None:
            continue
        d = dist_m(la, lo)
        fin = r.get("fh_final", "")[:16].replace("T", " ")
        if d <= CFG["radio_incidencias_m"] and (not fin or fin >= TS):
            activas.append({"id": r.get("id_incidencia", ""), "tipo": r.get("nom_tipo_incidencia", ""), "desc": r.get("descripcion", ""),
                            "inicio": r.get("fh_inicio", "")[:16].replace("T", " "), "fin": fin, "lat": la, "lon": lo,
                            "d": round(d), "obras": r.get("es_obras", "")})
    # historial: una fila cada vez que vemos una incidencia (se puede deduplicar luego por id)
    anexar(DIR / "incidencias" / f"{AHORA:%Y-%m}.csv", ["visto", "id", "tipo", "inicio", "fin", "lat", "lon", "dist_m", "descripcion"],
           [[TS, a["id"], a["tipo"], a["inicio"], a["fin"], a["lat"], a["lon"], a["d"], a["desc"]] for a in activas])
    anexar(DIR / "protocolo.csv", ["fecha_hora", "activo", "escenario", "descripcion"],
           [[TS, int(bool(proto)), (proto or {}).get("escenario", ""), (proto or {}).get("descripcion", "")]])
    apuntar("incidencias", True, f"{len(activas)} activas cerca · protocolo {'ACTIVO' if proto else 'no'}")
    return activas, proto


# ---------------------------------------------------------------- 3. cámaras
def camaras():
    primera = not any((DATA / "camaras" / "ultima").glob("*.jpg"))
    if AHORA.minute % CFG["camaras_cada_min"] >= 5 and not primera:
        apuntar("camaras", True, "no toca en esta vuelta")
        return []
    from PIL import Image
    guardadas = []
    for c in sorted(CFG["camaras"], key=lambda c: c["d"])[:CFG["camaras_guardar"]]:
        try:
            img = Image.open(io.BytesIO(bajar(c["url"]))).convert("L")
            img.thumbnail((480, 480))
            ruta = DATA / "camaras" / HOY / f"{c['id']}_{AHORA:%H%M}.jpg"
            ruta.parent.mkdir(parents=True, exist_ok=True)
            img.save(ruta, "JPEG", quality=60, optimize=True)
            ultima = DATA / "camaras" / "ultima" / f"{c['id']}.jpg"
            ultima.parent.mkdir(parents=True, exist_ok=True)
            img.save(ultima, "JPEG", quality=70, optimize=True)
            guardadas.append(c["id"])
        except Exception as e:
            apuntar("camara " + c["id"], False, e)
    apuntar("camaras", True, f"{len(guardadas)} fotos")
    return guardadas


# ---------------------------------------------------------------- 4. resumen para el terminal
def resumen(activas, proto):
    zona = {m["id"] for m in CFG["medidores"] if m["d"] <= CFG["radio_zona_trafico_m"]}
    serie, ahora, dias15 = {}, {}, {}
    recientes = {(AHORA - timedelta(days=1)).strftime("%Y-%m-%d"), HOY}
    limite = (AHORA - timedelta(days=14)).strftime("%Y-%m-%d")
    for p in sorted((DIR / "trafico").glob("*.csv")):
        dia = p.stem
        if dia < limite:
            continue
        for r in csv.DictReader(open(p, encoding="utf-8")):
            i = num(r["intensidad"])
            if i is None or i < 0:
                continue
            if r["id"] in zona:
                fh = r["fecha_hora"]
                b = fh[:14] + f"{int(fh[14:16]) // 15 * 15:02d}"
                d = dias15.setdefault(b, [0, 0, 0])
                d[0] += i
                d[1] += num(r["ocupacion"]) or 0
                d[2] += 1
                if dia in recientes:
                    s = serie.setdefault(fh, [0, 0, 0])
                    s[0] += i
                    s[1] += num(r["ocupacion"]) or 0
                    s[2] += 1
            if dia in recientes:
                ahora[r["id"]] = [r["fecha_hora"], i, num(r["ocupacion"]), num(r["carga"])]
    corte = (AHORA - timedelta(hours=24)).strftime("%Y-%m-%d %H:%M")
    serie = [[k, round(v[0] / v[2]), round(v[1] / v[2], 1)] for k, v in sorted(serie.items()) if k >= corte and v[2]]
    ult = max((v[0] for v in ahora.values()), default=None)
    med = [{**m, "int": ahora[m["id"]][1], "ocu": ahora[m["id"]][2]} for m in CFG["medidores"] if m["id"] in ahora and ahora[m["id"]][0] == ult]
    prev = {}
    pu = DATA / "ultimo.json"
    if pu.exists():
        try:
            prev = json.loads(pu.read_text(encoding="utf-8"))
        except Exception:
            prev = {}
    n_traf = sum(max(0, sum(1 for _ in open(p, encoding="utf-8")) - 1) for p in (DIR / "trafico").glob("*.csv"))
    fotos = list((DATA / "camaras").glob("20*/*.jpg"))
    cams = [{"id": c["id"], "d": c["d"], "lat": c["lat"], "lon": c["lon"], "foto": f"data/camaras/ultima/{c['id']}.jpg"}
            for c in sorted(CFG["camaras"], key=lambda c: c["d"])[:CFG["camaras_guardar"]] if (DATA / "camaras" / "ultima" / f"{c['id']}.jpg").exists()]
    out = {
        "actualizado": AHORA.isoformat(),
        "inicio": prev.get("inicio") or AHORA.isoformat(),
        "ejecuciones": int(prev.get("ejecuciones", 0)) + 1,
        "registros": {"trafico_filas": n_traf, "dias_trafico": len(list((DIR / "trafico").glob("*.csv"))), "fotos": len(fotos)},
        "trafico_24h": serie,
        "trafico_dias": [[k, round(v[0] / v[2]), round(v[1] / v[2], 1)] for k, v in sorted(dias15.items()) if v[2]],
        "medidores_ahora": med,
        "incidencias": activas,
        "protocolo": proto,
        "camaras": cams,
        "log": LOG,
    }
    pu.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("ultimo.json:", len(serie), "puntos de tráfico,", len(activas), "incidencias")


if __name__ == "__main__":
    DIR.mkdir(parents=True, exist_ok=True)
    activas, proto = [], None
    for nombre, f in [("trafico", trafico), ("incidencias", incidencias), ("camaras", camaras)]:
        try:
            r = f()
            if nombre == "incidencias":
                activas, proto = r
        except Exception as e:
            apuntar(nombre, False, f"{type(e).__name__}: {e}")
            traceback.print_exc()
    resumen(activas, proto)
    sys.exit(0 if any(l["ok"] for l in LOG) else 1)
