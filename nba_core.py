"""
nba_core.py
-----------
Toda la lógica de cálculo, sin interfaz. La GUI solo llama a estas funciones.

Se mantienen tus fórmulas:
  * MS = FDS/4*2 + 70, con FDS = WS/82*100 + PER (se calcula en limpiar_datos.py)
  * Modo Clásico y Moderno con las mismas listas de estadísticas
  * Similitud = coseno entre los vectores estandarizados (z-score). Cada
    jugador se estandariza respecto a SU temporada: el histórico con la suya
    y los candidatos con la actual (lo que hacía StandardScaler)

Correcciones respecto a la versión anterior:
  * Solo se usan las estadísticas que el jugador histórico TIENE (en 1958 no
    existían AST%, robos, tapones ni triples; antes se rellenaban con medias).
  * Posiciones simétricas y soporte para posiciones mixtas ("F-C", "G"...).
  * Un jugador traspasado aparece una sola vez (su fila TOT).
  * El rol se calcula con z-scores (antes casi todo salía "Anotador").
  * Sin scikit-learn: numpy hace lo mismo y el .exe pesa mucho menos.

Los datos se leen de la base de datos SQLite (nba_db.py). Las métricas MS,
FDS, MG… se calculan en SQL, en la vista v_estadisticas de schema.sql.
"""
import numpy as np
import pandas as pd

import nba_db
from idioma import tr
from nba_db import ANIO_MODERNO, ruta_recurso  # noqa: F401  (ruta_recurso la usa la GUI)

# ---------------------------------------------------------------------------
# Configuración (tus listas de siempre)
# ---------------------------------------------------------------------------
CLASSIC_STATS = ["FG%", "TSP", "FTr", "AST%", "OWS", "DWS", "WS", "WS/48", "PER"]
MODERN_STATS = [
    "3P%", "2P%", "eFG%", "FT%", "PER", "TSP", "3PAr", "FTr",
    "ORB%", "DRB%", "TRB%", "AST%", "STL%", "BLK%", "TOV%", "USG%",
    "OWS", "DWS", "WS", "WS/48", "OBPM", "DBPM", "BPM", "VORP",
]
MIN_G = 40                   # filtros de candidatos actuales
MIN_MP = 12
MIN_STATS = 4                # mínimo de estadísticas comunes para comparar

# Ajustes de la similitud (se restan al parecido estadístico, en puntos de %)
PENAL_POSICION = 6           # por cada puesto de diferencia (PG=1 … C=5)
PENAL_MS = 4                 # por cada desviación típica de diferencia de MS…
PENAL_MS_MAX = 20            # …con este máximo
POS_NUM = {"PG": 1, "SG": 2, "SF": 3, "PF": 4, "C": 5, "G": 1.5, "F": 3.5}

ROLES = {
    "Tirador": ["3P%", "3PAr", "eFG%"],
    "Asistente": ["AST%", "OBPM"],
    "Anotador": ["USG%", "PER"],
    "Reboteador": ["TRB%", "ORB%", "DRB%"],
    "Defensor": ["STL%", "BLK%", "DBPM", "DWS"],
}

# Posiciones vecinas: cada posición se compara con ella misma y las contiguas
VECINAS = {
    "PG": {"PG", "SG"},
    "SG": {"PG", "SG", "SF"},
    "SF": {"SG", "SF", "PF"},
    "PF": {"SF", "PF", "C"},
    "C": {"PF", "C"},
}
GENERICAS = {"G": ["PG", "SG"], "F": ["SF", "PF"]}


# ---------------------------------------------------------------------------
# Carga de datos
# ---------------------------------------------------------------------------
def anio(season):
    try:
        return int(str(season)[:4])
    except ValueError:
        return None


def cargar(con):
    """DataFrame con todas las temporadas de jugador (vista v_estadisticas)."""
    df = nba_db.leer(con)
    df["Pos"] = df["Pos"].fillna("").astype(str)
    df = estimar_ms(df)
    df["PosNum"] = posicion_numerica(df)
    return df


