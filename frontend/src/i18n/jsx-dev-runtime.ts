/** The development twin of jsx-runtime.ts (`npm run dev`, which is how the window runs). */
import * as react from 'react/jsx-dev-runtime';
import { props } from './translate';

export type { JSX } from 'react/jsx-dev-runtime';
export const Fragment = react.Fragment;
export const jsxDEV: typeof react.jsxDEV = (type, given, ...rest) => react.jsxDEV(type, props(type, given), ...rest);
