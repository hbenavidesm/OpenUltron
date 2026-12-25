/**
 * Spanish orders for what the phone does by itself. Each one becomes the English order it means, which
 * lib/commands, skills, routines, teach and phone already understand: one set of rules for every language.
 * Whole sentences only; anything else is null and goes to the AI. Your own words (a reminder, a song,
 * an app's name) stay as you said them.
 */
type Turn = [RegExp, string | ((m: RegExpMatchArray) => string | null)];

const POLITE = /^[^\p{L}\p{N}+]*(?:(?:oye|hola|hey|ok)[\s,.!]+)?(?:ultr[oó]n[\s,.!]+)?(?:por favor[\s,]+)?(?:(?:me )?(?:puedes|podr[ií]as) )?|(?:[\s,]+(?:por favor|porfa|ultr[oó]n|se[ñn]or|gracias))*[^\p{L}\p{N}%]*$/giu;
/** What was said without "oye Ultron, por favor". */
export const plain = (said: string): string => said.trim().replace(POLITE, '').trim();

const NUMBERS: Record<string, string> = { un: '1', una: '1', uno: '1', dos: '2', tres: '3', cinco: '5', diez: '10', quince: '15', veinte: '20', treinta: '30', media: '30' };
const UNITS: Record<string, string> = { s: 'seconds', m: 'minutes', h: 'hours' };
const SPAN = '(\\d{1,4}|una?|dos|tres|cinco|diez|quince|veinte|treinta) (segundos?|minutos?|horas?)|(media hora)';
const span = (n?: string, unit?: string, half?: string) => (half ? '30 minutes' : `${NUMBERS[n!.toLowerCase()] ?? n} ${UNITS[unit![0].toLowerCase()]}`);
// "las 7", "las 7:30 de la mañana", "la 1 y media", "19:05", "mediodía"
const CLOCK = '(?:las? )?(\\d{1,2})(?:[:. ](\\d{2})| y (media|cuarto))?(?: ?(am|pm|a\\. ?m\\.|p\\. ?m\\.)| de la (ma[ñn]ana|tarde|noche|madrugada))?|(mediod[ií]a|medianoche)';
const CLOCK_GROUPS = 6;
function clock(g: (string | undefined)[]): string {
  const [h, mi, part, half, time, word] = g;
  if (word) return /^media/i.test(word) ? 'midnight' : 'noon';
  const minute = part ? (/^media$/i.test(part) ? '30' : '15') : mi;
  const hour = Number(h);
  const pm = half ? /^p/i.test(half) : time ? /tarde|noche/i.test(time) : null;
  const night = !!time && /noche/i.test(time) && hour === 12; // "las 12 de la noche"
  return `${h}${minute ? `:${minute}` : ''}${pm === null || hour > 12 || hour === 0 ? '' : pm && !night ? ' pm' : ' am'}`;
}
const whole = (pattern: string) => new RegExp(`^(?:${pattern})$`, 'iu');
const SONG = '(?:canci[oó]n|tema|pista|video|m[uú]sica)';
const LIGHT = '(?:la |el )?(?:linterna|flash)';
const PAGES: Record<string, string> = { wifi: 'wifi', 'wi-fi': 'wifi', bluetooth: 'bluetooth', pantalla: 'display', sonido: 'sound', volumen: 'sound', 'batería': 'battery', bateria: 'battery', almacenamiento: 'storage', aplicaciones: 'apps', apps: 'apps', 'ubicación': 'location', ubicacion: 'location', notificaciones: 'notifications', '': '' };

