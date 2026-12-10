import os
import glob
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

cache_unidades = {}
detener_resumen = False

def detectar_unidad(ruta):
    ruta_mayus = ruta.upper()
    if "UNIDAD IV" in ruta_mayus or "UNIDAD 4" in ruta_mayus:
        return "4"
    elif "UNIDAD III" in ruta_mayus or "UNIDAD 3" in ruta_mayus:
        return "3"
    elif "UNIDAD II" in ruta_mayus or "UNIDAD 2" in ruta_mayus:
        return "2"
    elif "UNIDAD I" in ruta_mayus or "UNIDAD 1" in ruta_mayus:
        return "1"
    return "otras"

def obtener_archivos_unidad(num_unidad):
    if num_unidad in cache_unidades and cache_unidades[num_unidad]:
        return cache_unidades[num_unidad], None

    ya_en_nube = {}
    try:
        for f in client.files.list():
            if f.display_name:
                ya_en_nube[f.display_name] = f
    except Exception as e:
        return [], f"Error conectando con Gemini API (revisa GEMINI_API_KEY en Render): {e}"

    rutas_pdf = glob.glob("**/*.pdf", recursive=True)
    if not rutas_pdf:
        return [], "No hay ningun archivo PDF subido en el repositorio de GitHub."

    lista = []
    for ruta in rutas_pdf:
        if detectar_unidad(ruta) == num_unidad:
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

    if not lista:
        carpetas = list(set([os.path.dirname(r) for r in rutas_pdf]))
        return [], f"Encontre {len(rutas_pdf)} PDFs en total, pero ninguno coincide con Unidad {num_unidad}. Carpetas detectadas: {carpetas[:5]}"

    cache_unidades[num_unidad] = lista
    return lista, None

@bot.event
async def on_ready():
    print(f"Bot conectado como {bot.user} - Listo al instante!")

async def responder_unidad(ctx, num_unidad, pregunta):
    async with ctx.typing():
        archivos, error = await asyncio.to_thread(obtener_archivos_unidad, num_unidad)
        if error:
            await ctx.send(f"⚠️ {error}")
            return

        instruccion = (
            f"Eres un profesor asistente experto en Didactica General (Unidad {num_unidad}). "
            "Responde basandote UNICAMENTE en los documentos PDF adjuntos. "
            "Cita siempre el autor o texto y explica con claridad.\n\n"
            f"Pregunta: {pregunta}"
        )
        try:
            respuesta = await asyncio.to_thread(
                client.models.generate_content,
                model="gemini-3.5-flash-lite",
                contents=archivos + [instruccion]
            )
            texto = respuesta.text
            for i in range(0, len(texto), 1900):
                await ctx.send(texto[i:i+1900])
        except Exception as e:
            await ctx.send(f"❌ Error al consultar Unidad {num_unidad}: {e}")

@bot.command(name="u1")
async def cmd_u1(ctx, *, pregunta: str):
    await responder_unidad(ctx, "1", pregunta)

@bot.command(name="u2")
async def cmd_u2(ctx, *, pregunta: str):
    await responder_unidad(ctx, "2", pregunta)

@bot.command(name="u3")
async def cmd_u3(ctx, *, pregunta: str):
    await responder_unidad(ctx, "3", pregunta)

@bot.command(name="u4")
async def cmd_u4(ctx, *, pregunta: str):
    await responder_unidad(ctx, "4", pregunta)

@bot.command(name="unidad")
async def cmd_unidad(ctx, unidad: str, *, pregunta: str):
    num = unidad.lower().replace("u", "").replace("unidad", "").strip()
    await responder_unidad(ctx, num, pregunta)

@bot.command(name="didactica")
async def cmd_didactica(ctx, unidad: str, *, pregunta: str):
    num = unidad.lower().replace("u", "").replace("unidad", "").strip()
    await responder_unidad(ctx, num, pregunta)

