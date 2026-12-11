"""
SOLUCIONES PLUS - Registro de equipos en reparación

Instalar:   pip install customtkinter opencv-python pillow mysql-connector-python
Antes:      ejecutar reparaciones_mysql.sql y poner su clave en config.ini
Ejecutar:   python reparaciones.py
"""
import os
import sys
from datetime import datetime
from pathlib import Path
from decimal import Decimal, InvalidOperation
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk
import cv2
from PIL import Image, ImageOps

import base_datos as bd

MAX_FOTOS = 5
ESTADOS = ["Recibido", "En reparación", "Listo", "Entregado", "No arreglado"]
OBLIGATORIOS = ("producto", "problema", "nombre", "telefono")

# Colores (cámbielos aquí)
AZUL = "#0B2A5B"
NARANJA = "#F57C00"
NARANJA_OSCURO = "#C96500"
BLANCO = "#FFFFFF"
FONDO = "#F3F5F9"        # fondo general
BORDE = "#D5DCE8"        # bordes suaves


# ---------------------------------------------------------------------- Icono
def ruta_icono():
    """ico.ico junto al codigo (dev) o empaquetado en el exe (PyInstaller)."""
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", "") or Path(sys.executable).parent
        return Path(base) / "ico.ico"
    return Path(__file__).resolve().parent / "ico.ico"


def poner_icono(ventana):
    """Pone ico.ico en la barra de titulo y en la barra de tareas (Windows).

    default= hace que las ventanas hijas (detalle, orden registrada) lo hereden.
    iconbitmap solo arregla la barra de titulo: la barra de tareas de Windows
    usa el icono del proceso (el de Python al ejecutar desde el IDE), por eso
    ademas se fija el icono grande/chico de la ventana via Win32 y un ID propio
    de aplicacion. Si el archivo falta o algo falla, la app sigue sin icono.
    """
    ruta = ruta_icono()
    if not ruta.is_file():
        return
    try:
        ventana.iconbitmap(default=str(ruta))
        ventana.iconbitmap(str(ruta))
    except Exception:
        pass
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "SOLUCIONESPLUS.App.1")
        user32 = ctypes.windll.user32
        user32.LoadImageW.restype = ctypes.c_void_p
        user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                         ctypes.c_size_t, ctypes.c_void_p]
        user32.SetClassLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                             ctypes.c_void_p]
        user32.SetClassLongPtrW.restype = ctypes.c_void_p
        hwnd = ctypes.c_void_p(ventana.winfo_id())
        # IMAGE_ICON=1, LR_LOADFROMFILE=0x10; ICON_SMALL=0, ICON_BIG=1 (WM_SETICON=0x80)
        for tamano, mensaje, clase in ((32, 1, -14), (16, 0, -34)):
            hicon = user32.LoadImageW(None, str(ruta), 1, tamano, tamano, 0x10)
            if hicon:
                user32.SendMessageW(hwnd, 0x80, mensaje, hicon)
                user32.SetClassLongPtrW(hwnd, clase, hicon)  # GCLP_HICON / _SM
    except Exception:
        pass


# ---------------------------------------------------------------------- Montos
def leer_dinero(texto):
    """Convierte '1,250.50' o 'Q 300' a número. Vacío devuelve None."""
    texto = texto.strip().lstrip("Qq").replace(",", "").strip()
    if not texto:
        return None
    try:
        valor = Decimal(texto)
    except InvalidOperation:
        raise ValueError(f"'{texto}' no es una cantidad válida.")
    if not valor.is_finite() or valor < 0:
        raise ValueError("Las cantidades deben ser números positivos.")
    return float(round(valor, 2))


def validar_montos(texto_precio, texto_anticipo):
    precio = leer_dinero(texto_precio)
    anticipo = leer_dinero(texto_anticipo) or 0.0
    if precio is not None and anticipo > precio:
        raise ValueError("El anticipo no puede ser mayor que el precio.")
    return precio, anticipo


def dinero(valor):
    return "Pendiente" if valor is None else f"Q {valor:,.2f}"


