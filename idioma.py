"""
idioma.py
---------
Idioma de la interfaz. El programa está escrito en castellano y por defecto
se muestra en inglés: cada texto visible pasa por tr("texto en castellano"),
que devuelve su traducción si el idioma elegido es el inglés.

    tr("Convertir equipo")                     -> "Convert team"
    tr("Calculando {equipo}…").format(...)     -> plantillas con huecos

La elección se guarda en config.json, en la carpeta del usuario.
"""
import json
import os

IDIOMAS = {"en": "English", "es": "Español"}
POR_DEFECTO = "en"
_actual = POR_DEFECTO


def tr(texto):
    """Texto en el idioma actual (si falta la traducción, sale en castellano)."""
    if _actual == "es":
        return texto
    return EN.get(texto, texto)


def actual():
    return _actual


def cambiar(codigo):
    global _actual
    _actual = codigo if codigo in IDIOMAS else POR_DEFECTO


def miles(n):
    """1234 -> '1,234' en inglés y '1.234' en castellano."""
    texto = f"{int(n):,}"
    return texto if _actual == "en" else texto.replace(",", ".")


def formato_csv():
    """(separador, decimal) que abre bien Excel en cada idioma."""
    return (",", ".") if _actual == "en" else (";", ",")


# ---------------------------------------------------------------------------
# Preferencia guardada
# ---------------------------------------------------------------------------
def _ruta_config(carpeta):
    return os.path.join(carpeta, "config.json")


def cargar_preferencia(carpeta):
    """Lee el idioma guardado (si no hay, inglés) y lo aplica."""
    try:
        with open(_ruta_config(carpeta), encoding="utf-8") as f:
            cambiar(json.load(f).get("idioma", POR_DEFECTO))
    except (OSError, ValueError, AttributeError):
        cambiar(POR_DEFECTO)
    return _actual


