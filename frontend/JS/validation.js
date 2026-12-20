window.Validate = {
  _errEl(input) {
    const group = input.closest('.form-group');
    if (!group) return null;
    const err = group.querySelector('.form-error');
    if (err && input.id && !err.id) err.id = `${input.id}-error`;
    return err;
  },
  showError(input, message) {
    const group = input.closest('.form-group');
    if (!group) return;
    group.classList.add('has-error');
    input.setAttribute('aria-invalid', 'true');
    const err = this._errEl(input);
    if (err) {
      err.textContent = message;
      if (err.id) input.setAttribute('aria-describedby', err.id);
    }
  },
  clearError(input) {
    const group = input.closest('.form-group');
    if (group) group.classList.remove('has-error');
    input.removeAttribute('aria-invalid');
  },
  wireLiveClear(form) {
    if (!form || form.dataset.liveClear === '1') return;
    form.dataset.liveClear = '1';
    form.addEventListener('input', (e) => {
      const target = e.target;
      if (target && target.closest('.form-group.has-error')) {
        this.clearError(target);
      }
    });
  },
  focusFirstError(form) {
    const first = form.querySelector('.form-group.has-error .form-control');
    if (first) first.focus();
  },
  required(form) {
    this.wireLiveClear(form);
    let ok = true;
    form.querySelectorAll('[required]').forEach(el => {
      this.clearError(el);
      if (!el.value.trim()) {
        this.showError(el, 'This field is required.');
        ok = false;
      }
    });
    if (!ok) this.focusFirstError(form);
    return ok;
  },
  email(input) {
    const re = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    this.clearError(input);
    if (!re.test(input.value.trim())) {
      this.showError(input, 'Enter a valid email address.');
      input.focus();
      return false;
    }
    return true;
  },
  minLength(input, min) {
    this.clearError(input);
    if (input.value.length < min) {
      this.showError(input, `Must be at least ${min} characters.`);
      input.focus();
      return false;
    }
    return true;
  },
  file(input, options = {}) {
    const maxBytes = options.maxBytes || 5 * 1024 * 1024;
    const allowed = options.allowedExtensions || ['png', 'jpg', 'jpeg', 'gif', 'webp', 'pdf'];
    this.clearError(input);
    const f = input?.files?.[0];
    if (!f) return true;
    const ext = f.name.includes('.') ? f.name.split('.').pop().toLowerCase() : '';
    if (!allowed.includes(ext)) {
      this.showError(input, 'Unsupported file type. Upload PNG, JPG, GIF, WEBP, or PDF files.');
      input.focus();
      return false;
    }
    if (f.size > maxBytes) {
      this.showError(input, 'File exceeds the 5 MB size limit.');
      input.focus();
      return false;
    }
    return true;
  }
};