def aplicar_colores():
    tema = ctk.ThemeManager.theme
    estilos = {
        "CTk": dict(fg_color=FONDO),
        "CTkToplevel": dict(fg_color=BLANCO),
        "CTkFrame": dict(fg_color=BLANCO, top_fg_color=BLANCO, border_color=BORDE),
        "CTkButton": dict(fg_color=NARANJA, hover_color=NARANJA_OSCURO, text_color=BLANCO),
        "CTkLabel": dict(text_color=AZUL),
        "CTkEntry": dict(fg_color=BLANCO, border_color="#AAB6CC", text_color=AZUL),
        "CTkTextbox": dict(fg_color=BLANCO, border_color="#AAB6CC", text_color=AZUL),
        "CTkOptionMenu": dict(fg_color=AZUL, button_color=NARANJA,
                              button_hover_color=NARANJA_OSCURO, text_color=BLANCO),
        "CTkSegmentedButton": dict(fg_color=AZUL, unselected_color=AZUL, text_color=BLANCO,
                                   selected_color=NARANJA, selected_hover_color=NARANJA_OSCURO,
                                   unselected_hover_color="#1B4283"),
    }
    for nombre, valores in estilos.items():
        for clave, color in valores.items():
            tema[nombre][clave] = [color, color]


def miniatura(imagen, ancho, alto):
    copia = imagen.copy()
    copia.thumbnail((ancho, alto))
    return ctk.CTkImage(light_image=copia, dark_image=copia, size=copia.size)


