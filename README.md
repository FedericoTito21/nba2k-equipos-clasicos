# NBA 2K · Equipos Clásicos

Aplicación de escritorio que encuentra el **equivalente actual de cada jugador histórico** de la NBA para recrear plantillas clásicas en NBA 2K (por ejemplo, los New York Knicks de 1957-58).

Trabaja sobre una **base de datos SQLite** con más de 22.000 temporadas de jugador, desde 1948-49 hasta la actualidad, y compara a los jugadores con **estadística** (z-scores y similitud del coseno).

## ⬇️ Descargar (Windows)

1. Descarga **[NBA2K-Equipos-Clasicos.exe](https://github.com/FedericoTito21/nba2k-equipos-clasicos/releases/latest/download/NBA2K-Equipos-Clasicos.exe)**, que también está en [Releases](https://github.com/FedericoTito21/nba2k-equipos-clasicos/releases/latest).
2. Ábrelo y listo. No hay que instalar nada ni tener Python: los datos van dentro del propio programa y se actualizan solos.

> Si Windows muestra «Windows protegió su PC», pulsa **Más información → Ejecutar de todas formas**. Sale porque el programa no está firmado digitalmente.

## Qué hace

- **Inglés y español**: el programa se abre en inglés y se puede cambiar a español desde el selector de arriba a la derecha (se recuerda para la próxima vez). Los textos están en `idioma.py`.

- **Equipo histórico**: eliges una temporada y un equipo, y para cada jugador te da su valoración (MS), su equivalente actual, alternativas y el porcentaje de parecido. No repite equivalentes dentro de un mismo equipo. Se puede exportar a CSV.
- **Jugador**: compara un jugador concreto con los de la temporada que elijas, te dice en qué estadísticas se parece más y calcula su rol (tirador, anotador, defensor…).
- **Datos siempre al día**: al abrirse (como mucho una vez cada 12 horas) descarga en segundo plano de Basketball-Reference la temporada en curso, la anterior y las que falten o estén incompletas. También hay un botón «Actualizar datos». No hace falta recompilar: el `.exe` guarda la copia actualizada en `%LOCALAPPDATA%\NBA2K Equipos Clasicos`.
- **Consultas**: rankings sacados con SQL (mejores temporadas de la historia, plantillas con más Hall of Fame, evolución del triple…). El SQL se ve al lado y **se puede editar**: escribe tu consulta, ejecútala con Ctrl+Enter y guárdala con un nombre (sale con ★). Se ejecutan en solo lectura, así que no pueden cambiar los datos; «Tablas y columnas» enseña qué hay en la base de datos. Tus consultas se guardan en `mis_consultas.json` (en `%LOCALAPPDATA%\NBA2K Equipos Clasicos`), aparte de los datos.

## Base de datos

Modelo relacional normalizado ([`schema.sql`](schema.sql)):

```
equipos (codigo PK, nombre)
jugadores (id PK, bref_id UNIQUE, nombre_base, nombre, hof)
temporadas (temporada PK, anio, era)
estadisticas (id PK, jugador_id FK, temporada FK, equipo FK, g, pts, trb, ast, per, ws, …)
```

- **Cada jugador se identifica por su código de Basketball-Reference** (`bref_id`), no por el nombre: hay padres e hijos que se llaman igual (Mike Dunleavy) y homónimos (Bobby Jones). Si dos jugadores se llaman igual, se muestran con su año de debut: «Mike Dunleavy (1976)» y «Mike Dunleavy (2002)».
- **Claves foráneas e índices**: el índice `(temporada, equipo)` hace que sacar una plantilla sea inmediato.
- **Vista `v_estadisticas`**: une las cuatro tablas y **calcula en SQL las métricas propias** (MS, FDS, MG, PPR…), así nunca se desincronizan de los datos.
- **Escritura en una transacción** (`nba_db.guardar`): al actualizar una temporada se borra y se vuelve a insertar entera. Si algo falla, no se guarda nada.
- **Consultas** con `JOIN`, `GROUP BY` / `HAVING`, subconsultas `NOT EXISTS`, CTE (`WITH`) y funciones de ventana (`ROW_NUMBER() OVER (PARTITION BY …)`).
## Cómo compara a los jugadores

1. Elige las estadísticas según la era: **Clásico** (antes de 1980-81: FG%, TS%, WS, PER…) o **Moderno** (24 estadísticas avanzadas). Solo usa las que el jugador histórico tiene de verdad, porque en 1958 no se contaban ni robos ni tapones.
2. Filtra los candidatos de la temporada actual por posición (y las contiguas), partidos y minutos. Si la temporada está a medias, los partidos mínimos se ajustan en proporción (40 de 82).
3. Estandariza cada estadística con **z-score** respecto a la temporada de cada jugador: el histórico con la suya y los candidatos con la actual. Así un 0,500 en tiro de 1958 se compara con lo normal en 1958 y no con lo de hoy.
4. Calcula el parecido de estilo con la **similitud del coseno** entre los vectores (NumPy).
5. Le resta dos ajustes, para que no salgan parecidos jugadores de posición o nivel muy distintos:
   - **Posición**: −6 por cada puesto de diferencia (PG=1 … C=5). La posición es la media entre la de esa temporada y la de toda su carrera, porque Basketball-Reference cambia la etiqueta según el año (Kyrie Irving sale de SG en Dallas).
   - **Nivel**: −4 por cada desviación típica de diferencia de MS dentro de su temporada, con un máximo de −20 (un 93 contra un 73 resta 20; un 93 contra un 88, unos 6). Se mide dentro de cada temporada para que una temporada a medias, con los MS aún bajos, no salga perjudicada.

   La pestaña «Jugador» muestra el estilo, lo que resta cada ajuste y la similitud final.

## Tecnologías

Python · **SQLite / SQL** · pandas · NumPy · Tkinter · PyInstaller

## Estructura

| Archivo | Qué hace |
| --- | --- |
| `schema.sql` | Tablas, claves, índices y la vista con las métricas |
| `nba_db.py` | Acceso a la base de datos: crear, guardar, leer y consultas |
| `nba_core.py` | Lógica: comparación, rol y conversión de equipos |
| `nba_gui.py` | Interfaz de escritorio (Tkinter) |
| `idioma.py` | Textos en inglés y español (`tr()`) e idioma elegido |
| `actualizar_datos.py` | Descarga temporadas de Basketball-Reference y las guarda en la base de datos |
| `limpiar_datos.py` | Importa y limpia el Excel original (`NBAStats.xlsx`) |
| `compilar.bat` | Genera el `.exe` con los datos dentro |

## Ejecutar desde el código

Los datos no van en el repositorio (vienen de [Basketball-Reference](https://www.basketball-reference.com)), así que primero se crea la base de datos:

```bash
pip install -r requirements.txt
python actualizar_datos.py      # crea nba.db y descarga todas las temporadas (~15 min)
python nba_gui.py
```

- Sin argumentos rellena las temporadas que falten y refresca siempre las dos últimas (la que está en curso cambia cada día). La marca de Hall of Fame se saca del `*` de Basketball-Reference.
- Para actualizar solo una temporada: `python actualizar_datos.py 2026` (2026 = 2025-26).
- Para crear el `.exe`, que lleva los datos dentro y no necesita Python: `compilar.bat`.

## Fórmulas (las del Excel original)

- PPR, RPR, APR, SPR, BPR = totales / 82
- FDS = WS / 82 × 100 + PER
- **MS = FDS / 4 × 2 + 70** (valoración general)
- MG = ((WS / G × 100 + PER) / 4 × 2) + 70

**Antes de 1951-52** no se apuntaban los minutos jugados, así que no hay PER y el MS no se puede calcular tal cual. Para esas temporadas se usa un **PER estimado** con lo que sí existe (puntos, asistencias, faltas, FG%, TS%, tiros libres y Win Shares por partido, todo relativo a su temporada). El modelo se ajusta con 1951-52 a 1960-61, que tienen PER real: se equivoca de media ±1,3 de PER (±0,6 de MS). Esos MS salen con «≈» delante, solo se calculan con 10 partidos o más y el PER estimado no se usa para comparar jugadores.

## ☕ Apoya el proyecto

El programa es gratis. Si te resulta útil y quieres apoyar que siga mejorándolo, puedes invitarme a un café en **[Ko-fi](https://ko-fi.com/federicotito)**. ¡Gracias!

## Fuente de los datos

Los datos son de [Basketball-Reference.com](https://www.basketball-reference.com). Este es un proyecto independiente y sin ánimo de lucro, sin relación con la NBA, 2K ni Sports Reference.

## Autor

Federico Mathias
