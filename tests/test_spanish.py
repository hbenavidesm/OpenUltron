"""Ultron in Spanish: what it understands, what it says, and what stays closed."""

from __future__ import annotations

import ast
import re
import time
from datetime import datetime
from pathlib import Path

import pytest

from ultron import first_run, languages, ultron_voice
from ultron.languages import spanish
from ultron.server import assistant_tools, pc_control, ultron_brain

SRC = Path(languages.__file__).parents[1]


@pytest.fixture
def es(monkeypatch):
    monkeypatch.setenv("ULTRON_LANGUAGE", "es-CL")


# -- which language ------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "code"),
    [("es", "es"), ("es_CL.UTF-8", "es"), ("Spanish", "es"), ("C", ""), ("xx", "")],
)
def test_language_codes(value, code):
    assert languages.code_of(value) == code


def test_english_is_the_default_and_changes_nothing(monkeypatch):
    monkeypatch.delenv("ULTRON_LANGUAGE", raising=False)
    monkeypatch.delenv("ULTRON_REPLY_LANGUAGE", raising=False)
    assert languages.current() == "en"
    assert languages.reply_rule() == ""
    for text in languages.get("es")["says"]:
        assert languages.say(text) == text


# -- confirmations -------------------------------------------------------------

CLOSE = (
    "I'm about to close Safari (3 processes). Unsaved work there may be lost. "
    "Say yes to close it, or cancel."
)


@pytest.mark.parametrize(
    "said",
    [
        "sí",
        "Si",
        "sí, por favor",
        "Dale.",
        "claro que sí",
        "hazlo",
        "envíalo",
        "adelante, señor",
    ],
)
def test_a_whole_yes_approves(said):
    assert ultron_brain._YES.match(said)


@pytest.mark.parametrize(
    "said",
    [
        "si puedes, dime la hora",
        "sí pero espera",
        "ya",
        "bueno",
        "para",
        "claro que no",
        "dale una vuelta",
        "sí, no lo hagas",
    ],
)
def test_these_are_not_a_yes(said):
    assert not ultron_brain._YES.match(said)
    assert not ultron_brain._restates(said, CLOSE)


@pytest.mark.parametrize("said", ["cancela", "Cancélalo", "no", "mejor no", "detente"])
def test_no_cancels(said):
    assert ultron_brain._NO.match(said)


def test_a_yes_that_names_the_action_counts(es):
    question = languages.say(CLOSE)
    assert "sí, cierra Safari" in question
    assert ultron_brain._restates("sí, cierra Safari", CLOSE)
    assert ultron_brain._restates("Sí, cierra el Safari, por favor", CLOSE)
    assert not ultron_brain._restates("sí, cierra Chrome", CLOSE)
    assert not ultron_brain._restates("sí, cierra Safari pero mejor espera", CLOSE)
    assert not ultron_brain._restates("sí, नहीं", CLOSE)


def test_the_confirmation_asked_is_the_one_run(es, monkeypatch):
    ran = []
    monkeypatch.setattr(
        pc_control, "execute", lambda a, args: ran.append((a, args)) or "Closed Safari."
    )
    draft = {
        "kind": "pc",
        "tool": "close_app",
        "say": CLOSE,
        "action": "close_app",
        "args": {"name": "Safari"},
        "ts": time.time(),
    }
    for said, answer, count in [
        ("cancela", "De acuerdo, cancelado.", 0),
        ("sí, cierra Safari", "Cerré Safari.", 1),
    ]:
        ultron_brain._DRAFTS["t-es"] = dict(draft)
        out = list(
            ultron_brain.reply_stream("t-es", [{"role": "user", "content": said}])
        )
        assert out == [answer] and len(ran) == count