# ------------------------------------------------------------------- Aplicación
class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("SOLUCIONES PLUS - Equipos en reparación")
        poner_icono(self)          # icono junto al titulo y en la barra de tareas
        self.geometry("1100x700")
        self.minsize(1000, 680)

        self.camara = None
        self.tarea_camara = None
        self.cuadro = None          # última imagen de la cámara
        self.fotos = []             # fotos tomadas, aún sin guardar

        barra = ctk.CTkFrame(self, fg_color=AZUL, corner_radius=0, height=58)
        barra.pack(fill="x")
        barra.pack_propagate(False)
        ctk.CTkLabel(barra, text="SOLUCIONES PLUS", text_color=BLANCO,
                     font=("", 21, "bold")).pack(side="left", padx=(20, 12))
        ctk.CTkLabel(barra, text="Equipos en reparación", text_color=NARANJA,
                     font=("", 15)).pack(side="left")
        ctk.CTkFrame(self, fg_color=NARANJA, corner_radius=0, height=4).pack(fill="x")

        tabs = ctk.CTkTabview(self, fg_color=FONDO)
        tabs.pack(fill="both", expand=True, padx=12, pady=(4, 10))
        self.crear_ingreso(tabs.add("Nuevo ingreso"))
        self.crear_listado(tabs.add("Equipos registrados"))
        self.protocol("WM_DELETE_WINDOW", self.cerrar)
        self.actualizar_reloj()
        self.cargar_lista()

    # ---------- Pestaña: nuevo ingreso
    def crear_ingreso(self, tab):
        tab.grid_columnconfigure((0, 1), weight=1, uniform="col")
        tab.grid_rowconfigure(0, weight=1)

        form = ctk.CTkScrollableFrame(tab, fg_color=BLANCO, border_width=1,
                                      scrollbar_button_color=BORDE)
        form.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        form.grid_columnconfigure(1, weight=1)

        self.campos = {}
        filas = [
            ("DATOS DEL EQUIPO", None, None),
            ("Producto *", "producto", "Ej. iPhone 13 Pro"),
            ("Problema *", "problema", "Ej. Problema de PIN"),
            ("DATOS DEL CLIENTE", None, None),
            ("Nombre completo *", "nombre", ""),
            ("Dirección", "direccion", ""),
            ("Teléfono *", "telefono", ""),
            ("PAGO", None, None),
            ("Precio (Q)", "precio", "Vacío si está pendiente"),
            ("Anticipo (Q)", "anticipo", "0.00"),
        ]
        for fila, (texto, clave, ejemplo) in enumerate(filas):
            if clave is None:
                titulo = ctk.CTkFrame(form, fg_color="transparent")
                titulo.grid(row=fila, column=0, columnspan=2, sticky="ew", padx=6, pady=(8, 4))
                ctk.CTkLabel(titulo, text=texto, font=("", 14, "bold")).pack(anchor="w")
                ctk.CTkFrame(titulo, fg_color=NARANJA, height=2).pack(fill="x")
                continue
            ctk.CTkLabel(form, text=texto).grid(
                row=fila, column=0, sticky="w", padx=(8, 10))
            entrada = ctk.CTkEntry(form, placeholder_text=ejemplo)
            entrada.grid(row=fila, column=1, sticky="ew", padx=(0, 6), pady=3)
            self.campos[clave] = entrada

        n = len(filas)
        ctk.CTkLabel(form, text="Observación").grid(row=n, column=0, sticky="nw", padx=8)
        self.observacion = ctk.CTkTextbox(form, height=80, border_width=2)
        self.observacion.grid(row=n, column=1, sticky="ew", padx=(0, 6), pady=3)
        self.reloj = ctk.CTkLabel(form, text="")
        self.reloj.grid(row=n + 1, column=0, columnspan=2, sticky="w", padx=8, pady=8)

        # Cámara
        panel = ctk.CTkFrame(tab, border_width=1)
        panel.grid(row=0, column=1, sticky="nsew")
        ctk.CTkLabel(panel, text="FOTOS DE EVIDENCIA", font=("", 14, "bold")).pack(pady=(10, 6))
        self.vista = ctk.CTkLabel(panel, text="Cámara apagada", width=360, height=270,
                                  fg_color="#E8EDF5")
        self.vista.pack(padx=10)

        botones = ctk.CTkFrame(panel, fg_color="transparent")
        botones.pack(pady=8)
        self.btn_camara = ctk.CTkButton(botones, text="Encender cámara", width=130,
                                        command=self.alternar_camara)
        self.btn_camara.pack(side="left", padx=4)
        self.btn_foto = ctk.CTkButton(botones, text="📷 Tomar foto", width=130,
                                      command=self.tomar_foto, state="disabled")
        self.btn_foto.pack(side="left", padx=4)
        ctk.CTkButton(botones, text="Cargar fotos", width=130,
                      command=self.cargar_fotos).pack(side="left", padx=4)

        self.marco_fotos = ctk.CTkFrame(panel, fg_color="transparent")
        self.marco_fotos.pack(pady=4)
        self.mostrar_fotos()

        ctk.CTkButton(tab, text="GUARDAR INGRESO", height=44, font=("", 15, "bold"),
                      command=self.guardar).grid(
            row=1, column=0, columnspan=2, sticky="ew", pady=(8, 0))

    def actualizar_reloj(self):
        self.reloj.configure(text=f"Fecha y hora de ingreso a SP: {datetime.now():%d/%m/%Y %H:%M}")
        self.after(1000, self.actualizar_reloj)

    # ---------- Cámara
    def alternar_camara(self):
        if self.camara:
            self.apagar_camara()
            return
        # Si tiene más de una cámara, cambie el 0 por 1
        modo = cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY
        camara = cv2.VideoCapture(0, modo)
        if not camara.isOpened():
            camara.release()
            messagebox.showerror("Cámara", "No se pudo abrir la cámara.\n"
                                 "Revise que esté conectada y que otro programa no la esté usando.")
            return
        self.camara = camara
        self.btn_camara.configure(text="Apagar cámara")
        self.leer_camara()

    def leer_camara(self):
        ok, cuadro = self.camara.read()
        if ok:
            self.cuadro = Image.fromarray(cv2.cvtColor(cuadro, cv2.COLOR_BGR2RGB))
            self.imagen_vista = miniatura(self.cuadro, 360, 270)
            self.vista.configure(image=self.imagen_vista, text="")
            if len(self.fotos) < MAX_FOTOS:
                self.btn_foto.configure(state="normal")
        self.tarea_camara = self.after(30, self.leer_camara)

    def apagar_camara(self):
        if self.tarea_camara:
            self.after_cancel(self.tarea_camara)
            self.tarea_camara = None
        if self.camara:
            self.camara.release()
            self.camara = None
        self.cuadro = None
        # Imagen transparente: CustomTkinter no siempre limpia con image=None
        vacia = Image.new("RGBA", (1, 1))
        self.imagen_vista = ctk.CTkImage(vacia, vacia, size=(1, 1))
        self.vista.configure(image=self.imagen_vista, text="Cámara apagada")
        self.btn_camara.configure(text="Encender cámara")
        self.btn_foto.configure(state="disabled")

    def tomar_foto(self):
        if self.cuadro is not None and len(self.fotos) < MAX_FOTOS:
            self.fotos.append(self.cuadro.copy())
            self.mostrar_fotos()

    def cargar_fotos(self):
        libres = MAX_FOTOS - len(self.fotos)
        if libres <= 0:
            messagebox.showinfo("Fotos", f"Ya tiene {MAX_FOTOS} fotos. Quite una para cargar otra.")
            return
        rutas = filedialog.askopenfilenames(
            title="Seleccione las fotos",
            filetypes=[("Imágenes", "*.jpg *.jpeg *.png *.bmp *.webp")])
        if not rutas:
            return
        fallidas = []
        agregadas = 0
        for ruta in rutas:
            if agregadas >= libres:
                break
            try:
                with Image.open(ruta) as img:
                    # Respeta la orientación de las fotos tomadas con celular
                    foto = ImageOps.exif_transpose(img).convert("RGB")
            except (OSError, ValueError, Image.DecompressionBombError):
                fallidas.append(os.path.basename(ruta))
                continue
            foto.thumbnail((1920, 1920))      # evita archivos demasiado pesados
            self.fotos.append(foto)
            agregadas += 1
        self.mostrar_fotos()
        if fallidas:
            messagebox.showwarning("No se pudieron abrir", "\n".join(fallidas))
        if len(rutas) - len(fallidas) > agregadas:
            messagebox.showinfo("Fotos", f"El máximo es {MAX_FOTOS}. "
                                f"Solo se agregaron {agregadas}.")

    def quitar_foto(self, indice):
        del self.fotos[indice]
        self.mostrar_fotos()

    def mostrar_fotos(self):
        for w in self.marco_fotos.winfo_children():
            w.destroy()
        ctk.CTkLabel(self.marco_fotos, text=f"{len(self.fotos)} de {MAX_FOTOS} fotos").grid(
            row=0, column=0, columnspan=MAX_FOTOS)
        for i, foto in enumerate(self.fotos):
            ctk.CTkLabel(self.marco_fotos, text="", image=miniatura(foto, 86, 64)).grid(
                row=1, column=i, padx=3)
            ctk.CTkButton(self.marco_fotos, text="Quitar", width=70,
                          command=lambda i=i: self.quitar_foto(i)).grid(
                row=2, column=i, pady=3)
        if len(self.fotos) >= MAX_FOTOS:
            self.btn_foto.configure(state="disabled")

    # ---------- Guardar
    def guardar(self):
        datos = {clave: e.get().strip() for clave, e in self.campos.items()}
        if not all(datos[c] for c in OBLIGATORIOS):
            messagebox.showwarning("Faltan datos", "Complete los campos marcados con *.")
            return
        try:
            datos["precio"], datos["anticipo"] = validar_montos(datos["precio"], datos["anticipo"])
        except ValueError as error:
            messagebox.showwarning("Revise los montos", str(error))
            return
        if not self.fotos and not messagebox.askyesno(
                "Sin fotos", "No hay fotos de evidencia. ¿Guardar de todos modos?"):
            return
        datos["observacion"] = self.observacion.get("1.0", "end").strip()
        datos["ingreso"] = datetime.now().replace(microsecond=0)
        try:
            numero = bd.guardar_orden(datos, self.fotos)
        except (OSError, bd.Error) as error:
            messagebox.showerror("No se guardó", str(error))
            return
        self.limpiar()
        self.cargar_lista()
        NumeroOrden(self, bd.numero_orden(numero), datos["producto"], datos["nombre"])

    def limpiar(self):
        self.focus_set()
        for entrada in self.campos.values():
            if entrada.get():
                entrada.delete(0, "end")
        self.observacion.delete("1.0", "end")
        self.apagar_camara()
        self.fotos.clear()
        self.mostrar_fotos()

    # ---------- Pestaña: listado
    def crear_listado(self, tab):
        self.buscar = ctk.CTkEntry(tab, placeholder_text="Buscar por número de orden, nombre, teléfono o producto...")
        self.buscar.pack(fill="x", pady=(0, 8))
        self.buscar.bind("<KeyRelease>", lambda e: self.cargar_lista())

        columnas = {"id": ("Orden", 90), "ingreso": ("Ingreso", 130), "producto": ("Producto", 160),
                    "nombre": ("Cliente", 190), "telefono": ("Teléfono", 100),
                    "precio": ("Precio", 100), "saldo": ("Saldo", 100), "estado": ("Estado", 110)}
        estilo = ttk.Style(self)
        estilo.theme_use("clam")
        estilo.configure("Treeview", background=BLANCO, fieldbackground=BLANCO,
                         foreground=AZUL, rowheight=28, bordercolor=AZUL)
        estilo.configure("Treeview.Heading", background=AZUL, foreground=BLANCO,
                         font=("", 10, "bold"))
        estilo.map("Treeview.Heading", background=[("active", AZUL)])
        estilo.map("Treeview", background=[("selected", NARANJA)],
                   foreground=[("selected", BLANCO)])
        self.tabla = ttk.Treeview(tab, columns=list(columnas), show="headings")
        for clave, (titulo, ancho) in columnas.items():
            self.tabla.heading(clave, text=titulo)
            self.tabla.column(clave, width=ancho)
        self.tabla.pack(fill="both", expand=True)
        self.tabla.bind("<Double-1>", self.abrir_detalle)
        botones = ctk.CTkFrame(tab, fg_color="transparent")
        botones.pack(pady=8)
        ctk.CTkButton(botones, text="Editar", command=self.editar).pack(side="left", padx=6)
        ctk.CTkButton(botones, text="Eliminar", command=self.eliminar).pack(side="left", padx=6)

    def seleccionada(self):
        seleccion = self.tabla.selection()
        if not seleccion:
            messagebox.showinfo("Seleccione", "Primero haga clic en un registro de la lista.")
            return None
        return int(seleccion[0])

    def editar(self):
        orden_id = self.seleccionada()
        if orden_id:
            Detalle(self, orden_id)

    def eliminar(self):
        orden_id = self.seleccionada()
        if not orden_id:
            return
        cliente = self.tabla.set(str(orden_id), "nombre")
        if not messagebox.askyesno(
                "Eliminar", f"¿Eliminar la orden {bd.numero_orden(orden_id)} de {cliente}?\n"
                "Se borran también sus fotos. No se puede deshacer.", icon="warning"):
            return
        try:
            bd.eliminar_orden(orden_id)
        except (OSError, bd.Error) as error:
            messagebox.showerror("No se eliminó", str(error))
        self.cargar_lista()

    def cargar_lista(self):
        try:
            filas = bd.buscar_ordenes(self.buscar.get().strip())
        except (OSError, bd.Error) as error:
            messagebox.showerror("Sin conexión a la base de datos", str(error))
            return
        self.tabla.delete(*self.tabla.get_children())
        for f in filas:
            fecha = f"{f['ingreso']:%d/%m/%Y %H:%M}"
            self.tabla.insert("", "end", iid=f["id"], values=(
                bd.numero_orden(f["id"]), fecha, f["producto"], f["nombre"], f["telefono"],
                dinero(f["precio"]), dinero(f["saldo"]), f["estado"]))

    def abrir_detalle(self, evento):
        fila_id = self.tabla.identify_row(evento.y)
        if fila_id:
            Detalle(self, int(fila_id))

    def cerrar(self):
        if self.fotos and not messagebox.askyesno(
                "Salir", "Hay fotos sin guardar. ¿Salir de todos modos?"):
            return
        if self.camara:
            self.camara.release()
        self.destroy()


