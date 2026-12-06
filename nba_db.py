"""
nba_db.py
---------
Acceso a la base de datos SQLite (nba.db). El esquema está en schema.sql.

    python nba_db.py nba_data.csv.gz     -> crea nba.db a partir del CSV antiguo

El resto de módulos no tocan SQL directamente: usan estas funciones.
  * guardar(con, df)  -> mete temporadas nuevas (o las reemplaza)
  * leer(con)         -> DataFrame con todo, para los cálculos de nba_core
  * consulta(con, …)  -> las consultas de la pestaña "Consultas"
"""
import json
import os
import pathlib
import shutil
import sqlite3
import sys
import time

import pandas as pd

from idioma import tr

ARCHIVO_BD = "nba.db"
ARCHIVO_ESQUEMA = "schema.sql"
NOMBRE_APP = "NBA2K Equipos Clasicos"   # carpeta de datos del usuario
VERSION_ESQUEMA = 2          # 2 = jugadores identificados por código de Basketball-Reference
ANIO_MODERNO = 1980          # desde 1980-81 se considera era Moderna

EQUIPOS = {
    "AND": "Anderson Packers", "ATL": "Atlanta Hawks", "BAL": "Baltimore Bullets",
    "BLB": "Baltimore Bullets", "BOS": "Boston Celtics", "BRK": "Brooklyn Nets",
    "BUF": "Buffalo Braves", "CHA": "Charlotte Bobcats", "CHH": "Charlotte Hornets",
    "CHI": "Chicago Bulls", "CHO": "Charlotte Hornets", "CHP": "Chicago Packers",
    "CHS": "Chicago Stags", "CHZ": "Chicago Zephyrs", "CIN": "Cincinnati Royals",
    "CLE": "Cleveland Cavaliers", "DAL": "Dallas Mavericks", "DEN": "Denver Nuggets",
    "DET": "Detroit Pistons", "DNN": "Denver Nuggets", "FTW": "Fort Wayne Pistons",
    "GSW": "Golden State Warriors", "HOU": "Houston Rockets", "INA": "Indiana Pacers (ABA)",
    "IND": "Indiana Pacers", "INJ": "Indianapolis Jets", "INO": "Indianapolis Olympians",
    "KCK": "Kansas City Kings", "KCO": "Kansas City-Omaha Kings", "KEN": "Kentucky Colonels",
    "LAC": "Los Angeles Clippers", "LAL": "Los Angeles Lakers", "MEM": "Memphis Grizzlies",
    "MIA": "Miami Heat", "MIL": "Milwaukee Bucks", "MIN": "Minnesota Timberwolves",
    "MLH": "Milwaukee Hawks", "MMS": "Memphis Sounds", "MNL": "Minneapolis Lakers",
    "MNM": "Minnesota Muskies", "NJN": "New Jersey Nets", "NOH": "New Orleans Hornets",
    "NOJ": "New Orleans Jazz", "NOK": "New Orleans/Oklahoma City Hornets",
    "NOP": "New Orleans Pelicans", "NYA": "New York Nets (ABA)", "NYK": "New York Knicks",
    "NYN": "New York Nets", "OAK": "Oakland Oaks", "OKC": "Oklahoma City Thunder",
    "ORL": "Orlando Magic", "PHI": "Philadelphia 76ers", "PHO": "Phoenix Suns",
    "PHW": "Philadelphia Warriors", "POR": "Portland Trail Blazers",
    "PRO": "Providence Steamrollers", "ROC": "Rochester Royals", "SAA": "San Antonio Spurs (ABA)",
    "SAC": "Sacramento Kings", "SAS": "San Antonio Spurs", "SDC": "San Diego Clippers",
    "SEA": "Seattle SuperSonics", "SFW": "San Francisco Warriors", "SHE": "Sheboygan Red Skins",
    "SSL": "Spirits of St. Louis", "STB": "St. Louis Bombers", "STL": "St. Louis Hawks",
    "SYR": "Syracuse Nationals", "TOR": "Toronto Raptors", "TRI": "Tri-Cities Blackhawks",
    "UTA": "Utah Jazz", "UTS": "Utah Stars", "VAN": "Vancouver Grizzlies",
    "VIR": "Virginia Squires", "WAS": "Washington Wizards", "WAT": "Waterloo Hawks",
    "WSA": "Washington Capitols (ABA)", "WSB": "Washington Bullets", "WSC": "Washington Capitols",
    "TOT": "Varios equipos",
}

