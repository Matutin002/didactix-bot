import os
import glob
import random
import asyncio
import threading
import unicodedata
from http.server import HTTPServer, BaseHTTPRequestHandler
import discord
from discord.ext import commands
from google import genai
from dotenv import load_dotenv

load_dotenv()
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
client = genai.Client(api_key=GEMINI_API_KEY)

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

todos_los_pdfs = []
detener_resumen = False
examenes_activos = {}

AUTORES_UNIDAD = {
    "1": [
        "rivilla", "odetti", "ubicuo", "baez", "angulo rasco",
        "aprender y ensenar en entornos virtuales", "aprendizaje situado",
        "aprendizajeinvisible", "siemens", "garay", "narodosky", "violant",
        "vilanova", "kaprompiendolacuartapared", "gvirtz", "justicia curricular",
        "etcheverry", "medios de ensenanza", "dussel", "herencias, deudas y legados"
    ],
    "2": [
        "justicia curricular", "torres jurjo", "angulo rasco", "aprendizaje situado",
        "feldman", "perez gomez", "conferencia_onrubia", "desintermediacion",
        "el aprendizaje ubicuo", "contreras", "gladys palacin", "desing thinking",
        "souto", "carlino"
    ],
    "3": [
        "steiman", "angulo rasco", "proyectos-de-aula", "abc_de_la_tarea",
        "celaman", "estelacols", "gladys palacin", "calidad de los programas",
        "perrenoud", "sacristan gimeno", "davini", "orientaciones basicas"
    ],
}

def obtener_todos_pdfs():
    global todos_los_pdfs
    if todos_los_pdfs:
        return todos_los_pdfs, None
    ya_en_nube = {}
    try:
        for f in client.files.list():
            if f.display_name:
                ya_en_nube[f.display_name] = f
    except Exception as e:
        return [], f"Error conectando con Gemini API: {e}"
    rutas_pdf = sorted(glob.glob("**/*.pdf", recursive=True))
    if not rutas_pdf:
        return [], "No encontre archivos PDF en el servidor."
    lista = []
    for ruta in rutas_pdf:
        nombre_limpio = unicodedata.normalize("NFKD", os.path.basename(ruta)).encode("ascii", "ignore").decode("ascii")
        if nombre_limpio in ya_en_nube:
            lista.append(ya_en_nube[nombre_limpio])
        else:
            try:
                with open(ruta, "rb") as f:
                    archivo = client.files.upload(file=f, config={"mime_type": "application/pdf", "display_name": nombre_limpio})
                    lista.append(archivo)
            except Exception as e:
                print(f"Error subiendo {nombre_limpio}: {e}")
    todos_los_pdfs = lista
    return lista, None

def filtrar_por_unidad(archivos, num_unidad):
    claves = AUTORES_UNIDAD.get(num_unidad, [])
    return [a for a in archivos if any(c in a.display_name.lower() for c in claves)]

async def generar_con_respaldo(contenidos, instruccion):
    modelos = ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite"]
    ultimo_error = None
    for idx, modelo in enumerate(modelos):
        try:
            return await asyncio.to_thread(
                client.models.generate_content,
                model=modelo,
                contents=contenidos + [instruccion]
            )
        except Exception as e:
            ultimo_error = e
            if idx < len(modelos) - 1:
                await asyncio.sleep(5)
    raise ultimo_error

@bot.event
async def on_ready():
    print(f"Bot conectado como {bot.user} - Listo con Modo Examen!")

