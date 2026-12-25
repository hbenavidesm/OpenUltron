/** React's JSX runtime with the interface's texts in the chosen language. See index.ts. */
import * as react from 'react/jsx-runtime';
import { props } from './translate';

export type { JSX } from 'react/jsx-runtime';
export const Fragment = react.Fragment;
export const jsx: typeof react.jsx = (type, given, key) => react.jsx(type, props(type, given), key);
export const jsxs: typeof react.jsxs = (type, given, key) => react.jsxs(type, props(type, given), key);
