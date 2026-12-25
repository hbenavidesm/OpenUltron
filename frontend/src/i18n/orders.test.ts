import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { HELP } from '../components/PhoneSettings';
import { parseCommand } from '../lib/commands';
import { isBargeIn, STOP_WORDS } from '../lib/echo';
import { cameraCommand, lookCommand } from '../lib/phone';
import { routineCommand } from '../lib/routines';
import { memoryCommand, wants } from '../lib/skills';
import { parseTask } from '../lib/teach';
import { setLocale, t } from './index';
import { order } from './orders';

vi.mock('../components/PhoneVision', () => ({ CAM_CSS: '', openCam: vi.fn() }));
vi.mock('@tauri-apps/api/core', () => ({ Channel: class {}, invoke: vi.fn(async (_: string, c: { action: string }) => ({ said: c.action === 'volume' ? 'Volume 40 percent.' : 'Opening Netflix.' })) }));

const NOW = new Date(2026, 11, 25, 10, 0);
const cmd = (said: string, linked = false) => parseCommand(said, linked, NOW);
beforeEach(() => {
  const kept = new Map<string, string>();
  vi.stubGlobal('localStorage', { getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => void kept.set(k, v) });
  setLocale('es');
});
afterEach(() => setLocale('en'));

describe('phone commands in Spanish', () => {
  it.each([
    ['oye Ultron, sube el volumen por favor', { action: 'louder' }],
    ['pon el volumen al 40%', { action: 'volume', number: 40 }],
    ['silencia el teléfono', { action: 'volume', number: 0 }],
    ['pausa la música', { action: 'pause' }],
    ['pon música', { action: 'play' }],
    ['siguiente canción', { action: 'next' }],
    ['enciende la linterna', { action: 'torch', number: 1 }],
    ['Apaga la linterna.', { action: 'torch', number: 0 }],
    ['¿cuánta batería me queda?', { action: 'battery' }],
    ['abre los ajustes de wifi', { action: 'settings', text: 'wifi' }],
    ['pon un temporizador de 10 minutos', { action: 'timer', number: 600 }],
    ['temporizador de media hora', { action: 'timer', number: 1800 }],
    ['pon una alarma a las 7:30 de la mañana', { action: 'alarm', hour: 7, minute: 30, text: '' }],
    ['despiértame a las 6 y media', { action: 'alarm', hour: 6, minute: 30, text: 'Wake up' }],
    ['recuérdame en 10 minutos sacar la ropa', { action: 'remindin', number: 600, text: 'sacar la ropa' }],
    ['recuérdame llamar a mamá a las 7 de la tarde', { action: 'remindat', hour: 19, minute: 0, text: 'llamar a mamá' }],
    ['recuérdame mañana a las 9 pagar la luz', { action: 'remindat', hour: 9, minute: 0, text: 'pagar la luz' }],
    ['llama al +56 9 1234 5678', { action: 'call', text: '+56912345678' }],
    ['pon Gracias a la Vida en YouTube', { action: 'playthis', text: 'Gracias a la Vida' }],
    ['abre Netflix', { action: 'open', text: 'Netflix' }],
  ])('%s', (said, want) => expect(cmd(said)).toEqual(want));
  it.each(['¿por qué el cielo es azul?', 'cuéntame un chiste', 'juguemos ajedrez', 'escribe un correo a Ana'])('for the AI: %s', (said) => expect(cmd(said)).toBeNull());
  it('does it where you say', () => {
    expect(cmd('abre Safari en mi mac')).toBeNull();
    expect(cmd('sube el volumen', true)).toBeNull(); // linked: the PC does it
    expect(cmd('sube el volumen en el celular', true)).toEqual({ action: 'louder' });
    expect(cmd('abre el log en el servidor')).toBeNull();
  });
});