@bot.command(name="didactica")
async def cmd_didactica(ctx, *, pregunta: str):
    async with ctx.typing():
        archivos, error = await asyncio.to_thread(obtener_todos_pdfs)
        if error:
            await ctx.send(f"⚠️ {error}")
            return
        bloques = [archivos[i:i+15] for i in range(0, len(archivos), 15)]
        respuestas_parciales = []
        for bloque in bloques:
            instruccion = (
                "Eres un profesor asistente experto en Didactica General. "
                "Responde la pregunta basandote UNICAMENTE en estos PDFs citando el autor exacto. "
                "Si ninguno trata el tema, responde SOLO: NADA.\n\n"
                f"Pregunta: {pregunta}"
            )
            try:
                resp = await generar_con_respaldo(bloque, instruccion)
                txt = resp.text.strip()
                if txt and "NADA" not in txt[:15].upper():
                    respuestas_parciales.append(txt)
            except Exception as e:
                print(f"Aviso en bloque: {e}")
        if not respuestas_parciales:
            await ctx.send("No encontre informacion sobre esa pregunta en los apuntes cargados.")
            return
        final = "\n\n---\n\n".join(respuestas_parciales)
        for i in range(0, len(final), 1900):
            await ctx.send(final[i:i+1900])

async def responder_unidad_especifica(ctx, num_unidad, pregunta):
    async with ctx.typing():
        archivos, error = await asyncio.to_thread(obtener_todos_pdfs)
        if error:
            await ctx.send(f"⚠️ {error}")
            return
        seleccionados = filtrar_por_unidad(archivos, num_unidad)
        if not seleccionados:
            await ctx.send(f"⚠️ No encontre textos para la Unidad {num_unidad}.")
            return
        bloques = [seleccionados[i:i+12] for i in range(0, len(seleccionados), 12)]
        respuestas = []
        for bloque in bloques:
            instruccion = (
                f"Eres un profesor asistente experto en Didactica General (Unidad {num_unidad}). "
                "Responde basandote UNICAMENTE en los PDFs adjuntos citando el autor exacto. "
                "Si ninguno trata el tema, responde SOLO: NADA.\n\n"
                f"Pregunta: {pregunta}"
            )
            try:
                resp = await generar_con_respaldo(bloque, instruccion)
                txt = resp.text.strip()
                if txt and "NADA" not in txt[:15].upper():
                    respuestas.append(txt)
            except Exception as e:
                print(f"Error en unidad {num_unidad}: {e}")
        if not respuestas:
            await ctx.send(f"No encontre esa informacion en los textos de la Unidad {num_unidad}.")
            return
        final = "\n\n---\n\n".join(respuestas)
        for i in range(0, len(final), 1900):
            await ctx.send(final[i:i+1900])

@bot.command(name="u1")
async def cmd_u1(ctx, *, pregunta: str):
    await responder_unidad_especifica(ctx, "1", pregunta)

@bot.command(name="u2")
async def cmd_u2(ctx, *, pregunta: str):
    await responder_unidad_especifica(ctx, "2", pregunta)

@bot.command(name="u3")
async def cmd_u3(ctx, *, pregunta: str):
    await responder_unidad_especifica(ctx, "3", pregunta)

@bot.command(name="general")
async def cmd_general(ctx, *, pregunta: str):
    await cmd_didactica(ctx, pregunta=pregunta)

@bot.command(name="lista")
async def cmd_lista(ctx):
    async with ctx.typing():
        archivos, error = await asyncio.to_thread(obtener_todos_pdfs)
        if error:
            await ctx.send(f"⚠️ {error}")
            return
        nombres = [f"• {a.display_name}" for a in archivos]
        texto = f"📚 **Textos cargados ({len(archivos)} PDFs):**\n" + "\n".join(nombres)
        for i in range(0, len(texto), 1900):
            await ctx.send(texto[i:i+1900])