def test_a_spoken_yes_in_spanish_needs_the_owners_voice(es, monkeypatch):
    from ultron import voice_id

    monkeypatch.setattr(voice_id, "active", lambda: True)
    monkeypatch.setitem(
        ultron_brain._DRAFTS, "t-v", {"kind": "pc", "say": CLOSE, "ts": time.time()}
    )
    for said in ("sí", "sí, cierra Safari"):
        asked = [{"role": "user", "content": said}]
        assert ultron_brain._unverified_spoken_reply("t-v", True, asked)
    asked = [{"role": "user", "content": "cancela"}]
    assert not ultron_brain._unverified_spoken_reply("t-v", True, asked)


# -- orders --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("said", "order"),
    [
        ("Ultron, ¿qué hora es?", "what time is it"),
        ("oye Ultron, por favor sube el volumen", "volume up"),
        ("Baja el volumen, por favor", "volume down"),
        ("pon el volumen al 40%", "volume to 40"),
        ("volumen al 40 por ciento", "volume to 40"),
        ("silencio", None),  # stops Ultron; it isn't the PC's mute
        ("pausa la música", "pause"),
        ("siguiente canción", "next song"),
        ("la canción anterior", "previous song"),
        ("bloquea el mac", "lock my computer"),
        ("¿Qué hay en mi pantalla?", "what's on my screen"),
        ("abre la calculadora", "open calculator"),
        ("abre Safari", "open safari"),
        ("aprende mi voz", "learn my voice"),
        ("olvida mi voz", "forget my voice"),
        ("reiníciate", "restart yourself"),
        ("modo humanoide", "humanoid mode"),
        ("vuelve al orbe", "back to the orb"),
        ("sal del modo visión", "exit vision mode"),
        ("revisa el sistema", "system check"),
        ("¿qué hora es en Tokio?", None),
        ("borra mi voz del informe", None),
        ("cierra Safari", None),
        ("what time is it", None),
    ],
)
def test_orders(said, order):
    assert spanish.order(said) == order


def test_every_order_is_one_the_brain_knows():
    """A typo in the English side would silently send the order to the model."""
    for _pattern, english in spanish._ORDERS:
        text = ultron_brain._FILLER.sub("", english.replace(r"\1", "40"))
        assert any(p.fullmatch(text) for p, _ in ultron_brain._INSTANT), english


def test_instant_orders_answer_in_spanish(es, monkeypatch):
    calls = []

    def tool(conv, name, args, said=""):
        calls.append((name, args))
        return "Volume set to 40%."

    monkeypatch.setattr(ultron_brain, "_run_tool", tool)
    ask = [{"role": "user", "content": "Ultrón, pon el volumen al 40"}]
    assert list(ultron_brain.reply_stream("t-i", ask)) == ["Volumen al 40%."]
    assert calls == [("media_control", {"action": "set_volume", "level": 40})]


def test_the_time_and_the_day():
    assert spanish.clock(datetime(2026, 12, 25, 15, 4)) == "Son las 15:04."
    assert spanish.clock(datetime(2026, 12, 25, 1, 20)) == "Es la 1:20."
    assert (
        spanish.today(datetime(2026, 12, 25))
        == "Hoy es viernes 25 de diciembre de 2026."
    )


# -- the words that open a tool --------------------------------------------------


@pytest.mark.parametrize(
    ("tool", "args", "said", "opens"),
    [
        ("read_clipboard", {}, "lee lo que copié", True),
        ("read_clipboard", {}, "abre Notas", False),
        ("remember", {"fact": "x"}, "recuerda que estacioné en el 3", True),
        ("remember", {"fact": "x"}, "¿qué hora es?", False),
        ("set_reminder", {"text": "x"}, "recuérdame llamar a mamá", True),
        ("set_reminder", {"text": "x"}, "abre el correo", False),
    ],
)
def test_gates_know_spanish(monkeypatch, tmp_path, tool, args, said, opens):
    monkeypatch.setattr(assistant_tools, "_clipboard", lambda: "texto")
    monkeypatch.setattr(assistant_tools, "looks_secret", lambda _f: True)  # stop there
    out = str(assistant_tools.run(tool, args, said))
    assert out.startswith("Only") is not opens


