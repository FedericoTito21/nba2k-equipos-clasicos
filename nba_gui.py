"""
NBA 2K · Equipos Clásicos
-------------------------
Interfaz (Tkinter). Toda la lógica está en nba_core.py.

Pestaña "Equipo histórico": eliges temporada y equipo (p. ej. 1957-58 New York
Knicks) y te dice, para cada jugador, su MS y su equivalente actual para
recrearlo en NBA 2K.

Pestaña "Jugador": la comparación de siempre, jugador a jugador, más el rol.

Pestaña "Consultas": rankings y curiosidades sacados con SQL de nba.db.

Al abrirse, si hace más de 12 horas de la última vez, descarga en segundo
plano de Basketball-Reference las dos últimas temporadas y las que falten o
estén incompletas (botón "Actualizar datos" para hacerlo a mano). No hace
falta recompilar el .exe para esto.
"""
import csv
import datetime
import queue
import threading
import tkinter as tk
import webbrowser
from tkinter import ttk, messagebox, filedialog, simpledialog

import pandas as pd

import actualizar_datos
import idioma
import nba_core as core
import nba_db
from idioma import tr

APP_TITULO = "NBA 2K · Equipos Clásicos"
VERSION = "2.1"
URL_KOFI = "https://ko-fi.com/federicotito"

# Paleta
FONDO = "#0f1115"
PANEL = "#171a21"
BORDE = "#262b36"
TEXTO = "#e8eaf0"
TEXTO_2 = "#9aa3b2"
ACENTO = "#f28c28"     # naranja balón
ACENTO_2 = "#3b82f6"
OK = "#22c55e"
AVISO = "#f59e0b"
FUENTE = "Segoe UI"
HORAS_ENTRE_ACTUALIZACIONES = 12


# ---------------------------------------------------------------------------
# Utilidades de interfaz
# ---------------------------------------------------------------------------
def estilo(root):
    s = ttk.Style(root)
    s.theme_use("clam")
    root.configure(bg=FONDO)
    s.configure(".", background=FONDO, foreground=TEXTO, fieldbackground=PANEL,
                bordercolor=BORDE, font=(FUENTE, 10))
    s.configure("TFrame", background=FONDO)
    s.configure("Panel.TFrame", background=PANEL)
    s.configure("TLabel", background=FONDO, foreground=TEXTO)
    s.configure("Panel.TLabel", background=PANEL, foreground=TEXTO)
    s.configure("Sub.TLabel", background=FONDO, foreground=TEXTO_2)
    s.configure("PanelSub.TLabel", background=PANEL, foreground=TEXTO_2)
    s.configure("Titulo.TLabel", background=FONDO, foreground=TEXTO, font=(FUENTE, 18, "bold"))
    s.configure("Seccion.TLabel", background=PANEL, foreground=ACENTO, font=(FUENTE, 10, "bold"))
    s.configure("Info.TLabel", background=FONDO, foreground=TEXTO_2, font=(FUENTE, 9))
    s.configure("Grande.TLabel", background=PANEL, foreground=OK, font=(FUENTE, 12, "bold"))

    s.configure("TButton", background=PANEL, foreground=TEXTO, bordercolor=BORDE,
                focuscolor=PANEL, padding=(12, 6))
    s.map("TButton", background=[("active", BORDE)])
    s.configure("Cafe.TButton", background=PANEL, foreground="#ffd27f", bordercolor=BORDE)
    s.map("Cafe.TButton", background=[("active", BORDE)])
    s.configure("Accion.TButton", background=ACENTO, foreground="#111", bordercolor=ACENTO,
                font=(FUENTE, 10, "bold"))
    s.map("Accion.TButton", background=[("active", "#ffa64d")])

    s.configure("TCombobox", fieldbackground=PANEL, background=PANEL, foreground=TEXTO,
                arrowcolor=TEXTO, bordercolor=BORDE, padding=4)
    s.map("TCombobox", fieldbackground=[("readonly", PANEL)],
          foreground=[("readonly", TEXTO)], selectbackground=[("readonly", PANEL)],
          selectforeground=[("readonly", TEXTO)])
    root.option_add("*TCombobox*Listbox.background", PANEL)
    root.option_add("*TCombobox*Listbox.foreground", TEXTO)
    root.option_add("*TCombobox*Listbox.selectBackground", ACENTO)
    root.option_add("*TCombobox*Listbox.selectForeground", "#111")

    s.configure("TRadiobutton", background=PANEL, foreground=TEXTO)
    s.map("TRadiobutton", background=[("active", PANEL)])

    s.configure("TNotebook", background=FONDO, borderwidth=0)
    s.configure("TNotebook.Tab", background=PANEL, foreground=TEXTO_2, padding=(18, 8),
                font=(FUENTE, 10, "bold"))
    s.map("TNotebook.Tab", background=[("selected", BORDE)],
          foreground=[("selected", ACENTO)])

    s.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXTO,
                rowheight=26, bordercolor=BORDE)
    s.configure("Treeview.Heading", background=BORDE, foreground=TEXTO,
                font=(FUENTE, 9, "bold"), relief="flat")
    s.map("Treeview", background=[("selected", ACENTO_2)], foreground=[("selected", "#fff")])
    s.configure("Vertical.TScrollbar", background=PANEL, troughcolor=FONDO, arrowcolor=TEXTO)


