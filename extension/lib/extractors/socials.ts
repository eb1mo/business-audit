export const LOGIN_WALL_JS = `(() => {
  const text = (document.body?.innerText || '').toLowerCase().slice(0, 1200);
  const title = (document.title || '').toLowerCase();
  const markers = ['log in', 'sign up', 'login', 'log into facebook', 'create new account', 'captcha'];
  return markers.some(m => text.includes(m) || title.includes(m));
})()`

export const IG_JS = `(() => {
  const text = document.body.innerText || '';
  const meta = [...document.querySelectorAll('meta')].reduce((a,m)=>{
    const k = m.getAttribute('property') || m.getAttribute('name') || '';
    a[k] = m.getAttribute('content') || ''; return a;
  }, {});
  const counts = [...text.matchAll(/([\\d.,]+[KMB]?)\\s*(posts|followers|following)/gi)]
    .map(m => [m[2].toLowerCase(), m[1]]);
  const map = Object.fromEntries(counts);
  const links = [...document.querySelectorAll('a[href]')]
    .map(a => a.href)
    .filter(h => h && !/instagram\\.com|facebook\\.com|accounts\\/login/i.test(h))
    .slice(0, 8);
  const bio = (meta['og:description'] || '').split('·').slice(-1)[0].trim()
    || (document.querySelector('header section') || {}).innerText || '';
  const posts = [];
  for (const a of document.querySelectorAll('a[href*="/p/"], a[href*="/reel/"]')) {
    const label = a.getAttribute('aria-label') || '';
    const likes = (label.match(/([\\d,]+)\\s*like/i) || [])[1];
    const comments = (label.match(/([\\d,]+)\\s*comment/i) || [])[1];
    posts.push({ url: a.href, likes, comments, label: label.slice(0,120) });
    if (posts.length >= 12) break;
  }
  return {
    handle: location.pathname.split('/').filter(Boolean)[0] || '',
    bio: bio.slice(0, 400),
    followers: map.followers || null,
    posts_count: map.posts || null,
    following: map.following || null,
    links,
    recent_posts: posts,
    found: true,
    url: location.href,
    platform: 'instagram',
  };
})()`

export const FB_JS = `(() => {
  const text = document.body.innerText || '';
  const followers = (text.match(/([\\d.,]+[KMB]?)\\s*(followers|likes)/i) || [])[1];
  const links = [...document.querySelectorAll('a[href]')]
    .map(a => a.href)
    .filter(h => /http/i.test(h) && !/facebook\\.com|fb\\.com|messenger/i.test(h))
    .slice(0, 10);
  const posts = [];
  for (const el of document.querySelectorAll('[role="article"]')) {
    const t = el.innerText || '';
    const reactions = (t.match(/([\\d.,]+[KMB]?)\\s*(reactions|likes)/i) || [])[1];
    const comments = (t.match(/([\\d.,]+[KMB]?)\\s*comments?/i) || [])[1];
    posts.push({ text: t.slice(0, 160), likes: reactions, comments });
    if (posts.length >= 10) break;
  }
  return {
    handle: location.pathname.split('/').filter(Boolean)[0] || '',
    bio: text.slice(0, 400),
    followers,
    links,
    recent_posts: posts,
    found: true,
    url: location.href,
    platform: 'facebook',
  };
})()`

export const TT_JS = `(() => {
  const text = document.body.innerText || '';
  const followers = (text.match(/([\\d.,]+[KMB]?)\\s*Followers/i) || [])[1];
  const likes = (text.match(/([\\d.,]+[KMB]?)\\s*Likes/i) || [])[1];
  const links = [...document.querySelectorAll('a[href]')]
    .map(a => a.href)
    .filter(h => h && !/tiktok\\.com|byteoversea|login/i.test(h))
    .slice(0, 8);
  const posts = [];
  for (const a of document.querySelectorAll('a[href*="/video/"]')) {
    const label = a.getAttribute('aria-label') || a.innerText || '';
    const views = (label.match(/([\\d.,]+[KMB]?)\\s*view/i) || [])[1];
    posts.push({ url: a.href, views, label: label.slice(0, 120) });
    if (posts.length >= 12) break;
  }
  return {
    handle: location.pathname.split('/').filter(Boolean)[0] || '',
    bio: text.slice(0, 400),
    followers,
    total_likes: likes,
    links,
    recent_posts: posts,
    found: true,
    url: location.href,
    platform: 'tiktok',
  };
})()`
