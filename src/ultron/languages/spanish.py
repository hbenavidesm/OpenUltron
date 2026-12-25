"""Spanish orders that need no model, as the English ones the brain already knows.

"Ultron, sube el volumen" is the instant command "volume up": one table of orders here,
one table of actions there. Whole sentences only, matched without accents (speech to
text drops them now and then). Anything longer goes to the model, as in English.
"""

# ruff: noqa: E501 -- one order per line reads better than broken patterns

from __future__ import annotations

import re

from ultron import languages

_MACHINE = r"(?:mac(?:book)?|pc|computador(?:a)?|ordenador|equipo|laptop|notebook|portatil|sistema)"
_N = r"(\d{1,3})(?: ?%| por ciento)?"
_THE = r"(?:el |la |los |las |mi |tu |este |esta )?"
_ON = r"(?:(?:activa|activar|inicia|iniciar|enciende|prende|abre|pon|ponte en|entra (?:en|al|a)|pasa al?|cambia al?) )?"
_OFF = r"(?:sal|salir|salte|cierra|apaga|desactiva|quita|termina|deten)"
_SONG = r"(?:cancion|tema|pista|video|musica)"

# (the whole sentence, without accents and politeness; the English order it means)
_ORDERS: list[tuple[str, str]] = [
    (rf"{_OFF}(?: del?| el)? modo pilot[oe]", "exit pilot mode"),
    (rf"{_ON}(?:el )?modo pilot[oe]", "pilot mode"),
    (rf"{_OFF}(?: del?| el)? modo (?:de )?(?:vision|camara)", "exit vision mode"),
    (rf"{_ON}(?:el )?modo (?:de )?(?:vision|camara)", "vision mode"),
    (r"(?:olvida|borra|elimina|restablece) mi voz", "forget my voice"),
    (
        r"(?:aprende|graba|registra|memoriza|reconoce|configura) mi voz",
        "learn my voice",
    ),
    (r"reiniciate|reinicia(?:te)? ultron|reinicia a ultron", "restart yourself"),
    (
        r"(?:haz|ejecuta|corre|inicia)(?:te)? (?:una |la |tu )?(?:autoprueba|prueba de ti mismo)|pruebate(?: a ti mismo)?",
        "test yourself",
    ),
    (
        rf"(?:revisa|chequea|analiza|diagnostica|haz (?:un |una )?(?:chequeo|revision|diagnostico|analisis) (?:del?|a)) {_THE}{_MACHINE}(?: completo)?"
        rf"|(?:chequeo|revision|diagnostico) (?:del?|de mi|de la|de el) {_MACHINE}",
        "system check",
    ),
    (
        r"(?:que hora es|que horas son|dime la hora|la hora)(?: ahora)?",
        "what time is it",
    ),
    (
        r"(?:que (?:dia|fecha) es(?: hoy)?|a que (?:dia |fecha )?estamos(?: hoy)?|(?:dime )?la fecha(?: de hoy)?|que fecha tenemos)",
        "what day is it",
    ),
    (
        rf"(?:(?:pon|sube|baja|deja|ajusta|coloca|cambia) )?(?:el )?volumen (?:al?|en) {_N}",
        r"volume to \1",
    ),
    (
        r"(?:sube(?:le)?|subir|aumenta)(?: el| al)? volumen(?: un poco| mas)?|mas (?:fuerte|volumen)",
        "volume up",
    ),
    (
        r"(?:baja(?:le)?|bajar|reduce|disminuye)(?: el| al)? volumen(?: un poco| mas)?|menos volumen",
        "volume down",
    ),
    (
        r"silencia(?: (?:el |la )?(?:sonido|audio|volumen|musica))?|quita(?:le)? el (?:sonido|volumen)|pon(?:te)?(?:lo)? en silencio",
        "mute",
    ),
    (r"(?:quita el silencio|activa el sonido|devuelve el sonido)", "unmute"),
    (
        rf"(?:pausa(?:r|la|lo)?|pon pausa|deten|para)(?: a)?(?: (?:la |el |esta |este )?{_SONG})|pausa|pausalo|pausala|pon pausa",
        "pause",
    ),
    (
        rf"(?:reanuda|continua|sigue con|dale play a|reproduce)(?: (?:la |el )?{_SONG})|dale play|pon play|pon musica|reanuda",
        "resume",
    ),
    (
        rf"(?:(?:pon|pasa a|salta a|reproduce) )?(?:la |el )?(?:siguiente|proxim[ao])(?: {_SONG})?|(?:salta|cambia)(?: de)?(?: (?:la |el |esta |este )?{_SONG})|(?:la |el )?{_SONG} siguiente|otra cancion",
        "next song",
    ),
    (
        rf"(?:(?:pon|vuelve a|reproduce) )?(?:la |el )?(?:{_SONG} anterior|anterior {_SONG})",
        "previous song",
    ),
    (
        rf"(?:(?:pon|sube|baja|deja|ajusta) )?(?:el )?brillo(?: de la pantalla)? (?:al?|en) {_N}",
        r"brightness to \1",
    ),
    (rf"bloquea(?:r)? {_THE}(?:{_MACHINE}|pantalla)", "lock my computer"),
    (
        r"(?:que (?:hay|ves|sale|aparece|tengo) en (?:mi |la )?pantalla|(?:lee|mira|describe|revisa) (?:mi |la )?pantalla|que estoy viendo)(?: ahora)?",
        "what's on my screen",
    ),
    (
        r"baja(?: en)? la pagina(?: un poco| mas)?|desplaza(?:te)? hacia abajo",
        "scroll down",
    ),
    (
        r"sube(?: en)? la pagina(?: un poco| mas)?|desplaza(?:te)? hacia arriba",
        "scroll up",
    ),
    (
        r"(?:(?:ve|pasa|cambia) a )?(?:la )?(?:siguiente pestana|pestana siguiente|proxima pestana)",
        "next tab",
    ),
    (
        r"(?:(?:ve|pasa|cambia|vuelve) a )?(?:la )?(?:pestana anterior|anterior pestana)",
        "previous tab",
    ),
    (
        r"(?:vuelve|ve|regresa)(?: hacia)? atras|(?:vuelve a )?(?:la )?pagina anterior",
        "go back",
    ),
    (r"ve(?: hacia)? adelante|(?:ve a )?(?:la )?pagina siguiente", "go forward"),
    (
        r"(?:(?:vuelve|volver|cambia|pasa|regresa)(?:te)? al? (?:modo )?|modo )orbe|(?:quita|apaga|cierra|oculta) (?:el )?(?:humanoide|holograma)",
        "back to the orb",
    ),
    (
        r"(?:(?:vuelve|cambia|pasa|ponte|pon|activa|muestra)(?:te)? (?:al? |en |el |la )?)?(?:modo |forma |version )?(?:humanoide|holograma)",
        "humanoid mode",
    ),
]
_COMPILED = [(re.compile(p), order) for p, order in _ORDERS]
_OPEN = re.compile(
    r"(?:abre|abrir|abreme|lanza|ejecuta|inicia) ((?:el |la |los |las |mi )?[a-z][a-z0-9 .]{1,30})"
)
# "oye Ultron, por favor, ¿puedes …?" and "…, por favor, señor"
_POLITE = re.compile(
    r"^\W*(?:(?:oye|hola|hey|ok)\W+)?(?:ultron\W+)?(?:por favor\W+)?(?:(?:me )?(?:puedes|podrias|quiero que)\s+)?"
    r"|(?:\W+(?:por favor|porfa|ultron|senor|gracias))*\W*$"
)