describe('the rest of what it understands', () => {
  it('camera and looks', () => {
    expect(cameraCommand('modo visión', 'back')).toBe('on');
    expect(cameraCommand('sal del modo visión', 'back')).toBe('off');
    expect(cameraCommand('cámara frontal', 'back')).toBe('front');
    expect(cameraCommand('cambia la cámara', 'front')).toBe('back');
    expect(lookCommand('cambia a humanoide')).toBe('humanoid');
    expect(lookCommand('vuelve al orbe')).toBe('orb');
    expect(order('modo piloto')).toBe('pilot mode');
    expect(order('nueva conversación')).toBe('new conversation');
  });
  it('memory', () => {
    expect(memoryCommand('recuerda que estacioné en el nivel 3')).toBe('Voy a recordar: estacioné en el nivel 3.');
    expect(memoryCommand('¿qué recuerdas?')).toBe('Me pediste recordar: estacioné en el nivel 3.');
    expect(memoryCommand('mi contraseña es gatito')).toBeNull();
    expect(memoryCommand('recuerda que mi contraseña es gatito')).toMatch(/^No guardo contraseñas/);
    expect(memoryCommand('olvida lo de estacioné')).toBe('Olvidado: estacioné en el nivel 3.');
    expect(memoryCommand('¿recuerdas la película?')).toBeNull();
  });
  it('looks up weather and news, and never your clients', () => {
    expect(wants('¿cómo está el clima en Viña del Mar hoy?')).toEqual({ kind: 'weather', query: 'Viña del Mar' });
    expect(wants('¿va a llover mañana?')).toEqual({ kind: 'weather', query: '' });
    expect(wants('noticias sobre astronomía')).toEqual({ kind: 'news', query: 'astronomía' });
    expect(wants('busca en internet la altura del Aconcagua')).toEqual({ kind: 'web', query: 'la altura del Aconcagua' });
    expect(wants('cuánto cuesta el dólar hoy')?.kind).toBe('web');
    expect(wants('cómo está hoy el servidor del cliente')).toBeNull();
    expect(wants('cuál es el último pedido de mi cliente')).toBeNull();
  });
  it('tasks you teach it', () => {
    expect(parseTask('déjame enseñarte a pedir un taxi', [])).toEqual({ do: 'learn', name: 'pedir un taxi' });
    expect(parseTask('pedir un taxi', ['pedir un taxi'])).toEqual({ do: 'replay', name: 'pedir un taxi' });
    expect(parseTask('haz pedir un taxi', ['pedir un taxi'])).toEqual({ do: 'replay', name: 'pedir un taxi' });
    expect(parseTask('olvida cómo pedir un taxi', ['pedir un taxi'])).toEqual({ do: 'unlearn', name: 'pedir un taxi' });
    expect(parseTask('aprende mi voz', [])).toBeNull();
  });
  it('routines', async () => {
    expect(await routineCommand('cuando diga hora de cine, volumen 40 y abre Netflix')).toBe('Guardada. “hora de cine” hará esto: volumen 40 y abre Netflix.');
    expect(await routineCommand('Hora de cine')).toBe('Volumen al 40 por ciento. Abro Netflix.');
    expect(await routineCommand('mis rutinas')).toBe('Tienes una rutina: “hora de cine”.');
    expect(await routineCommand('borra la rutina hora de cine')).toBe('Borré la rutina “hora de cine”.');
    expect(await routineCommand('cuando llegue a casa te cuento')).toBeNull();
  });
  it('stops when told', () => {
    for (const s of ['para', 'Ultron, detente', 'espera', 'cállate por favor', 'Silencio.', 'Ultron, stop']) expect(STOP_WORDS.test(s), s).toBe(true);
    for (const s of ['para mañana qué tengo', 'espera un correo de Ana']) expect(STOP_WORDS.test(s), s).toBe(false);
    expect(isBargeIn('mejor cuéntame después sobre mañana', 'El clima en Santiago está despejado.')).toBe(true);
  });
  it('every example in “What you can say” is in Spanish', () => {
    for (const [name, text, say] of HELP) for (const s of [name, text, say]) if (s && !/Ultron$/.test(s)) expect(t(s), s).not.toBe(s);
  });
});