const TURNS: Turn[] = [
  // ------------------------------------------------------------------ music and sound
  [whole(`(?:pausa|deten|det[eé]n|para|pon en pausa)(?: (?:la |el |esta |este )?${SONG})|pausa|pausar|pon pausa`), 'pause'],
  [whole(`(?:reanuda|contin[uú]a|sigue con)(?: (?:la |el )?${SONG})|reanudar?|pon m[uú]sica|dale play|pon play`), 'play music'],
  [whole(`(?:(?:pon|pasa a) )?(?:la |el )?(?:siguiente|pr[oó]xim[ao])(?: ${SONG})?|(?:salta|cambia)(?: de)? (?:la |el |esta |este )?${SONG}|(?:la )?${SONG} siguiente`), 'next song'],
  [whole(`(?:(?:pon|vuelve a) )?(?:la |el )?(?:${SONG} anterior|anterior ${SONG})`), 'previous song'],
  [whole('(?:sube(?:le)?|aumenta)(?: el| al)? volumen(?: un poco| m[aá]s)?|m[aá]s (?:fuerte|volumen)'), 'volume up'],
  [whole('(?:baja(?:le)?|reduce)(?: el| al)? volumen(?: un poco| m[aá]s)?|m[aá]s bajo|menos volumen'), 'volume down'],
  [whole('(?:(?:pon|sube|baja|deja|ajusta) )?(?:el )?volumen (?:al? |en )?(\\d{1,3})(?: ?%| por ciento)?'), 'volume $1'],
  [whole('silencia(?: (?:el |la )?(?:sonido|volumen|m[uú]sica|tel[eé]fono|celular))?|quita el sonido'), 'mute'],
  // ------------------------------------------------------------------ light, battery, settings
  [whole(`(?:enciende|prende|activa) ${LIGHT}`), 'turn on the flashlight'],
  [whole(`(?:apaga|desactiva) ${LIGHT}`), 'turn off the flashlight'],
  [whole('(?:cu[aá]nta bater[ií]a (?:tengo|queda|me queda|tiene el (?:celular|tel[eé]fono))|(?:nivel|estado) de (?:la )?bater[ií]a|c[oó]mo est[aá] la bater[ií]a|(?:la )?bater[ií]a)'), 'battery level'],
  [whole('(?:abre|muestra|ve a) (?:los |la )?(?:ajustes|configuraci[oó]n)(?: (?:de(?: la| las| el)?|del) ([\\p{L}-]+))?'), (m) => {
    const page = PAGES[(m[1] ?? '').toLowerCase()];
    return page === undefined ? null : `open ${page ? `${page} ` : ''}settings`;
  }],
  // ------------------------------------------------------------------ clock
  [whole(`(?:pon|crea|programa|activa|ponme)(?: una| la)? alarma (?:a|para) (?:${CLOCK})(?: (?:para|llamada|de) (.{1,60}))?`), (m) => `set an alarm for ${clock(m.slice(1))}${m[1 + CLOCK_GROUPS] ? ` for ${m[1 + CLOCK_GROUPS]}` : ''}`],
  [whole(`despi[eé]rtame a (?:${CLOCK})`), (m) => `wake me up at ${clock(m.slice(1))}`],
  [whole(`(?:(?:pon|crea|inicia|ponme) )?(?:un |el )?(?:temporizador|timer|cron[oó]metro) (?:de|por|para|en) (?:${SPAN})`), (m) => `set a timer for ${span(m[1], m[2], m[3])}`],
  [whole(`(?:recu[eé]rdame|av[ií]same) (?:en|dentro de) (?:${SPAN})(?: que)? (?:de )?(.{2,100})`), (m) => `remind me in ${span(m[1], m[2], m[3])} to ${m[4]}`],
  [whole(`(?:recu[eé]rdame|av[ií]same)(?: que| de)? (.{2,100}?) (?:en|dentro de) (?:${SPAN})`), (m) => `remind me to ${m[1]} in ${span(m[2], m[3], m[4])}`],
  [whole(`(?:recu[eé]rdame|av[ií]same) (ma[ñn]ana )?a (?:${CLOCK})( ma[ñn]ana)?(?: que| de)? (.{2,100})`), (m) => `remind me ${m[1] || m[8] ? 'tomorrow ' : ''}at ${clock(m.slice(2))} to ${m[9]}`],
  [whole(`(?:recu[eé]rdame|av[ií]same) (ma[ñn]ana )?(?:que |de )?(.{2,100}?)( ma[ñn]ana)? a (?:${CLOCK})( ma[ñn]ana)?`), (m) => `remind me ${m[1] || m[3] || m[10] ? 'tomorrow ' : ''}to ${m[2]} at ${clock(m.slice(4))}`],
  // ------------------------------------------------------------------ calls, camera, looks
  [whole('(?:llama|marca|disca) (?:al? )?(\\+?[\\d ()-]{3,20})'), 'call $1'],
  [whole('(?:(?:activa|abre|enciende|inicia|pon|entra (?:en|al)) )?(?:el )?modo (?:de )?(?:visi[oó]n|c[aá]mara)|(?:abre|enciende|activa) la c[aá]mara'), 'vision mode'],
  [whole('(?:sal|salir|cierra|apaga|quita|desactiva)(?: del?| el)? modo (?:de )?(?:visi[oó]n|c[aá]mara)|(?:cierra|apaga) la c[aá]mara'), 'exit vision mode'],
  [whole('(?:cambia|gira|voltea)(?: de| la)? c[aá]mara'), 'switch camera'],
  [whole('(?:(?:abre|usa|pon|muestra) )?(?:la )?c[aá]mara (?:trasera|de atr[aá]s)'), 'back camera'],
  [whole('(?:(?:abre|usa|pon|muestra) )?(?:la )?c[aá]mara (?:frontal|delantera|de selfies?)'), 'front camera'],
  [whole('(?:(?:abre|usa|pon|muestra) )?(?:las )?(?:dos|ambas) c[aá]maras'), 'both cameras'],
  [whole('(?:(?:activa|inicia|enciende|abre|pon) )?(?:el )?modo pilot[oe]'), 'pilot mode'],
  [whole('(?:(?:vuelve|cambia|pasa|regresa)(?:te)? al? (?:modo )?|modo )orbe|(?:quita|apaga|cierra|oculta) (?:el )?(?:modo )?(?:humanoide|holograma)'), 'back to the orb'],
  [whole('(?:(?:vuelve|cambia|pasa|ponte|pon|activa|muestra)(?:te)? (?:al? |en |el |la |tu )?)?(?:modo |forma |versi[oó]n )?(?:humanoide|holograma|humana)'), 'humanoid mode'],
  [whole('(?:aprende|graba|registra|memoriza|reconoce|configura) mi voz'), 'learn my voice'],
  [whole('(?:(?:empieza|inicia|abre|comienza) )?(?:una |un )?(?:nuev[ao] (?:conversaci[oó]n|chat)|(?:conversaci[oó]n|chat) nuev[ao])|empecemos de nuevo|olvida (?:esta|nuestra) conversaci[oó]n'), 'new conversation'],
  // ------------------------------------------------------------------ what you taught it
  [whole('(?:d[eé]jame|quiero|voy a) (?:ense[ñn]arte|mostrarte)(?: c[oó]mo)?(?: a)? (.{2,60})|te (?:ense[ñn]o|voy a ense[ñn]ar)(?: c[oó]mo)?(?: a)? (.{2,60})'), (m) => `teach you to ${m[1] ?? m[2]}`],
  [whole('qu[eé] te (?:he ense[ñn]ado|ense[ñn][eé])|qu[eé] tareas (?:sabes|conoces)|(?:muestra|lista) (?:mis |las )?tareas'), 'list my tasks'],
  // ------------------------------------------------------------------ memory
  [whole('qu[eé] (?:sabes|recuerdas)(?: de m[ií]| sobre m[ií])?|qu[eé] te (?:he pedido|ped[ií]) (?:que recuerdes|recordar)'), 'what do you remember'],
  [whole('(?:borra|elimina) tod[oa]s? (?:mis|tus|los) recuerdos'), 'delete all my memories'],
  [whole('olv[ií]da(?:lo)? todo(?: (?:lo que sabes de m[ií]|sobre m[ií]))?'), 'forget everything'],
  [whole('(?:recuerda|acu[eé]rdate(?: de)?|no olvides|anota)(?: que|:)? (?!c[oó]mo\\b|cu[aá]ndo\\b|qu[eé]\\b|qui[eé]n\\b|d[oó]nde\\b|esto\\b|eso\\b)(.{3,200})'), 'remember that $1'],
  // ------------------------------------------------------------------ routines
  [whole('(?:(?:cu[aá]les son|mu[eé]strame|lista|dime) )?(?:todas )?mis rutinas|qu[eé] rutinas (?:tengo|hay)'), 'my routines'],
  [whole('(?:borra|elimina|olvida) todas(?: mis| las)? rutinas'), 'delete all my routines'],
  [whole('(?:borra|elimina|olvida) (?:la |mi )?rutina (?:de |llamada )?(.+)'), 'delete the routine $1'],
  [whole('qu[eé] hace (?:la |mi )?rutina (?:de )?(.+)'), 'what does the $1 routine do'],
  // ------------------------------------------------------------------ last: names
  [whole(`(?:pon|reproduce|toca|escucha) (?!(?:un |una |el |la |los |las )?(?:juego|alarma|temporizador|timer|volumen|modo|recordatorio|algo)\\b)(.{2,80})`), (m) => {
    const what = m[1].replace(/^(?:(?:la|una|el|un) )?(?:canci[oó]n|tema|pista|video)s? (?:(?:llamad[ao]|titulad[ao]|de) )?/iu, '');
    const on = what.match(/^(.{2,}) en (youtube|spotify)$/iu);
    return `play ${on ? `${on[1]} on ${on[2]}` : what}`;
  }],
  [whole("(?:abre|abrir|lanza|inicia) (?:la app (?:de )?|el |la |los |las |mi )?([\\p{L}\\p{N} .'&+-]{1,40})"), 'open $1'],
];

