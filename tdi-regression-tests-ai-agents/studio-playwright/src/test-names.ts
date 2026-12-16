import { randomUUID } from 'node:crypto';

export const testResourcePrefix = '[e2e-test] - ';

export function testResourceName(name: string): string {
  return `${testResourcePrefix}${name}-${randomUUID().slice(0, 8)}`;
}