def _pos_num(pos):
    partes = [POS_NUM[p.strip()] for p in str(pos).replace(",", "-").split("-") if p.strip() in POS_NUM]
    return float(np.mean(partes)) if partes else np.nan


def posicion_numerica(df):
    """Posición como número (PG=1 … C=5): media entre la de esa temporada y la
    de toda su carrera (ponderada por partidos). Basketball-Reference cambia
    la etiqueta según el año (Kyrie Irving sale de SG en Dallas), pero un base
    de toda la vida sigue siendo base."""
    temporada = df["Pos"].map(_pos_num)
    peso = df["G"].fillna(0).where((df["Tm"] != "TOT") & temporada.notna(), 0)
    suma = (temporada.fillna(0) * peso).groupby(df["Name"]).transform("sum")
    partidos = peso.groupby(df["Name"]).transform("sum")
    carrera = (suma / partidos.where(partidos > 0)).fillna(temporada)
    return (temporada.fillna(carrera) + carrera) / 2


def _z_ms(valores, referencia):
    """MS en desviaciones típicas respecto a los jugadores de su temporada."""
    ref = pd.Series(referencia).dropna().astype(float)
    v = np.asarray(valores, dtype=float)
    if len(ref) < 2 or not ref.std(ddof=0):
        return np.full(v.shape, np.nan)
    return (v - ref.mean()) / ref.std(ddof=0)


# ---------------------------------------------------------------------------
# MS estimado (antes de 1951-52 no se apuntaban los minutos: no hay PER)
# ---------------------------------------------------------------------------
# Lo que sí existe en esas temporadas y sirve para predecir el PER
_VARS_PER = ["PTS", "AST", "PF", "FG%", "FT%", "TSP", "FTr", "WS_G", "OWS_G", "DWS_G"]
TEMPORADAS_AJUSTE = ("1951-52", "1960-61")   # primeras temporadas con PER real
MIN_G_ESTIMAR = 10


def _variables_per(d):
    X = d[["PTS", "AST", "PF", "FG%", "FT%", "TSP", "FTr"]].astype(float).copy()
    g = d["G"].astype(float).where(d["G"] > 0)
    X["WS_G"], X["OWS_G"], X["DWS_G"] = d["WS"] / g, d["OWS"] / g, d["DWS"] / g
    # Respecto a su temporada, igual que el PER (que siempre tiene media 15)
    X = X.groupby(d["Season"]).transform(lambda s: (s - s.mean()) / (s.std(ddof=0) or 1))
    return np.c_[np.ones(len(X)), X[_VARS_PER].fillna(0).values]


def estimar_ms(df):
    """Rellena MS, FDS y MG de los jugadores sin PER (antes de 1951-52) con un
    PER estimado. El modelo se ajusta con 1951-52 a 1960-61, que tienen PER
    real: en prueba se equivoca ±1,3 de PER (±0,6 de MS).
    La columna MS_est indica qué MS son estimados. El PER estimado NO se usa
    en las comparaciones (siguen solo con datos reales)."""
    df["MS_est"] = False
    # Solo con 10 partidos o más (como los del ajuste): con menos, sale ruido
    sin_per = df["PER"].isna() & df["WS"].notna() & (df["G"] >= MIN_G_ESTIMAR)
    a, b = TEMPORADAS_AJUSTE
    ajuste = df[(df["Season"] >= a) & (df["Season"] <= b) & df["PER"].notna() & (df["G"] >= 10)]
    if not sin_per.any() or len(ajuste) < 50:
        return df
    coef = np.linalg.lstsq(_variables_per(ajuste), ajuste["PER"].astype(float).values, rcond=None)[0]
    # Las variables se estandarizan con TODA la temporada (como al ajustar)
    temporadas = df[df["Season"].isin(df.loc[sin_per, "Season"].unique())]
    per = pd.Series(_variables_per(temporadas) @ coef, index=temporadas.index)[sin_per[temporadas.index]]
    i = per.index
    df.loc[i, "FDS"] = df.loc[i, "WS"] / 82 * 100 + per
    df.loc[i, "MS"] = df.loc[i, "FDS"] / 4 * 2 + 70
    df.loc[i, "MG"] = (df.loc[i, "WS"] / df.loc[i, "G"] * 100 + per) / 4 * 2 + 70
    df.loc[i, "MS_est"] = True
    return df


