"""
actualizar_datos.py
-------------------
Descarga temporadas de Basketball-Reference y las guarda en la base de datos
nba.db (la crea si no existe). Las temporadas que ya estaban se reemplazan.

Uso (en tu PC, con Internet):

    pip install pandas lxml
    python actualizar_datos.py              -> rellena temporadas que faltan o
                                               están incompletas, añade las
                                               nuevas y refresca las dos últimas
    python actualizar_datos.py 1970 2026    -> solo esas temporadas
                                               (1970 = 1969-70, 2026 = 2025-26)

Respeta el límite de Basketball-Reference: espera 8 segundos entre descargas
(unos 35 s por temporada, son 3 páginas). Con menos espera la web no da error,
pero empieza a responder muy despacio.

El programa (nba_gui.py / el .exe) también usa este módulo: al abrirse
descarga solo las temporadas recientes, en segundo plano, sin recompilar nada.
"""
import datetime
import io
import re
import sys
import time
import urllib.error
import urllib.request

import lxml.html
import pandas as pd

import nba_db
from idioma import tr


def _print(msg):
    print(msg, flush=True)          # que el progreso se vea al momento en la consola

ESPERA = 8.0                 # segundos entre peticiones (con 4, la web empezaba a
                             # responder muy despacio a partir de la 3.ª temporada)
MIN_POR_EQUIPO = 6           # menos jugadores por equipo = temporada incompleta
                             # (las completas tienen 10-15; en los años 50 había
                             # menos equipos, así que no vale un mínimo fijo de filas)
PRIMER_ANIO = 1947           # 1946-47 (BAA)

RENOMBRAR = {"Player": "Name", "Team": "Tm", "Tm": "Tm", "TS%": "TSP"}
POR_PARTIDO = ["MP", "FG", "FGA", "3P", "3PA", "2P", "2PA", "FT", "FTA", "ORB", "DRB",
               "TRB", "AST", "STL", "BLK", "TOV", "PF", "PTS"]
PORCENTAJES = ["FG%", "3P%", "2P%", "eFG%", "FT%"]
AVANZADAS = ["PER", "TSP", "3PAr", "FTr", "ORB%", "DRB%", "TRB%", "AST%", "STL%", "BLK%",
             "TOV%", "USG%", "OWS", "DWS", "WS", "WS/48", "OBPM", "DBPM", "BPM", "VORP"]


def etiqueta(anio_fin):
    return f"{anio_fin - 1}-{str(anio_fin)[-2:]}"


def ultimo_anio():
    """anio_fin de la temporada más reciente que puede existir (empiezan en octubre)."""
    hoy = datetime.date.today()
    return hoy.year + (1 if hoy.month >= 10 else 0)


def liga(anio_fin):
    return "BAA" if anio_fin <= 1949 else "NBA"


def descargar_tabla(anio_fin, tipo, aviso=_print, intentos=3):
    url = f"https://www.basketball-reference.com/leagues/{liga(anio_fin)}_{anio_fin}_{tipo}.html"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (NBA2K Equipos Clasicos)"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            html = r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        if e.code == 429 and intentos > 1:
            try:
                pausa = min(int(e.headers.get("Retry-After", 60)), 600)
            except (TypeError, ValueError):
                pausa = 60
            aviso(tr("Basketball-Reference pide esperar (429). Pausa de {s} s…").format(s=pausa))
            time.sleep(pausa)
            return descargar_tabla(anio_fin, tipo, aviso, intentos - 1)
        raise
    finally:
        time.sleep(ESPERA)
    # Algunas tablas vienen dentro de comentarios HTML
    html = html.replace("<!--", "").replace("-->", "")
    # extract_links: cada celda llega como (texto, enlace); del enlace del
    # jugador sale su código ('/players/d/dunlemi02.html' -> 'dunlemi02')
    tablas = [t for t in pd.read_html(io.StringIO(html), extract_links="body")
              if "Player" in map(str, t.columns)]
    if not tablas:
        return None
    t = max(tablas, key=len)
    if isinstance(t.columns, pd.MultiIndex):
        t.columns = t.columns.get_level_values(-1)
    t = t.loc[:, ~t.columns.astype(str).str.startswith("Unnamed")]
    enlaces = t["Player"].map(lambda c: c[1] if isinstance(c, tuple) else None)
    t = t.apply(lambda col: col.map(lambda c: c[0] if isinstance(c, tuple) else c))
    t["bref_id"] = enlaces.astype("string").str.extract(r"/players/\w/([^/.]+)\.html", expand=False)
    t = t[t["bref_id"].notna()]                                   # fuera "League Average"
    t = t[t["Player"].astype(str).ne("Player")]                 # cabeceras repetidas
    t = t[~t["Player"].astype(str).str.contains("League Average", na=False)]
    return t.rename(columns=RENOMBRAR)


