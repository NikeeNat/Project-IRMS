document.addEventListener('layout:ready', () => {
  if (!Auth.requireAuth()) return;

  const wrap = document.getElementById('profileWrap');
  if (!wrap) return;

  const initialUser = Auth.getUser();
  wrap.innerHTML = `
    <div class="card">
      <div class="profile-avatar-lg" id="profAvatar" aria-hidden="true">${Utils.initials(initialUser.name)}</div>
      <div class="profile-name" id="profDisplayName">${Utils.esc(initialUser.name)}</div>
      <div class="profile-role"><span class="badge ${Utils.roleClass(initialUser.role)}">${Utils.esc(initialUser.role)}</span></div>
      <ul class="profile-meta">
        <li><strong>Email</strong><span>${Utils.esc(initialUser.email)}</span></li>
        <li><strong>Department</strong><span id="profDisplayDept">${Utils.esc(initialUser.dept || '—')}</span></li>
        <li><strong>User ID</strong><span class="tabular">#${initialUser.id}</span></li>
      </ul>
    </div>

    <div class="card">
      <h2 class="section-title">Edit profile</h2>
      <div id="profileAlert" class="alert"></div>
      <form id="profileForm" novalidate>
        <div class="form-group">
          <label for="profName">Full name</label>
          <input type="text" id="profName" name="name" class="form-control" value="${Utils.esc(initialUser.name)}" autocomplete="name" maxlength="120" required>
          <div class="form-error"></div>
        </div>
        <div class="form-group">
          <label for="profDept">Department</label>
          <input type="text" id="profDept" name="dept" class="form-control" value="${Utils.esc(initialUser.dept || '')}" autocomplete="organization" maxlength="120">
        </div>
        <div class="form-group">
          <label for="profCurPw">Current password <span class="label-note">(required only when changing password)</span></label>
          <div class="input-password-wrap">
            <input type="password" id="profCurPw" name="currentPassword" class="form-control" autocomplete="current-password" maxlength="128">
            <button type="button" class="btn-icon password-toggle" data-toggle-password="profCurPw" aria-label="Show password" aria-pressed="false">
              ${Utils.icon('i-eye')}
            </button>
          </div>
          <div class="form-error"></div>
        </div>
        <div class="form-group">
          <label for="profNewPw">New password</label>
          <div class="input-password-wrap">
            <input type="password" id="profNewPw" name="newPassword" class="form-control" autocomplete="new-password" minlength="6" maxlength="128" placeholder="Leave blank to keep current password">
            <button type="button" class="btn-icon password-toggle" data-toggle-password="profNewPw" aria-label="Show password" aria-pressed="false">
              ${Utils.icon('i-eye')}
            </button>
          </div>
          <div class="form-hint">Minimum 6 characters. Changing password signs out other sessions.</div>
          <div class="form-error"></div>
        </div>
        <button type="submit" class="btn btn-primary">Save profile</button>
      </form>
    </div>
  `;

  App.wirePasswordToggles(wrap);

  const form = document.getElementById('profileForm');
  const curPwEl = form.querySelector('[name="currentPassword"]');
  const newPwEl = form.querySelector('[name="newPassword"]');

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!Validate.required(form)) return;
    Validate.clearError(curPwEl);
    Validate.clearError(newPwEl);

    if (newPwEl.value) {
      if (!curPwEl.value) {
        Validate.showError(curPwEl, 'Enter your current password.');
        curPwEl.focus();
        return;
      }
      if (!Validate.minLength(newPwEl, 6)) return;
    }

    const payload = Object.fromEntries(new FormData(form).entries());
    const btn = form.querySelector('[type="submit"]');
    btn.disabled = true;
    btn.setAttribute('aria-busy', 'true');

    try {
      const updated = await API.updateProfile(payload);
      Auth.setUser(updated);
      Auth.renderAuthState();
      // Update summary card in place to preserve keyboard focus and scroll position
      document.getElementById('profAvatar').textContent = Utils.initials(updated.name);
      document.getElementById('profDisplayName').textContent = updated.name;
      document.getElementById('profDisplayDept').textContent = updated.dept || '—';
      curPwEl.value = '';
      newPwEl.value = '';
      App.showAlert('profileAlert', 'Profile updated successfully.', 'success');
    } catch (err) {
      App.showAlert('profileAlert', err.message || 'Could not update profile.', 'error');
    } finally {
      btn.disabled = false;
      btn.removeAttribute('aria-busy');
    }
  });
});