@pytest.mark.parametrize(
    "said",
    [
        "cómo está el servidor del cliente hoy",
        "últimos correos de mi cliente",
        "el precio que le di al cliente",
    ],
)
def test_nothing_about_a_client_goes_to_a_search_engine(monkeypatch, said):
    sent = []
    monkeypatch.setattr(
        ultron_brain, "_run_tool", lambda c, n, a, s="": sent.append(n) or "{}"
    )
    monkeypatch.setattr(ultron_brain, "desktop_control_enabled", lambda: False)
    assert ultron_brain._prefetch("t", said) is None
    assert sent == []


@pytest.mark.parametrize(
    ("said", "place"),
    [
        ("¿cómo está el clima en Santiago?", "Santiago"),
        ("el clima de hoy en Viña del Mar", "Viña del Mar"),
        ("¿va a llover mañana en Concepción?", None),
        ("¿lloverá en Concepción mañana?", "Concepción"),
    ],
)
def test_weather_in_a_place(monkeypatch, said, place):
    asked = []
    monkeypatch.setattr(
        ultron_brain, "_run_tool", lambda c, n, a, s="": asked.append((n, a)) or "{}"
    )
    monkeypatch.setattr(ultron_brain, "desktop_control_enabled", lambda: False)
    ultron_brain._prefetch("t", said)
    if place:
        assert asked == [("get_weather", {"location": place})]


# -- what Ultron says ------------------------------------------------------------


def test_say_translates_only_its_own_sentences(es):
    say = languages.say
    assert say("Opened Safari.") == "Abrí Safari."
    assert say(" Reminder: llamar a mamá ") == " Recordatorio: llamar a mamá "
    assert say("Closed Notes. Volume up 10%.") == "Cerré Notas. Subí el volumen un 10%."
    assert say("El servidor está bien.") == "El servidor está bien."
    assert say("") == ""


def test_every_question_before_an_action_has_a_spanish_version(es):
    """A confirmation left in English could be approved without being understood."""
    asked = []
    for path in [*(SRC / "server").glob("*.py"), SRC / "server_link.py"]:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Dict):
                continue
            for key, value in zip(node.keys, node.values, strict=True):
                if isinstance(key, ast.Constant) and key.value == "confirm":
                    asked.append((path.name, value))
    checked = 0
    for name, value in asked:
        if not isinstance(value, ast.JoinedStr):
            continue
        text = "".join(
            v.value if isinstance(v, ast.Constant) else "Xy" for v in value.values
        )
        text = text.replace("about to Xy the PC", "about to sleep the PC")
        text = text.replace("yes to Xy,", "yes to sleep,")
        text = text.replace("about to Xy Xy starting", "about to enable Xy starting")
        said = languages.say(text)
        assert re.search(r"Di “sí, ", said) and "Say yes" not in said, (name, text)
        checked += 1
    assert checked >= 8


def test_the_voice_is_spanish_and_never_taken_for_hindi(es):
    assert languages.get("es")["tts_voice"].startswith("es-")
    assert not ultron_voice.is_hindi("No se sabe si se puede.")
    assert ultron_voice.is_hindi("नमस्ते")


def test_the_model_is_told_to_answer_in_spanish(es):
    assert "Spanish" in languages.reply_rule()


@pytest.mark.parametrize(
    ("said", "name"),
    [
        ("la Calculadora", "calculator"),
        ("Música", "music"),
        ("Visual Studio Code", "Visual Studio Code"),
    ],
)
def test_app_names(said, name):
    assert languages.app_name(said) == name


# -- the first start -------------------------------------------------------------


