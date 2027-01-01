import { cookies } from "next/headers";
import { NextRequest, NextResponse } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

function getBackendBase(): string {
  const raw = process.env.BACKEND_API_BASE_URL || process.env.NEXT_PUBLIC_API_BASE_URL || "";
  return raw.replace(/\/+$/, "");
}

const ACCESS_COOKIE = "ti_access_token";
const REFRESH_COOKIE = "ti_refresh_token";
const IS_PROD = process.env.NODE_ENV === "production";

const AUTH_ISSUE_PATHS = new Set([
  "auth/login",
  "auth/verify-otp",
  "auth/register",
  "auth/demo",
  "auth/refresh",
]);

const AUTH_PUBLIC_PATHS = new Set([
  "auth/login",
  "auth/register",
  "auth/demo",
  "auth/refresh",
  "auth/verify-otp",
  "auth/resend-otp",
  "auth/forgot-password",
  "auth/reset-password",
  "auth/logout",
]);

const HOP_BY_HOP = new Set([
  "connection",
  "keep-alive",
  "proxy-authenticate",
  "proxy-authorization",
  "te",
  "trailers",
  "transfer-encoding",
  "upgrade",
  "host",
  "cookie",
  "authorization",
  "content-length",
]);

function setAuthCookies(
  res: NextResponse,
  accessToken: string,
  refreshToken: string,
  expiresInSeconds?: number,
): void {
  const maxAge =
    typeof expiresInSeconds === "number" && expiresInSeconds > 0
      ? expiresInSeconds
      : 60 * 30;
  res.cookies.set(ACCESS_COOKIE, accessToken, {
    httpOnly: true,
    secure: IS_PROD,
    sameSite: "strict",
    path: "/",
    maxAge,
  });
  res.cookies.set(REFRESH_COOKIE, refreshToken, {
    httpOnly: true,
    secure: IS_PROD,
    sameSite: "strict",
    path: "/api/backend",
    maxAge: 60 * 60 * 24 * 30,
  });
}

function clearAuthCookies(res: NextResponse): void {
  res.cookies.set(ACCESS_COOKIE, "", {
    httpOnly: true,
    secure: IS_PROD,
    sameSite: "strict",
    path: "/",
    maxAge: 0,
  });
  res.cookies.set(REFRESH_COOKIE, "", {
    httpOnly: true,
    secure: IS_PROD,
    sameSite: "strict",
    path: "/api/backend",
    maxAge: 0,
  });
}

