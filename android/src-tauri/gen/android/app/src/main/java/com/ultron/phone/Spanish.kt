package com.ultron.phone

/**
 * Spanish for what the phone draws itself, over other apps: the bar that says what Pilot does and asks
 * before a risky tap. Everything else Ultron says is translated in the window (frontend/src/i18n), which
 * has these texts too. No Android in here, so SpanishTest checks it on any PC.
 */
object Spanish {
    /** Buttons that need a yes first, in Spanish. The same words as the PC's (src/ultron/languages/spanish.py). */
    const val RISKY =
        """env[iíÍ][ae](?:r|rlo|rla|rse|te|lo|la|me)?|mand[aáÁe](?:r|rlo|rla|rse|te|lo|la|me)?|public(?:a|á|ar|arlo)|publique|""" +
            """poste(?:a|ar)|coment(?:a|ar)|respond(?:e|er)|comparti[rd]?|comparte|tuitear|twittear|retuitear|compr(?:a|á|ar|""" +
            """e)(?: ahora)?|pag(?:a|á|ar|ue)|pago|abonar|contratar|girar|transf[ei]r(?:ir|e)|transfiere|transferencia|(?:realizar|""" +
            """hacer|confirmar|finalizar|enviar) (?:el )?(?:pedido|pago|compra|orden)|pedir|ordenar ahora|elimin(?:a|á|ar|e|arlo|arla)|""" +
            """borr(?:a|á|ar|e|arlo|arla|ar todo)|suprim(?:e|ir)|quitar|vaciar|papelera|format(?:ea|ear)|(?:des)?instal(?:a|á|ar|e)|""" +
            """actualizar(?: ahora)?|restablecer|resetear|reiniciar|apagar|desactivar|deshabilitar|cerrar (?:la )?sesi[oóÓ]n|""" +
            """salir de la cuenta|dar(?:se)? de baja|anular|permit(?:e|í|ir)|conceder|autoriz(?:a|á|ar|o)|acept(?:a|á|ar|o)|""" +
            """(?:estoy )?de acuerdo|confirm(?:a|á|ar|o)|aprobar|suscr[iíÍ]b(?:ir|irse|irme|ete|ase)|reserv(?:a|á|ar)|donar?|retirar|""" +
            """deposit(?:a|ar)|prueba gratis"""

    /** *text* in Spanish, or as it is when it isn't one of these. {0} is whatever stands there: one word may be a button's name and stays. */
    fun say(text: String): String {
        SAYS[text]?.let { return it }
        for ((pattern, own) in HOLES) {
            val found = pattern.matchEntire(text) ?: continue
            return HOLE.replace(own) { h -> found.groupValues[h.groupValues[1].toInt() + 1].let { if (it != text && ' ' in it) say(it) else it } }
        }
        return text
    }