def test_the_setup_asks_in_the_computers_language(monkeypatch, tmp_path):
    monkeypatch.setattr(first_run, "get_config_dir", lambda: tmp_path)
    monkeypatch.setattr(first_run, "ollama_list", lambda url=None: None)
    monkeypatch.setattr(first_run, "check_key", lambda base, key: True)
    for name in ("LC_ALL", "LC_MESSAGES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LANG", "es_CL.UTF-8")
    said = []
    answers = iter(["1", "", "", "no", "sí"])

    def ask(question):
        said.append(question)
        return next(answers)

    values = first_run.run(ask, lambda q: "nvapi-test", said.append)
    assert values and values["ULTRON_LANGUAGE"] == "es"
    text = "\n".join(said)
    assert "¿Con qué IA debe pensar Ultron?" in text and "[S/n]" in text
    english = re.compile(r"\b(the|you|your|with|which|please|empty)\b", re.I)
    left = [s for s in said if english.search(re.sub(r"https?://\S+", "", s))]
    assert left == []
    path = first_run.write_keys(values)
    assert first_run.read_keys(path)["ULTRON_LANGUAGE"] == "es"


def test_the_language_can_be_saved_from_the_command_line(monkeypatch, tmp_path):
    from ultron.languages.__main__ import main

    monkeypatch.setattr(first_run, "get_config_dir", lambda: tmp_path)
    first_run.write_keys({"NVIDIA_API_KEY": "keep-me"})
    assert main(["es"]) == 0
    kept = first_run.read_keys()
    assert (kept["ULTRON_LANGUAGE"], kept["NVIDIA_API_KEY"]) == ("es", "keep-me")
    assert main(["xx"]) == 2


# -- the safety rules hold for apps and mails in Spanish -------------------------

RISKY = [
    *("Enviar", "Envía", "ENVÍALO", "Comprar ahora", "Pagar", "Finalizar compra"),
    *("Eliminar", "Borrar todo", "Publicar", "Permitir", "Aceptar", "Suscríbete"),
    "Cerrar sesión",
]
FREE = [
    "Buscar",
    "Ajustes",
    "Enviados",
    "Siguiente",
    "Compartidos",
    "Inicio",
    "Pedidos",
]


def _risky(text):
    return re.search(rf"\b(?:{spanish.RISKY})(?!\w)", text, re.I)


def test_buttons_in_spanish_ask_first():
    from ultron.server import browser_control

    for label in RISKY:
        assert _risky(label), label
        assert browser_control._RISKY_CLICK.search(label), label
    for label in FREE:
        assert not _risky(label), label
        assert not browser_control._RISKY_CLICK.search(label), label


def test_the_phone_uses_the_same_words():
    """android/…/Spanish.kt keeps a copy: a word added here belongs there too."""
    root = SRC.parents[1]
    kotlin = root / "android/src-tauri/gen/android/app/src/main/java/com/ultron/phone"
    if not kotlin.exists():
        pytest.skip("no Android sources in this install")
    text = (kotlin / "Spanish.kt").read_text(encoding="utf-8")
    block = text.split("const val RISKY =")[1].split("\n\n")[0]
    assert "".join(re.findall(r'"""(.*?)"""', block)) == spanish.RISKY


@pytest.mark.parametrize(
    ("text", "gone"),
    [
        ("mi contraseña: hunter2", "hunter2"),
        ("la contraseña del wifi es gatito", "gatito"),
        ("la clave de acme es Abc123", "Abc123"),
        ("Tu código es 482913, vence en 10 minutos", "482913"),
        ("código de verificación: 5521", "5521"),
    ],
)
def test_secrets_in_spanish_are_hidden(text, gone):
    from ultron.server.ultron_safety import looks_secret, redact

    assert gone not in redact(text)
    assert looks_secret(text)


@pytest.mark.parametrize(
    "text",
    [
        "la clave es la paciencia",
        "código postal 8320000",
        "reunión a las 10:30",
        "código de barras 12345678",
    ],
)
def test_plain_spanish_is_not_hidden(text):
    from ultron.server.ultron_safety import redact

    assert redact(text) == text


def test_password_fields_and_files_in_spanish():
    for field in ("Contraseña", "Ingresa tu clave", "Código de seguridad"):
        assert re.search(spanish.SECRET_FIELD, field, re.I), field
    assert assistant_tools._SECRET_FILE.search("contraseñas.txt")
    assert not assistant_tools._SECRET_FILE.search("informe de ventas.xlsx")