def tabla(padre, columnas, anchos, alto=12):
    marco = ttk.Frame(padre, style="Panel.TFrame")
    tv = ttk.Treeview(marco, columns=columnas, show="headings", height=alto)
    for col, ancho in zip(columnas, anchos):
        tv.heading(col, text=col)
        tv.column(col, width=ancho, minwidth=40,
                  anchor="w" if ancho >= 140 else "center", stretch=ancho >= 140)
    sb = ttk.Scrollbar(marco, orient="vertical", command=tv.yview)
    tv.configure(yscrollcommand=sb.set)
    tv.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    tv.tag_configure("par", background="#1b1f27")
    tv.tag_configure("aviso", foreground=AVISO)
    tv.tag_configure("hof", foreground="#facc15")
    return marco, tv


def fmt(x, dec=0, sufijo=""):
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return "—"
    return f"{x:.{dec}f}{sufijo}"


def ajuste(fila):
    """Lo que restan la posición y el nivel: «−6 pos · −2 MS»."""
    partes = [f"−{fila[c]:.0f} {t}" for c, t in (("Pen. posición", "pos"), ("Pen. MS", "MS"))
              if fila[c] >= 0.5]
    return " · ".join(partes)


def fmt_ms(fila, dec=1):
    """MS con «≈» delante si es estimado (antes de 1951-52 no hay PER)."""
    texto = fmt(fila["MS"], dec)
    return "≈" + texto if fila.get("MS_est", False) and texto != "—" else texto