def modo_para(season):
    """Clásico antes de 1980-81, Moderno a partir de ahí."""
    a = anio(season)
    return "Moderno" if a is not None and a >= ANIO_MODERNO else "Clásico"


# ---------------------------------------------------------------------------
# Posiciones
# ---------------------------------------------------------------------------
def posiciones_comparables(pos):
    partes = [p.strip() for p in str(pos).replace(",", "-").split("-") if p.strip()]
    reales = set()
    for p in partes:
        reales.update(GENERICAS.get(p, [p]))
    comparables = set()
    for p in reales:
        comparables |= VECINAS.get(p, {p})
    return comparables or set(VECINAS)          # sin posición -> todas


def pos_coincide(pos_candidato, validas):
    partes = [p.strip() for p in str(pos_candidato).replace(",", "-").split("-") if p.strip()]
    reales = set()
    for p in partes:
        reales.update(GENERICAS.get(p, [p]))
    return bool(reales & validas)


# ---------------------------------------------------------------------------
# Candidatos de una temporada (sin duplicar a los traspasados)
# ---------------------------------------------------------------------------
def jugadores_temporada(df, season):
    s = df[df["Season"] == season]
    con_tot = set(s.loc[s["Tm"] == "TOT", "Name"])
    # Si un jugador tiene fila TOT, nos quedamos solo con esa
    return s[(s["Tm"] == "TOT") | (~s["Name"].isin(con_tot))]


def min_partidos(temporada, min_g=MIN_G):
    """Partidos mínimos exigidos en una temporada. Si la temporada es corta o
    está a medias (p. ej. en diciembre nadie tiene 40 partidos), se exige la
    misma proporción: 40 de 82 -> 12 si el que más ha jugado lleva 25."""
    maximo = temporada["G"].max()
    if pd.isna(maximo) or maximo >= 82:
        return min_g
    return max(1, int(round(maximo * min_g / 82)))


def referencia_temporada(df, season, min_g=MIN_G, min_mp=MIN_MP):
    """Jugadores 'normales' de una temporada (con minutos de verdad), que sirven
    de referencia para la media y la desviación de los z-scores. En las
    temporadas sin minutos registrados (antes de 1951-52) se usan todos."""
    s = jugadores_temporada(df, season)
    ref = s[(s["G"] >= min_partidos(s, min_g)) & (s["MP"] >= min_mp)]
    return ref if len(ref) >= 10 else s


def equipos_jugador_actual(df, nombre, season):
    """Para un traspasado (TOT) devuelve 'ATL/SAC', si no el propio equipo."""
    s = df[(df["Season"] == season) & (df["Name"] == nombre) & (df["Tm"] != "TOT")]
    return "/".join(s["Tm"].tolist()) or tr("Varios")


