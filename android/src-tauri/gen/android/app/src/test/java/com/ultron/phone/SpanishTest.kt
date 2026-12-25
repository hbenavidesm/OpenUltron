package com.ultron.phone

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** A phone in Spanish: the same taps ask first, the same secrets stay hidden, and the question can be understood. */
class SpanishTest {
    @Test fun asksBeforeRiskyTaps() {
        for (l in listOf("Enviar", "Envía", "Comprar ahora", "Pagar", "Eliminar chat", "Borrar", "Publicar", "Permitir", "Aceptar", "Acepto", "Confirmar pedido", "Suscríbete", "Cerrar sesión", "Desinstalar", "Transferir"))
            assertTrue(l, PilotRules.risky(l, ""))
        for (l in listOf("Buscar", "Alarma", "Ajustes", "Enviados", "Siguiente", "Compartidos", "Pedidos", "Paganini", "Inicio")) assertFalse(l, PilotRules.risky(l, ""))
        assertTrue(PilotRules.risky("Comentar", "", drafted = true))
        assertTrue(PilotRules.enterIsSafe("Buscar en YouTube", ""))
        assertFalse(PilotRules.enterIsSafe("Escribe un mensaje", ""))
    }

    @Test fun staysOutOfMoneyAndPasswords() {
        for (a in listOf("BancoEstado", "Banco de Chile", "Santander", "Mercado Pago", "Tenpo", "ClaveÚnica", "Contraseñas")) assertTrue(a, PilotRules.blocked(a))
        for (a in listOf("Spotify", "Maps", "Cámara")) assertFalse(a, PilotRules.blocked(a))
        assertTrue(PilotRules.secretField("Contraseña", ""))
        assertTrue(PilotRules.secretField("Código de verificación", ""))
        assertEquals("Tu código es [hidden]", PilotRules.redact("Tu código es 482913"))
    }

    @Test fun opensTheAppNamed() {
        val apps = listOf("YouTube", "Spotify")
        assertEquals("YouTube", PilotRules.firstApp("abre YouTube y busca gatos", apps))
        assertEquals("Spotify", PilotRules.firstApp("Por favor, abre Spotify", apps))
        assertEquals(null, PilotRules.firstApp("abre la puerta", apps))
    }

    @Test fun saysItInSpanish() {
        assertEquals("¿Toco \"Enviar\" en WhatsApp?", Spanish.say("Tap \"Enviar\" in WhatsApp?"))
        assertEquals("¿Toco \"Done\" en Chat? Está junto a \"Ana\".", Spanish.say("Tap \"Done\" in Chat? It's next to \"Ana\"."))
        assertEquals("¿Toco \"un botón sin nombre\" en Chat?", Spanish.say("Tap \"a button with no name\" in Chat?"))
        assertEquals("2 de 5: Tocar \"Enviar\"", Spanish.say("2 of 5: Tap \"Enviar\""))
        assertEquals("Sí", Spanish.say("Yes"))
        assertEquals("Ya está todo.", Spanish.say("Ya está todo."))
    }
}