async function tryServerRefresh(
  backendBase: string,
  refreshToken: string,
): Promise<{ access_token: string; refresh_token: string; expires_in?: number } | null> {
  try {
    const resp = await fetch(`${backendBase}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
      cache: "no-store",
    });
    if (!resp.ok) return null;
    const data = (await resp.json()) as {
      access_token?: string;
      refresh_token?: string;
      expires_in?: number;
    };
    if (!data.access_token || !data.refresh_token) return null;
    return {
      access_token: data.access_token,
      refresh_token: data.refresh_token,
      expires_in: data.expires_in,
    };
  } catch {
    return null;
  }
}

async function proxyRequest(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  const backendBase = getBackendBase();
  if (!backendBase) {
    return NextResponse.json(
      { detail: "BACKEND_API_BASE_URL is not configured." },
      { status: 500 },
    );
  }
  const { path } = await context.params;
  const relPath = path.join("/");
  const cookieStore = await cookies();
  const accessToken = cookieStore.get(ACCESS_COOKIE)?.value;
  const refreshToken = cookieStore.get(REFRESH_COOKIE)?.value;

  if (relPath === "auth/logout" && req.method === "POST") {
    if (refreshToken) {
      await fetch(`${backendBase}/auth/logout`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refreshToken }),
        cache: "no-store",
      }).catch(() => undefined);
    }
    const out = NextResponse.json({ status: "ok" }, { status: 200 });
    clearAuthCookies(out);
    return out;
  }

  const targetUrl = `${backendBase}/${relPath}${req.nextUrl.search}`;
  const isPublic = AUTH_PUBLIC_PATHS.has(relPath);

  const forwardHeaders = new Headers();
  req.headers.forEach((value, key) => {
    if (!HOP_BY_HOP.has(key.toLowerCase())) {
      forwardHeaders.set(key, value);
    }
  });
  if (accessToken && !isPublic) {
    forwardHeaders.set("Authorization", `Bearer ${accessToken}`);
  }

  const hasBody = req.method !== "GET" && req.method !== "HEAD";
  let bodyBuffer: ArrayBuffer | undefined;
  if (hasBody) {
    bodyBuffer = await req.arrayBuffer();
  }

  if (relPath === "auth/refresh" && req.method === "POST") {
    if (!refreshToken) {
      const out = NextResponse.json({ detail: "Session expired." }, { status: 401 });
      clearAuthCookies(out);
      return out;
    }
    bodyBuffer = new TextEncoder().encode(JSON.stringify({ refresh_token: refreshToken })).buffer;
    forwardHeaders.set("Content-Type", "application/json");
  }

  let upstream: Response;
  try {
    upstream = await fetch(targetUrl, {
      method: req.method,
      headers: forwardHeaders,
      body: hasBody ? bodyBuffer : undefined,
      cache: "no-store",
    });
  } catch {
    return NextResponse.json(
      { detail: "Could not reach the backend API server." },
      { status: 502 },
    );
  }

  let refreshedTokens: {
    access_token: string;
    refresh_token: string;
    expires_in?: number;
  } | null = null;

  if (upstream.status === 401 && !isPublic && refreshToken) {
    refreshedTokens = await tryServerRefresh(backendBase, refreshToken);
    if (refreshedTokens) {
      forwardHeaders.set("Authorization", `Bearer ${refreshedTokens.access_token}`);
      upstream = await fetch(targetUrl, {
        method: req.method,
        headers: forwardHeaders,
        body: hasBody ? bodyBuffer : undefined,
        cache: "no-store",
      });
    }
  }

  const contentType = upstream.headers.get("content-type") ?? "";
  if (AUTH_ISSUE_PATHS.has(relPath) && upstream.ok && contentType.includes("application/json")) {
    const data = (await upstream.json()) as Record<string, unknown>;
    const nextAccess = typeof data.access_token === "string" ? data.access_token : null;
    const nextRefresh = typeof data.refresh_token === "string" ? data.refresh_token : null;
    const expiresIn = typeof data.expires_in === "number" ? data.expires_in : undefined;

    if (nextAccess && nextRefresh) {
      const sanitized = { ...data };
      delete sanitized.access_token;
      delete sanitized.refresh_token;
      sanitized.authenticated = true;
      const out = NextResponse.json(sanitized, { status: upstream.status });
      setAuthCookies(out, nextAccess, nextRefresh, expiresIn);
      return out;
    }
    return NextResponse.json(data, { status: upstream.status });
  }

  const respHeaders = new Headers();
  const passHeaders = ["content-type", "content-disposition", "retry-after", "x-trace-id"];
  for (const h of passHeaders) {
    const v = upstream.headers.get(h);
    if (v) respHeaders.set(h, v);
  }
  const respBody = await upstream.arrayBuffer();
  const out = new NextResponse(respBody, {
    status: upstream.status,
    headers: respHeaders,
  });

  if (refreshedTokens) {
    setAuthCookies(
      out,
      refreshedTokens.access_token,
      refreshedTokens.refresh_token,
      refreshedTokens.expires_in,
    );
  } else if (upstream.status === 401 && !isPublic) {
    clearAuthCookies(out);
  }
  return out;
}

export const GET = proxyRequest;
export const POST = proxyRequest;
export const PUT = proxyRequest;
export const PATCH = proxyRequest;
export const DELETE = proxyRequest;
