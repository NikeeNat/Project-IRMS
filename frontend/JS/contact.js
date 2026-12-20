// Contact form handling (shared by frontend/contact.html and frontend/index.html)
document.addEventListener('layout:ready', () => {
  const form = document.getElementById('contactForm');
  if (!form) return;

  const nameEl = form.querySelector('[name="fullName"]');
  const emailEl = form.querySelector('[name="email"]');
  const btn = form.querySelector('[type="submit"]');

  function applyUserDefaults() {
    const user = Auth.getUser ? Auth.getUser() : null;
    if (user) {
      if (nameEl && !nameEl.value) nameEl.value = user.name || '';
      if (emailEl && !emailEl.value) emailEl.value = user.email || '';
    }
  }
  applyUserDefaults();

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!Validate.required(form)) return;
    if (!Validate.email(emailEl)) return;

    const data = Object.fromEntries(new FormData(form).entries());
    if (btn) {
      btn.classList.remove('is-success');
      btn.disabled = true;
      btn.setAttribute('aria-busy', 'true');
    }

    try {
      await API.submitContact(data);
      App.showAlert('contactAlert', 'Thank you. Your message has been sent and logged for review.', 'success');
      if (btn) btn.classList.add('is-success');
      form.reset();
      applyUserDefaults();
      setTimeout(() => btn?.classList.remove('is-success'), 2600);
    } catch (err) {
      App.showAlert('contactAlert', err.message || 'Could not send message. Please try again.', 'error');
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.removeAttribute('aria-busy');
      }
    }
  });
});
