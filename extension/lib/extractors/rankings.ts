export const MAPS_LIST_JS = `(() => {
  const out = [];
  const seen = new Set();
  for (const a of document.querySelectorAll('a[href*="/maps/place/"]')) {
    const href = a.href;
    if (seen.has(href)) continue;
    seen.add(href);
    const title = (a.getAttribute('aria-label') || a.textContent || '').trim().split('\\n')[0];
    if (!title) continue;
    const card = a.closest('[role="article"], .Nv2PK') || a.parentElement;
    const text = (card && card.innerText) || '';
    const rating = parseFloat((text.match(/\\b([0-9]\\.[0-9])\\b/) || [])[1] || '') || null;
    out.push({ title, href, rating, position: out.length + 1 });
    if (out.length >= 20) break;
  }
  return out;
})()`