@bot.command(name="resumir")
async def cmd_resumir(ctx, *, busqueda: str):
    async with ctx.typing():
        archivos, error = await asyncio.to_thread(obtener_todos_pdfs)
        if error:
            await ctx.send(f"⚠️ {error}")
            return
        termino = unicodedata.normalize("NFKD", busqueda.lower()).encode("ascii", "ignore").decode("ascii")
        encontrados = [a for a in archivos if termino in a.display_name.lower()]
        if not encontrados:
            await ctx.send(f"⚠️ No encontre ningun PDF con **{busqueda}**.")
            return
        nombres = ", ".join([f.display_name for f in encontrados[:2]])
        instruccion = f"Eres profesor experto en Didactica General. Resume y explica {nombres}: 1) Idea central, 2) Conceptos clave, 3) Aplicacion para examen. Basate SOLO en el PDF."
        try:
            respuesta = await generar_con_respaldo(encontrados[:2], instruccion)
            for i in range(0, len(respuesta.text), 1900):
                await ctx.send(respuesta.text[i:i+1900])
        except Exception as e:
            await ctx.send(f"❌ Error al resumir: {e}")

@bot.command(name="examen")
async def cmd_examen(ctx, tema: str = "general"):
    async with ctx.typing():
        archivos, error = await asyncio.to_thread(obtener_todos_pdfs)
        if error:
            await ctx.send(f"⚠️ {error}")
            return
        num = tema.lower().replace("u", "").replace("unidad", "").strip()
        if num in AUTORES_UNIDAD:
            pool = filtrar_por_unidad(archivos, num)
            titulo = f"Unidad {num}"
        else:
            pool = archivos
            titulo = "Toda la materia"

        if not pool:
            await ctx.send(f"⚠️ No encontre textos para {titulo}.")
            return

        elegidos = random.sample(pool, min(2, len(pool)))
        nombres = ", ".join([a.display_name for a in elegidos])
        instruccion = (
            f"Eres un profesor titular de Didactica General tomando examen final ({titulo}). "
            f"Basandote UNICAMENTE en los textos adjuntos ({nombres}), formula UNA pregunta de examen desafiante "
            "para un futuro docente (puede ser desarrollar un concepto clave, relacionar autores o analizar una situacion de aula). "
            "Indica sobre que autor/texto es la pregunta, pero NO des la respuesta todavia."
        )
        try:
            respuesta = await generar_con_respaldo(elegidos, instruccion)
            examenes_activos[ctx.author.id] = {
                "archivos": elegidos,
                "pregunta": respuesta.text
            }
            mensaje = (
                f"📝 **SIMULACRO DE EXAMEN ({titulo})**\n\n"
                f"{respuesta.text}\n\n"
                "👉 *Escribe `!responder` seguido de tu desarrollo para que te corrija.*"
            )
            for i in range(0, len(mensaje), 1900):
                await ctx.send(mensaje[i:i+1900])
        except Exception as e:
            await ctx.send(f"❌ Error al generar examen: {e}")

@bot.command(name="responder")
async def cmd_responder(ctx, *, respuesta_usuario: str):
    datos = examenes_activos.get(ctx.author.id)
    if not datos:
        await ctx.send("⚠️ No tienes ninguna pregunta de examen activa. Escribe `!examen 1`, `!examen 2`, `!examen 3` o `!examen general` primero.")
        return

    async with ctx.typing():
        instruccion = (
            "Eres un profesor titular de Didactica General corrigiendo un examen final. "
            "Evalua la respuesta del estudiante comparandola con los documentos PDF adjuntos.\n\n"
            f"Pregunta del examen:\n{datos['pregunta']}\n\n"
            f"Respuesta del estudiante:\n{respuesta_usuario}\n\n"
            "Organiza tu devolucion en:\n"
            "1) ✅ **Aciertos** (que conceptos explico bien)\n"
            "2) 🔍 **A mejorar o completar** (que falto segun los autores del PDF)\n"
            "3) 🏆 **Respuesta modelo de 10** (como redactarlo de forma completa para el examen)"
        )
        try:
            correccion = await generar_con_respaldo(datos["archivos"], instruccion)
            del examenes_activos[ctx.author.id]
            for i in range(0, len(correccion.text), 1900):
                await ctx.send(correccion.text[i:i+1900])
        except Exception as e:
            await ctx.send(f"❌ Error al corregir: {e}")

