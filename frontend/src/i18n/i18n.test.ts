import kotlin from '../../../android/src-tauri/gen/android/app/src/main/java/com/ultron/phone/Spanish.kt?raw';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import es from './es.json';
import { find, setLocale, t } from './index';
import { jsx, jsxs } from './jsx-runtime';

const html = (el: unknown) => renderToStaticMarkup(el as ReturnType<typeof createElement>);
beforeEach(() => setLocale('es'));
afterEach(() => setLocale('en'));

describe('es.json', () => {
  const holes = (s: string) => new Set(s.match(/\{\d+\}/g) ?? []);
  it('fills in nothing the English text does not have', () => {
    for (const [english, own] of Object.entries(es)) {
      expect(own.trim(), english).not.toBe('');
      for (const h of holes(own)) expect(holes(english).has(h), `${english} → ${own}`).toBe(true);
    }
  });
  it('says the same as the bar the phone draws itself', () => {
    const pairs = [...kotlin.matchAll(/^ {8}("(?:[^"\\]|\\.)*") to ("(?:[^"\\]|\\.)*"),$/gm)];
    expect(pairs.length).toBeGreaterThan(60);
    for (const [, english, own] of pairs) expect((es as Record<string, string>)[JSON.parse(english)], english).toBe(JSON.parse(own));
  });
});

describe('t', () => {
  it('leaves everything alone in English', () => {
    setLocale('en');
    expect(t('Settings')).toBe('Settings');
  });
  it.each([
    ['Settings', 'Ajustes'],
    ['  Settings ', '  Ajustes '],
    ['Timer started: 10 minutes.', 'Temporizador iniciado: 10 minutos.'],
    ['Forgotten: la llave está en el cajón.', 'Olvidado: la llave está en el cajón.'],
    ['4m ago', 'hace 4 min'],
    ['Good morning, sir', 'Buenos días, sir'],
  ])('%s', (english, own) => expect(t(english)).toBe(own));
  it.each(['Reunión con Ana', 'cats of Rome', '', '12:30', 'x'.repeat(5000)])('not one of ours: %.20s', (text) => {
    expect(find(text)).toBeNull();
    expect(t(text)).toBe(text);
  });
  it('is quick with long lists', () => {
    const start = performance.now();
    for (let i = 0; i < 4000; i++) t(`Some text nobody translated, number ${i}`);
    expect(performance.now() - start).toBeLessThan(2000);
  });
});

describe('texts on the screen', () => {
  it('translates children and the texts of attributes', () => {
    expect(html(jsx('button', { 'aria-label': 'Settings', children: 'Settings' }))).toBe('<button aria-label="Ajustes">Ajustes</button>');
  });
  it('puts split texts together first', () => {
    expect(html(jsxs('p', { children: ['Your battery is at ', 80, ' percent', false, '.'] }))).toBe('<p>Tu batería está al 80 por ciento.</p>');
  });
  it('keeps what people and AIs wrote, and code', () => {
    expect(html(jsx('p', { translate: 'no', children: 'Settings' }))).toBe('<p translate="no">Settings</p>');
    expect(html(jsx('code', { children: 'Settings' }))).toBe('<code>Settings</code>');
  });
  it('keeps the value of an option', () => {
    expect(html(jsx('option', { children: 'Settings' }))).toBe('<option value="Settings">Ajustes</option>');
  });
  it('gives components their own texts', () => {
    const seen: string[] = [];
    html(jsx((p: { name: string }) => (seen.push(p.name), null), { name: 'Settings' }));
    expect(seen).toEqual(['Settings']);
  });
});
