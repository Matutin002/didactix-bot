import os
import json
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
intents.members = True
bot = commands.Bot(command_prefix="!", intents=intents)

todos_los_pdfs = []
detener_resumen = False
examenes_activos = {}
puntos_cache = {}

NIVELES = [
    (300, "Bibliotecario/a del Server", discord.Color.gold()),
    (150, "Activo/a en el Debate", discord.Color.purple()),
    (50,  "Lector/a de Apuntes", discord.Color.blue()),
    (0,   "Nuevo/a en el Canal", discord.Color.green()),
]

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

def obtener_rango(pts):
    for minimo, nombre, color in NIVELES:
        if pts >= minimo:
            return nombre, color
    return "Nuevo/a en el Canal", discord.Color.green()

async def cargar_puntos_desde_discord(guild):
    global puntos_cache
    if not guild or guild.id in puntos_cache:
        return puntos_cache.get(guild.id, {})
    canal = discord.utils.get(guild.text_channels, name="registro-puntos")
    if not canal:
        puntos_cache[guild.id] = {}
        return {}
    async for msg in canal.history(limit=10):
        if msg.author == bot.user and msg.content.startswith("{"):
            try:
                puntos_cache[guild.id] = json.loads(msg.content)
                return puntos_cache[guild.id]
            except Exception:
                pass
    puntos_cache[guild.id] = {}
    return {}

async def sumar_puntos(ctx, cantidad, motivo):
    if not ctx.guild:
        return
    datos = await cargar_puntos_desde_discord(ctx.guild)
    uid = str(ctx.author.id)
    antes = datos.get(uid, 0)
    despues = antes + cantidad
    datos[uid] = despues
    puntos_cache[ctx.guild.id] = datos
    canal = discord.utils.get(ctx.guild.text_channels, name="registro-puntos")
    if canal:
        try:
            await canal.send(json.dumps(datos))
        except Exception as e:
            print(f"Aviso guardando puntos: {e}")
    rango_antes, _ = obtener_rango(antes)
    rango_despues, color_nuevo = obtener_rango(despues)
    if rango_despues != rango_antes:
        try:
            rol = discord.utils.get(ctx.guild.roles, name=rango_despues)
            if not rol:
                rol = await ctx.guild.create_role(name=rango_despues, color=color_nuevo)
            roles_viejos = [discord.utils.get(ctx.guild.roles, name=n) for _, n, _ in NIVELES if n != rango_despues]
            roles_viejos = [r for r in roles_viejos if r and r in ctx.author.roles]
            if roles_viejos:
                await ctx.author.remove_roles(*roles_viejos)
            await ctx.author.add_roles(rol)
        except Exception as e:
            print(f"Aviso asignando rol: {e}")
        await ctx.send(f"🎉 **¡SUBISTE DE NIVEL, {ctx.author.mention}!** (+{cantidad} pts por {motivo} | Total: **{despues} pts**)\n🏅 Nuevo rango: **{rango_despues}**")
    else:
        await ctx.send(f"✨ *+{cantidad} pts por {motivo} (Total: {despues} pts — Rango: {rango_despues})*", delete_after=15)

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
            return await asyncio.to_thread(client.models.generate_content, model=modelo, contents=contenidos + [instruccion])
        except Exception as e:
            ultimo_error = e
            if idx < len(modelos) - 1:
                await asyncio.sleep(5)
    raise ultimo_error