    private val HOLE = Regex("""\{(\d)\}""")
    private val SAYS = mapOf(
        "STOP" to "DETENER",
        "Yes" to "Sí",
        "No" to "No",
        "Tap" to "Tocar",
        "Back" to "Atrás",
        "Enter" to "Enter",
        "Cancel" to "Cancelar",
        "Done" to "Listo",
        "Looking" to "Mirando",
        "Thinking" to "Pensando",
        "open \"{0}\"" to "abrir \"{0}\"",
        "Tap \"{0}\" in {1}?" to "¿Toco \"{0}\" en {1}?",
        "Tap \"{0}\" in {1}? It's next to \"{2}\"." to "¿Toco \"{0}\" en {1}? Está junto a \"{2}\".",
        "a button with no name" to "un botón sin nombre",
        "Press Enter in {0}? It may send this." to "¿Presiono Enter en {0}? Puede que esto se envíe.",
        "Pilot was switched off." to "El piloto se desactivó.",
        "Android stopped me." to "Android me detuvo.",
        "You pressed Volume Down twice, so I stopped." to "Presionaste bajar volumen dos veces, así que me detuve.",
        "You pressed STOP, so I stopped." to "Presionaste DETENER, así que me detuve.",
        "You stopped me." to "Me detuviste.",
        "I'm already driving. Press STOP first." to "Ya estoy manejando el teléfono. Presiona DETENER primero.",
        "Pilot hit a problem, so I stopped." to "El piloto tuvo un problema, así que me detuve.",
        "Show me \"{0}\": open the app, wait until I say \"{1}\", then do it once. If I miss a tap, I'll ask for it again." to "Muéstrame \"{0}\": abre la app, espera a que diga \"{1}\" y hazlo una vez. Si se me pasa un toque, te lo pido de nuevo.",
        "Okay, go on." to "Bien, continúa.",
        "Now touch what I should tap." to "Ahora toca lo que debo tocar yo.",
        "Open the app first, by its icon." to "Primero abre la app desde su ícono.",
        "That took over 10 minutes, so I stopped watching." to "Pasaron más de 10 minutos, así que dejé de mirar.",
        "Okay, I forgot what I saw." to "De acuerdo, olvidé lo que vi.",
        "I didn't see any steps, so there's nothing to repeat." to "No vi ningún paso, así que no hay nada que repetir.",
        "That button has no name I could find again, so I can't learn this one." to "Ese botón no tiene un nombre que pueda volver a encontrar, así que no puedo aprender esta tarea.",
        "{0}. {1}. Go ahead." to "{0}. {1}. Continúa.",
        "I can't see a button there." to "No veo un botón ahí.",
        "That didn't work. Try again." to "Eso no funcionó. Intenta de nuevo.",
        "That's more than {0} steps. Please teach me a shorter task." to "Son más de {0} pasos. Enséñame una tarea más corta.",
        "Touch it again." to "Tócalo de nuevo.",
        "I missed that tap" to "Se me pasó ese toque",
        "I couldn't read that button" to "No pude leer ese botón",
        "{0}. If it did something, undo it. Then press Tap and touch it again." to "{0}. Si hizo algo, deshazlo. Después presiona Tocar y tócalo de nuevo.",
        "{0}, so I went back. Touch it again." to "{0}, así que volví atrás. Tócalo de nuevo.",
        "{0} of {1}: {2}" to "{0} de {1}: {2}",
        "{0}, so I stopped at step {1} of {2}. If the app has changed, teach me again." to "{0}, así que me detuve en el paso {1} de {2}. Si la app cambió, enséñame de nuevo.",
        "I tapped \"{0}\", but it's still {1}. Please check." to "Toqué \"{0}\", pero no cambió. Revísalo, por favor.",
        "Done: {0}." to "Listo: {0}.",
        "Something went wrong at step {0}, so I stopped." to "Algo salió mal en el paso {0}, así que me detuve.",
        "I stay out of money, password and permission apps." to "No entro en apps de dinero, contraseñas ni permisos.",
        "I stay out of money, password and permission apps. Please open {0} yourself." to "No entro en apps de dinero, contraseñas ni permisos. Abre {0} tú, por favor.",
        "I stay out of money, password and permission screens. Please do that part yourself." to "No toco pantallas de dinero, contraseñas ni permisos. Haz esa parte tú, por favor.",
        "{0} isn't on this phone" to "{0} no está en este teléfono",
        "{0} didn't open" to "{0} no se abrió",
        "Going back didn't work" to "Volver atrás no funcionó",
        "Tapping \"{0}\" didn't work" to "Tocar \"{0}\" no funcionó",
        "That's a password box. Please fill it in yourself." to "Ese es un campo de contraseña. Complétalo tú, por favor.",
        "That's a password box. Please finish it yourself." to "Ese es un campo de contraseña. Termínalo tú, por favor.",
        "That looks like a card number. Please type it yourself." to "Eso parece un número de tarjeta. Escríbelo tú, por favor.",
        "Okay, I didn't do it." to "De acuerdo, no lo hice.",
        "Okay, I didn't send it." to "De acuerdo, no lo envié.",
        "The screen changed while I asked, so I didn't tap." to "La pantalla cambió mientras preguntaba, así que no toqué nada.",
        "The phone locked, so I stopped." to "El teléfono se bloqueó, así que me detuve.",
        "Android isn't showing me your screen. In its Accessibility settings, switch Ultron Pilot off and on again." to "Android no me muestra tu pantalla. En los ajustes de Accesibilidad, apaga y vuelve a encender Ultron Pilot.",
        "I can't see this screen, Android keeps it private. Please do this part yourself." to "No puedo ver esta pantalla, Android la mantiene privada. Haz esta parte tú, por favor.",
        "{0}. But I can't see {1} on the screen, so please check." to "{0}. Pero no veo {1} en la pantalla, así que revísalo.",
        "{0} is open. Tell me if there's more to do." to "{0} está abierta. Dime si falta algo.",
        "I tried {0} three times and nothing changed, so I stopped." to "Intenté {0} tres veces y nada cambió, así que me detuve.",
        "I stopped after {0} screens. Tell me if there's more to do." to "Me detuve después de {0} pantallas. Dime si falta algo.",
        "I couldn't work out what to do next, so I stopped." to "No supe qué hacer después, así que me detuve.",
        "My AI's limit is used up for now. Try again later, or add another free key in Settings, AI and keys." to "Se acabó el límite de mi IA por ahora. Intenta más tarde o agrega otra clave gratuita en Ajustes, IA y claves.",
        "My AI key wasn't accepted. Please check it in Settings, AI and keys." to "No aceptaron mi clave de IA. Revísala en Ajustes, IA y claves.",
        "None of my AIs answered. Try again in a moment." to "Ninguna de mis IA respondió. Intenta de nuevo en un momento.",
        "Open {0}" to "Abrir {0}",
        "Type \"{0}\"" to "Escribir \"{0}\"",
        "Go back" to "Volver atrás",
        "Press Enter" to "Presionar Enter",
        "Switch \"{0}\" on" to "Encender \"{0}\"",
        "Switch \"{0}\" off" to "Apagar \"{0}\"",
        "I couldn't repeat that: {0}." to "No pude repetir eso: {0}.",
        "another button has the same name" to "otro botón tiene el mismo nombre",
        "That button has no name I could find again." to "Ese botón no tiene un nombre que pueda volver a encontrar.",
        "there are {0} called \"{1}\"" to "hay {0} que se llaman \"{1}\"",
        "I can't find \"{0}\"" to "no encuentro \"{0}\"",
        "\"{0}\" was next to \"{1}\", but I can't see that now" to "\"{0}\" estaba junto a \"{1}\", pero ahora no lo veo",
        "\"{0}\" was next to \"{1}\", but now it's next to \"{2}\"" to "\"{0}\" estaba junto a \"{1}\", pero ahora está junto a \"{2}\"",
        "Tap \"{0}\"" to "Tocar \"{0}\"",
        "Learned \"{0}\"" to "Aprendí \"{0}\"",
        "I couldn't save that. Is the phone's storage full?" to "No pude guardarlo. ¿Está llena la memoria del teléfono?",
        "go ahead" to "continúa",
        "the text box" to "el campo de texto",
    )

    // The longest first: "Tap … in …? It's next to …" before "Tap … in …?".
    private val HOLES = SAYS.entries.filter { HOLE.containsMatchIn(it.key) }.sortedByDescending { it.key.replace(HOLE, "").length }
        .map { (english, own) -> Regex(HOLE.split(english).joinToString("([\\s\\S]*?)") { Regex.escape(it) }) to own }
}
