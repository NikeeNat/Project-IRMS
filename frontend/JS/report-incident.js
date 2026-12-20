document.addEventListener('layout:ready', () => {
  if (!Auth.requireAuth()) return;

  const form = document.getElementById('incidentForm');
  if (!form) return;

  const catSel = form.querySelector('[name="category"]');
  if (catSel) {
    catSel.innerHTML = `<option value="">Select category</option>` +
      IRMS.categories.map(c => `<option value="${Utils.esc(c)}">${Utils.esc(c)}</option>`).join('');
  }
  const priSel = form.querySelector('[name="priority"]');
  if (priSel) {
    priSel.innerHTML = `<option value="">Select priority</option>` +
      IRMS.priorities.map(p => `<option value="${Utils.esc(p)}">${Utils.esc(p)}</option>`).join('');
  }

  const dateInput = form.querySelector('[name="incidentDate"]');
  if (dateInput && !dateInput.value) {
    const now = new Date();
    const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
    dateInput.value = local;
  }

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!Validate.required(form)) return;

    const fileInput = form.querySelector('[name="evidenceFile"]');
    if (fileInput && !Validate.file(fileInput)) return;

    const formData = new FormData(form);
    const btn = form.querySelector('[type="submit"]');
    if (btn) {
      btn.disabled = true;
      btn.setAttribute('aria-busy', 'true');
    }

    try {
      const created = await API.createIncident(formData);
      App.showAlert('formAlert', `Report #${created.id} submitted successfully.`, 'success');
      form.reset();
      setTimeout(() => { location.href = `incident-details.html?id=${created.id}`; }, 700);
    } catch (err) {
      App.showAlert('formAlert', err.message || 'Could not submit report.', 'error');
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.removeAttribute('aria-busy');
      }
    }
  });
});