class NumeroOrden(ctk.CTkToplevel):
    """Muestra en grande el número de la orden recién guardada."""
    def __init__(self, app, numero, producto, cliente):
        super().__init__(app)
        self.title("Orden registrada")
        poner_icono(self)
        self.resizable(False, False)
        self.transient(app)

        ctk.CTkLabel(self, text="ORDEN REGISTRADA", font=("", 18, "bold")).pack(pady=(24, 4))
        ctk.CTkLabel(self, text=numero, text_color=NARANJA,
                     font=("", 72, "bold")).pack(padx=30)
        ctk.CTkLabel(self, text=f"{producto}\n{cliente}", font=("", 15),
                     wraplength=440).pack(pady=(4, 16))
        ctk.CTkButton(self, text="Aceptar", width=180, height=42, font=("", 15, "bold"),
                      command=self.destroy).pack(pady=(0, 22))
        self.bind("<Return>", lambda e: self.destroy())

        # Centrar sobre la ventana principal
        self.update_idletasks()
        x = app.winfo_rootx() + (app.winfo_width() - self.winfo_reqwidth()) // 2
        y = app.winfo_rooty() + (app.winfo_height() - self.winfo_reqheight()) // 2
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self.after(250, self.activar)

    def activar(self):
        self.lift()
        self.grab_set()       # obliga a cerrar esta ventana antes de continuar
        self.focus_force()


