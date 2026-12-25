/**
 * The interface in Spanish. The code keeps its English texts; this turns a text into Spanish as
 * it is shown, from es.json ("English": "Español", with {0} {1} where something is filled in).
 * Texts rendered by React pass through here by themselves (jsx-runtime.ts); t() is for the rest:
 * what Ultron says, notices, browser dialogs. A text that isn't in es.json comes back unchanged.
 */
import es from './es.json';

const WORDS = es as Record<string, string>;
const has = (s: string) => Object.prototype.hasOwnProperty.call(WORDS, s); // no Object.hasOwn: old WebViews
const LONGEST = 600; // longer is somebody's text, not the interface's
const KEPT = 3000;

/** The language chosen in Settings; before anyone chose, the device's. */
export function locale(): 'es' | 'en' {
  let lang = '';
  try {
    lang = JSON.parse(localStorage.getItem('ultron.settings') || '{}').lang || '';
  } catch {
    /* unreadable settings: the device decides */
  }
  if (!lang && typeof navigator !== 'undefined') lang = navigator.language || '';
  return /^es\b/i.test(lang) ? 'es' : 'en';
}

let spanish = locale() === 'es';
/** For tests, and for the page itself after a change of language. */
export const setLocale = (code: 'es' | 'en') => {
  spanish = code === 'es';
  if (typeof document !== 'undefined') document.documentElement.lang = spanish ? 'es' : 'en';
};
export const inSpanish = () => spanish;
/** For dates and numbers: Spanish, or what the code asked for. */
export const dateLocale = (otherwise?: string): string | undefined => (spanish ? 'es' : otherwise);

type Template = { literal: string; pattern: RegExp; order: number[]; own: string };
let templates: Template[] | null = null;
const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const letters = (s: string) => s.replace(/[^\p{L}]/gu, '').length;

function compile(): Template[] {
  const out: (Template & { weight: number })[] = [];
  for (const [english, own] of Object.entries(WORDS)) {
    const parts = english.split(/\{(\d+)\}/); // text, number, text, number, text
    if (parts.length < 3) continue;
    const texts = parts.filter((_, i) => i % 2 === 0);
    const weight = letters(texts.join(''));
    if (weight < 4) continue; // "{0} of {1}" would catch other people's sentences
    out.push({
      weight,
      literal: texts.reduce((a, b) => (b.length > a.length ? b : a)),
      pattern: new RegExp(`^${parts.map((p, i) => (i % 2 ? '([\\s\\S]*?)' : escape(p))).join('')}$`),
      order: parts.filter((_, i) => i % 2).map(Number),
      own,
    });
  }
  return out.sort((a, b) => b.weight - a.weight);
}

const known = new Map<string, string | null>();

/** *text* in Spanish, or null when it isn't one of the interface's. */
export function find(text: string, depth = 0): string | null {
  const core = text.trim();
  if (!core || core.length > LONGEST) return null;
  let own = known.get(core);
  if (own === undefined) {
    own = has(core) ? WORDS[core] : null;
    if (own === null && letters(core) >= 4) {
      for (const it of (templates ??= compile())) {
        const m = core.includes(it.literal) && core.match(it.pattern);
        if (!m) continue;
        const filled = new Map(it.order.map((n, i) => [n, m[i + 1]]));
        own = it.own.replace(/\{(\d+)\}/g, (_, n) => {
          const value = filled.get(Number(n)) ?? ''; // "10 minutes" inside "Timer started: {0}."
          return depth < 2 && value.length <= 80 ? (find(value, depth + 1) ?? value) : value;
        });
        break;
      }
    }
    if (known.size >= KEPT) known.clear();
    known.set(core, own);
  }
  if (own === null) return null;
  const at = text.indexOf(core);
  return text.slice(0, at) + own + text.slice(at + core.length);
}

/** *text* in the language of the interface. */
export const t = (text: string): string => (spanish ? (find(text) ?? text) : text);

if (typeof document !== 'undefined' && spanish) document.documentElement.lang = 'es';