# ---------------------------------------------------------------------------
# Comparación (tu método: z-score + similitud del coseno)
# ---------------------------------------------------------------------------
def comparar(df, player_id, season_actual, modo=None, top=10,
             min_g=MIN_G, min_mp=MIN_MP, filtrar_posicion=True):
    filas = df[df["Id"] == player_id]
    if filas.empty:
        raise ValueError(tr("No se encontró el jugador: {id}").format(id=player_id))
    jugador = filas.iloc[0]

    modo = modo or modo_para(jugador["Season"])
    if modo == "Moderno" and (jugador["Anio"] or 0) < ANIO_MODERNO:
        raise ValueError(tr("El modo Moderno solo está disponible desde 1980-81."))
    stats = CLASSIC_STATS if modo == "Clásico" else MODERN_STATS

    # Solo las estadísticas que el jugador histórico tiene de verdad
    usadas = [c for c in stats if c in df.columns and pd.notna(jugador[c])]
    if len(usadas) < MIN_STATS:
        raise ValueError(tr("No hay suficientes estadísticas de este jugador para compararlo."))

    # El propio jugador también es candidato: si se compara una temporada
    # consigo misma, cada jugador debe salir como su propio equivalente (100 %).
    cand = jugadores_temporada(df, season_actual)
    min_g_actual = min_partidos(cand, min_g)
    cand = cand[(cand["G"] >= min_g_actual) & (cand["MP"].fillna(min_mp) >= min_mp)]
    validas = posiciones_comparables(jugador["Pos"])
    if filtrar_posicion and str(jugador["Pos"]).strip():
        cand = cand[cand["Pos"].map(lambda p: pos_coincide(p, validas))]
    if cand.empty:
        raise ValueError(tr("No hay jugadores en {temporada} con esos filtros.").format(temporada=season_actual))

    # Candidatos: z-score respecto a TODA la liga de la temporada actual (no
    # solo a los de su posición), igual que el histórico con la suya. Así las
    # dos escalas son la misma y un jugador comparado consigo mismo da 100 %.
    ref_actual = referencia_temporada(df, season_actual, min_g, min_mp)
    ref_act = ref_actual[usadas].astype(float)
    media = ref_act.mean().values
    desv = ref_act.std(ddof=0).replace(0, 1).fillna(1).values    # igual que StandardScaler
    X = cand[usadas].astype(float)
    X = X.fillna(pd.Series(media, index=usadas))   # huecos -> media de ESA temporada
    Z = np.nan_to_num((X.values - media) / desv)

    # Jugador histórico: z-score respecto a SU temporada (un 0,457 en tiro en
    # 1961-62 se compara con lo normal en 1961-62, no con lo de hoy)
    ref_hist = referencia_temporada(df, jugador["Season"], min_g, min_mp)
    ref = ref_hist[usadas].astype(float)
    media_h = ref.mean().values
    desv_h = ref.std(ddof=0).replace(0, 1).fillna(1).values
    media_h = np.where(np.isnan(media_h), media, media_h)
    z_hist = np.nan_to_num((jugador[usadas].astype(float).values - media_h) / desv_h)

    normas = np.linalg.norm(Z, axis=1) * np.linalg.norm(z_hist)
    sim = np.where(normas > 0, Z @ z_hist / np.where(normas > 0, normas, 1), 0)

    res = cand[["Id", "Name", "Season", "Tm", "Pos", "G", "MP", "MS", "MS_est"]].copy()
    res["Estilo"] = 100 * sim                     # parecido solo con las estadísticas

    # Ajustes: posición y nivel. El nivel es el MS dentro de su temporada (un
    # 93 de 1987 y un 93 de hoy son igual de buenos; y en una temporada a medias
    # todos los MS salen más bajos porque aún no han sumado Win Shares).
    pen_pos = PENAL_POSICION * np.abs(cand["PosNum"].values - jugador["PosNum"])
    z_h = _z_ms([jugador["MS"]], ref_hist["MS"])[0]
    pen_ms = np.minimum(PENAL_MS * np.abs(_z_ms(cand["MS"].values, ref_actual["MS"]) - z_h), PENAL_MS_MAX)
    res["Pen. posición"] = np.nan_to_num(pen_pos)
    res["Pen. MS"] = np.nan_to_num(pen_ms)
    res["Similitud"] = np.clip(res["Estilo"] - res["Pen. posición"] - res["Pen. MS"], 0, 100)

    # "Por qué se parece": las 3 estadísticas más cercanas en z-score
    dif = np.abs(Z - z_hist)
    res["Parecido en"] = [", ".join(np.array(usadas)[np.argsort(d)[:3]]) for d in dif]

    res = res.sort_values("Similitud", ascending=False).head(top).reset_index(drop=True)
    res["Equipo"] = [equipos_jugador_actual(df, n, season_actual) if t == "TOT" else t
                     for n, t in zip(res["Name"], res["Tm"])]
    info = {"modo": modo, "stats_usadas": usadas, "posiciones": sorted(validas),
            "jugador": jugador, "min_g": min_g_actual, "min_mp": min_mp}
    return res, info