# Columna de Basketball-Reference -> columna de la tabla `estadisticas`
_ESPECIALES = {"Age": "edad", "Pos": "posicion", "Lg": "liga", "TSP": "ts_pct",
               "3PAr": "fg3a_rate", "FTr": "ft_rate", "WS/48": "ws_48"}
_ESTADISTICAS = [
    "G", "GS", "MP", "FG", "FGA", "FG%", "3P", "3PA", "3P%", "2P", "2PA", "2P%", "eFG%",
    "FT", "FTA", "FT%", "ORB", "DRB", "TRB", "AST", "STL", "BLK", "TOV", "PF", "PTS",
    "MP_tot", "FG_tot", "FGA_tot", "3P_tot", "3PA_tot", "2P_tot", "2PA_tot", "FT_tot",
    "FTA_tot", "ORB_tot", "DRB_tot", "TRB_tot", "AST_tot", "STL_tot", "BLK_tot", "TOV_tot",
    "PF_tot", "PTS_tot", "PER", "TSP", "3PAr", "FTr", "ORB%", "DRB%", "TRB%", "AST%",
    "STL%", "BLK%", "TOV%", "USG%", "OWS", "DWS", "WS", "WS/48", "OBPM", "DBPM", "BPM", "VORP",
]


def _col_sql(c):
    if c in _ESPECIALES:
        return _ESPECIALES[c]
    return c.replace("3P", "FG3").replace("2P", "FG2").replace("%", "_pct").lower()


COLUMNAS = {c: _col_sql(c) for c in ["Lg", "Age", "Pos"] + _ESTADISTICAS}


# ---------------------------------------------------------------------------
# Conexión
# ---------------------------------------------------------------------------
def ruta_recurso(nombre):
    """Ruta de un archivo junto al .exe (o junto al .py) o dentro del .exe."""
    candidatas = []
    if getattr(sys, "frozen", False):
        candidatas.append(os.path.dirname(sys.executable))       # junto al .exe
        candidatas.append(getattr(sys, "_MEIPASS", ""))           # empaquetado
    candidatas.append(os.path.dirname(os.path.abspath(__file__)))
    for carpeta in candidatas:
        p = os.path.join(carpeta, nombre)
        if os.path.exists(p):
            return p
    return os.path.join(candidatas[0], nombre)


def carpeta_usuario():
    """Carpeta donde el .exe guarda su copia actualizable de nba.db
    (%LOCALAPPDATA%\\NBA2K Equipos Clasicos en Windows)."""
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, NOMBRE_APP)


def _esquema_actual(con):
    """True si la base de datos ya identifica a los jugadores por código."""
    return any(c[1] == "bref_id" for c in con.execute("PRAGMA table_info(jugadores)"))


def uri_solo_lectura(ruta):
    """URI para abrir una base de datos en solo lectura (funciona también con
    rutas de Windows con espacios: 'file:///C:/Users/…/nba.db?mode=ro')."""
    return pathlib.Path(ruta).resolve().as_uri() + "?mode=ro"


def _version(ruta):
    """(esquema al día, última temporada, nº de filas) de una nba.db, para
    saber cuál es más nueva."""
    try:
        con = sqlite3.connect(uri_solo_lectura(ruta), uri=True)
        try:
            return (_esquema_actual(con),) + tuple(
                con.execute("SELECT MAX(temporada), COUNT(*) FROM estadisticas").fetchone())
        finally:
            con.close()
    except sqlite3.Error:
        return (False, "", 0)


def _empaquetada(ruta):
    """True si la ruta está dentro del .exe (carpeta temporal, se borra al cerrar)."""
    meipass = getattr(sys, "_MEIPASS", None)
    return bool(meipass) and os.path.abspath(ruta).startswith(os.path.abspath(meipass))


def ruta_bd():
    """La nba.db que se usa:
    * Desde el código: la de la carpeta del .py.
    * Con el .exe: la que haya junto al .exe; si no, la más nueva entre la copia
      actualizada del usuario y la que va dentro del .exe (así, al bajar un .exe
      nuevo con datos más recientes, se usan esos)."""
    if not getattr(sys, "frozen", False):
        return ruta_recurso(ARCHIVO_BD)
    junto = os.path.join(os.path.dirname(sys.executable), ARCHIVO_BD)
    if os.path.exists(junto):
        return junto
    dentro = os.path.join(getattr(sys, "_MEIPASS", ""), ARCHIVO_BD)
    usuario = os.path.join(carpeta_usuario(), ARCHIVO_BD)
    if os.path.exists(usuario) and (not os.path.exists(dentro) or _version(usuario) >= _version(dentro)):
        return usuario
    return dentro


