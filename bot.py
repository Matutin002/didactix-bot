# Palabras clave (apellidos o títulos) de los textos de cada unidad
AUTORES_UNIDAD = {
    "1": ["rivilla", "odetti", "ubicuo", "baez", "angulo", "camilloni", "davini"],
    "2": ["litwin", "stenhouse", "gimeno", "sacristan", "feldman", "diker", "terigi"],
    "3": ["anis", "anijovich", "camilloni", "perrenoud", "evaluacion", "celman", "santos"],
}

@bot.command(name="resumir_unidad")
async def cmd_resumir_unidad(ctx, num_unidad: str):
    global detener_resumen
    detener_resumen = False
    num = num_unidad.lower().replace("u", "").replace("unidad", "").strip()
    claves = AUTORES_UNIDAD.get(num, [])

    if not claves:
        await ctx.send("⚠️ Indica una unidad válida (`1`, `2` o `3`). Ejemplo: `!resumir_unidad 1`")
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
        await ctx.send(f"⚠️ No encontré textos que coincidan con los autores configurados para la Unidad {num}. Usa `!lista` para revisar los nombres.")
        return

    await ctx.send(f"📚 **Iniciando resumen de la Unidad {num}** ({len(seleccionados)} textos). Usa `!parar` para detenerlo...")

    for idx, archivo in enumerate(seleccionados, 1):
        if detener_resumen:
            await ctx.send("🛑 Resumen detenido.")
            return
        async with ctx.typing():
            instruccion = (
                f"Eres un profesor experto en Didáctica General. Resume y explica con claridad el texto {archivo.display_name}: "
                "1) Autor y tema central, 2) Conceptos clave, y 3) Ideas principales para el examen. Básate SOLO en el PDF."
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
                        await ctx.send(f"⏳ Límite de velocidad con {archivo.display_name}. Esperando 60s...")
                        await asyncio.sleep(60)
                    else:
                        await ctx.send(f"⚠️ Error con {archivo.display_name}: {e}")
            if idx < len(seleccionados) and not detener_resumen:
                await asyncio.sleep(35)

    if not detener_resumen:
        await ctx.send(f"✅ **¡Listo! Terminé de resumir la Unidad {num}.**")
