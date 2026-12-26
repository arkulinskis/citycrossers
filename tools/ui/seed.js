/* For screenshots of member pages: sign up a fresh walker, host the route of an example walk, and move it to 20 minutes from
   now, so its page shows the walk on the road. Resolves to window.SEED = {walk, other, home}. window.T has the small helpers. */
(async function () {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const $ = (s) => document.querySelector(s), $$ = (s) => Array.from(document.querySelectorAll(s));
  const vis = (e) => !!e && e.getClientRects().length > 0;
  async function until(fn, what, ms) {
    const end = Date.now() + (ms || 40000);
    while (Date.now() < end) { try { const v = fn(); if (v) return v; } catch (e) {} await sleep(150); }
    throw new Error('timed out waiting for: ' + what);
  }
  function type(input, value) {
    input.focus(); input.value = value;
    input.dispatchEvent(new Event('input', { bubbles: true })); input.dispatchEvent(new Event('change', { bubbles: true }));
  }
  const btn = (re, root) => $$((root || 'body') + ' button, ' + (root || 'body') + ' a.cc-btn').find((b) => re.test(b.textContent.trim()) && vis(b));
  const press = async (re, root, what) => (await until(() => btn(re, root), what || 'button ' + re)).click();
  const modal = () => $$('.modal, .anvil-modal').find((m) => vis(m) && m.innerText.trim().length > 5);
  const M = '.modal, .anvil-modal';
  async function page(hash) {
    if (location.hash !== hash) { window.UI_READY = false; location.hash = hash; }
    await until(() => window.UI_READY && location.hash === hash, hash);
    await sleep(500);
  }
  async function signup(name) {
    if (location.hash !== '#landing') await page('#landing');
    $$('[data-act=signup]').find(vis).click();
    const dlg = await until(modal, 'sign-up dialog');
    await sleep(400);
    const i = Array.from(dlg.querySelectorAll('input:not([type=checkbox]):not([type=hidden])')).filter(vis);
    const who = { email: 'shots' + Date.now() + Math.random().toString(36).slice(2, 6) + '@example.com', pw: 'Cc-' + Math.random().toString(36).slice(2) + '-Kq7' };
    type(i[0], name); type(i[1], who.email); type(i[2], who.pw);
    const tick = Array.from(dlg.querySelectorAll('input[type=checkbox]')).find(vis);
    if (tick && !tick.checked) tick.click();
    btn(/^Create my account$/).click();
    await until(() => !modal() && window.UI_READY && vis($('.cc-me-btn')), 'signed up', 60000);
    return who;
  }
  async function signout() {
    $('.cc-me-btn').click(); await sleep(300);
    btn(/Log out/, '.cc-menu').click();
    await until(() => location.hash === '#landing' && window.UI_READY && !vis($('.cc-me-btn')), 'signed out');
    await sleep(500);
  }
  async function login(who) {
    if (location.hash !== '#landing') await page('#landing');
    $$('[data-act=login]').find(vis).click();
    const dlg = await until(modal, 'log-in dialog'); await sleep(400);
    const i = Array.from(dlg.querySelectorAll('input:not([type=checkbox]):not([type=hidden])')).filter(vis);
    type(i[0], who.email); type(i[1], who.pw);
    Array.from(dlg.querySelectorAll('button')).find((b) => /^Log in$/.test(b.textContent.trim()) && vis(b)).click();
    await until(() => !modal() && window.UI_READY && vis($('.cc-me-btn')), 'logged in', 60000);
  }
  /* Anvil's date picker: type into its text box, in the picker's own format (Wed 06 Jan 2027, 03:30) */
  function pick(input, date) {
    input.focus(); input.value = window.moment(date).format('ddd DD MMM YYYY, HH:mm');
    ['input', 'keyup', 'change'].forEach((e) => input.dispatchEvent(new Event(e, { bubbles: true })));
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', keyCode: 13, bubbles: true })); input.blur();
  }
  window.T = { signout, login, sleep, $, $$, vis, until, type, btn, press, modal, page, signup, pick };
  try {
    const host = await signup('Sam Rivera');
    await page('#discover');
    await press(/^Take it$/);
    const pledge = await until(modal, 'pledge');
    await sleep(300);
    pledge.querySelectorAll('input[type=checkbox]').forEach((c) => { if (!c.checked) c.click(); });
    await press(/^I promise/);
    await until(() => !modal(), 'pledge taken');
    await page('#map');
    const row = await until(() => $$('a.cc-walk-row').find((a) => /#walk\//.test(a.getAttribute('href'))), 'an example walk');
    const other = row.getAttribute('href');
    await page('#plan/again/' + other.split('/')[1]);
    const dd = $$('.ccw-promise-edit select');
    [2, 1, 2, 1, 1].forEach((n, i) => { dd[i].selectedIndex = n; dd[i].dispatchEvent(new Event('change', { bubbles: true })); });
    (await until(() => btn(/^Create walk/), 'create')).click();
    await until(() => /^#walk\//.test(location.hash) && window.UI_READY, 'the new walk', 60000);
    window.SEED = { walk: location.hash, other: other, host: host };
    await press(/^Weather call$/, '.ccw-acts');
    await until(modal, 'weather dialog');
    await sleep(500);
    $$('.cc-option').find((b) => /Move/.test(b.textContent) && vis(b)).click();
    const when = await until(() => $$('.modal input, .anvil-modal input').filter(vis)[0], 'date');
    pick(when, new Date(Date.now() + 20 * 60000));
    await sleep(300);
    await press(/^Move it/);
    await until(() => !modal() && vis($('.ccw-road')), 'on the road');
    return window.SEED;
  } catch (e) {
    return { error: String(e && e.message || e) + ' at ' + location.hash };
  }
})();