def guardar_preferencia(carpeta, codigo):
    cambiar(codigo)
    ruta = _ruta_config(carpeta)
    try:
        with open(ruta, encoding="utf-8") as f:
            datos = json.load(f)
        if not isinstance(datos, dict):
            datos = {}
    except (OSError, ValueError):
        datos = {}
    datos["idioma"] = _actual
    os.makedirs(carpeta, exist_ok=True)
    temporal = ruta + ".tmp"
    with open(temporal, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
    os.replace(temporal, ruta)


# ---------------------------------------------------------------------------
# Traducciones al inglés (clave = texto en castellano, tal cual en el código)
# ---------------------------------------------------------------------------
EN = {
    'NBA 2K · Equipos Clásicos':
        'NBA 2K · Classic Teams',
    'Puedes usar :temporada (la temporada elegida arriba). Los nombres con símbolos van entre comillas dobles: "FG%", "3P", "WS/48".\nLa vista v_estadisticas ya une las tablas y trae las métricas (MS, FDS, MG…).\n\n':
        'You can use :temporada (the season chosen above). Names with symbols go in double quotes: "FG%", "3P", "WS/48".\nThe v_estadisticas view already joins the tables and includes the metrics (MS, FDS, MG…).\n\n',
    'Buscando datos nuevos en Basketball-Reference…':
        'Checking Basketball-Reference for new data…',
    '  ·  ≈ = MS estimado (antes de 1951-52 no se apuntaban los minutos)':
        "  ·  ≈ = estimated MS (minutes weren't recorded before 1951-52)",
    'Plantilla copiada al portapapeles.':
        'Roster copied to the clipboard.',
    'Nombre de la consulta:':
        'Query name:',
    'Tablas y columnas':
        'Tables and columns',
    '⟳ Actualizar datos':
        '⟳ Update data',
    'Espera a que termine la actualización de datos.':
        'Please wait until the data update finishes.',
    'No se pudo conectar con Basketball-Reference: se usan los datos guardados.':
        "Couldn't connect to Basketball-Reference: using the saved data.",
    'Los datos ya estaban al día.':
        'The data was already up to date.',
    'Elige una temporada y un equipo.':
        'Choose a season and a team.',
    'Primero convierte un equipo.':
        'Convert a team first.',
    'Sí':
        'Yes',
    'Elige un jugador histórico.':
        'Choose a historic player.',
    'Elige jugador, temporada y equipo.':
        'Choose a player, season and team.',
    'No hay estadísticas suficientes para calcular el rol.':
        "There aren't enough stats to work out the role.",
    'Ya hay una consulta del programa con ese nombre. Elige otro.':
        "There's already a built-in query with that name. Choose another one.",
    'Primero ejecuta una consulta con resultados.':
        'Run a query with results first.',
    'Similitud':
        'Similarity',
    'Datos actualizados: {temporadas}.':
        'Data updated: {temporadas}.',
    'Calculando {equipo} {temporada}…':
        'Calculating {equipo} {temporada}…',
    '{equipo} {temporada} convertido.':
        '{equipo} {temporada} converted.',
    'Exportado a {ruta}':
        'Exported to {ruta}',
    '{equipo} {temporada} → NBA 2K (comparado con {actual})':
        '{equipo} {temporada} → NBA 2K (compared with {actual})',
    'Rol':
        'Role',
    'Comparación de {jugador} lista.':
        '{jugador} comparison ready.',
    'Rol principal: {principal}\nSecundario: {secundario}\n\nPuntuación (desviaciones respecto a su temporada):\n{detalle}':
        'Main role: {principal}\nSecondary: {secundario}\n\nScore (standard deviations from his season):\n{detalle}',
    'Consulta «{nombre}» guardada.':
        'Query “{nombre}” saved.',
    'Comparar con la temporada:':
        'Compare with season:',
    '☕ Invítame a un café':
        '☕ Buy me a coffee',
    'Encuentra el equivalente actual de cada jugador histórico para recrear plantillas clásicas en NBA 2K. MS = valoración general.  ·  Datos de Basketball-Reference.com (proyecto independiente, no oficial).':
        'Find the modern equivalent of every historic player to rebuild classic rosters in NBA 2K. MS = overall rating.  ·  Data from Basketball-Reference.com (independent, unofficial project).',
    'Equipo histórico':
        'Historic team',
    'Jugador':
        'Player',
    'Consultas':
        'Queries',
    '{n} temporadas de jugador cargadas ({desde} a {hasta}).':
        '{n} player seasons loaded ({desde} to {hasta}).',
    ' ({n} temporada(s) con error.)':
        ' ({n} season(s) with errors.)',
    'Temporada':
        'Season',
    'Equipo':
        'Team',
    'Convertir equipo':
        'Convert team',
    'Exportar CSV':
        'Export CSV',
    'Copiar':
        'Copy',
    'Doble clic en un jugador para ver todos sus parecidos. No se repiten equivalentes dentro del mismo equipo. ★ = Hall of Fame.':
        "Double-click a player to see all his matches. Equivalents aren't repeated within the same team. ★ = Hall of Fame.",
    'Buscar parecidos':
        'Find matches',
    'Modo {modo} contra {actual}  ·  posiciones: {posiciones}  ·  Similitud = parecido de estilo menos posición (−{pen_pos} por puesto) y nivel de MS (hasta −{pen_ms})  ·  PJ ≥ {min_g}, MIN ≥ {min_mp}  ·  estadísticas usadas ({n}): {stats}':
        '{modo} mode vs {actual}  ·  positions: {posiciones}  ·  Similarity = style match minus position (−{pen_pos} per spot) and MS level (up to −{pen_ms})  ·  GP ≥ {min_g}, MIN ≥ {min_mp}  ·  stats used ({n}): {stats}',
    'Consulta':
        'Query',
    'Temporada (:temporada)':
        'Season (:temporada)',
    'Ejecutar':
        'Run',
    'SQL editable · Ctrl+Enter para ejecutar · solo lectura':
        'Editable SQL · Ctrl+Enter to run · read-only',
    '{consulta}: {n} filas':
        '{consulta}: {n} rows',
    '¿Borrar la consulta «{nombre}»?':
        'Delete the query “{nombre}”?',
    'No se pudieron cargar los datos (nba.db).\n\nDetalle: {error}':
        "Couldn't load the data (nba.db).\n\nDetails: {error}",
    '{equipo} {temporada}  ·  {n} jugadores  ·  MS medio de los 8 con más minutos: {ms}  ·  comparado con {actual}':
        '{equipo} {temporada}  ·  {n} players  ·  average MS of the top 8 in minutes: {ms}  ·  compared with {actual}',
    ' (estimado)':
        ' (estimated)',
    'Error en la consulta:\n\n{error}':
        'Query error:\n\n{error}',
    ' (se muestran las primeras {max}).':
        ' (showing the first {max}).',
    'Ya tienes una consulta llamada «{nombre}». ¿Quieres reemplazarla?':
        'You already have a query called “{nombre}”. Replace it?',
    'No se pudo guardar la consulta:\n\n{error}':
        "Couldn't save the query:\n\n{error}",
    'No se pudo borrar la consulta:\n\n{error}':
        "Couldn't delete the query:\n\n{error}",
    'Actualizando datos':
        'Updating data',
    'Datos descargados, pero no se pudieron cargar: {error}':
        "Data downloaded, but it couldn't be loaded: {error}",
    ' (editada)':
        ' (edited)',
    'No se pudieron actualizar los datos: {error}':
        "Couldn't update the data: {error}",
    'Varios':
        'Several',
    'El modo Moderno solo está disponible desde 1980-81.':
        'Modern mode is only available from 1980-81 on.',
    'No hay suficientes estadísticas de este jugador para compararlo.':
        "There aren't enough stats for this player to compare him.",
    'Muy pocos partidos':
        'Very few games',
    'Pocos partidos':
        'Few games',
    'No se encontró el jugador: {id}':
        'Player not found: {id}',
    'No hay jugadores en {temporada} con esos filtros.':
        'No players in {temporada} match those filters.',
    'No existe la base de datos {ruta}. Créala con actualizar_datos.py o nba_db.py.':
        "The database {ruta} doesn't exist. Create it with actualizar_datos.py or nba_db.py.",
    'Solo se pueden hacer consultas que devuelvan datos (SELECT o WITH).':
        'Only queries that return data are allowed (SELECT or WITH).',
    'Las consultas son de solo lectura: no se pueden cambiar ni borrar datos.':
        "Queries are read-only: data can't be changed or deleted.",
    'Escribe una sola consulta (sin varias separadas por «;»).':
        'Write a single query (not several separated by “;”).',
    'vista':
        'view',
    'tabla':
        'table',
    'La consulta tardaba más de {s} s y se ha parado.':
        'The query took more than {s} s and was stopped.',
    'faltan tablas en Basketball-Reference':
        'tables missing on Basketball-Reference',
    'Descargando {temporada}…':
        'Downloading {temporada}…',
    '{temporada}: {n} jugadores':
        '{temporada}: {n} players',
    '{temporada} no existe en Basketball-Reference (todavía).':
        "{temporada} isn't on Basketball-Reference (yet).",
    'Temporadas a descargar: {lista}':
        'Seasons to download: {lista}',
    'ninguna':
        'none',
    'Basketball-Reference pide esperar (429). Pausa de {s} s…':
        'Basketball-Reference asks us to wait (429). Pausing for {s} s…',
    'Hall of Fame: {n} jugadores marcados.':
        'Hall of Fame: {n} players marked.',
    ' (demasiadas peticiones: prueba más tarde).':
        ' (too many requests: try again later).',
    'Sin conexión con Basketball-Reference ({motivo}).':
        'No connection to Basketball-Reference ({motivo}).',
    'ERROR en {temporada}: {error}':
        'ERROR in {temporada}: {error}',
    'No se pudo leer el Hall of Fame: {error}':
        "Couldn't read the Hall of Fame: {error}",
    'Basketball-Reference devuelve error {codigo}':
        'Basketball-Reference returned error {codigo}',
    'Jugador (escribe para buscar)':
        'Player (type to search)',
    'Modo':
        'Mode',
    'Auto':
        'Auto',
    'Clásico':
        'Classic',
    'Moderno':
        'Modern',
    'Tirador':
        'Shooter',
    'Asistente':
        'Playmaker',
    'Anotador':
        'Scorer',
    'Reboteador':
        'Rebounder',
    'Defensor':
        'Defender',
    'Guardar como…':
        'Save as…',
    'Borrar':
        'Delete',
    'Restaurar':
        'Restore',
    '#':
        '#',
    'Pos':
        'Pos',
    'PJ':
        'GP',
    'Min':
        'Min',
    'MS':
        'MS',
    'Equivalente actual':
        'Current equivalent',
    'Alternativas':
        'Alternatives',
    'Nota':
        'Note',
    'Estilo':
        'Style',
    'Ajuste':
        'Adjustment',
    'Parecido en':
        'Similar in',
    'MS estimado':
        'Estimated MS',
    'Equipo actual':
        'Current team',
    'Mejores jugadores de la temporada':
        'Best players of the season',
    'Mejores temporadas de la historia':
        'Best seasons of all time',
    'Plantillas con más Hall of Fame':
        'Rosters with the most Hall of Famers',
    'Evolución de la liga':
        'How the league has changed',
    'Jugadores con más temporadas':
        'Players with the most seasons',
}