def plain(said: str) -> str:
    """What was said: lower case, no accents, no politeness around it."""
    text = re.sub(r"\s+", " ", languages.fold(said).lower())
    return _POLITE.sub("", text).strip()


def order(said: str) -> str | None:
    """The English instant order that *said* means, or None when it isn't one."""
    text = plain(said)
    for pattern, english in _COMPILED:
        if m := pattern.fullmatch(text):
            return m.expand(english)
    if m := _OPEN.fullmatch(text):
        return f"open {languages.app_name(re.sub(r'^(?:el|la|los|las|mi) ', '', m[1]))}"
    return None


_DAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_MONTHS = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
    "septiembre", "octubre", "noviembre", "diciembre",
)  # fmt: skip


def clock(now) -> str:  # noqa: ANN001
    """'Son las 15:04.' / 'Es la 1:20.'"""
    return f"{'Es la' if now.hour == 1 else 'Son las'} {now.hour}:{now:%M}."


def today(now) -> str:  # noqa: ANN001
    return f"Hoy es {_DAYS[now.weekday()]} {now.day} de {_MONTHS[now.month - 1]} de {now.year}."


# -- words the safety rules look for ------------------------------------------------
# Apps, pages and mails in Spanish: the English words alone would let "Enviar" be
# clicked without asking, and "contraseña: …" reach the cloud. They hold whatever
# language Ultron speaks. A button says "Enviar", "Envía", "Envíe" or "Envíalo".