@bot.command(name="general")
async def cmd_general(ctx, *, pregunta: str):
    async with ctx.typing():
        muestra_global = []
        for u in ["1", "2", "3"]:
            archs, _ = await asyncio.to_thread(obtener_archivos_unidad, u)
            muestra_global.extend(archs[:2])
        if not muestra_global:
            await ctx.send("⚠️ No encontre textos cargados en las unidades.")
            return
        instruccion = (
            "Eres un profesor titular de Didactica General. "
            "Responde de forma integral conectando las unidades de la materia, basandote UNICAMENTE en los PDFs adjuntos. "
            "Cita siempre los autores.\n\n"
            f"Pregunta: {pregunta}"
        )
        try:
            respuesta = await asyncio.to_thread(
                client.models.generate_content,
                model="gemini-3.5-flash-lite",
                contents=muestra_global + [instruccion]
            )
            texto = respuesta.text
            for i in range(0, len(texto), 1900):
                await ctx.send(texto[i:i+1900])
        except Exception as e:
            await ctx.send(f"❌ Error en consulta general: {e}")

@bot.command(name="resumir")
async def cmd_resumir(ctx, *, busqueda: str):
    async with ctx.typing():
        termino = unicodedata.normalize("NFKD", busqueda.lower()).encode("ascii", "ignore").decode("ascii")
        encontrados = []
        for u in ["1", "2", "3", "4"]:
            archs, _ = await asyncio.to_thread(obtener_archivos_unidad, u)
            for archivo in archs:
                if termino in archivo.display_name.lower() and archivo not in encontrados:
                    encontrados.append(archivo)
        if not encontrados:
            await ctx.send(f"⚠️ No encontre ningun PDF con **{busqueda}**.")
            return
        nombres = ", ".join([f.display_name for f in encontrados[:2]])
        instruccion = (
            f"Eres un profesor experto en Didactica General. Resume y explica el texto: {nombres}. "
            "Incluye: 1) Idea central del autor, 2) Conceptos clave, y 3) Aplicacion practica para un examen. "
            "Basate UNICAMENTE en el PDF."
        )
        try:
            respuesta = await asyncio.to_thread(
                client.models.generate_content,
                model="gemini-3.5-flash-lite",
                contents=encontrados[:2] + [instruccion]
            )
            texto = respuesta.text
            for i in range(0, len(texto), 1900):
                await ctx.send(texto[i:i+1900])
        except Exception as e:
            await ctx.send(f"❌ Error al resumir: {e}")

@bot.command(name="resumir_unidad")
async def cmd_resumir_unidad(ctx, num_unidad: str):
    global detener_resumen
    detener_resumen = False
    num = num_unidad.lower().replace("u", "").replace("unidad", "").strip()
    await ctx.send(f"📚 Preparando textos de la Unidad {num}...")
    archivos, error = await asyncio.to_thread(obtener_archivos_unidad, num)
    if error:
        await ctx.send(f"⚠️ {error}")
        return
    await ctx.send(f"Iniciando resumen de la Unidad {num} ({len(archivos)} textos). Usa `!parar` para detenerlo...")
    for idx, archivo in enumerate(archivos, 1):
        if detener_resumen:
            await ctx.send("🛑 Resumen detenido.")
            return
        async with ctx.typing():
            instruccion = (
                f"Eres un profesor experto en Didactica General. Resume y explica con claridad el texto {archivo.display_name}: "
                "1) Autor y tema central, 2) Conceptos clave, y 3) Ideas principales para el examen. Basate SOLO en el PDF."
            )
            for intento in range(2):
                if detener_resumen:
                    break
                try:
                    respuesta = await asyncio.to_thread(
                        client.models.generate_content,
                        model="gemini-3.5-flash-lite",
                        contents=[archivo, instruccion]
                    )
                    txt = f"### 📄 [{idx}/{len(archivos)}] {archivo.display_name}\n" + respuesta.text
                    for i in range(0, len(txt), 1900):
                        await ctx.send(txt[i:i+1900])
                    break
                except Exception as e:
                    if "429" in str(e) and intento == 0:
                        await ctx.send(f"⏳ Limite de velocidad con {archivo.display_name}. Esperando 60s...")
                        await asyncio.sleep(60)
                    else:
                        await ctx.send(f"⚠️ Error con {archivo.display_name}: {e}")
            if idx < len(archivos) and not detener_resumen:
                await asyncio.sleep(35)
    if not detener_resumen:
        await ctx.send(f"✅ **¡Listo! Termine de resumir toda la Unidad {num}.**")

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
