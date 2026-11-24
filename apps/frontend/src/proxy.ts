import { type NextRequest, NextResponse } from "next/server";

/**
 * Barreira de navegação do painel: sem cookie de sessão, vai para o login.
 * A autorização de verdade é sempre feita pela API (papel + organização).
 */
const PUBLIC_PANEL_PATHS = ["/painel/login", "/painel/redefinir-senha"];

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  if (PUBLIC_PANEL_PATHS.some((p) => pathname.startsWith(p))) {
    return NextResponse.next();
  }
  if (!request.cookies.has("sessionid")) {
    return NextResponse.redirect(new URL("/painel/login", request.url));
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/painel/:path*"],
};