@bot.event
async def on_ready():
    print(f"Bot conectado como {bot.user} - Sistema completo activo!")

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
            instruccion = "Eres profesor asistente de Didactica General. Responde basandote UNICAMENTE en estos PDFs citando el autor. Si ninguno trata el tema, responde SOLO: NADA.\n\nPregunta: " + pregunta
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
        await sumar_puntos(ctx, 5, "consulta teórica")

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
            instruccion = f"Eres profesor asistente de Didactica General (Unidad {num_unidad}). Responde basandote UNICAMENTE en los PDFs citando el autor. Si ninguno trata el tema, responde SOLO: NADA.\n\nPregunta: {pregunta}"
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
        await sumar_puntos(ctx, 5, f"consulta en Unidad {num_unidad}")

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
        instruccion = f"Eres profesor experto en Didactica General. Resume {nombres}: 1) Idea central, 2) Conceptos clave, 3) Aplicacion para examen. Basate SOLO en el PDF."
        try:
            respuesta = await generar_con_respaldo(encontrados[:2], instruccion)
            for i in range(0, len(respuesta.text), 1900):
                await ctx.send(respuesta.text[i:i+1900])
            await sumar_puntos(ctx, 10, "ficha bibliográfica")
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
        instruccion = f"Eres profesor titular de Didactica General ({titulo}). Basandote SOLO en {nombres}, formula UNA pregunta de examen desafiante para un futuro docente. Indica el autor/texto, pero NO des la respuesta."
        try:
            respuesta = await generar_con_respaldo(elegidos, instruccion)
            examenes_activos[ctx.author.id] = {"archivos": elegidos, "pregunta": respuesta.text}
            mensaje = f"📝 **SIMULACRO DE EXAMEN ({titulo})**\n\n{respuesta.text}\n\n👉 *Escribe `!responder` seguido de tu desarrollo para que te corrija (+20 pts).*"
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
        instruccion = f"Eres profesor titular de Didactica General corrigiendo un examen.\nPregunta:\n{datos['pregunta']}\n\nRespuesta del estudiante:\n{respuesta_usuario}\n\nDevuelve:\n1) ✅ **Aciertos**\n2) 🔍 **A mejorar**\n3) 🏆 **Respuesta modelo de 10**"
        try:
            correccion = await generar_con_respaldo(datos["archivos"], instruccion)
            del examenes_activos[ctx.author.id]
            for i in range(0, len(correccion.text), 1900):
                await ctx.send(correccion.text[i:i+1900])
            await sumar_puntos(ctx, 20, "completar simulacro de examen")
        except Exception as e:
            await ctx.send(f"❌ Error al corregir: {e}")

@bot.command(name="perfil")
async def cmd_perfil(ctx):
    if not ctx.guild:
        return
    datos = await cargar_puntos_desde_discord(ctx.guild)
    pts = datos.get(str(ctx.author.id), 0)
    rango, _ = obtener_rango(pts)
    await ctx.send(f"🎓 **Perfil de {ctx.author.display_name}**\n• **Puntos:** {pts} pts\n• **Rango actual:** {rango}")

@bot.command(name="ranking")
async def cmd_ranking(ctx):
    if not ctx.guild:
        return
    datos = await cargar_puntos_desde_discord(ctx.guild)
    if not datos:
        await ctx.send("📊 Todavía no hay puntos registrados. ¡Haz una consulta o un `!examen`!")
        return
    ordenados = sorted(datos.items(), key=lambda x: x[1], reverse=True)[:10]
    lineas = ["🏆 **RANKING DE ESTUDIO — DIDÁCTICA GENERAL** 🏆\n"]
    medallas = ["🥇", "🥈", "🥉"]
    for idx, (uid, pts) in enumerate(ordenados):
        miembro = ctx.guild.get_member(int(uid))
        nombre = miembro.display_name if miembro else f"Estudiante ({uid[-4:]})"
        rango, _ = obtener_rango(pts)
        icono = medallas[idx] if idx < 3 else f"**{idx+1}.**"
        lineas.append(f"{icono} **{nombre}** — `{pts} pts` (*{rango}*)")
    await ctx.send("\n".join(lineas))

