export const WEBSITE_METRICS_JS = `(() => {
  const overflow = document.documentElement.scrollWidth > window.innerWidth + 4;
  const text = document.body ? document.body.innerText.slice(0, 500) : '';
  const hasCta = !!document.querySelector(
    'a[href^="tel:"], a[href^="mailto:"], a[href*="wa.me"], a[href*="whatsapp"], button, [role="button"]'
  );
  const title = document.title || '';
  return {
    overflow,
    has_cta: hasCta,
    title,
    readyState: document.readyState,
    text_len: text.length,
    status: null,
  };
})()`
