/* Item sales (local App Server, no Stripe key = gate off): signs in as the ADMIN_EMAILS address, opens
   Admin -> "Item sales", checks it says the gate is off, closes it. Kit file (tools/payments_rollout.py), with the
   sign-in changed for CityCrossers: there is no #auth page, people sign in through the landing page's "Log in"
   dialog (the same steps as smoke.js), and the admin page is #admin. Resolves to {ok, log}. */
(async function () {
  const log = [];
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  async function until(fn, what, ms) {
    const end = Date.now() + (ms || 30000);
    while (Date.now() < end) { try { const v = fn(); if (v) return v; } catch (e) {} await sleep(150); }
    throw new Error('timed out waiting for: ' + what);
  }
  const $ = (s) => document.querySelector(s), $$ = (s) => Array.from(document.querySelectorAll(s));
  const ok = (c, m) => { if (!c) throw new Error('FAILED: ' + m); log.push('ok   ' + m); };
  const visible = (el) => !!el && el.getClientRects().length > 0;
  function type(input, value) {
    input.focus(); input.value = value;
    input.dispatchEvent(new Event('input', { bubbles: true })); input.dispatchEvent(new Event('change', { bubbles: true }));
  }
  function button(re, root) {
    const sel = (root || '').split(',').map((r) => (r.trim() + ' button').trim()).join(', ');
    return $$(sel).find((b) => re.test(b.textContent.trim()) && visible(b));
  }
  const modal = () => $$('.modal, .anvil-modal').find((m) => visible(m) && m.innerText.trim().length > 5);
  const signedIn = () => visible($('.cc-me-btn'));
  async function authDialog(mode, name, email, password) {
    if (location.hash !== '#landing') { window.UI_READY = false; location.hash = '#landing'; }
    await until(() => window.UI_READY && $$('[data-act=login]').find(visible), '#landing');
    $$('[data-act=login]').find(visible).click();
    const dlg = await until(modal, 'sign-in dialog');
    await sleep(400);
    if (mode === 'signup') { button(/^Create an account$/, '.anvil-modal, .modal').click(); await sleep(300); }
    const inputs = Array.from(dlg.querySelectorAll('input:not([type=checkbox]):not([type=hidden]):not([type=radio]):not([type=file])')).filter(visible);
    if (mode === 'signup') { type(inputs[0], name); type(inputs[1], email); type(inputs[2], password); }
    else { type(inputs[0], email); type(inputs[1], password); }
    const tick = Array.from(dlg.querySelectorAll('input[type=checkbox]')).find(visible);
    if (mode === 'signup' && tick && !tick.checked) tick.click();
    button(mode === 'signup' ? /^Create my account$/ : /^Log in$/, '.anvil-modal, .modal').click();
    const end = Date.now() + 30000;
    while (Date.now() < end) {
      if (!modal() && window.UI_READY && signedIn()) return true;
      const msg = dlg.querySelector('.anvil-role-msg-error');
      if (msg && visible(msg) && msg.textContent.trim()) {
        log.push(mode + ' said: ' + msg.textContent.trim());
        const close = $$('.modal button, .anvil-modal button').find((b) => /^(Cancel|Close|Not now|×)$/.test(b.textContent.trim()) && visible(b));
        if (close) close.click(); else document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
        await until(() => !modal(), 'dialog closed', 10000);
        return false;
      }
      await sleep(200);
    }
    log.push(mode + ': no sign-in after 30 s');
    return false;
  }
  try {
    const pw = 'Cc-smoke-adm-93Kx-7q';   // the same admin password as smoke.js
    await until(() => window.UI_READY, 'app ready', 40000);
    if (!signedIn()) {
      if (!(await authDialog('login', '', 'admin@example.com', pw))) {
        if (!(await authDialog('signup', 'Admin Tester', 'admin@example.com', pw))) throw new Error('admin sign-in failed');
      }
    }
    ok(true, 'signed in as admin');
    window.UI_READY = false; location.hash = '#admin';
    const btn = await until(() => $$('button').find((b) => /Item sales/.test(b.textContent) && b.offsetParent), 'the Item sales button on #admin', 40000);
    ok(true, 'admin has the Item sales button');
    ok(!$$('.cc-footer button').some((b) => /Support this app/.test(b.textContent) && visible(b)), 'gate off: no Support link in the footer');
    btn.click();
    await until(() => $('.item-sales') && /Gate off/.test($('.item-sales').textContent), 'Item sales dialog', 30000);
    ok(/No purchases yet|to review/.test($('.item-sales').textContent), 'Item sales: gate off, list drawn');
    $$('.item-sales button').find((b) => /Close/.test(b.textContent)).click();
    await until(() => !$('.item-sales'), 'dialog closes');
    ok(true, 'Item sales closes');
    log.push('PASSED');
    return { ok: true, log };
  } catch (e) {
    log.push(String(e && e.message || e));
    return { ok: false, log };
  }
})();
