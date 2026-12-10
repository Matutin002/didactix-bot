# 🎓 Didactix — Asistente Virtual de Didáctica General

**Didactix** es un asistente pedagógico virtual desarrollado para acompañar a estudiantes y futuros docentes en el estudio de **Didáctica General**.

A diferencia de un chat generalista, Didactix responde consultas, elabora fichas bibliográficas y toma simulacros de examen basándose **exclusivamente en los 44 textos oficiales de la cátedra** (Unidades 1, 2 y 3), citando siempre a los autores correspondientes para evitar información externa o imprecisiones.

---

## 🎯 Propósito Pedagógico
* **Acompañamiento continuo (24/7):** Disponible desde celular o computadora a través de Discord, sin necesidad de instalar programas adicionales.
* **Rigor bibliográfico:** Todas las explicaciones están ancladas en los autores trabajados en clase (Camilloni, Davini, Litwin, Angulo Rasco, Contreras, Feldman, Anijovich, Perrenoud, Gimeno Sacristán, Souto, entre otros).
* **Preparación activa para exámenes:** Permite pasar de la lectura pasiva a la práctica mediante preguntas de desarrollo tipo parcial/final con devolución formativa inmediata.

---

## 🛠️ Guía de Comandos para Estudiantes

### 1. Consultas Teóricas por Unidad
* **`!u1 [pregunta]`** — Responde sobre la **Unidad 1** (Didáctica general, currículum, tecnologías y aprendizaje ubicuo).
  * *Ejemplo:* `!u1 ¿Cómo define Angulo Rasco al currículum?`
* **`!u2 [pregunta]`** — Responde sobre la **Unidad 2** (Justicia curricular, diseño, lo grupal y enseñanza).
  * *Ejemplo:* `!u2 ¿Qué plantea Marta Souto sobre lo grupal en la clase escolar?`
* **`!u3 [pregunta]`** — Responde sobre la **Unidad 3** (Evaluación, programación y métodos de enseñanza).
  * *Ejemplo:* `!u3 ¿Cuál es la diferencia entre programar y planificar según Davini?`
* **`!didactica [pregunta]`** o **`!general [pregunta]`** — Realiza una búsqueda transversal en toda la bibliografía conectando autores de distintas unidades.

---

### 2. Resúmenes y Exploración Bibliográfica
* **`!lista`** — Muestra el listado completo de los 44 textos cargados en la cátedra.
* **`!resumir [autor o palabra clave]`** — Elabora una ficha de estudio (idea central, conceptos clave y aplicación para examen) de un texto puntual.
  * *Ejemplo:* `!resumir justicia curricular`
* **`!resumir_unidad [1 / 2 / 3]`** — Genera secuencialmente las fichas de estudio de todos los textos de una unidad.
* **`!parar`** — Detiene de inmediato un resumen por unidad en curso.

---

### 3. Simulacro de Examen y Retroalimentación Formativa
* **`!examen [1 / 2 / 3 / general]`** — Formula una pregunta desafiante de examen o un caso de aula basado en textos de la unidad elegida.
* **`!responder [tu desarrollo]`** — Evalúa tu respuesta comparándola con la bibliografía oficial y devuelve:
  1. **Aciertos** conceptuales.
  2. **Aspectos a profundizar** según los autores.
  3. **Respuesta modelo** completa para el examen.

---

### 4. Ayuda Rápida
* **`!ayuda`** — Muestra el menú de bienvenida y todos los comandos dentro del canal de Discord.

---

## ⚙️ Arquitectura y Despliegue (Para la Cátedra)
El sistema funciona con una arquitectura en la nube sin costo de mantenimiento:
1. **Repositorio (GitHub):** Almacena el código en Python (`bot.py`) y la bibliografía en PDF.
2. **Motor de IA (Google Gemini API):** Procesa los documentos originales de la cátedra mediante `google-genai`.
3. **Interfaz (Discord):** Canal accesible y familiar para estudiantes desde cualquier dispositivo.
4. **Servidor 24/7 (Render + UptimeRobot):** Mantiene el asistente activo de forma permanente.

### ¿Cómo actualizar bibliografía en futuras cohortes?
Para agregar un texto nuevo al programa, basta con subir el archivo PDF al repositorio en GitHub (**Add file → Upload files**) y añadir una palabra clave de su título o autor en el diccionario `AUTORES_UNIDAD` dentro de `bot.py`. El servidor se actualiza automáticamente en 1 minuto.
