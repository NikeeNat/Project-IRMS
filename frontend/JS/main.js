// Shared UI helpers: race-free live alerts, native <dialog> confirmation, password toggles
(function () {
  const alertTimers = new WeakMap();

  window.App = {
    showAlert(elOrId, message, type = 'info') {
      const el = typeof elOrId === 'string' ? document.getElementById(elOrId) : elOrId;
      if (!el) return;
      const prev = alertTimers.get(el);
      if (prev) clearTimeout(prev);

      el.className = `alert alert-${type} show`;
      el.setAttribute('role', type === 'error' ? 'alert' : 'status');
      el.setAttribute('aria-live', type === 'error' ? 'assertive' : 'polite');
      el.textContent = message;

      const timer = setTimeout(() => {
        el.classList.remove('show');
        alertTimers.delete(el);
      }, type === 'error' ? 6000 : 4000);
      alertTimers.set(el, timer);
    },

    confirmDialog({ title = 'Confirm action', message = 'Are you sure?', confirmLabel = 'Confirm', cancelLabel = 'Cancel', danger = true } = {}) {
      return new Promise((resolve) => {
        let dialog = document.getElementById('irmsConfirmDialog');
        if (!dialog) {
          dialog = document.createElement('dialog');
          dialog.id = 'irmsConfirmDialog';
          dialog.className = 'irms-dialog dialog-sm';
          dialog.setAttribute('aria-labelledby', 'confirmDlgTitle');
          dialog.innerHTML = `
            <div class="dialog-head">
              <h2 id="confirmDlgTitle"></h2>
            </div>
            <div class="dialog-body dialog-body-surface">
              <p id="confirmDlgMsg" class="text-sm"></p>
            </div>
            <form method="dialog" class="dialog-foot">
              <button type="submit" value="cancel" class="btn btn-secondary btn-sm" id="confirmDlgCancel" autofocus></button>
              <button type="submit" value="confirm" class="btn btn-sm" id="confirmDlgOk"></button>
            </form>
          `;
          document.body.appendChild(dialog);
        }

        document.getElementById('confirmDlgTitle').textContent = title;
        document.getElementById('confirmDlgMsg').textContent = message;
        document.getElementById('confirmDlgCancel').textContent = cancelLabel;
        const okBtn = document.getElementById('confirmDlgOk');
        okBtn.textContent = confirmLabel;
        okBtn.className = `btn btn-sm ${danger ? 'btn-primary' : 'btn-primary'}`;

        const onClose = () => {
          const accepted = dialog.returnValue === 'confirm';
          dialog.returnValue = '';
          dialog.removeEventListener('close', onClose);
          resolve(accepted);
        };
        dialog.addEventListener('close', onClose);
        dialog.returnValue = '';
        dialog.showModal();
      });
    },

    wirePasswordToggles(root = document) {
      root.querySelectorAll('[data-toggle-password]').forEach(btn => {
        if (btn.dataset.wired === '1') return;
        btn.dataset.wired = '1';
        btn.addEventListener('click', () => {
          const input = document.getElementById(btn.dataset.togglePassword);
          if (!input) return;
          const show = input.type === 'password';
          input.type = show ? 'text' : 'password';
          btn.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
          btn.setAttribute('aria-pressed', String(show));
          const use = btn.querySelector('use');
          if (use) use.setAttribute('href', `assets/icons.svg#${show ? 'i-eye-off' : 'i-eye'}`);
        });
      });
    }
  };
})();