class Detalle(ctk.CTkToplevel):
    def __init__(self, app, orden_id):
        super().__init__(app)
        self.app = app
        self.orden_id = orden_id
        try:
            o, rutas = bd.obtener_orden(orden_id)
        except (OSError, bd.Error) as error:
            messagebox.showerror("Sin conexión a la base de datos", str(error))
            self.destroy()
            return
        if not o:
            messagebox.showinfo("No existe", "Esta orden ya fue eliminada.")
            self.destroy()
            app.cargar_lista()
            return

        self.title(f"Editar orden {bd.numero_orden(orden_id)}")
        poner_icono(self)
        self.geometry("660x660")
        ctk.CTkButton(self, text="Guardar cambios", command=self.actualizar).pack(
            side="bottom", pady=12)
        cuerpo = ctk.CTkScrollableFrame(self)
        cuerpo.pack(fill="both", expand=True, padx=10, pady=(10, 0))
        ctk.CTkLabel(cuerpo, text=f"{bd.numero_orden(orden_id)}  ·  Ingresado a SP: {o['ingreso']}").pack(anchor="w", padx=10)

        marco = ctk.CTkFrame(cuerpo, fg_color="transparent")
        marco.pack(pady=6)
        for i, relativa in enumerate(rutas):
            ruta = bd.ruta_foto(relativa)
            try:
                with Image.open(ruta) as img:
                    mini = miniatura(img, 190, 143)
            except OSError:
                ctk.CTkLabel(marco, text="Foto no encontrada", width=190).grid(
                    row=i // 3, column=i % 3, padx=4, pady=4)
                continue
            etiqueta = ctk.CTkLabel(marco, text="", image=mini, cursor="hand2")
            etiqueta.grid(row=i // 3, column=i % 3, padx=4, pady=4)
            # Clic para abrir la foto en grande
            etiqueta.bind("<Button-1>", lambda e, r=ruta: self.abrir_foto(r))

        form = ctk.CTkFrame(cuerpo, border_width=2)
        form.pack(fill="x", padx=5, pady=6)
        form.grid_columnconfigure(1, weight=1)
        filas = [("Producto *", "producto"), ("Problema *", "problema"),
                 ("Nombre completo *", "nombre"), ("Dirección", "direccion"),
                 ("Teléfono *", "telefono"), ("Precio (Q)", "precio"),
                 ("Anticipo (Q)", "anticipo")]
        self.campos = {}
        for fila, (texto, clave) in enumerate(filas):
            ctk.CTkLabel(form, text=texto).grid(row=fila, column=0, sticky="w", padx=10, pady=(6, 2))
            entrada = ctk.CTkEntry(form)
            valor = o[clave]
            if clave in ("precio", "anticipo"):
                valor = "" if valor is None else f"{valor:.2f}"
            entrada.insert(0, valor or "")
            entrada.grid(row=fila, column=1, sticky="ew", padx=10, pady=(6, 2))
            self.campos[clave] = entrada

        n = len(filas)
        ctk.CTkLabel(form, text="Estado").grid(row=n, column=0, sticky="w", padx=10)
        self.estado = ctk.CTkOptionMenu(form, values=ESTADOS)
        self.estado.set(o["estado"])
        self.estado.grid(row=n, column=1, sticky="ew", padx=10, pady=4)
        ctk.CTkLabel(form, text="Observación").grid(row=n + 1, column=0, sticky="nw", padx=10)
        self.obs = ctk.CTkTextbox(form, height=80, border_width=2)
        self.obs.insert("1.0", o["observacion"] or "")
        self.obs.grid(row=n + 1, column=1, sticky="ew", padx=10, pady=(4, 10))
        self.after(200, self.grab_set)

    def abrir_foto(self, ruta):
        if os.name == "nt":
            os.startfile(ruta)
        else:
            with Image.open(ruta) as img:
                img.show()

    def actualizar(self):
        datos = {clave: e.get().strip() for clave, e in self.campos.items()}
        if not all(datos[c] for c in OBLIGATORIOS):
            messagebox.showwarning("Faltan datos", "Complete los campos marcados con *.", parent=self)
            return
        try:
            datos["precio"], datos["anticipo"] = validar_montos(datos["precio"], datos["anticipo"])
        except ValueError as error:
            messagebox.showwarning("Revise los montos", str(error), parent=self)
            return
        datos["estado"] = self.estado.get()
        datos["observacion"] = self.obs.get("1.0", "end").strip()
        try:
            bd.actualizar_orden(self.orden_id, datos)
        except (OSError, bd.Error) as error:
            messagebox.showerror("No se guardó", str(error), parent=self)
            return
        self.app.cargar_lista()
        self.destroy()


if __name__ == "__main__":
    ctk.set_appearance_mode("light")
    aplicar_colores()
    try:
        bd.probar_conexion()
    except Exception as error:      # config.ini, clave, servidor apagado, tablas
        messagebox.showerror("No se pudo conectar a MySQL",
                             f"{error}\n\nRevise config.ini y que MySQL esté encendido.")
        sys.exit(1)
    App().mainloop()