async def procesar_resumen_lista(ctx, lista_archivos, titulo):
    global detener_resumen
    detener_resumen = False
    await ctx.send(f"📚 **Iniciando resumen de {titulo}** ({len(lista_archivos)} textos). Usa `!parar` para detenerlo...")
    for idx, archivo in enumerate(lista_archivos, 1):
        if detener_resumen:
            await ctx.send("🛑 Resumen detenido.")
            return
        async with ctx.typing():
            instruccion = f"Eres profesor experto en Didactica General. Resume {archivo.display_name}: 1) Autor y tema central, 2) Conceptos clave, 3) Ideas para examen. Basate SOLO en el PDF."
            for intento in range(3):
                if detener_resumen:
                    break
                try:
                    respuesta = await generar_con_respaldo([archivo], instruccion)
                    txt = f"### 📄 [{idx}/{len(lista_archivos)}] {archivo.display_name}\n" + respuesta.text
                    for i in range(0, len(txt), 1900):
                        await ctx.send(txt[i:i+1900])
                    break
                except Exception as e:
                    err = str(e)
                    if ("429" in err or "503" in err or "UNAVAILABLE" in err) and intento < 2:
                        await ctx.send(f"⏳ Servidor ocupado con {archivo.display_name}. Reintentando en 30s...")
                        await asyncio.sleep(30)
                    else:
                        await ctx.send(f"⚠️ Error con {archivo.display_name}: {e}")
            if idx < len(lista_archivos) and not detener_resumen:
                await asyncio.sleep(35)
    if not detener_resumen:
        await ctx.send(f"✅ **¡Listo! Termine de resumir {titulo}.**")

@bot.command(name="resumir_unidad")
async def cmd_resumir_unidad(ctx, num_unidad: str):
    num = num_unidad.lower().replace("u", "").replace("unidad", "").strip()
    if num not in AUTORES_UNIDAD:
        await ctx.send("⚠️ Indica una unidad valida (`1`, `2` o `3`).")
        return
    archivos, error = await asyncio.to_thread(obtener_todos_pdfs)
    if error:
        await ctx.send(f"⚠️ {error}")
        return
    seleccionados = filtrar_por_unidad(archivos, num)
    if not seleccionados:
        await ctx.send(f"⚠️ No encontre textos para la Unidad {num}.")
        return
    await procesar_resumen_lista(ctx, seleccionados, f"la Unidad {num}")

@bot.command(name="resumir_todo")
async def cmd_resumir_todo(ctx):
    archivos, error = await asyncio.to_thread(obtener_todos_pdfs)
    if error:
        await ctx.send(f"⚠️ {error}")
        return
    await procesar_resumen_lista(ctx, archivos, "todos los textos")

@bot.command(name="ayuda")
async def cmd_ayuda(ctx):
    mensaje = (
        "🎓 **¡Hola! Soy Didactix, tu asistente virtual de Didáctica General.**\n"
        "Estoy entrenado exclusivamente con la bibliografía oficial de la cátedra (Unidades 1, 2 y 3).\n\n"
        "📌 **Consultas por Unidad:**\n"
        "• `!u1 [pregunta]` → Dudas sobre la Unidad 1 (Didáctica, currículum, tecnologías y aprendizaje ubicuo)\n"
        "• `!u2 [pregunta]` → Dudas sobre la Unidad 2 (Justicia curricular, diseño, lo grupal y enseñanza)\n"
        "• `!u3 [pregunta]` → Dudas sobre la Unidad 3 (Evaluación, programación y métodos de enseñanza)\n"
        "• `!didactica [pregunta]` o `!general [pregunta]` → Busca en toda la materia conectando autores\n\n"
        "📚 **Resúmenes y Bibliografía:**\n"
        "• `!lista` → Ver los 44 textos cargados en la cátedra\n"
        "• `!resumir [autor o tema]` → Ficha de estudio de un texto puntual (ej.: `!resumir Angulo Rasco`)\n"
        "• `!resumir_unidad [1/2/3]` → Resume todos los textos de una unidad uno por uno (`!parar` lo detiene)\n\n"
        "📝 **Práctica para Parciales y Finales:**\n"
        "• `!examen [1/2/3/general]` → Te hago una pregunta de examen sobre esa unidad\n"
        "• `!responder [tu desarrollo]` → Corrijo tu respuesta según los autores y te doy un modelo de 10"
    )
    await ctx.send(mensaje)