const ON_PHONE = / (?:en|desde) (?:mi |el |este )?(?:tel[eé]fono|celular|m[oó]vil)$/iu;
const ELSEWHERE = / (?:en|desde) (?:mi |el |la |este )?(?:mac(?:book)?|pc|computador(?:a)?|laptop|notebook|equipo|servidor|dev)$/iu;

/** The English order *said* means, or null when it is none of these. */
export function order(said: string): string | null {
  const text = plain(said);
  const where = ON_PHONE.test(text) ? ' on my phone' : ELSEWHERE.test(text) ? ' on my mac' : '';
  const words = where ? text.replace(ON_PHONE, '').replace(ELSEWHERE, '') : text;
  for (const [pattern, turn] of TURNS) {
    const m = words.match(pattern);
    const english = m && (typeof turn === 'string' ? turn.replace(/\$(\d)/g, (_, n) => m[Number(n)] ?? '') : turn(m));
    if (english) return english.trim() + where;
  }
  return null;
}

/** "cuando diga hora de cine, …" -> its English frame. The steps after the phrase stay Spanish: each is read on its own. */
export const routineFrame = (said: string): string =>
  plain(said)
    .replace(/^(?:cuando|si|cada vez que) (?:yo )?diga (?:que )?/iu, 'when I say ')
    .replace(/^(?:crea|haz|agrega|a[ñn]ade) (?:una |la )?(?:nueva )?rutina (?:llamada |de |para )?/iu, 'make a routine called ')
    .replace(/^(?:cuando|cada vez que) (?:yo )?(?:llegue|vuelva|est[eé])(?: a| en)? (?:mi )?casa/iu, 'when I say estoy en casa')
    .replace(/^(?:cuando|cada vez que) (?:yo )?(?:salga|me vaya)(?: de (?:mi )?casa)?/iu, 'when I say me voy')
    .replace(/^(?:cuando|cada vez que) (?:yo )?me (?:acueste|vaya a (?:dormir|acostar))/iu, 'when I say buenas noches')
    .replace(/^(?:cuando|cada vez que) (?:yo )?me (?:despierte|levante)/iu, 'when I say buenos días');
