import { NextResponse } from 'next/server';

export async function POST() {
  const result = await new Promise((res) => {
    setTimeout(() => res(true), 1000);
  });
  return NextResponse.json({ result });
}
