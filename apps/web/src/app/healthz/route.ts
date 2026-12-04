// Liveness for the container health check: the Next.js server answers. It does not call the
// API, so an API outage does not make Docker restart the web container too.
export const dynamic = "force-dynamic";

export function GET() {
  return Response.json({ status: "ok" }, { headers: { "Cache-Control": "no-store" } });
}