URL_HOF = "https://www.basketball-reference.com/awards/hof.html"


def salon_de_la_fama():
    """Códigos de Basketball-Reference de los miembros del Hall of Fame que
    jugaron en la NBA/ABA, sea cual sea la categoría por la que entraron.
    Basketball-Reference ya no los marca con "*" en las tablas de
    temporadas, así que se saca de su lista oficial."""
    req = urllib.request.Request(URL_HOF, headers={"User-Agent": "Mozilla/5.0 (NBA2K Equipos Clasicos)"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            html = r.read().decode("utf-8", errors="replace")
    finally:
        time.sleep(ESPERA)
    doc = lxml.html.fromstring(html.replace("<!--", "").replace("-->", ""))
    codigos = set()
    for enlace in doc.xpath("//td[@data-stat='name_full']//a[starts-with(@href, '/players/')]/@href"):
        m = re.search(r"/players/\w/([^/.]+)\.html", enlace)
        if m:
            codigos.add(m.group(1))
    return codigos


def temporada(anio_fin, aviso=_print):
    aviso(tr("Descargando {temporada}…").format(temporada=etiqueta(anio_fin)))
    pg = descargar_tabla(anio_fin, "per_game", aviso)
    if pg is None:
        aviso(tr("{temporada} no existe en Basketball-Reference (todavía).").format(temporada=etiqueta(anio_fin)))
        return None
    tot = descargar_tabla(anio_fin, "totals", aviso)
    adv = descargar_tabla(anio_fin, "advanced", aviso)
    if tot is None or adv is None:
        raise ValueError(tr("faltan tablas en Basketball-Reference"))

    clave = ["bref_id", "Tm"]        # el código, no el nombre: hay homónimos

    def normalizar(t):
        t = t.copy()
        t["Name"] = t["Name"].astype(str).str.replace("*", "", regex=False).str.strip()
        t["Tm"] = t["Tm"].astype(str).replace({"2TM": "TOT", "3TM": "TOT", "4TM": "TOT", "5TM": "TOT"})
        return t.drop_duplicates(subset=clave)

    pg, tot, adv = normalizar(pg), normalizar(tot), normalizar(adv)

    # En las primeras temporadas no existen algunas columnas (GS, MP…)
    base = pg[[c for c in ["bref_id", "Name", "Age", "Tm", "Pos", "G", "GS"] + POR_PARTIDO + PORCENTAJES
               if c in pg.columns]].copy()
    tot_cols = [c for c in POR_PARTIDO if c in tot.columns]
    tot = tot[clave + tot_cols].rename(columns={c: f"{c}_tot" for c in tot_cols})
    adv = adv[clave + [c for c in AVANZADAS if c in adv.columns]]

    df = base.merge(tot, on=clave, how="left").merge(adv, on=clave, how="left")
    for c in df.columns:
        if c not in ("bref_id", "Name", "Tm", "Pos"):
            df[c] = pd.to_numeric(df[c], errors="coerce")
    df["Season"] = etiqueta(anio_fin)
    df["Lg"] = liga(anio_fin)
    df["Pos"] = df["Pos"].fillna("").astype(str) if "Pos" in df.columns else ""
    df["HOF"] = False                # se marca después, con la lista oficial
    aviso(tr("{temporada}: {n} jugadores").format(temporada=etiqueta(anio_fin), n=len(df)))
    return df


def anios_pendientes(con, recientes=False):
    """Temporadas a descargar, de la más nueva a la más antigua: siempre las dos
    últimas (la que está en curso cambia cada día) y las que faltan o están
    incompletas. Con recientes=True solo desde la última temporada guardada."""
    resumen = nba_db.resumen_temporadas(con)
    ultimo = ultimo_anio()
    desde = PRIMER_ANIO
    if recientes and resumen:
        desde = max(nba_db._anio(t) for t in resumen) + 1     # '2024-25' -> 2025

    def incompleta(a):
        filas, equipos, solo_tot = resumen.get(etiqueta(a), (0, 0, 0))
        return (filas == 0 or filas < MIN_POR_EQUIPO * max(equipos, 1)
                or solo_tot > 0)      # traspasados sin sus filas por equipo

    return [a for a in range(ultimo, desde - 1, -1) if a >= ultimo - 1 or incompleta(a)]


def actualizar(ruta=None, anios=None, recientes=False, aviso=_print):
    """Descarga las temporadas y las guarda en la base de datos de `ruta`.
    Devuelve (temporadas actualizadas, nº de errores). Si no hay conexión se
    para enseguida. Solo apunta la fecha de actualización si todo fue bien."""
    con = nba_db.conectar(ruta, crear=True)
    try:
        anios = anios or anios_pendientes(con, recientes)
        aviso(tr("Temporadas a descargar: {lista}").format(
            lista=", ".join(etiqueta(a) for a in anios) or tr("ninguna")))

        hechas, errores = [], 0
        for a in anios:
            try:
                t = temporada(a, aviso)
            except urllib.error.HTTPError as e:      # la web responde, pero con error
                aviso(tr("Basketball-Reference devuelve error {codigo}").format(codigo=e.code)
                      + (tr(" (demasiadas peticiones: prueba más tarde).") if e.code == 429 else "."))
                errores += 1
                break
            except urllib.error.URLError as e:       # sin Internet
                aviso(tr("Sin conexión con Basketball-Reference ({motivo}).").format(motivo=getattr(e, "reason", e)))
                errores += 1
                break
            except Exception as e:                   # una temporada fallida no para el resto
                aviso(tr("ERROR en {temporada}: {error}").format(temporada=etiqueta(a), error=e))
                errores += 1
                continue
            if t is not None and len(t):
                # Se guarda cada temporada en cuanto llega (en su transacción):
                # si se corta a medias, lo descargado ya no se pierde.
                # El Hall of Fame sale del "*" de Basketball-Reference y el que ya
                # había se conserva (nba_db.guardar no lo borra, solo lo añade).
                nba_db.guardar(con, t)
                hechas.append(t["Season"].iloc[0])

        nba_db.borrar_sin_estadisticas(con)
        if not errores:
            # Hall of Fame: una página más, con la lista oficial
            try:
                total = nba_db.marcar_hof(con, salon_de_la_fama())
                aviso(tr("Hall of Fame: {n} jugadores marcados.").format(n=total))
            except Exception as e:
                aviso(tr("No se pudo leer el Hall of Fame: {error}").format(error=e))
                errores += 1
        if not errores:
            nba_db.guardar_meta(con, "ultima_actualizacion",
                                datetime.datetime.now().isoformat(timespec="seconds"))
        return sorted(hechas), errores
    finally:
        con.close()


def main():
    anios = [int(a) for a in sys.argv[1:]] or None
    hechas, errores = actualizar(anios=anios)
    con = nba_db.conectar()
    total = sum(nba_db.filas_por_temporada(con).values())
    con.close()
    if hechas:
        print(f"OK -> {nba_db.ARCHIVO_BD}: {total} filas en total. "
              f"Temporadas actualizadas: {', '.join(hechas)}")
    else:
        print("Nada que actualizar.")
    if errores:
        print(f"Hubo {errores} error(es): revisa los mensajes de arriba.")


if __name__ == "__main__":
    main()
