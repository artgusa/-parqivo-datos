#!/bin/bash
# PARQIVO · Viajes de móviles 2025 (Ministerio de Transportes) · solo Madrid capital
# Qué hace: baja los días 1 al 14 de cada mes de 2025, uno a uno. De cada día se queda
# solo con los viajes que LLEGAN a un distrito de Madrid y los suma por hora. El archivo
# grande no se guarda nunca: se lee, se filtra y se descarta. Al final lo comprime todo.
# Si se corta, vuelve a lanzarlo: continúa por donde iba.

export LC_ALL=C
BASE="https://movilidad-opendata.mitma.es"
RUTA="estudios_basicos/por-distritos/viajes/ficheros-diarios"
DIR="$HOME/Downloads/parqivo_moviles_2025"
mkdir -p "$DIR/dias"
cd "$DIR" || exit 1
echo "Guardando en: $DIR"

filtrar() {
  # Lee el CSV del día por la entrada y escribe: fecha,hora,origen,destino,actividad_destino,viajes
  awk '
    NR==1 { sep = (index($0,"|") ? "|" : ","); n = split($0, h, sep);
            for (i=1; i<=n; i++) { g=h[i]; gsub(/[\r" ]/,"",g); col[g]=i }
            if (!("destino" in col) || !("viajes" in col)) { print "ERROR columnas: " $0 > "/dev/stderr"; exit 1 }
            FS = sep; next }
    NR==2 { $0 = $0 }
    {
      d = $col["destino"]; gsub(/"/,"",d)
      if (d !~ /^28079/) next
      o = $col["origen"]; gsub(/"/,"",o); if (o !~ /^28079/) o = "fuera"
      a = ("actividad_destino" in col) ? $col["actividad_destino"] : ""; gsub(/"/,"",a)
      k = $col["fecha"] "," $col["periodo"] "," o "," d "," a
      v = $col["viajes"]; gsub(/,/,".",v)
      s[k] += v
    }
    END { for (k in s) printf "%s,%.1f\n", k, s[k] }'
}

ok=0; fallo=0
for m in 01 02 03 04 05 06 07 08 09 10 11 12; do
  for d in 01 02 03 04 05 06 07 08 09 10 11 12 13 14; do
    dia="2025${m}${d}"
    out="dias/${dia}.csv"
    if [ -s "$out" ]; then ok=$((ok+1)); continue; fi
    url="$BASE/$RUTA/2025-${m}/${dia}_Viajes_distritos.csv.gz"
    if ! curl -sfI "$url" >/dev/null; then
      # Plan B: buscar el nombre real del archivo en el listado del mes
      clave=$(curl -s "$BASE/?prefix=$RUTA/2025-${m}/&delimiter=/" | grep -o "<Key>[^<]*${dia}[^<]*</Key>" | head -1 | sed -e 's/<Key>//' -e 's#</Key>##')
      if [ -z "$clave" ]; then echo "✗ $dia no encontrado"; fallo=$((fallo+1)); continue; fi
      url="$BASE/$clave"
    fi
    printf "↓ %s ... " "$dia"
    curl -s "$url" | gunzip -c | filtrar > "$out.tmp"
    if [ -s "$out.tmp" ]; then mv "$out.tmp" "$out"; echo "ok ($(wc -l < "$out" | tr -d ' ') filas)"; ok=$((ok+1))
    else rm -f "$out.tmp"; echo "falló"; fallo=$((fallo+1)); fi
  done
done

echo "fecha,hora,origen,destino,actividad_destino,viajes" > moviles_madrid_2025.csv
cat dias/*.csv >> moviles_madrid_2025.csv
gzip -f moviles_madrid_2025.csv
echo ""
echo "Terminado: $ok días bien, $fallo con problemas."
echo "Súbeme este archivo al chat: $DIR/moviles_madrid_2025.csv.gz"
ls -lh "$DIR/moviles_madrid_2025.csv.gz"