def ruta_bd_escribible():
    """nba.db donde se pueden guardar datos nuevos. Si la que se usa es la de
    dentro del .exe, primero se copia a la carpeta del usuario."""
    ruta = ruta_bd()
    if _empaquetada(ruta):
        destino = os.path.join(carpeta_usuario(), ARCHIVO_BD)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        temporal = destino + ".tmp"
        shutil.copy2(ruta, temporal)
        os.replace(temporal, destino)          # o se copia entera o no se copia
        ruta = destino
    return ruta


def conectar(ruta=None, crear=False):
    """Abre nba.db. Con crear=True crea el archivo y las tablas si no existen."""
    ruta = ruta or ruta_bd()
    if not crear and not os.path.exists(ruta):
        raise FileNotFoundError(tr("No existe la base de datos {ruta}. "
                                   "Créala con actualizar_datos.py o nba_db.py.").format(ruta=ruta))
    con = sqlite3.connect(ruta, timeout=15)
    con.execute("PRAGMA foreign_keys = ON")
    if crear and not _esquema_actual(con) and con.execute(
            "SELECT 1 FROM sqlite_master WHERE name = 'jugadores'").fetchone():
        # Base de datos antigua (jugadores por nombre): no se pueden separar los
        # homónimos sin volver a descargar, así que se vacía y se descarga todo.
        with con:
            con.execute("DROP VIEW IF EXISTS v_estadisticas")
            con.execute("DROP TABLE IF EXISTS estadisticas")
            con.execute("DROP TABLE IF EXISTS jugadores")
            con.execute("DROP TABLE IF EXISTS meta")
    if crear:
        with open(ruta_recurso(ARCHIVO_ESQUEMA), encoding="utf-8") as f:
            con.executescript(f.read())
    return con


# ---------------------------------------------------------------------------
# Escritura
# ---------------------------------------------------------------------------
def _anio(season):
    return int(str(season)[:4])


def guardar(con, df):
    """Guarda las temporadas de `df` (columnas de Basketball-Reference: bref_id,
    Name, Season, Tm, Lg, G, PTS…). Las temporadas que ya existían se reemplazan
    enteras. Todo va en una transacción: si algo falla no se guarda nada."""
    df = df.copy()
    if "bref_id" not in df.columns:                  # p. ej. el Excel antiguo
        df["bref_id"] = None
    df["bref_id"] = df["bref_id"].fillna("nombre:" + df["Name"].astype(str))
    df = df.drop_duplicates(subset=["bref_id", "Season", "Tm"], keep="first")
    cols = [c for c in COLUMNAS if c in df.columns]
    temporadas = sorted(df["Season"].unique())

    with con:   # BEGIN … COMMIT (o ROLLBACK si hay una excepción)
        con.executemany(
            "INSERT OR IGNORE INTO equipos (codigo, nombre) VALUES (?, ?)",
            [(c, EQUIPOS.get(c, c)) for c in df["Tm"].unique()])
        con.executemany(
            "INSERT OR IGNORE INTO temporadas (temporada, anio, era) VALUES (?, ?, ?)",
            [(t, _anio(t), "Moderno" if _anio(t) >= ANIO_MODERNO else "Clásico")
             for t in temporadas])

        # Un jugador es Hall of Fame si lo es en cualquiera de sus filas
        hof = (df["HOF"].map(lambda v: bool(v) if pd.notna(v) else False)
               .groupby(df["bref_id"]).max()
               if "HOF" in df.columns else {})
        nombres = df.groupby("bref_id")["Name"].last()       # la grafía más reciente
        con.executemany(
            """INSERT INTO jugadores (bref_id, nombre_base, nombre, hof) VALUES (?, ?, ?, ?)
               ON CONFLICT (bref_id) DO UPDATE SET nombre_base = excluded.nombre_base,
                                                   hof = MAX(hof, excluded.hof)""",
            [(b, n, n, int(bool(hof.get(b, False)))) for b, n in nombres.items()])
        ids = dict(con.execute("SELECT bref_id, id FROM jugadores"))

        con.execute(f"DELETE FROM estadisticas WHERE temporada IN ({','.join('?' * len(temporadas))})",
                    temporadas)
        destino = ["jugador_id", "temporada", "equipo"] + [COLUMNAS[c] for c in cols]
        filas = df[cols].astype(object).where(df[cols].notna(), None)
        con.executemany(
            f"INSERT INTO estadisticas ({', '.join(destino)}) "
            f"VALUES ({', '.join('?' * len(destino))})",
            [(ids[b], s, t, *valores) for b, s, t, valores in
             zip(df["bref_id"], df["Season"], df["Tm"], filas.itertuples(index=False, name=None))])
        renombrar_homonimos(con)
    return len(df)


