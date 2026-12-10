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

todos_los_pdfs = []
detener_resumen = False

AUTORES_UNIDAD = {
    "1": ["rivilla", "odetti", "ubicuo", "baez", "angulo", "camilloni", "davini"],
    "2": ["litwin", "stenhouse", "gimeno", "sacristan", "feldman", "diker", "terigi"],
    "3": ["anis", "anijovich", "camilloni", "perrenoud", "evaluacion", "celman", "santos"],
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
        return [], f"Error conectando con Gemini API (revisa GEMINI_API_KEY en Render): {e}"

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

@bot.event
async def on_ready():
    print(f"Bot conectado como {bot.user} - Listo para responder!")

@bot.command(name="didactica")
async def cmd_didactica(ctx, *, pregunta: str):
    async with ctx.typing():
        archivos, error = await asyncio.to_thread(obtener_todos_pdfs)
        if error:
            await ctx.send(f"⚠️ {error}")
            return

        bloques = [archivos[i:i+15] for i in range(0, len(archivos), 15)]
        respuestas_parciales = []

        for idx, bloque in enumerate(bloques, 1):
            instruccion = (
                "Eres un profesor asistente experto en Didactica General. "
                "Busca si en estos documentos PDF adjuntos hay informacion para responder la pregunta del estudiante. "
                "Si la hay, responde citando el autor o texto exacto. "
                "Si ninguno de estos documentos trata el tema, responde UNICAMENTE con la palabra: NADA.\n\n"
                f"Pregunta: {pregunta}"
            )
            try:
                resp = await asyncio.to_thread(
                    client.models.generate_content,
                    model="gemini-3.5-flash-lite",
                    contents=bloque + [instruccion]
                )
                txt = resp.text.strip()
                if txt and "NADA" not in txt[:15].upper():
                    respuestas_parciales.append(txt)
            except Exception as e:
                print(f"Aviso en bloque {idx}: {e}")

        if not respuestas_parciales:
            await ctx.send("No encontre informacion sobre esa pregunta en los apuntes cargados. Prueba formularla con otras palabras o menciona un autor.")
            return

        resultado_final = "\n\n---\n\n".join(respuestas_parciales)
        for i in range(0, len(resultado_final), 1900):
            await ctx.send(resultado_final[i:i+1900])

@bot.command(name="u1")
async def cmd_u1(ctx, *, pregunta: str):
    await cmd_didactica(ctx, pregunta=pregunta)

@bot.command(name="u2")
async def cmd_u2(ctx, *, pregunta: str):
    await cmd_didactica(ctx, pregunta=pregunta)

@bot.command(name="u3")
async def cmd_u3(ctx, *, pregunta: str):
    await cmd_didactica(ctx, pregunta=pregunta)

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
            await ctx.send(f"⚠️ No encontre ningun PDF con **{busqueda}**. Usa `!lista` para ver los nombres exactos.")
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
    claves = AUTORES_UNIDAD.get(num, [])

    if not claves:
        await ctx.send("⚠️ Indica una unidad valida (`1`, `2` o `3`). Ejemplo: `!resumir_unidad 1`")
        return

    archivos, error = await asyncio.to_thread(obtener_todos_pdfs)
    if error:
        await ctx.send(f"⚠️ {error}")
        return

    seleccionados = [
        a for a in archivos
        if any(clave in a.display_name.lower() for clave in claves)
    ]

    if not seleccionados:
        await ctx.send(f"⚠️ No encontre textos que coincidan con los autores de la Unidad {num}. Usa `!lista` para revisar los nombres.")
        return

    await ctx.send(f"📚 **Iniciando resumen de la Unidad {num}** ({len(seleccionados)} textos). Usa `!parar` para detenerlo...")

    for idx, archivo in enumerate(seleccionados, 1):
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
                    txt = f"### 📄 [{idx}/{len(seleccionados)}] {archivo.display_name}\n" + respuesta.text
                    for i in range(0, len(txt), 1900):
                        await ctx.send(txt[i:i+1900])
                    break
                except Exception as e:
                    if "429" in str(e) and intento == 0:
                        await ctx.send(f"⏳ Limite de velocidad con {archivo.display_name}. Esperando 60s...")
                        await asyncio.sleep(60)
                    else:
                        await ctx.send(f"⚠️ Error con {archivo.display_name}: {e}")
            if idx < len(seleccionados) and not detener_resumen:
                await asyncio.sleep(35)

    if not detener_resumen:
        await ctx.send(f"✅ **¡Listo! Termine de resumir la Unidad {num}.**")

@bot.command(name="resumir_todo")
async def cmd_resumir_todo(ctx):
    global detener_resumen
    detener_resumen = False
    archivos, error = await asyncio.to_thread(obtener_todos_pdfs)
    if error:
        await ctx.send(f"⚠️ {error}")
        return
    await ctx.send(f"📚 Iniciando resumen de los {len(archivos)} textos uno por uno. Usa `!parar` para detenerlo...")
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
