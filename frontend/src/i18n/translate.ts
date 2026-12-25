/** Turns the texts of one HTML element into Spanish. Used by the JSX runtimes next to it. */
import { Fragment } from 'react/jsx-runtime';
import { find, inSpanish, t } from './index';

const SHOWN = ['title', 'placeholder', 'aria-label', 'alt'];
const RAW = new Set(['code', 'pre', 'samp', 'kbd', 'textarea', 'style', 'script']);

const isText = (c: unknown) => typeof c === 'string' || typeof c === 'number';
const isEmpty = (c: unknown) => c === null || c === undefined || typeof c === 'boolean';

/** JSX splits "{n} findings" into a number and a text: they are looked up together first. */
function children(kids: unknown[]): unknown[] {
  const out = [...kids];
  for (let i = 0; i < out.length; i++) {
    if (Array.isArray(out[i])) out[i] = children(out[i] as unknown[]);
    if (!isText(out[i])) continue;
    let end = i + 1;
    while (end < out.length && (isText(out[end]) || isEmpty(out[end]))) end++;
    const run = out.slice(i, end);
    const whole = run.length > 1 ? find(run.filter(isText).join('')) : null;
    if (whole !== null) out.splice(i, run.length, whole, ...run.slice(1).map(() => null));
    else for (let j = i; j < end; j++) if (typeof out[j] === 'string') out[j] = t(out[j] as string);
    i = end - 1;
  }
  return out;
}

/** The same props with their texts in Spanish. `translate="no"` keeps what people and AIs wrote. */
export function props<P>(type: unknown, given: P): P {
  if (!inSpanish() || !given || (typeof type !== 'string' && type !== Fragment)) return given;
  const p = given as Record<string, unknown>;
  if (p.translate === 'no') return given;
  const next = { ...p };
  for (const name of SHOWN) if (typeof p[name] === 'string') next[name] = t(p[name] as string);
  if (RAW.has(type as string)) return next as P;
  // An option without a value has its text as one: keep the value the code expects.
  if (type === 'option' && p.value === undefined && isText(p.children)) next.value = p.children;
  if (typeof p.children === 'string') next.children = t(p.children);
  else if (Array.isArray(p.children)) next.children = children(p.children);
  return next as P;
}