def renombrar_homonimos(con):
    """Nombre que se muestra: el de Basketball-Reference y, si hay varios
    jugadores que se llaman igual, su año de debut: 'Mike Dunleavy (1976)' y
    'Mike Dunleavy (2002)'. (Se llama dentro de la transacción de guardar.)"""
    filas = con.execute("""SELECT j.id, j.nombre_base, j.bref_id, MIN(t.anio)
                           FROM jugadores j
                           LEFT JOIN estadisticas e ON e.jugador_id = j.id
                           LEFT JOIN temporadas t ON t.temporada = e.temporada
                           GROUP BY j.id""").fetchall()
    grupos = {}
    for i, base, bref, debut in filas:
        grupos.setdefault(base, []).append((i, bref, debut))
    nuevos = []
    for base, js in grupos.items():
        if len(js) == 1:
            nuevos.append((base, js[0][0]))
            continue
        debuts = [d for _, _, d in js]
        for i, bref, debut in js:
            nombre = f"{base} ({debut})" if debut is not None else f"{base} ({bref})"
            if debut is not None and debuts.count(debut) > 1:       # mismo año: casi nunca
                nombre = f"{base} ({debut}, {bref})"
            nuevos.append((nombre, i))
    con.executemany("UPDATE jugadores SET nombre = ? WHERE id = ? AND nombre <> ?",
                    [(n, i, n) for n, i in nuevos])


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------
def leer(con):
    """Todas las filas de v_estadisticas, con los nombres de columna originales."""
    df = pd.read_sql_query('SELECT * FROM v_estadisticas ORDER BY "Fila"', con)
    df["HOF"] = df["HOF"].astype(bool)
    return df.drop(columns="Fila")


def leer_meta(con, clave):
    """Valor guardado en la tabla meta (None si no existe; las bases de datos
    antiguas ni siquiera tienen la tabla)."""
    try:
        fila = con.execute("SELECT valor FROM meta WHERE clave = ?", (clave,)).fetchone()
    except sqlite3.Error:
        return None
    return fila[0] if fila else None


def guardar_meta(con, clave, valor):
    with con:
        con.execute("INSERT OR REPLACE INTO meta (clave, valor) VALUES (?, ?)", (clave, str(valor)))


def marcar_hof(con, codigos):
    """Marca como Hall of Fame a los jugadores con esos códigos de
    Basketball-Reference (no desmarca a nadie). Devuelve cuántos jugadores de
    la base de datos están marcados en total."""
    with con:
        con.executemany("UPDATE jugadores SET hof = 1 WHERE bref_id = ?", [(c,) for c in codigos])
    return con.execute("SELECT SUM(hof) FROM jugadores").fetchone()[0] or 0


def borrar_sin_estadisticas(con):
    """Borra jugadores que se han quedado sin ninguna fila (nombres antiguos
    del Excel que al volver a descargar llegan escritos de otra forma)."""
    with con:
        return con.execute("""DELETE FROM jugadores WHERE NOT EXISTS (
                                SELECT 1 FROM estadisticas e WHERE e.jugador_id = jugadores.id)""").rowcount


def resumen_temporadas(con):
    """{'1957-58': (99, 8, 0), …}: filas, equipos (sin TOT) y traspasados que
    solo tienen la fila TOT, sin las de cada equipo (datos incompletos)."""
    return {t: (n, e, h) for t, n, e, h in con.execute(
        """SELECT temporada, COUNT(*),
                  COUNT(DISTINCT CASE WHEN equipo <> 'TOT' THEN equipo END),
                  SUM(equipo = 'TOT' AND NOT EXISTS (
                      SELECT 1 FROM estadisticas x WHERE x.jugador_id = e.jugador_id
                      AND x.temporada = e.temporada AND x.equipo <> 'TOT'))
           FROM estadisticas e GROUP BY temporada""")}


