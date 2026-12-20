document.addEventListener('layout:ready', () => {
  if (Auth.isLoggedIn()) {
    location.href = 'dashboard.html';
    return;
  }

  const form = document.getElementById('regForm');
  if (!form) return;

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!Validate.required(form)) return;

    const emailEl = form.querySelector('[name="email"]');
    const pwEl = form.querySelector('[name="password"]');
    if (!Validate.email(emailEl)) return;
    if (!Validate.minLength(pwEl, 6)) return;

    const data = Object.fromEntries(new FormData(form).entries());
    const btn = form.querySelector('[type="submit"]');
    if (btn) btn.disabled = true;

    try {
      await Auth.register(data);
      App.showAlert('regAlert', 'Account created! Redirecting…', 'success');
      setTimeout(() => { location.href = 'dashboard.html'; }, 800);
    } catch (err) {
      App.showAlert('regAlert', err.message || 'Could not create account.', 'error');
    } finally {
      if (btn) btn.disabled = false;
    }
  });
});
