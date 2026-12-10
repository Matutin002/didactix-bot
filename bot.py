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

def filtrar_por_unidad(archivos, num_unidad):
    claves = AUTORES_UNIDAD.get(num_unidad, [])
    return [a for a in archivos if any(c in a.display_name.lower() for c in claves)]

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
                resp = await asyncio.to_thread(
                    client.models.generate_content,
                    model="gemini-3.5-flash-lite",
                    contents=bloque + [instruccion]
                )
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

async def procesar_resumen_lista(ctx, lista_archivos, titulo):
    global detener_resumen
    detener_resumen = False
    await ctx.send(f"📚 **Iniciando resumen de {titulo}** ({len(lista_archivos)} textos). Usa `!parar` para detenerlo...")
    for idx, archivo in enumerate(lista_archivos, 1):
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
                    txt = f"### 📄 [{idx}/{len(lista_archivos)}] {archivo.display_name}\n" + respuesta.text