def filas_por_temporada(con):
    """{'1957-58': 98, …} para saber qué temporadas están incompletas."""
    return dict(con.execute(
        "SELECT temporada, COUNT(*) FROM estadisticas GROUP BY temporada"))


# ---------------------------------------------------------------------------
# Consultas de la pestaña "Consultas" (:temporada es la temporada elegida)
# ---------------------------------------------------------------------------
CONSULTAS = {
    "Mejores jugadores de la temporada": """
-- Top 25 por MS en la temporada elegida (mínimo 40 partidos, o la
-- misma proporción si la temporada está a medias: 40 de 82).
-- Si un jugador fue traspasado, solo cuenta su fila total (TOT).
SELECT "Name" AS Jugador, "Tm" AS Equipo, "Pos", "G" AS PJ,
       ROUND("PTS", 1) AS PTS, ROUND("TRB", 1) AS REB, ROUND("AST", 1) AS AST,
       ROUND("MS", 1) AS MS
FROM v_estadisticas v
WHERE "Season" = :temporada
  AND "G" >= MIN(40, (SELECT MAX(g) FROM estadisticas WHERE temporada = :temporada) * 40 / 82)
  AND ("Tm" = 'TOT' OR NOT EXISTS (
        SELECT 1 FROM v_estadisticas t
        WHERE t."Name" = v."Name" AND t."Season" = v."Season" AND t."Tm" = 'TOT'))
ORDER BY "MS" DESC
LIMIT 25;""",

    "Mejores temporadas de la historia": """
-- La mejor temporada de cada jugador (función de ventana ROW_NUMBER)
-- y, de ellas, las 25 con más MS.
WITH ranking AS (
    SELECT "Name", "Season", "Tm", "MS",
           ROW_NUMBER() OVER (PARTITION BY "Name" ORDER BY "MS" DESC) AS n
    FROM v_estadisticas
    WHERE "G" >= 40 AND "MS" IS NOT NULL
)
SELECT "Name" AS Jugador, "Season" AS Temporada, "Tm" AS Equipo, ROUND("MS", 1) AS MS
FROM ranking
WHERE n = 1
ORDER BY "MS" DESC
LIMIT 25;""",

    "Plantillas con más Hall of Fame": """
-- Equipos con más jugadores del Hall of Fame en una misma temporada.
SELECT e.temporada AS Temporada, q.nombre AS Equipo,
       SUM(j.hof) AS HOF, COUNT(*) AS Jugadores
FROM estadisticas e
JOIN jugadores j ON j.id = e.jugador_id
JOIN equipos   q ON q.codigo = e.equipo
WHERE e.equipo <> 'TOT'
GROUP BY e.temporada, e.equipo
HAVING SUM(j.hof) >= 4
ORDER BY HOF DESC, Temporada
LIMIT 25;""",

    "Evolución de la liga": """
-- Cómo ha cambiado el juego temporada a temporada: puntos cada 36 minutos
-- y porcentaje de los tiros que son triples (vacío antes de 1979-80).
SELECT e.temporada AS Temporada,
       COUNT(DISTINCT e.equipo) AS Equipos,
       COUNT(DISTINCT e.jugador_id) AS Jugadores,
       ROUND(SUM(CASE WHEN e.mp_tot IS NOT NULL THEN e.pts_tot END) * 36.0
             / SUM(e.mp_tot), 1) AS "PTS por 36 min",
       ROUND(100.0 * SUM(e.fg3a_tot) / SUM(e.fga_tot), 1) AS "% tiros de 3"
FROM estadisticas e
WHERE e.equipo <> 'TOT' AND e.liga = 'NBA'
GROUP BY e.temporada
ORDER BY e.temporada DESC;""",

    "Jugadores con más temporadas": """
-- Las carreras más largas (temporadas distintas jugadas).
SELECT j.nombre AS Jugador,
       COUNT(DISTINCT e.temporada) AS Temporadas,
       MIN(e.temporada) AS Primera, MAX(e.temporada) AS Ultima,
       CASE j.hof WHEN 1 THEN 'Sí' ELSE '' END AS HOF
FROM jugadores j
JOIN estadisticas e ON e.jugador_id = j.id
GROUP BY j.id
ORDER BY Temporadas DESC, Jugador
LIMIT 25;""",
}


