import type { PageKind } from "~lib/types"

export function detectPageKind(url: string): PageKind {
  try {
    const u = new URL(url)
    const host = u.hostname.replace(/^www\./, "")
    if (host.includes("google.") && u.pathname.includes("/maps")) {
      if (u.pathname.includes("/place/") || u.href.includes("/place/")) return "maps_place"
      return "maps_search"
    }
    if (host.includes("instagram.com")) return "instagram"
    if (host.includes("facebook.com") || host === "fb.com") return "facebook"
    if (host.includes("tiktok.com")) return "tiktok"
    if (u.protocol.startsWith("http")) return "website"
  } catch {
    /* ignore */
  }
  return "unknown"
}

export function isFieldnoteUrl(url: string): boolean {
  try {
    const u = new URL(url)
    return (
      (u.hostname === "127.0.0.1" || u.hostname === "localhost") &&
      (u.port === "3000" || u.port === "")
    )
  } catch {
    return false
  }
}