@bot.command(name="premios")
async def cmd_premios(ctx):
    mensaje = (
        "🎁 **TIENDA DE RECOMPENSAS DE LA CÁTEDRA (300 pts cada una)**\n"
        "Al alcanzar los **300 puntos** estudiando con Didactix, puedes canjearlos por uno de estos beneficios (sujetos a acuerdo con la cátedra):\n\n"
        "1️⃣ **`!canjear falta`** → Justificación de una inasistencia a clase.\n"
        "2️⃣ **`!canjear punto`** → +1 punto extra en un Trabajo Práctico o instancia evaluativa.\n\n"
        "📌 *Al canjear, se descuentan 300 pts y se emite un comprobante oficial para el equipo docente.*"
    )
    await ctx.send(mensaje)

@bot.command(name="canjear")
async def cmd_canjear(ctx, opcion: str = ""):
    if not ctx.guild:
        return
    opcion = opcion.lower().strip()
    if opcion not in ["falta", "punto"]:
        await ctx.send("⚠️ Indica qué recompensa quieres canjear: **`!canjear falta`** o **`!canjear punto`** (costo: 300 pts).")
        return

    datos = await cargar_puntos_desde_discord(ctx.guild)
    uid = str(ctx.author.id)
    pts_actuales = datos.get(uid, 0)

    if pts_actuales < 300:
        faltan = 300 - pts_actuales
        await ctx.send(f"⏳ Todavía te faltan **{faltan} puntos** para canjear un beneficio (tienes `{pts_actuales}/300 pts`). ¡Sigue practicando con `!examen` o consultas!")
        return

    datos[uid] = pts_actuales - 300
    puntos_cache[ctx.guild.id] = datos
    canal = discord.utils.get(ctx.guild.text_channels, name="registro-puntos")
    if canal:
        try:
            await canal.send(json.dumps(datos))
        except Exception:
            pass

    beneficio = "Justificación de 1 falta" if opcion == "falta" else "+1 punto en Trabajo Práctico / Evaluación"
    comprobante = (
        f"🎟️ **COMPROBANTE OFICIAL DE CANJE — DIDÁCTICA GENERAL**\n"
        f"• **Estudiante:** {ctx.author.mention} ({ctx.author.display_name})\n"
        f"• **Beneficio canjeado:** **{beneficio}**\n"
        f"• **Puntos utilizados:** `300 pts` (Saldo restante: `{datos[uid]} pts`)\n"
        f"📌 *Este mensaje queda registrado como constancia para la cátedra.*"
    )
    await ctx.send(comprobante)
    if canal:
        await canal.send(f"🎟️ REGISTRO CANJE: {ctx.author.display_name} -> {beneficio}")

@bot.command(name="parar")
async def cmd_parar(ctx):
    global detener_resumen
    detener_resumen = True
    await ctx.send("🛑 Deteniendo el resumen despues del texto actual...")

class KeepAliveHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Didactix activo 24/7")
    def log_message(self, format, *args):
        pass

def iniciar_web():
    puerto = int(os.environ.get("PORT", 8080))
    HTTPServer(("0.0.0.0", puerto), KeepAliveHandler).serve_forever()

threading.Thread(target=iniciar_web, daemon=True).start()
bot.run(DISCORD_TOKEN)



