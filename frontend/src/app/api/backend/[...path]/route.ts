import { NextResponse } from "next/server";

/**
 * Same-origin API proxy (server-side only).
 *
 * The browser calls this route on the Next.js origin (port 3000); this handler
 * forwards the request to the FastAPI backend over the internal Docker network.
 * This keeps the backend private (no published ports) and means the browser never
 * needs a public backend URL.
 *
 * Path mapping (pure passthrough of everything after /api/backend):
 *   /api/backend/api/v1/sources      -> http://backend:8000/api/v1/sources
 *   /api/backend/health              -> http://backend:8000/health
 *   /api/backend/ready               -> http://backend:8000/ready
 *
 * Security: this handler never reads, injects, or forwards any auth token or
 * cookie. Only a minimal, safe set of request headers is forwarded, so no
 * private backend/InstaBox token can leak through the proxy. The upstream
 * backend URL is resolved from a server-only env var (BACKEND_INTERNAL_URL),
 * never from a NEXT_PUBLIC_* variable.
 */

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

const PROXY_PREFIX = "/api/backend/";

// Upstream base resolved at request time (server-only env). Defaults to the
// internal Docker service name so no public URL or credential is required.
function backendBaseUrl(): string {
  return process.env.BACKEND_INTERNAL_URL || "http://backend:8000";
}

// Forward a safe allowlist of request headers. Includes the operator's
// X-Admin-Token (entered in the browser, held in memory, sent over HTTPS) so
// protected provider mutations reach the backend. Deliberately excludes
// Authorization/Cookie and host-specific headers, so no server-side credential
// (master encryption key, InstaBox token) is embedded or exposed by the proxy.
const FORWARD_HEADERS = new Set(["content-type", "accept", "x-admin-token"]);

function buildTargetUrl(req: Request): string | null {
  const incoming = new URL(req.url);
  const raw = incoming.pathname;
  if (!raw.startsWith(PROXY_PREFIX)) return null;
  const subPath = raw.slice(PROXY_PREFIX.length); // e.g. "api/v1/sources"
  const base = backendBaseUrl().replace(/\/+$/, "");
  const query = incoming.search || "";
  return `${base}/${subPath}${query}`;
}

// Forward request headers, filtering to the safe allowlist.
function forwardRequestHeaders(req: Request): Headers {
  const headers = new Headers();
  for (const [key, value] of req.headers.entries()) {
    if (FORWARD_HEADERS.has(key.toLowerCase())) headers.set(key, value);
  }
  return headers;
}

// Forward upstream response headers, excluding hop-by-hop headers.
const HOP_BY_HOP = new Set([
  "connection",
  "keep-alive",
  "proxy-authenticate",
  "proxy-authorization",
  "te",
  "trailer",
  "transfer-encoding",
  "upgrade",
  "host",
]);

function forwardResponseHeaders(upstream: Response): Headers {
  const headers = new Headers();
  for (const [key, value] of upstream.headers.entries()) {
    if (!HOP_BY_HOP.has(key.toLowerCase())) headers.set(key, value);
  }
  return headers;
}

async function proxy(req: Request): Promise<Response> {
  const target = buildTargetUrl(req);
  if (!target) {
    return NextResponse.json({ detail: "Invalid proxy path" }, { status: 400 });
  }

  const method = req.method;
  const init: RequestInit = {
    method,
    headers: forwardRequestHeaders(req),
    // Do not follow/redirect; pass through the upstream response as-is.
    redirect: "manual",
  };

  // Forward a body only for methods that carry one.
  if (!["GET", "HEAD"].includes(method)) {
    init.body = await req.arrayBuffer();
  }

  let upstream: Response;
  try {
    upstream = await fetch(target, init);
  } catch {
    // Never leak internal host details in the error body.
    return NextResponse.json(
      { detail: "Backend service unavailable" },
      { status: 502 },
    );
  }

  const headers = forwardResponseHeaders(upstream);

  // Stream binary/other bodies straight through (e.g. DOCX downloads).
  if (upstream.body) {
    return new NextResponse(upstream.body, {
      status: upstream.status,
      statusText: upstream.statusText,
      headers,
    });
  }

  return new NextResponse(null, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers,
  });
}

export async function GET(req: Request) {
  return proxy(req);
}
export async function POST(req: Request) {
  return proxy(req);
}
export async function PUT(req: Request) {
  return proxy(req);
}
export async function PATCH(req: Request) {
  return proxy(req);
}
export async function DELETE(req: Request) {
  return proxy(req);
}
export async function HEAD(req: Request) {
  return proxy(req);
}
export async function OPTIONS(req: Request) {
  return proxy(req);
}