_VERB = r"(?:r|rlo|rla|rse|te|lo|la|me)?"
# What goes out to other people, or costs money.
OUTBOUND = (
    r"env[iíÍ][ae]"
    + _VERB
    + r"|mand[aáÁe]"
    + _VERB
    + r"|public(?:a|á|ar|arlo)|publique"
    r"|poste(?:a|ar)|coment(?:a|ar)|respond(?:e|er)|comparti[rd]?|comparte|tuitear|twittear|retuitear"
    r"|compr(?:a|á|ar|e)(?: ahora)?|pag(?:a|á|ar|ue)|pago|abonar|contratar|girar|transf[ei]r(?:ir|e)|transfiere|transferencia"
    r"|(?:realizar|hacer|confirmar|finalizar|enviar) (?:el )?(?:pedido|pago|compra|orden)|pedir|ordenar ahora"
)
# What needs a yes first: all of that, and what deletes, installs, agrees or signs up.
RISKY = (
    OUTBOUND
    + r"|elimin(?:a|á|ar|e|arlo|arla)|borr(?:a|á|ar|e|arlo|arla|ar todo)|suprim(?:e|ir)|quitar|vaciar"
    r"|papelera|format(?:ea|ear)|(?:des)?instal(?:a|á|ar|e)|actualizar(?: ahora)?|restablecer|resetear|reiniciar|apagar"
    r"|desactivar|deshabilitar|cerrar (?:la )?sesi[oóÓ]n|salir de la cuenta|dar(?:se)? de baja|anular"
    r"|permit(?:e|í|ir)|conceder|autoriz(?:a|á|ar|o)|acept(?:a|á|ar|o)|(?:estoy )?de acuerdo|confirm(?:a|á|ar|o)|aprobar"
    r"|suscr[iíÍ]b(?:ir|irse|irme|ete|ase)|reserv(?:a|á|ar)|donar?|retirar|deposit(?:a|ar)|prueba gratis"
)
# A box that takes a password or a code.
SECRET_FIELD = r"contrase[nñÑ]a|\bclave\b|c[oóÓ]digo de (?:verificaci|seguridad|acceso)|n[uúÚ]mero de (?:la )?tarjeta"
# "contraseña: x", "mi clave es x1", "código de verificación 482913". "La clave es la
# paciencia" and "código postal 8320000" stay.
LABELLED_SECRET = (
    r"\b(contrase[nñ]a|clave|pin|c[oó]digo secreto|token)((?:\s+(?:de|del)\s+[\w.@-]+){0,3}"
    r"(?:\s*[:=]\s*|\s+es\s+(?=\S*\d)))([^\s&]+)"
)
PASSWORD_IS = r"\b(contrase[nñ]a)((?:\s+(?:de|del)\s+[\w.@-]+){0,3}\s+es:?\s+)([^\s&]+)"
ONE_TIME_CODE = (
    r"\b((?:tu|su) c[oó]digo|c[oó]digo de (?:verificaci[oó]n|seguridad|acceso|confirmaci[oó]n"
    r"|autorizaci[oó]n|un solo uso)|clave din[aá]mica|superclave|verificaci[oó]n|inicio de sesi[oó]n)\b"
    r"([^.\n\d]{0,40}?)\b(\d{4,8})\b"
)
SECRET_FILE = r"contrase[nñ]a|\bclaves?\b|credencial|secreto|semilla|billetera"
