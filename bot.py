import os
import glob
import asyncio
import unicodedata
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

unidades = {}
cargando = False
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

def preparar_pdfs():
    ya_en_nube = {}
    try:
        for f in client.files.list():
            if f.display_name:
                ya_en_nube[f.display_name] = f
    except Exception as e:
        print(f"Aviso al listar nube: {e}")

    rutas_pdf = glob.glob("apuntes/**/*.pdf", recursive=True)
    resultado = {}

    for ruta in rutas_pdf:
        unidad = detectar_unidad(ruta)
        if unidad not in resultado:
            resultado[unidad] = []

        nombre_limpio = unicodedata.normalize("NFKD", os.path.basename(ruta)).encode("ascii", "ignore").decode("ascii")
        if nombre_limpio in ya_en_nube:
            resultado[unidad].append(ya_en_nube[nombre_limpio])
        else:
            print(f"Subiendo a Unidad {unidad}: {nombre_limpio}")
            try:
                with open(ruta, "rb") as f:
                    archivo = client.files.upload(file=f, config={"mime_type": "application/pdf", "display_name": nombre_limpio})
                    resultado[unidad].append(archivo)
            except Exception as e:
                print(f"Error con {nombre_limpio}: {e}")
    return resultado

@bot.event
async def on_ready():
    global unidades, cargando
    print(f"Bot conectado como {bot.user}")
    if unidades or cargando:
        return
    cargando = True
    print("Organizando apuntes por unidad...")
    unidades = await asyncio.to_thread(preparar_pdfs)
    cargando = False
    for u, lista in sorted(unidades.items()):
        print(f"Unidad {u}: {len(lista)} textos listos.")
    print("Todo listo! Comandos: !u1, !u2, !u3, !u4, !general, !resumir, !resumir_unidad y !parar.")

async def responder_unidad(ctx, num_unidad, pregunta):
    if cargando or not unidades:
        await ctx.send("Todavia estoy organizando los apuntes, dame unos segundos.")
        return
    archivos = unidades.get(num_unidad, [])
    if not archivos:
        await ctx.send(f"No encontre textos cargados para la Unidad {num_unidad}.")
        return
    async with ctx.typing():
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
            await ctx.send(f"Error al consultar Unidad {num_unidad}: {e}")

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

@bot.command(name="didactica")
async def cmd_didactica(ctx, unidad: str, *, pregunta: str):
    num = unidad.lower().replace("u", "").replace("unidad", "").strip()
    if num not in ["1", "2", "3", "4"]:
        await ctx.send("Indica la unidad primero. Ejemplo: !didactica 1 Que es el curriculum?")
        return
    await responder_unidad(ctx, num, pregunta)

@bot.command(name="general")
async def cmd_general(ctx, *, pregunta: str):
    if cargando or not unidades:
        await ctx.send("Todavia estoy organizando los apuntes, dame unos segundos.")
        return
    muestra_global = []
    for u in sorted(unidades.keys()):
        muestra_global.extend(unidades[u][:2])
    async with ctx.typing():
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
            await ctx.send(f"Error en consulta general: {e}")

@bot.command(name="resumir")
async def cmd_resumir(ctx, *, busqueda: str):
    if cargando or not unidades:
        await ctx.send("Todavia estoy organizando los apuntes, dame unos segundos.")
        return
    termino = unicodedata.normalize("NFKD", busqueda.lower()).encode("ascii", "ignore").decode("ascii")
    encontrados = []
    for lista in unidades.values():
        for archivo in lista:
            if termino in archivo.display_name.lower() and archivo not in encontrados:
                encontrados.append(archivo)
    if not encontrados:
        await ctx.send(f"No encontre ningun PDF con {busqueda}.")
        return
    async with ctx.typing():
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
            await ctx.send(f"Error al resumir: {e}")

@bot.command(name="resumir_unidad")
async def cmd_resumir_unidad(ctx, num_unidad: str):
    global detener_resumen
    detener_resumen = False
    num = num_unidad.lower().replace("u", "").replace("unidad", "").strip()
    archivos = unidades.get(num, [])
    if not archivos:
        await ctx.send(f"No encontre textos en la Unidad {num}.")
        return
    await ctx.send(f"Iniciando resumen de la Unidad {num} ({len(archivos)} textos). Usa !parar para detenerlo...")
    for idx, archivo in enumerate(archivos, 1):
        if detener_resumen:
            await ctx.send("Resumen detenido.")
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
                    txt = f"### [{idx}/{len(archivos)}] {archivo.display_name}\n" + respuesta.text
                    for i in range(0, len(txt), 1900):
                        await ctx.send(txt[i:i+1900])
                    break
                except Exception as e:
                    if "429" in str(e) and intento == 0:
                        await ctx.send(f"Limite de velocidad con {archivo.display_name}. Esperando 60s...")
                        await asyncio.sleep(60)
                    else:
                        await ctx.send(f"Error con {archivo.display_name}: {e}")
            if idx < len(archivos) and not detener_resumen:
                await asyncio.sleep(35)
    if not detener_resumen:
        await ctx.send(f"Listo! Termine de resumir toda la Unidad {num}.")

@bot.command(name="parar")
async def cmd_parar(ctx):
    global detener_resumen
    detener_resumen = True
    await ctx.send("Deteniendo el resumen despues del texto actual...")

import threading
from http.server import HTTPServer, BaseHTTPRequestHandler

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