# ---------------------------------------------------------------------------
# Aplicación
# ---------------------------------------------------------------------------
class App:
    def __init__(self, root, df, con, actualizar_al_abrir=True, pestana=0):
        global APP_TITULO
        APP_TITULO = tr("NBA 2K · Equipos Clásicos")
        self.root = root
        self.df = df
        self.con = con
        self.temporadas = core.temporadas_disponibles(df)
        self.ultimo_equipo = None   # DataFrame del último equipo convertido

        root.title(APP_TITULO)
        root.geometry("1180x760")
        root.minsize(980, 620)
        estilo(root)

        # Cabecera
        cab = ttk.Frame(root)
        cab.pack(fill="x", padx=20, pady=(16, 6))
        ttk.Label(cab, text="🏀 " + APP_TITULO, style="Titulo.TLabel").pack(side="left")
        der = ttk.Frame(cab)
        der.pack(side="right")
        ttk.Label(der, text=tr("Comparar con la temporada:"), style="Sub.TLabel").pack(side="left", padx=(0, 6))
        self.cb_actual = ttk.Combobox(der, values=self.temporadas[::-1], width=10, state="readonly")
        self.cb_actual.set(self.temporadas[-1])
        self.cb_actual.pack(side="left")
        self.btn_actualizar = ttk.Button(der, text=tr("⟳ Actualizar datos"),
                                         command=lambda: self.iniciar_actualizacion(manual=True))
        self.btn_actualizar.pack(side="left", padx=(10, 0))
        ttk.Button(der, text=tr("☕ Invítame a un café"), style="Cafe.TButton",
                   command=lambda: webbrowser.open(URL_KOFI)).pack(side="left", padx=(8, 0))
        # Idioma (se guarda y se rehace la ventana)
        self.cb_idioma = ttk.Combobox(der, values=list(idioma.IDIOMAS.values()), width=8,
                                      state="readonly")
        self.cb_idioma.set(idioma.IDIOMAS[idioma.actual()])
        self.cb_idioma.pack(side="left", padx=(8, 0))
        self.cb_idioma.bind("<<ComboboxSelected>>", self.cambiar_idioma)

        ttk.Label(root, style="Info.TLabel",
                  text=tr("Encuentra el equivalente actual de cada jugador histórico para recrear "
                          "plantillas clásicas en NBA 2K. MS = valoración general.  ·  Datos de "
                          "Basketball-Reference.com (proyecto independiente, no oficial).")).pack(
            anchor="w", padx=22, pady=(0, 8))

        nb = ttk.Notebook(root)
        nb.pack(fill="both", expand=True, padx=20, pady=(0, 6))
        self.nb = nb
        self.tab_equipo = ttk.Frame(nb)
        self.tab_jugador = ttk.Frame(nb)
        self.tab_consultas = ttk.Frame(nb)
        nb.add(self.tab_equipo, text=f"  {tr('Equipo histórico')}  ")
        nb.add(self.tab_jugador, text=f"  {tr('Jugador')}  ")
        nb.add(self.tab_consultas, text=f"  {tr('Consultas')}  ")

        self.construir_equipo()
        self.construir_jugador()

        self.estado = tk.StringVar(value=tr("{n} temporadas de jugador cargadas ({desde} a {hasta}).").format(
            n=idioma.miles(len(df)), desde=self.temporadas[0], hasta=self.temporadas[-1]))
        ttk.Label(root, textvariable=self.estado, style="Info.TLabel").pack(
            anchor="w", padx=22, pady=(0, 10))
        self.construir_consultas()

        # Actualización de datos en segundo plano
        self.cola = queue.Queue()
        self.hilo = None
        self.manual = False
        self._auto = root.after(1500, self.actualizar_auto) if actualizar_al_abrir else None
        self.nb.select(pestana)

    def cambiar_idioma(self, _evt=None):
        codigo = {v: k for k, v in idioma.IDIOMAS.items()}[self.cb_idioma.get()]
        if codigo == idioma.actual():
            return
        if self.hilo is not None and self.hilo.is_alive():
            messagebox.showinfo(APP_TITULO, tr("Espera a que termine la actualización de datos."))
            self.cb_idioma.set(idioma.IDIOMAS[idioma.actual()])
            return
        try:
            idioma.guardar_preferencia(nba_db.carpeta_usuario(), codigo)
        except OSError:
            idioma.cambiar(codigo)           # si no se puede guardar, al menos se cambia ahora
        # Se rehace la ventana entera en el idioma nuevo, con los mismos datos
        if self._auto:
            self.root.after_cancel(self._auto)
        pestana = self.nb.index(self.nb.select())
        for w in self.root.winfo_children():
            w.destroy()
        App(self.root, self.df, self.con, actualizar_al_abrir=False, pestana=pestana)

    # ------------------------------------------------------------ Actualización
    def actualizar_auto(self):
        """Al abrir: si hace más de 12 h de la última actualización, se busca."""
        ultima = nba_db.leer_meta(self.con, "ultima_actualizacion")
        try:
            if ultima and (datetime.datetime.now() - datetime.datetime.fromisoformat(ultima)
                           < datetime.timedelta(hours=HORAS_ENTRE_ACTUALIZACIONES)):
                return
        except ValueError:
            pass
        self.iniciar_actualizacion(manual=False)

    def iniciar_actualizacion(self, manual=True):
        if self.hilo is not None and self.hilo.is_alive():
            return
        self.manual = manual
        self.btn_actualizar.state(["disabled"])
        self.estado.set(tr("Buscando datos nuevos en Basketball-Reference…"))
        self.hilo = threading.Thread(target=self._hilo_actualizar, daemon=True)
        self.hilo.start()
        self.root.after(300, self._revisar_cola)

    def _hilo_actualizar(self):
        # Este hilo NO toca la interfaz (Tkinter no lo permite): solo manda
        # mensajes por la cola, que lee _revisar_cola desde el hilo principal.
        try:
            ruta = nba_db.ruta_bd_escribible()
            hechas, errores = actualizar_datos.actualizar(
                ruta, aviso=lambda m: self.cola.put(("aviso", m)))
            self.cola.put(("fin", ruta, hechas, errores))
        except Exception as e:
            self.cola.put(("error", str(e)))

    def _revisar_cola(self):
        try:
            while True:
                msg = self.cola.get_nowait()
                if msg[0] == "aviso":
                    self.estado.set(tr("Actualizando datos") + " · " + str(msg[1]).strip())
                elif msg[0] == "fin":
                    self._terminar_actualizacion(*msg[1:])
                    return
                else:
                    self._avisar_fin(tr("No se pudieron actualizar los datos: {error}").format(error=msg[1]),
                                    error=True)
                    return
        except queue.Empty:
            pass
        self.root.after(300, self._revisar_cola)

    def _terminar_actualizacion(self, ruta, hechas, errores):
        if hechas:
            try:
                con = nba_db.conectar(ruta)
                df = core.cargar(con)
            except Exception as e:
                self._avisar_fin(tr("Datos descargados, pero no se pudieron cargar: {error}").format(error=e),
                                 error=True)
                return
            self.con.close()
            self.con, self.df = con, df
            self._refrescar_listas()
            texto = tr("Datos actualizados: {temporadas}.").format(temporadas=", ".join(hechas))
            if errores:
                texto += tr(" ({n} temporada(s) con error.)").format(n=errores)
        elif errores:
            texto = tr("No se pudo conectar con Basketball-Reference: se usan los datos guardados.")
        else:
            texto = tr("Los datos ya estaban al día.")
        self._avisar_fin(texto, error=bool(errores) and not hechas)

    def _avisar_fin(self, texto, error=False):
        self.btn_actualizar.state(["!disabled"])
        self.estado.set(texto)
        if self.manual:      # al abrir el programa no se molesta con ventanas
            (messagebox.showwarning if error else messagebox.showinfo)(APP_TITULO, texto)

    def _refrescar_listas(self):
        """Tras cargar datos nuevos, actualiza las listas de temporadas y jugadores
        sin perder lo que el usuario tenía elegido."""
        ultima_antes = self.temporadas[-1]
        self.temporadas = core.temporadas_disponibles(self.df)
        for cb in (self.cb_actual, self.cb_cons_temp):
            elegida = cb.get()
            cb["values"] = self.temporadas[::-1]
            if elegida == ultima_antes or elegida not in self.temporadas:
                cb.set(self.temporadas[-1])
        self.cb_eq_temp["values"] = self.temporadas
        self.jugadores = sorted(self.df["Name"].unique())
        self.cb_jugador["values"] = self.jugadores

    # ------------------------------------------------------------------ Equipo
    def construir_equipo(self):
        t = self.tab_equipo
        barra = ttk.Frame(t, style="Panel.TFrame", padding=14)
        barra.pack(fill="x", pady=(10, 8))

        ttk.Label(barra, text=tr("Temporada"), style="PanelSub.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(barra, text=tr("Equipo"), style="PanelSub.TLabel").grid(row=0, column=1, sticky="w", padx=(12, 0))
        self.cb_eq_temp = ttk.Combobox(barra, values=self.temporadas, width=10, state="readonly")
        self.cb_eq_temp.grid(row=1, column=0, sticky="w")
        self.cb_eq_equipo = ttk.Combobox(barra, width=34, state="readonly")
        self.cb_eq_equipo.grid(row=1, column=1, sticky="w", padx=(12, 0))
        ttk.Button(barra, text=tr("Convertir equipo"), style="Accion.TButton",
                   command=self.convertir_equipo).grid(row=1, column=2, padx=(14, 0))
        ttk.Button(barra, text=tr("Exportar CSV"), command=self.exportar).grid(row=1, column=3, padx=(8, 0))
        ttk.Button(barra, text=tr("Copiar"), command=self.copiar).grid(row=1, column=4, padx=(8, 0))

        self.cb_eq_temp.bind("<<ComboboxSelected>>", self.actualizar_equipos)
        if "1957-58" in self.temporadas:
            self.cb_eq_temp.set("1957-58")
            self.actualizar_equipos()
            self.seleccionar_equipo("NYK")

        self.lbl_equipo = ttk.Label(t, text="", style="Sub.TLabel")
        self.lbl_equipo.pack(anchor="w", pady=(0, 6))

        cols = tuple(tr(c) for c in ("Jugador", "Pos", "PJ", "Min", "MS", "Equivalente actual",
                                     "Equipo", "Similitud", "Alternativas", "Nota"))
        anchos = (170, 45, 40, 50, 55, 165, 115, 75, 240, 140)
        marco, self.tv_equipo = tabla(t, cols, anchos, alto=14)
        marco.pack(fill="both", expand=True)
        self.tv_equipo.bind("<Double-1>", self.abrir_jugador_desde_equipo)
        ttk.Label(t, style="Info.TLabel",
                  text=tr("Doble clic en un jugador para ver todos sus parecidos. "
                          "No se repiten equivalentes dentro del mismo equipo. ★ = Hall of Fame.")).pack(
            anchor="w", pady=(6, 0))

    def actualizar_equipos(self, _evt=None):
        equipos = core.equipos_temporada(self.df, self.cb_eq_temp.get())
        self._equipos = equipos
        self.cb_eq_equipo["values"] = [f"{nombre} ({cod})" for cod, nombre in equipos]
        self.cb_eq_equipo.set("")

    def seleccionar_equipo(self, codigo):
        for i, (cod, _n) in enumerate(self._equipos):
            if cod == codigo:
                self.cb_eq_equipo.current(i)

    def convertir_equipo(self):
        temporada = self.cb_eq_temp.get()
        idx = self.cb_eq_equipo.current()
        if not temporada or idx < 0:
            messagebox.showinfo(APP_TITULO, tr("Elige una temporada y un equipo."))
            return
        codigo, nombre = self._equipos[idx]
        actual = self.cb_actual.get()
        self.estado.set(tr("Calculando {equipo} {temporada}…").format(equipo=nombre, temporada=temporada))
        self.root.config(cursor="watch")
        self.root.update_idletasks()
        try:
            res = core.equipo_a_actual(self.df, codigo, temporada, actual)
        finally:
            self.root.config(cursor="")
        self.ultimo_equipo = res.assign(Temporada=temporada, EquipoHist=nombre, Comparado=actual)

        tv = self.tv_equipo
        tv.delete(*tv.get_children())
        for i, r in res.iterrows():
            tags = ["par"] if i % 2 else []
            if r["Nota"]:
                tags.append("aviso")
            nombre_j = ("★ " if r["HOF"] else "") + r["Jugador"]
            tv.insert("", "end", iid=r["Id"], tags=tags, values=(
                nombre_j, r["Pos"], fmt(r["G"]), fmt(r["MP"], 1), fmt_ms(r),
                r["Equivalente"] or "—", r["Equipo actual"] or "—", fmt(r["Similitud"], 0, " %"),
                r["Alternativas"], r["Nota"]))
        ms_medio = res.head(8)["MS"].mean() if len(res) else None
        aprox = "≈" if len(res) and res.head(8)["MS_est"].any() else ""
        nota = (tr("  ·  ≈ = MS estimado (antes de 1951-52 no se apuntaban los minutos)")
                if len(res) and res["MS_est"].any() else "")
        self.lbl_equipo.config(
            text=tr("{equipo} {temporada}  ·  {n} jugadores  ·  MS medio de los 8 con más minutos: "
                    "{ms}  ·  comparado con {actual}").format(
                equipo=nombre, temporada=temporada, n=len(res), ms=aprox + fmt(ms_medio, 1),
                actual=actual) + nota)
        self.estado.set(tr("{equipo} {temporada} convertido.").format(equipo=nombre, temporada=temporada))

    def abrir_jugador_desde_equipo(self, _evt=None):
        sel = self.tv_equipo.selection()
        if not sel:
            return
        fila = self.df[self.df["Id"] == sel[0]].iloc[0]
        self.nb.select(self.tab_jugador)
        self.cb_jugador.set(fila["Name"])
        self.al_elegir_jugador()
        self.cb_temp.set(fila["Season"])
        self.al_elegir_temporada()
        self.cb_equipo.set(fila["Tm"])
        self.buscar()

    def exportar(self):
        if self.ultimo_equipo is None:
            messagebox.showinfo(APP_TITULO, tr("Primero convierte un equipo."))
            return
        r = self.ultimo_equipo
        sugerido = f"{r['EquipoHist'].iloc[0]} {r['Temporada'].iloc[0]}.csv".replace("/", "-")
        ruta = filedialog.asksaveasfilename(defaultextension=".csv", initialfile=sugerido,
                                            filetypes=[("CSV", "*.csv")])
        if not ruta:
            return
        cols = ["Jugador", "Pos", "G", "MP", "MS", "MS_est", "Equivalente", "Equipo actual",
                "Similitud", "Alternativas", "Nota"]
        salida = r[cols].copy()
        salida["MS"] = salida["MS"].round(1)
        salida["MS_est"] = salida["MS_est"].map({True: tr("Sí"), False: ""})
        salida["Similitud"] = salida["Similitud"].round(0)
        nombres = {"G": "PJ", "MP": "Min", "MS_est": "MS estimado", "Equivalente": "Equivalente actual"}
        salida = salida.rename(columns={c: tr(nombres.get(c, c)) for c in salida.columns})
        sep, decimal = idioma.formato_csv()
        salida.to_csv(ruta, index=False, sep=sep, encoding="utf-8-sig", decimal=decimal,
                      quoting=csv.QUOTE_MINIMAL)
        self.estado.set(tr("Exportado a {ruta}").format(ruta=ruta))

    def copiar(self):
        if self.ultimo_equipo is None:
            messagebox.showinfo(APP_TITULO, tr("Primero convierte un equipo."))
            return
        r = self.ultimo_equipo
        lineas = [tr("{equipo} {temporada} → NBA 2K (comparado con {actual})").format(
            equipo=r["EquipoHist"].iloc[0], temporada=r["Temporada"].iloc[0], actual=r["Comparado"].iloc[0])]
        for _, f in r.iterrows():
            lineas.append(f"{f['Jugador']} ({f['Pos']}) · MS {fmt_ms(f, 0)} → {f['Equivalente'] or '—'}")
        self.root.clipboard_clear()
        self.root.clipboard_append("\n".join(lineas))
        self.estado.set(tr("Plantilla copiada al portapapeles."))

    # ----------------------------------------------------------------- Jugador
    def construir_jugador(self):
        t = self.tab_jugador
        self.jugadores = sorted(self.df["Name"].unique())

        barra = ttk.Frame(t, style="Panel.TFrame", padding=14)
        barra.pack(fill="x", pady=(10, 8))
        for i, txt in enumerate(["Jugador (escribe para buscar)", "Temporada", "Equipo", "Modo"]):
            ttk.Label(barra, text=tr(txt), style="PanelSub.TLabel").grid(
                row=0, column=i, sticky="w", padx=(0 if i == 0 else 12, 0))
        self.cb_jugador = ttk.Combobox(barra, values=self.jugadores, width=30)
        self.cb_jugador.grid(row=1, column=0, sticky="w")
        self.cb_temp = ttk.Combobox(barra, width=10, state="readonly")
        self.cb_temp.grid(row=1, column=1, sticky="w", padx=(12, 0))
        self.cb_equipo = ttk.Combobox(barra, width=8, state="readonly")
        self.cb_equipo.grid(row=1, column=2, sticky="w", padx=(12, 0))

        self.modo = tk.StringVar(value="Auto")
        modos = ttk.Frame(barra, style="Panel.TFrame")
        modos.grid(row=1, column=3, sticky="w", padx=(12, 0))
        for m in ("Auto", "Clásico", "Moderno"):
            ttk.Radiobutton(modos, text=tr(m), value=m, variable=self.modo).pack(side="left", padx=(0, 8))

        ttk.Button(barra, text=tr("Buscar parecidos"), style="Accion.TButton",
                   command=self.buscar).grid(row=1, column=4, padx=(10, 0))
        ttk.Button(barra, text=tr("Rol"), command=self.mostrar_rol).grid(row=1, column=5, padx=(8, 0))

        self.cb_jugador.bind("<KeyRelease>", self.filtrar_jugadores)
        self.cb_jugador.bind("<<ComboboxSelected>>", self.al_elegir_jugador)
        self.cb_jugador.bind("<Return>", self.al_elegir_jugador)
        self.cb_temp.bind("<<ComboboxSelected>>", self.al_elegir_temporada)

        info = ttk.Frame(t, style="Panel.TFrame", padding=(14, 10))
        info.pack(fill="x", pady=(0, 8))
        self.lbl_ms = ttk.Label(info, text=tr("Elige un jugador histórico."), style="Grande.TLabel")
        self.lbl_ms.pack(anchor="w")
        self.lbl_info = ttk.Label(info, text="", style="PanelSub.TLabel", wraplength=1080)
        self.lbl_info.pack(anchor="w", pady=(4, 0))

        cuerpo = ttk.Frame(t)
        cuerpo.pack(fill="both", expand=True)
        cols = tuple(tr(c) for c in ("#", "Jugador", "Equipo", "Pos", "PJ", "MS", "Similitud", "Estilo",
                                     "Ajuste", "Parecido en"))
        anchos = (30, 150, 60, 45, 40, 55, 70, 55, 115, 150)
        # El gráfico se coloca primero para que conserve su ancho; la tabla
        # ocupa el resto (si no, las columnas de la tabla lo aplastan)
        self.grafico = tk.Canvas(cuerpo, width=300, bg=PANEL, highlightthickness=0)
        self.grafico.pack(side="right", fill="y", padx=(10, 0))
        marco, self.tv_jug = tabla(cuerpo, cols, anchos, alto=10)
        marco.pack(side="left", fill="both", expand=True)

    def filtrar_jugadores(self, evt):
        if evt.keysym in ("Up", "Down", "Return", "Escape"):
            return
        texto = self.cb_jugador.get().lower().strip()
        self.cb_jugador["values"] = ([n for n in self.jugadores if texto in n.lower()]
                                     if texto else self.jugadores)

    def al_elegir_jugador(self, _evt=None):
        nombre = self.cb_jugador.get().strip()
        filas = self.df[self.df["Name"] == nombre]
        self.cb_temp["values"] = sorted(filas["Season"].unique())
        self.cb_temp.set(filas["Season"].iloc[0] if len(filas) else "")
        self.al_elegir_temporada()

    def al_elegir_temporada(self, _evt=None):
        filas = self.df[(self.df["Name"] == self.cb_jugador.get().strip()) &
                        (self.df["Season"] == self.cb_temp.get())]
        equipos = filas["Tm"].tolist()
        equipos.sort(key=lambda e: e == "TOT")
        self.cb_equipo["values"] = equipos
        self.cb_equipo.set(equipos[0] if equipos else "")

    def id_actual(self):
        j, t, e = self.cb_jugador.get().strip(), self.cb_temp.get(), self.cb_equipo.get()
        if not (j and t and e):
            messagebox.showinfo(APP_TITULO, tr("Elige jugador, temporada y equipo."))
            return None
        return f"{j}{t}{e}"

    def buscar(self):
        pid = self.id_actual()
        if not pid:
            return
        modo = None if self.modo.get() == "Auto" else self.modo.get()
        actual = self.cb_actual.get()
        try:
            res, info = core.comparar(self.df, pid, actual, modo=modo)
        except ValueError as e:
            messagebox.showwarning(APP_TITULO, str(e))
            return
        j = info["jugador"]
        roles, _ = core.calcular_rol(self.df, pid)
        rol_txt = f"  ·  {tr('Rol')}: {' / '.join(tr(r) for r in roles)}" if roles else ""
        self.lbl_ms.config(text=f"{j['Name']} ({j['Season']}, {j['Tm']}, {j['Pos'] or '?'})  ·  "
                                f"MS {fmt_ms(j)}{tr(' (estimado)') if j.get('MS_est', False) else ''}"
                                f"{rol_txt}")
        self.lbl_info.config(text=tr(
            "Modo {modo} contra {actual}  ·  posiciones: {posiciones}  ·  Similitud = parecido de "
            "estilo menos posición (−{pen_pos} por puesto) y nivel de MS (hasta −{pen_ms})  ·  "
            "PJ ≥ {min_g}, MIN ≥ {min_mp}  ·  estadísticas usadas ({n}): {stats}").format(
            modo=tr(info["modo"]), actual=actual, posiciones=", ".join(info["posiciones"]),
            pen_pos=core.PENAL_POSICION, pen_ms=core.PENAL_MS_MAX, min_g=info["min_g"],
            min_mp=info["min_mp"], n=len(info["stats_usadas"]), stats=", ".join(info["stats_usadas"])))
        tv = self.tv_jug
        tv.delete(*tv.get_children())
        for i, r in res.iterrows():
            tv.insert("", "end", tags=["par"] if i % 2 else [], values=(
                i + 1, r["Name"], r["Equipo"], r["Pos"], fmt(r["G"]), fmt_ms(r),
                fmt(r["Similitud"], 0, " %"), fmt(r["Estilo"], 0, " %"), ajuste(r), r["Parecido en"]))
        self.dibujar(res)
        self.estado.set(tr("Comparación de {jugador} lista.").format(jugador=j["Name"]))

    def mostrar_rol(self):
        pid = self.id_actual()
        if not pid:
            return
        try:
            roles, punt = core.calcular_rol(self.df, pid)
        except ValueError as e:
            messagebox.showwarning(APP_TITULO, str(e))
            return
        if not roles:
            messagebox.showinfo(APP_TITULO, tr("No hay estadísticas suficientes para calcular el rol."))
            return
        detalle = "\n".join(f"{tr(r)}: {v:+.2f}" for r, v in sorted(punt.items(), key=lambda x: -x[1]))
        messagebox.showinfo(APP_TITULO, tr("Rol principal: {principal}\nSecundario: {secundario}\n\n"
                                           "Puntuación (desviaciones respecto a su temporada):\n{detalle}").format(
            principal=tr(roles[0]), secundario=tr(roles[1]) if len(roles) > 1 else "—", detalle=detalle))

    # --------------------------------------------------------------- Consultas
    def construir_consultas(self):
        t = self.tab_consultas
        self.mis_consultas = nba_db.cargar_mis_consultas()
        self.ultima_consulta = None          # DataFrame del último resultado

        barra = ttk.Frame(t, style="Panel.TFrame", padding=14)
        barra.pack(fill="x", pady=(10, 8))
        ttk.Label(barra, text=tr("Consulta"), style="PanelSub.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(barra, text=tr("Temporada (:temporada)"), style="PanelSub.TLabel").grid(
            row=0, column=1, sticky="w", padx=(12, 0))
        self.cb_consulta = ttk.Combobox(barra, width=36, state="readonly")
        self.cb_consulta.grid(row=1, column=0, sticky="w")
        self.cb_cons_temp = ttk.Combobox(barra, values=self.temporadas[::-1], width=10,
                                         state="readonly")
        self.cb_cons_temp.set(self.temporadas[-1])
        self.cb_cons_temp.grid(row=1, column=1, sticky="w", padx=(12, 0))
        ttk.Button(barra, text=tr("Ejecutar"), style="Accion.TButton",
                   command=self.ejecutar_consulta).grid(row=1, column=2, padx=(14, 0))
        ttk.Button(barra, text=tr("Exportar CSV"), command=self.exportar_consulta).grid(
            row=1, column=3, padx=(8, 0))
        self.cb_consulta.bind("<<ComboboxSelected>>", self.al_elegir_consulta)
        self.cb_cons_temp.bind("<<ComboboxSelected>>", self.ejecutar_consulta)

        cuerpo = ttk.Frame(t)
        cuerpo.pack(fill="both", expand=True)

        # Editor de SQL (a la derecha; se coloca antes para que conserve su ancho)
        lado = ttk.Frame(cuerpo, style="Panel.TFrame")
        lado.pack(side="right", fill="y", padx=(10, 0))
        acciones = ttk.Frame(lado, style="Panel.TFrame", padding=(8, 8, 8, 0))
        acciones.pack(fill="x")
        for texto, accion in (("Guardar como…", self.guardar_consulta), ("Borrar", self.borrar_consulta),
                              ("Restaurar", self.restaurar_consulta), ("Tablas y columnas", self.ver_tablas)):
            b = ttk.Button(acciones, text=tr(texto), command=accion, padding=(8, 4))
            b.pack(side="left", padx=(0, 6))
            if texto == "Borrar":
                self.btn_borrar_consulta = b
        ttk.Label(lado, style="PanelSub.TLabel", padding=(10, 8, 10, 0),
                  text=tr("SQL editable · Ctrl+Enter para ejecutar · solo lectura")).pack(anchor="w")
        self.txt_sql = tk.Text(lado, width=46, bg=PANEL, fg=TEXTO, insertbackground=TEXTO,
                               relief="flat", font=("Consolas", 10), wrap="word", padx=10,
                               pady=10, undo=True)
        self.txt_sql.pack(fill="both", expand=True)
        for tecla in ("<Control-Return>", "<F5>"):
            self.txt_sql.bind(tecla, lambda e: (self.ejecutar_consulta(), "break")[1])
        # Ctrl+A selecciona todo (en Tk, por defecto, va al principio de la línea)
        for tecla in ("<Control-a>", "<Control-A>"):
            self.txt_sql.bind(tecla, lambda e: (self.txt_sql.tag_add("sel", "1.0", "end-1c"),
                                                self.txt_sql.mark_set("insert", "end-1c"), "break")[2])

        self.marco_consulta = ttk.Frame(cuerpo, style="Panel.TFrame")
        self.marco_consulta.pack(side="left", fill="both", expand=True)
        self.tv_consulta = None

        self.refrescar_lista_consultas(tr(list(nba_db.CONSULTAS)[0]))
        self.al_elegir_consulta()

    # Las consultas del usuario salen con ★ delante
    def _es_mia(self, etiqueta):
        return etiqueta.startswith("★ ")

    def _sql_guardado(self, etiqueta):
        if self._es_mia(etiqueta):
            return self.mis_consultas.get(etiqueta[2:], "")
        clave = {tr(k): k for k in nba_db.CONSULTAS}.get(etiqueta)
        return nba_db.sql_consulta(clave).strip() if clave else ""

    def refrescar_lista_consultas(self, elegir=None):
        etiquetas = [tr(k) for k in nba_db.CONSULTAS] + [f"★ {n}" for n in sorted(self.mis_consultas)]
        self.cb_consulta["values"] = etiquetas
        self.cb_consulta.set(elegir if elegir in etiquetas else etiquetas[0])

    def al_elegir_consulta(self, _evt=None):
        etiqueta = self.cb_consulta.get()
        self.txt_sql.delete("1.0", "end")
        self.txt_sql.insert("1.0", self._sql_guardado(etiqueta))
        self.txt_sql.edit_reset()
        self.btn_borrar_consulta.state(["!disabled"] if self._es_mia(etiqueta) else ["disabled"])
        self.ejecutar_consulta()

    def ejecutar_consulta(self, _evt=None):
        """Ejecuta lo que haya en el editor (editado o no)."""
        sql = self.txt_sql.get("1.0", "end").strip()
        if not sql:
            return
        try:
            res, hay_mas = nba_db.ejecutar_sql(self.con, sql, self.cb_cons_temp.get())
        except Exception as e:      # error de SQL: se avisa en vez de cerrar la app
            messagebox.showwarning(APP_TITULO, tr("Error en la consulta:\n\n{error}").format(error=e))
            return
        self.ultima_consulta = res

        # Las columnas cambian en cada consulta: se rehace la tabla
        if self.tv_consulta is not None:
            self.tv_consulta.master.destroy()
        cols, vistas = [], set()
        for c in res.columns:                # nombres repetidos (p. ej. SELECT * con JOIN)
            nombre, n = str(c) or "?", 2
            while nombre in vistas:
                nombre, n = f"{c} ({n})", n + 1
            vistas.add(nombre)
            cols.append(nombre)
        # Texto ancho y números estrechos (con pandas 3 el texto ya no es dtype object)
        anchos = [60 if pd.api.types.is_numeric_dtype(res.iloc[:, i]) or c in ("Pos", "Equipo", "Tm")
                  else 150 for i, c in enumerate(cols)]
        marco, self.tv_consulta = tabla(self.marco_consulta, cols, anchos, alto=18)
        for c, ancho in zip(cols, anchos):       # anchos fijos: si no, Tk encoge la de texto
            self.tv_consulta.column(c, width=ancho, minwidth=ancho, stretch=False)
        marco.pack(fill="both", expand=True)
        for i, fila in enumerate(res.itertuples(index=False)):
            self.tv_consulta.insert("", "end", tags=["par"] if i % 2 else [],
                                    values=["—" if pd.isna(v) else v for v in fila])
        editada = sql != self._sql_guardado(self.cb_consulta.get()).strip()
        self.estado.set(tr("{consulta}: {n} filas").format(
            consulta=self.cb_consulta.get() + (tr(" (editada)") if editada else ""), n=len(res))
            + (tr(" (se muestran las primeras {max}).").format(max=nba_db.MAX_FILAS) if hay_mas else "."))

    def guardar_consulta(self):
        actual = self.cb_consulta.get()
        nombre = simpledialog.askstring(APP_TITULO, tr("Nombre de la consulta:"), parent=self.root,
                                        initialvalue=actual[2:] if self._es_mia(actual) else "")
        if not nombre or not nombre.strip():
            return
        nombre = nombre.strip()
        if nombre in nba_db.CONSULTAS or nombre in {tr(k) for k in nba_db.CONSULTAS}:
            messagebox.showwarning(APP_TITULO, tr("Ya hay una consulta del programa con ese nombre. "
                                                  "Elige otro."))
            return
        if nombre in self.mis_consultas and not messagebox.askyesno(
                APP_TITULO, tr("Ya tienes una consulta llamada «{nombre}». ¿Quieres reemplazarla?").format(
                    nombre=nombre)):
            return
        self.mis_consultas[nombre] = self.txt_sql.get("1.0", "end").strip()
        try:
            nba_db.guardar_mis_consultas(self.mis_consultas)
        except OSError as e:
            messagebox.showwarning(APP_TITULO, tr("No se pudo guardar la consulta:\n\n{error}").format(error=e))
            return
        self.refrescar_lista_consultas(f"★ {nombre}")
        self.btn_borrar_consulta.state(["!disabled"])
        self.estado.set(tr("Consulta «{nombre}» guardada.").format(nombre=nombre))

    def borrar_consulta(self):
        actual = self.cb_consulta.get()
        if not self._es_mia(actual):
            return
        if not messagebox.askyesno(APP_TITULO, tr("¿Borrar la consulta «{nombre}»?").format(nombre=actual[2:])):
            return
        self.mis_consultas.pop(actual[2:], None)
        try:
            nba_db.guardar_mis_consultas(self.mis_consultas)
        except OSError as e:
            messagebox.showwarning(APP_TITULO, tr("No se pudo borrar la consulta:\n\n{error}").format(error=e))
            return
        self.refrescar_lista_consultas()
        self.al_elegir_consulta()

    def restaurar_consulta(self):
        """Vuelve al SQL guardado de la consulta elegida (deshace lo editado)."""
        self.al_elegir_consulta()

    def ver_tablas(self):
        v = tk.Toplevel(self.root)
        v.title(tr("Tablas y columnas"))
        v.configure(bg=FONDO)
        v.geometry("760x520")
        ayuda = tr("Puedes usar :temporada (la temporada elegida arriba). Los nombres con "
                   "símbolos van entre comillas dobles: \"FG%\", \"3P\", \"WS/48\".\n"
                   "La vista v_estadisticas ya une las tablas y trae las métricas (MS, FDS, MG…).\n\n")
        txt = tk.Text(v, bg=PANEL, fg=TEXTO, relief="flat", font=("Consolas", 10), wrap="word",
                      padx=12, pady=12)
        sb = ttk.Scrollbar(v, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        txt.pack(fill="both", expand=True)
        txt.insert("1.0", ayuda + nba_db.descripcion_tablas(self.con))
        txt.config(state="disabled")

    def exportar_consulta(self):
        if self.ultima_consulta is None or self.ultima_consulta.empty:
            messagebox.showinfo(APP_TITULO, tr("Primero ejecuta una consulta con resultados."))
            return
        sugerido = self.cb_consulta.get().replace("★ ", "").replace("/", "-") + ".csv"
        ruta = filedialog.asksaveasfilename(defaultextension=".csv", initialfile=sugerido,
                                            filetypes=[("CSV", "*.csv")])
        if not ruta:
            return
        sep, decimal = idioma.formato_csv()
        self.ultima_consulta.to_csv(ruta, index=False, sep=sep, encoding="utf-8-sig", decimal=decimal)
        self.estado.set(tr("Exportado a {ruta}").format(ruta=ruta))

    def dibujar(self, res):
        c = self.grafico
        c.delete("all")
        c.update_idletasks()
        ancho, alto = c.winfo_width() or 340, c.winfo_height() or 300
        c.create_text(14, 16, anchor="w", text=tr("Similitud"), fill=TEXTO, font=(FUENTE, 10, "bold"))
        if res.empty:
            return
        n = len(res)
        top, fila = 40, max(18, min(30, (alto - 50) // n))
        x0, x1 = 120, ancho - 44
        for i, r in res.iterrows():
            y = top + i * fila
            v = max(0.0, float(r["Similitud"]))
            nombre = r["Name"] if len(r["Name"]) <= 16 else r["Name"][:15] + "…"
            c.create_text(x0 - 8, y + fila / 2 - 2, anchor="e", text=nombre, fill=TEXTO_2,
                          font=(FUENTE, 9))
            c.create_rectangle(x0, y + 3, x1, y + fila - 7, fill=BORDE, width=0)
            c.create_rectangle(x0, y + 3, x0 + (x1 - x0) * v / 100, y + fila - 7,
                               fill=ACENTO if i == 0 else ACENTO_2, width=0)
            c.create_text(x1 + 6, y + fila / 2 - 2, anchor="w", text=f"{v:.0f}%", fill=TEXTO,
                          font=(FUENTE, 9))


def main():
    root = tk.Tk()
    try:
        root.iconbitmap(core.ruta_recurso("nba.ico"))
    except tk.TclError:
        pass
    idioma.cargar_preferencia(nba_db.carpeta_usuario())      # inglés si no hay nada guardado
    try:
        con = nba_db.conectar()
        df = core.cargar(con)
    except Exception as e:      # base de datos ausente o dañada
        root.withdraw()
        messagebox.showerror(tr("NBA 2K · Equipos Clásicos"),
                             tr("No se pudieron cargar los datos (nba.db).\n\nDetalle: {error}").format(error=e))
        root.destroy()
        return
    App(root, df, con)
    root.mainloop()


if __name__ == "__main__":
    main()