# ---------------------------------------------------------------------------
# Rol (z-scores dentro de su temporada)
# ---------------------------------------------------------------------------
def calcular_rol(df, player_id, n=2):
    filas = df[df["Id"] == player_id]
    if filas.empty:
        raise ValueError(tr("No se encontró el jugador: {id}").format(id=player_id))
    jugador = filas.iloc[0]
    # Cada jugador una sola vez (los traspasados con su fila TOT)
    temporada = jugadores_temporada(df, jugador["Season"])
    temporada = temporada[temporada["G"] >= 10]
    if player_id not in set(temporada["Id"]):
        temporada = pd.concat([temporada, filas])

    puntuaciones = {}
    for rol, cols in ROLES.items():
        zs = []
        for c in cols:
            if c not in df.columns or pd.isna(jugador[c]):
                continue
            col = temporada[c].astype(float)
            sd = col.std()
            if sd and not np.isnan(sd):
                zs.append((float(jugador[c]) - col.mean()) / sd)
        if zs:
            puntuaciones[rol] = float(np.mean(zs))
    if not puntuaciones:
        return [], {}
    orden = sorted(puntuaciones, key=puntuaciones.get, reverse=True)
    return orden[:n], puntuaciones


# ---------------------------------------------------------------------------
# Equipos históricos (modo NBA 2K)
# ---------------------------------------------------------------------------
def temporadas_disponibles(df):
    return sorted(df["Season"].unique())


def equipos_temporada(df, season):
    s = df[(df["Season"] == season) & (df["Tm"] != "TOT")]
    return sorted(set(zip(s["Tm"], s["Equipo"])))


def plantilla(df, team, season):
    p = df[(df["Season"] == season) & (df["Tm"] == team)].copy()
    orden = "MP_tot" if "MP_tot" in p.columns and p["MP_tot"].notna().any() else "G"
    return p.sort_values([orden, "G"], ascending=False)


def equipo_a_actual(df, team, season, season_actual, por_jugador=3, min_g_hist=1):
    """Para cada jugador de la plantilla histórica, sus equivalentes actuales.

    Evita repetir: si dos históricos tienen el mismo mejor equivalente, al
    segundo se le asigna el siguiente libre (para poder crear la plantilla
    en 2K sin jugadores duplicados).
    """
    usados = set()
    filas = []
    for _, j in plantilla(df, team, season).iterrows():
        fila = {"Id": j["Id"], "Jugador": j["Name"], "Pos": j["Pos"], "G": j["G"],
                "MP": j["MP"], "MS": j["MS"], "MS_est": bool(j.get("MS_est", False)),
                "HOF": bool(j.get("HOF", False)),
                "Equivalente": "", "Equipo actual": "", "Similitud": np.nan,
                "Alternativas": "", "Nota": ""}
        if j["G"] < min_g_hist:
            fila["Nota"] = tr("Muy pocos partidos")
        try:
            res, _ = comparar(df, j["Id"], season_actual, top=por_jugador + 10)
            libres = res[~res["Id"].isin(usados)]
            if not libres.empty:
                mejor = libres.iloc[0]
                usados.add(mejor["Id"])
                fila.update({"Equivalente": mejor["Name"], "Equipo actual": mejor["Equipo"],
                             "Similitud": mejor["Similitud"]})
                fila["Alternativas"] = ", ".join(libres["Name"].iloc[1:por_jugador + 1])
        except ValueError as e:
            fila["Nota"] = str(e)
        if j["G"] < 10 and not fila["Nota"]:
            fila["Nota"] = tr("Pocos partidos")
        filas.append(fila)
    return pd.DataFrame(filas)
