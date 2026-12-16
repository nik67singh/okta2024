export function GET() {
  return new Response("input,expected_output,expected_skill\r\n", {
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": 'attachment; filename="golden-dataset.csv"',
      "X-Content-Type-Options": "nosniff",
    },
  });
}
