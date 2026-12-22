export const MAPS_CANDIDATES_JS = `(() => {
  const out = [];
  const links = document.querySelectorAll('a[href*="/maps/place/"]');
  const seen = new Set();
  for (const a of links) {
    const href = a.href || '';
    if (seen.has(href)) continue;
    seen.add(href);
    const title = (a.getAttribute('aria-label') || a.textContent || '').trim().split('\\n')[0];
    if (!title || title.length < 2) continue;
    const card = a.closest('[role="article"], .Nv2PK, .fontHeadlineSmall') || a.parentElement;
    const text = (card && card.innerText) || '';
    const rating = (text.match(/([0-9]\\.[0-9])\\s*[\\(★]|([0-9]\\.[0-9])\\s*stars?/i) || [])[1]
      || (text.match(/\\b([0-9]\\.[0-9])\\b/) || [])[1] || null;
    const reviews = (text.match(/\\(([0-9,]+)\\)/) || text.match(/([0-9,]+)\\s*reviews?/i) || [])[1] || null;
    out.push({ title, href, snippet: text.slice(0, 280), rating, reviews });
    if (out.length >= 12) break;
  }
  const h1 = document.querySelector('h1');
  if (!out.length && h1) {
    out.push({
      title: h1.textContent.trim(),
      href: location.href,
      snippet: document.body.innerText.slice(0, 400),
      rating: null,
      reviews: null,
      single: true,
    });
  }
  return out;
})()`

export const MAPS_DETAILS_JS = `(() => {
  const text = document.body.innerText || '';
  const h1 = document.querySelector('h1');
  const name = h1 ? h1.textContent.trim() : '';
  const buttons = [...document.querySelectorAll('button, a')].map(el => ({
    label: (el.getAttribute('aria-label') || el.textContent || '').trim(),
    href: el.href || null,
  }));
  const phoneBtn = buttons.find(b => /phone|call|dial/i.test(b.label) && /\\+?\\d/.test(b.label));
  const webBtn = buttons.find(b => /website|web site/i.test(b.label));
  const addrBtn = buttons.find(b => /address|located|\\d/.test(b.label) && b.label.length > 12);
  const cat = [...document.querySelectorAll('button[jsaction*="category"], button[aria-label]')]
    .map(b => (b.getAttribute('aria-label') || b.textContent || '').trim())
    .find(t => t && t.length < 60 && !/direction|save|share|call|website|review/i.test(t));
  const ratingMatch = text.match(/([0-9]\\.[0-9])\\s*\\(?([0-9,]+)\\)?\\s*reviews?/i)
    || text.match(/([0-9]\\.[0-9]).{0,12}([0-9,]+)/);
  const hours = /open|closed|hours/i.test(text);
  const photos = document.querySelectorAll('img').length;
  const desc = [...document.querySelectorAll('[data-section-id], .PYvSYb, .fontBodyMedium')]
    .map(n => n.textContent.trim()).find(t => t.length > 40 && t.length < 600) || '';
  let lat = null, lng = null;
  const m = location.href.match(/@(-?\\d+\\.\\d+),(-?\\d+\\.\\d+)/);
  if (m) { lat = parseFloat(m[1]); lng = parseFloat(m[2]); }
  const website = (webBtn && webBtn.href) || null;
  const blocked = /captcha|unusual traffic|before you continue|sign in/i.test(document.title + ' ' + text.slice(0, 400));
  return {
    name,
    category: cat || '',
    phone: phoneBtn ? phoneBtn.label.replace(/[^0-9+]/g,'') : '',
    address: addrBtn ? addrBtn.label.replace(/^Address[,:\\s]*/i,'') : '',
    website,
    rating: ratingMatch ? parseFloat(ratingMatch[1]) : null,
    reviews: ratingMatch ? parseInt((ratingMatch[2]||'').replace(/,/g,''), 10) : null,
    hours_present: hours,
    photo_count: photos,
    description: desc.slice(0, 500),
    lat, lng,
    maps_url: location.href,
    matched: !!name,
    blocked,
  };
})()`

export const CHALLENGE_JS = `(() => {
  const text = ((document.title || '') + ' ' + (document.body?.innerText || '').slice(0, 800)).toLowerCase();
  return ['captcha', 'unusual traffic', 'before you continue', 'sign in'].some(s => text.includes(s));
})()`
