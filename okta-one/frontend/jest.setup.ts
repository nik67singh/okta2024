import React from 'react';
import '@testing-library/jest-dom';

// ── Web API polyfills for jsdom ──────────────────────────────────────────
// jsdom ships without TextEncoder/TextDecoder/ReadableStream which our SSE
// parser needs. Node 18+ has them in `util` / `node:stream/web`, so we just
// hoist them into globalThis when they're missing.
import {
  TextDecoder as NodeTextDecoder,
  TextEncoder as NodeTextEncoder,
} from 'node:util';
import { ReadableStream as NodeReadableStream } from 'node:stream/web';

if (typeof globalThis.TextEncoder === 'undefined') {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  (globalThis as any).TextEncoder = NodeTextEncoder;
}
if (typeof globalThis.TextDecoder === 'undefined') {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  (globalThis as any).TextDecoder = NodeTextDecoder;
}
if (typeof globalThis.ReadableStream === 'undefined') {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  (globalThis as any).ReadableStream = NodeReadableStream;
}

jest.mock('next/image', () => ({
  __esModule: true,
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  default: (props: any) => {
    const src = typeof props.src === 'function' ? '/mock-svg.svg' : props.src;
    return React.createElement('img', {
      ...props,
      src: src,
    });
  },
}));

// `react-markdown` is published as pure ESM and Jest cannot parse it without a
// custom transform pipeline. For unit tests we don't need real markdown
// rendering, so stub it with a passthrough component.
jest.mock('react-markdown', () => ({
  __esModule: true,
  default: ({ children }: { children: React.ReactNode }) =>
    React.createElement('div', { 'data-testid': 'markdown' }, children),
}));

// jsdom doesn't implement scrollIntoView; some components (e.g. Conversation)
// auto-scroll a bottom anchor in a useEffect, which would otherwise throw.
if (typeof Element !== 'undefined' && !Element.prototype.scrollIntoView) {
  Element.prototype.scrollIntoView = jest.fn();
}

global.ResizeObserver = jest.fn().mockImplementation(() => ({
  observe: jest.fn(),
  unobserve: jest.fn(),
  disconnect: jest.fn(),
}));

global.IntersectionObserver = jest.fn().mockImplementation(() => ({
  observe: jest.fn(),
  unobserve: jest.fn(),
  disconnect: jest.fn(),
  root: null,
  rootMargin: '',
  thresholds: [],
  takeRecords: jest.fn(),
}));

// Suppress console.error noise from intentional error-path tests. The
// application code logs errors for observability; tests verify behaviour via
// return values and status codes, not console output. Individual tests can
// still assert on console.error by calling jest.spyOn(console, 'error')
// *before* the call they want to inspect — that spy takes precedence.
beforeEach(() => {
  jest.spyOn(console, 'error').mockImplementation(() => {});
});
afterEach(() => {
  jest.restoreAllMocks();
});

// Guard the `window`-only mock so tests under @jest-environment node don't
// blow up trying to access `window`.
if (typeof window !== 'undefined') {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: jest.fn().mockImplementation((query) => ({
      matches: false,
      media: query,
      onchange: null,
      addListener: jest.fn(),
      removeListener: jest.fn(),
      addEventListener: jest.fn(),
      removeEventListener: jest.fn(),
      dispatchEvent: jest.fn(),
    })),
  });
}
