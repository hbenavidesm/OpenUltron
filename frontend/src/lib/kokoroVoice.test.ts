import { expect, it } from 'vitest';
import { kokoroVoice } from './kokoroVoice';

it('reads Spanish with a Spanish voice of the same kind', () => {
  expect(kokoroVoice('bm_george', 'es-CL')).toBe('em_alex');
  expect(kokoroVoice('af_heart', 'es-MX')).toBe('ef_dora');
  expect(kokoroVoice('ef_dora', 'es-CL')).toBe('ef_dora');
});
it('leaves other languages alone', () => expect(kokoroVoice('bm_george', 'en-GB')).toBe('bm_george'));
