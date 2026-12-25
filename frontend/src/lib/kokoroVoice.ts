/** "bm_george": the first letter is the language, the second says male or female. Android's own voice follows it. */
export const isMaleVoice = (id: string) => id[1] === 'm';

/** An English voice reads Spanish with English sounds: the Spanish one of the same kind instead. */
export const kokoroVoice = (id: string, lang: string): string =>
  /^es\b/i.test(lang) && id[0] !== 'e' ? (isMaleVoice(id) ? 'em_alex' : 'ef_dora') : id;
