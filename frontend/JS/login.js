document.addEventListener('layout:ready', () => {
  if (Auth.isLoggedIn()) {
    const u = Auth.getUser();
    const fallback = u.role === 'admin' ? 'admin.html' : 'dashboard.html';
    location.href = Auth.safeRedirect(Utils.qs('redirect'), fallback);
    return;
  }

  const form = document.getElementById('loginForm');
  if (!form) return;

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!Validate.required(form)) return;

    const emailEl = form.querySelector('[name="email"]');
    if (!Validate.email(emailEl)) return;

    const { email, password } = Object.fromEntries(new FormData(form).entries());
    const btn = form.querySelector('[type="submit"]');
    if (btn) btn.disabled = true;

    try {
      const user = await Auth.login(email, password);
      const fallback = user.role === 'admin' ? 'admin.html' : 'dashboard.html';
      location.href = Auth.safeRedirect(Utils.qs('redirect'), fallback);
    } catch (err) {
      App.showAlert('loginAlert', err.message || 'Invalid email or password.', 'error');
    } finally {
      if (btn) btn.disabled = false;
    }
  });
});
