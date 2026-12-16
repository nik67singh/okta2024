/* eslint-disable @typescript-eslint/no-empty-function */
/**
 * Jest setup file — runs before all tests.
 * Polyfills, global mocks, and test utilities.
 */

import React from "react";
import { TextEncoder, TextDecoder } from "util";
import "@testing-library/jest-dom";

// Polyfills for Node.js globals not available in jsdom
if (typeof global.TextEncoder === "undefined") {
  global.TextEncoder = TextEncoder;
  global.TextDecoder = TextDecoder as any;
}

// Polyfill ReadableStream/TransformStream for langchain compatibility. Use the
// real Node implementation (not a stub) so tests can actually read SSE bodies
// via `.getReader()`, e.g. oktaOneApi.streamRun's parser.
if (typeof global.ReadableStream === "undefined") {
  global.ReadableStream = require("node:stream/web").ReadableStream;
}

if (typeof global.TransformStream === "undefined") {
  global.TransformStream = class TransformStream {
    constructor() {}
  } as any;
}

if (typeof global.Response === "undefined") {
  global.Response = class Response {
    readonly body: BodyInit | null;
    readonly headers: Headers;
    readonly ok: boolean;
    readonly status: number;
    readonly statusText: string;

    constructor(body?: BodyInit | null, init?: ResponseInit) {
      this.body = body ?? null;
      this.headers = new Headers(init?.headers);
      this.status = init?.status ?? 200;
      this.statusText = init?.statusText ?? "";
      this.ok = this.status >= 200 && this.status < 300;
    }

    async json() {
      return JSON.parse(await this.text());
    }

    async text() {
      if (this.body === null) return "";
      if (typeof this.body === "string") return this.body;
      if (this.body instanceof ArrayBuffer) {
        return new TextDecoder().decode(this.body);
      }
      return String(this.body);
    }
  } as any;
}

// Mock next/image
jest.mock("next/image", () => ({
  __esModule: true,
  default: (props: any) => React.createElement("img", props),
}));

// Mock next/navigation
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: jest.fn(),
    replace: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/",
  useSearchParams: () => new URLSearchParams(),
  useParams: () => ({}),
}));

// Mock next-auth
jest.mock("next-auth/react", () => ({
  useSession: () => ({
    data: null,
    status: "unauthenticated",
  }),
  signIn: jest.fn(),
  signOut: jest.fn(),
}));

// Suppress console errors in tests (optional)
const originalError = console.error;
beforeAll(() => {
  console.error = (...args: any[]) => {
    if (
      typeof args[0] === "string" &&
      args[0].includes("Warning: ReactDOM.render")
    ) {
      return;
    }
    originalError.call(console, ...args);
  };
});

afterAll(() => {
  console.error = originalError;
});