# Las mismas consultas en inglés (comentarios y nombres de columna)
CONSULTAS_EN = {
    "Mejores jugadores de la temporada": """
-- Top 25 by MS in the chosen season (at least 40 games, or the same
-- proportion if the season is in progress: 40 of 82).
-- If a player was traded, only his total row (TOT) counts.
SELECT "Name" AS Player, "Tm" AS Team, "Pos", "G" AS GP,
       ROUND("PTS", 1) AS PTS, ROUND("TRB", 1) AS REB, ROUND("AST", 1) AS AST,
       ROUND("MS", 1) AS MS
FROM v_estadisticas v
WHERE "Season" = :temporada
  AND "G" >= MIN(40, (SELECT MAX(g) FROM estadisticas WHERE temporada = :temporada) * 40 / 82)
  AND ("Tm" = 'TOT' OR NOT EXISTS (
        SELECT 1 FROM v_estadisticas t
        WHERE t."Name" = v."Name" AND t."Season" = v."Season" AND t."Tm" = 'TOT'))
ORDER BY "MS" DESC
LIMIT 25;""",

    "Mejores temporadas de la historia": """
-- Each player's best season (ROW_NUMBER window function)
-- and, of those, the 25 with the highest MS.
WITH ranking AS (
    SELECT "Name", "Season", "Tm", "MS",
           ROW_NUMBER() OVER (PARTITION BY "Name" ORDER BY "MS" DESC) AS n
    FROM v_estadisticas
    WHERE "G" >= 40 AND "MS" IS NOT NULL
)
SELECT "Name" AS Player, "Season" AS Season, "Tm" AS Team, ROUND("MS", 1) AS MS
FROM ranking
WHERE n = 1
ORDER BY "MS" DESC
LIMIT 25;""",

    "Plantillas con más Hall of Fame": """
-- Teams with the most Hall of Fame players in a single season.
SELECT e.temporada AS Season, q.nombre AS Team,
       SUM(j.hof) AS HOF, COUNT(*) AS Players
FROM estadisticas e
JOIN jugadores j ON j.id = e.jugador_id
JOIN equipos   q ON q.codigo = e.equipo
WHERE e.equipo <> 'TOT'
GROUP BY e.temporada, e.equipo
HAVING SUM(j.hof) >= 4
ORDER BY HOF DESC, Season
LIMIT 25;""",

    "Evolución de la liga": """
-- How the game has changed season by season: points per 36 minutes
-- and share of shots that are threes (empty before 1979-80).
SELECT e.temporada AS Season,
       COUNT(DISTINCT e.equipo) AS Teams,
       COUNT(DISTINCT e.jugador_id) AS Players,
       ROUND(SUM(CASE WHEN e.mp_tot IS NOT NULL THEN e.pts_tot END) * 36.0
             / SUM(e.mp_tot), 1) AS "PTS per 36 min",
       ROUND(100.0 * SUM(e.fg3a_tot) / SUM(e.fga_tot), 1) AS "% of shots from 3"
FROM estadisticas e
WHERE e.equipo <> 'TOT' AND e.liga = 'NBA'
GROUP BY e.temporada
ORDER BY e.temporada DESC;""",

    "Jugadores con más temporadas": """
-- The longest careers (distinct seasons played).
SELECT j.nombre AS Player,
       COUNT(DISTINCT e.temporada) AS Seasons,
       MIN(e.temporada) AS First, MAX(e.temporada) AS Last,
       CASE j.hof WHEN 1 THEN 'Yes' ELSE '' END AS HOF
FROM jugadores j
JOIN estadisticas e ON e.jugador_id = j.id
GROUP BY j.id
ORDER BY Seasons DESC, Player
LIMIT 25;""",
}


def sql_consulta(nombre):
    """SQL de una consulta del programa en el idioma actual."""
    import idioma
    if idioma.actual() == "en" and nombre in CONSULTAS_EN:
        return CONSULTAS_EN[nombre]
    return CONSULTAS[nombre]


def consulta(con, nombre, temporada=None):
    """Ejecuta una de CONSULTAS y devuelve un DataFrame."""
    return ejecutar_sql(con, sql_consulta(nombre), temporada)[0]


