export const GBP_PROFILE_JS = `(() => {
  const text = document.body.innerText || '';
  const hasHours = /hours|open|closed/i.test(text);
  const hasDesc = [...document.querySelectorAll('button,div')].some(el =>
    /About|From the business|Description/i.test(el.textContent||'') && (el.textContent||'').length > 20
  );
  const hasPosts = /Posts|from the owner/i.test(text);
  const hasQa = /Questions\\s*&\\s*answers|Ask the community/i.test(text);
  const hasBooking = /Reserve|Book|Order online|Menu/i.test(text);
  const claimed = /Claim this business|Own this business/i.test(text) ? false :
    (/Verified|owned by/i.test(text) ? true : null);
  const cats = [...document.querySelectorAll('button')]
    .map(b => (b.getAttribute('aria-label') || b.textContent || '').trim())
    .filter(t => t && t.length < 40 && !/direction|save|share|call|website|review|photo|hour/i.test(t))
    .slice(0, 4);
  const h1 = document.querySelector('h1');
  return {
    name: h1 ? h1.textContent.trim() : '',
    hasHours, hasDesc, hasPosts, hasQa, hasBooking, claimed, cats,
    hours_present: hasHours,
    description_present: hasDesc,
    has_posts: hasPosts,
    has_qa: hasQa,
    has_booking_or_menu: hasBooking,
    categories: cats,
    maps_url: location.href,
  };
})()`

export const GBP_REVIEWS_JS = `(() => {
  const out = [];
  const cards = document.querySelectorAll('.jftiEf');
  for (const card of cards) {
    const text = card.innerText || '';
    const lines = text.split('\\n').map(s => s.trim()).filter(Boolean);
    const rating = (card.querySelector('[aria-label*="star"]') || {}).getAttribute?.('aria-label') || '';
    const stars = parseFloat((rating.match(/([0-9.]+)/) || [])[1] || '') || null;
    const ago = lines.find(l => /ago|yesterday|hour|day|week|month|year/i.test(l)) || '';
    const replyIdx = lines.findIndex(l => /response from|owner/i.test(l));
    const body = lines.slice(1, replyIdx > 0 ? replyIdx : 6).join(' ').slice(0, 500);
    const reply = replyIdx >= 0 ? lines.slice(replyIdx + 1).join(' ').slice(0, 300) : '';
    const photos = card.querySelectorAll('img').length;
    if (stars || body.length > 20) {
      out.push({ stars, relative: ago, text: body, reply, photos });
    }
    if (out.length >= 40) break;
  }
  return out;
})()`

export const GBP_OPEN_REVIEWS_JS = `(() => {
  const tab = [...document.querySelectorAll('[role="tab"], button, a')]
    .find(el => /review/i.test(el.getAttribute('aria-label') || el.textContent || ''));
  if (tab) { tab.click(); return true; }
  return false;
})()`

export const GBP_SORT_NEWEST_JS = `(() => {
  const sort = [...document.querySelectorAll('button')].find(b => /sort/i.test(b.getAttribute('aria-label') || b.textContent || ''));
  if (sort) sort.click();
  return true;
})()`

export const GBP_CLICK_NEWEST_JS = `(() => {
  const newest = [...document.querySelectorAll('div, li, button, span')]
    .find(el => /^\\s*newest\\s*$/i.test((el.textContent || '').trim()));
  if (newest) { newest.click(); return true; }
  return false;
})()`
