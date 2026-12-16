/**
 * @jest-environment node
 */
import { NextRequest } from 'next/server';
import { middleware } from './middleware';

function requestTo(path: string): NextRequest {
  return new NextRequest(new URL(path, 'http://localhost:3000'));
}

describe('middleware', () => {
  it('redirects an unauthenticated request to a protected route to /login', () => {
    const res = middleware(requestTo('/'));
    expect(res.headers.get('location')).toContain('/login');
  });
});