@bot.command(name="premios")
async def cmd_premios(ctx):
    await ctx.send("🎁 **TIENDA DE RECOMPENSAS (300 pts cada una)**\n1️⃣ **`!canjear falta`** → Justificación de una inasistencia.\n2️⃣ **`!canjear punto`** → +1 punto extra en TP o evaluación.\n📌 *Al canjear, se descuentan 300 pts y se emite un comprobante oficial para el equipo docente.*")

@bot.command(name="canjear")
async def cmd_canjear(ctx, opcion: str = ""):
    if not ctx.guild:
        return
    opcion = opcion.lower().strip()
    if opcion not in ["falta", "punto"]:
        await ctx.send("⚠️ Usa **`!canjear falta`** o **`!canjear punto`** (costo: 300 pts).")
        return
    datos = await cargar_puntos_desde_discord(ctx.guild)
    uid = str(ctx.author.id)
    pts_actuales = datos.get(uid, 0)
    if pts_actuales < 300:
        await ctx.send(f"⏳ Te faltan **{300 - pts_actuales} puntos** (tienes `{pts_actuales}/300 pts`).")
        return
    datos[uid] = pts_actuales - 300
    puntos_cache[ctx.guild.id] = datos
    canal = discord.utils.get(ctx.guild.text_channels, name="registro-puntos")
    if canal:
        try:
            await canal.send(json.dumps(datos))
        except Exception:
            pass
    beneficio = "Justificación de 1 falta" if opcion == "falta" else "+1 punto en TP / Evaluación"
    await ctx.send(f"🎟️ **COMPROBANTE OFICIAL**\n• **Estudiante:** {ctx.author.mention}\n• **Beneficio:** **{beneficio}**\n• **Saldo restante:** `{datos[uid]} pts`")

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
        "🎓 **¡Hola! Soy Didactix, tu asistente virtual de Didáctica General.** 📚\n"
        "Fui diseñado especialmente para acompañar a estudiantes y futuros docentes de la cátedra. "
        "Todas mis respuestas, resúmenes y exámenes se basan **exclusivamente en los 44 textos oficiales de la materia** (Unidades 1, 2 y 3), citando siempre a cada autor.\n\n"
        "📌 **1. Consultas Teóricas (+5 pts por consulta)**\n"
        "• `!u1 [pregunta]` → Dudas sobre la **Unidad 1** (Didáctica general, currículum, tecnologías y aprendizaje ubicuo)\n"
        "• `!u2 [pregunta]` → Dudas sobre la **Unidad 2** (Justicia curricular, diseño, lo grupal y enseñanza)\n"
        "• `!u3 [pregunta]` → Dudas sobre la **Unidad 3** (Evaluación, programación y métodos de enseñanza)\n"
        "• `!didactica [pregunta]` o `!general [pregunta]` → Busca en toda la materia conectando autores\n\n"
        "📖 **2. Resúmenes y Bibliografía (+10 pts por ficha)**\n"
        "• `!lista` → Ver los 44 textos cargados en la cátedra\n"
        "• `!resumir [autor o tema]` → Arma una ficha de estudio puntual *(ej.: `!resumir Angulo Rasco`)*\n"
        "• `!resumir_unidad [1 / 2 / 3]` → Resume todos los textos de una unidad uno por uno (`!parar` lo detiene)\n\n"
        "📝 **3. Simulacro de Examen (+20 pts por entrega)**\n"
        "• `!examen [1 / 2 / 3 / general]` → Te formulo una pregunta tipo parcial/final o caso de aula\n"
        "• `!responder [tu desarrollo]` → Corrijo tu respuesta según los autores y te doy una respuesta modelo de 10\n\n"
        "🏆 **4. Rangos de Estudio y Recompensas (300 pts)**\n"
        "• `!perfil` / `!ranking` → Mira tus puntos, tu rol en el servidor y el Top 10 de la comisión\n"
        "• `!premios` / `!canjear [falta / punto]` → Canjea **300 pts** por justificar una falta o sumar +1 punto en TP/evaluación"
    )
    await ctx.send(mensaje)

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