# ---------------------------------------------------------------------------
# Consultas escritas por el usuario
# ---------------------------------------------------------------------------
MAX_FILAS = 2000             # filas que se muestran como mucho
SEGUNDOS_MAX = 15            # una consulta que tarde más se para


def ejecutar_sql(con, sql, temporada=None, max_filas=MAX_FILAS, segundos=SEGUNDOS_MAX):
    """Ejecuta SQL (también el que escribe el usuario) en SOLO LECTURA: una
    consulta mal escrita no puede borrar ni cambiar datos. :temporada es la
    temporada elegida. Devuelve (DataFrame, hay_mas_filas)."""
    ruta = con.execute("PRAGMA database_list").fetchone()[2]
    ro = sqlite3.connect(uri_solo_lectura(ruta), uri=True)
    try:
        ro.execute("PRAGMA query_only = ON")
        limite = time.monotonic() + segundos
        ro.set_progress_handler(lambda: time.monotonic() > limite, 20000)
        try:
            cur = ro.execute(sql, {"temporada": temporada})
            if cur.description is None:
                raise ValueError(tr("Solo se pueden hacer consultas que devuelvan datos (SELECT o WITH)."))
            filas = cur.fetchmany(max_filas + 1)
        except sqlite3.OperationalError as e:
            texto = str(e)
            if "interrupted" in texto:
                texto = tr("La consulta tardaba más de {s} s y se ha parado.").format(s=segundos)
            elif "readonly" in texto or "query_only" in texto or "read-only" in texto:
                texto = tr("Las consultas son de solo lectura: no se pueden cambiar ni borrar datos.")
            raise ValueError(texto) from None
        except (sqlite3.Warning, sqlite3.ProgrammingError) as e:
            if "one statement" in str(e):          # varias sentencias separadas por ;
                raise ValueError(tr("Escribe una sola consulta (sin varias separadas por «;»).")) from None
            raise ValueError(str(e)) from None
        columnas = [d[0] for d in cur.description]
        return pd.DataFrame(filas[:max_filas], columns=columnas), len(filas) > max_filas
    finally:
        ro.close()


def ruta_mis_consultas():
    return os.path.join(carpeta_usuario(), "mis_consultas.json")


def cargar_mis_consultas():
    """{nombre: sql} de las consultas guardadas por el usuario. Van aparte de
    nba.db para que no se pierdan cuando se rehace la base de datos."""
    try:
        with open(ruta_mis_consultas(), encoding="utf-8") as f:
            datos = json.load(f)
    except (OSError, ValueError):
        return {}
    return {str(k): str(v) for k, v in datos.items()} if isinstance(datos, dict) else {}


def guardar_mis_consultas(consultas):
    ruta = ruta_mis_consultas()
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    temporal = ruta + ".tmp"
    with open(temporal, "w", encoding="utf-8") as f:
        json.dump(consultas, f, ensure_ascii=False, indent=2)
    os.replace(temporal, ruta)


def descripcion_tablas(con):
    """Texto con las tablas, la vista y sus columnas (ayuda para escribir SQL)."""
    lineas = []
    for nombre, tipo in con.execute("SELECT name, type FROM sqlite_master WHERE type IN ('table', 'view') "
                                    "AND name NOT LIKE 'sqlite_%' ORDER BY type, name"):
        cols = [c[1] for c in con.execute(f'PRAGMA table_info("{nombre}")')]
        lineas.append(f"{nombre} ({tr('vista') if tipo == 'view' else tr('tabla')}):")
        lineas.append("    " + ", ".join(f'"{c}"' if not c.isidentifier() else c for c in cols))
        lineas.append("")
    return "\n".join(lineas)


# ---------------------------------------------------------------------------
# Migración desde el CSV antiguo
# ---------------------------------------------------------------------------
def importar_csv(ruta_csv, ruta_bd=None):
    ruta_bd = ruta_bd or os.path.join(os.path.dirname(os.path.abspath(__file__)), ARCHIVO_BD)
    df = pd.read_csv(ruta_csv)
    con = conectar(ruta_bd, crear=True)
    n = guardar(con, df)
    con.execute("VACUUM")
    con.close()
    return n


if __name__ == "__main__":
    origen = sys.argv[1] if len(sys.argv) > 1 else "nba_data.csv.gz"
    n = importar_csv(origen)
    print(f"OK -> {ARCHIVO_BD}: {n} filas importadas desde {origen}")
