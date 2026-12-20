document.addEventListener('layout:ready', async () => {
  if (!Auth.requireAuth('admin')) return;

  // Accessible tab switching with arrow-key support
  const tabs = Array.from(document.querySelectorAll('.admin-tab'));
  const panels = Array.from(document.querySelectorAll('.admin-panel'));

  function activateTab(tab, focusTab = false) {
    tabs.forEach(t => {
      const selected = t === tab;
      t.classList.toggle('active', selected);
      t.setAttribute('aria-selected', String(selected));
      t.tabIndex = selected ? 0 : -1;
    });
    panels.forEach(p => {
      p.classList.toggle('active', p.id === tab.getAttribute('aria-controls'));
    });
    if (focusTab) tab.focus();
  }

  tabs.forEach((tab, idx) => {
    tab.addEventListener('click', () => activateTab(tab));
    tab.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowRight') {
        e.preventDefault();
        activateTab(tabs[(idx + 1) % tabs.length], true);
      } else if (e.key === 'ArrowLeft') {
        e.preventDefault();
        activateTab(tabs[(idx - 1 + tabs.length) % tabs.length], true);
      }
    });
  });

  let users = [];
  let incidents = [];
  let messages = [];

  await Promise.all([loadUsers(), loadIncidents(), loadMessages()]);

  const addUserForm = document.getElementById('addUserForm');
  addUserForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!Validate.required(addUserForm)) return;

    const emailEl = addUserForm.querySelector('[name="email"]');
    const pwEl = addUserForm.querySelector('[name="password"]');
    if (!Validate.email(emailEl)) return;
    if (!Validate.minLength(pwEl, 6)) return;

    const data = Object.fromEntries(new FormData(addUserForm).entries());
    const btn = addUserForm.querySelector('[type="submit"]');
    if (btn) {
      btn.disabled = true;
      btn.setAttribute('aria-busy', 'true');
    }

    try {
      await API.createUser(data);
      addUserForm.reset();
      await loadUsers();
      App.showAlert('adminAlert', 'User added successfully.', 'success');
    } catch (err) {
      App.showAlert('adminAlert', err.message || 'Could not add user.', 'error');
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.removeAttribute('aria-busy');
      }
    }
  });

  async function loadUsers() {
    try {
      users = await API.getUsers();
      renderUsers();
    } catch (err) {
      App.showAlert('adminAlert', err.message || 'Failed to load users.', 'error');
    }
  }

  function renderUsers() {
    const me = Auth.getUser();
    document.getElementById('usersBody').innerHTML = users.map(u => {
      const statusBadge = u.disabled
        ? `<span class="badge badge-disabled">Disabled</span>`
        : `<span class="badge ${Utils.roleClass(u.role)}">${Utils.esc(u.role)}</span>`;
      const actionCell = u.id === me.id
        ? '<span class="text-muted text-sm">Current user</span>'
        : u.disabled
          ? '<span class="text-muted text-sm">Inactive</span>'
          : `<button class="btn btn-danger-ghost btn-sm" data-del-user="${u.id}" data-user-name="${Utils.esc(u.name)}" type="button">Remove</button>`;

      return `
        <tr>
          <td class="cell-id">#${u.id}</td>
          <td>${Utils.esc(u.name)}</td>
          <td>${Utils.esc(u.email)}</td>
          <td>${Utils.esc(u.dept || '—')}</td>
          <td>${statusBadge}</td>
          <td>${actionCell}</td>
        </tr>
      `;
    }).join('') || `<tr><td colspan="6" class="text-center text-muted">No users found.</td></tr>`;

    document.querySelectorAll('[data-del-user]').forEach(b => {
      b.addEventListener('click', async () => {
        const id = Number(b.dataset.delUser);
        const name = b.dataset.userName || 'this user';
        const ok = await App.confirmDialog({
          title: 'Remove user?',
          message: `${name} will be deleted if they have no incidents, or disabled to preserve existing incident history and evidence.`,
          confirmLabel: 'Remove user'
        });
        if (!ok) return;

        try {
          const res = await API.deleteUser(id);
          await loadUsers();
          const msg = res.action === 'disabled'
            ? 'User disabled to preserve their incident audit trail.'
            : 'User deleted.';
          App.showAlert('adminAlert', msg, 'success');
        } catch (err) {
          App.showAlert('adminAlert', err.message || 'Failed to remove user.', 'error');
        }
      });
    });
  }

  async function loadIncidents() {
    try {
      incidents = await API.getIncidents({ limit: 100 });
      renderIncidents();
    } catch (err) {
      App.showAlert('adminAlert', err.message || 'Failed to load incidents.', 'error');
    }
  }

  function renderIncidents() {
    document.getElementById('adminIncidentsBody').innerHTML = incidents.map(i => `
      <tr>
        <td class="cell-id"><a href="incident-details.html?id=${i.id}">#${i.id}</a></td>
        <td>${Utils.esc(i.title)}</td>
        <td>${Utils.esc(i.category)}</td>
        <td><span class="badge ${Utils.statusClass(i.status)}">${Utils.esc(i.status)}</span></td>
        <td>${Utils.esc(i.reporterName)}</td>
        <td>
          <button class="btn btn-danger-ghost btn-sm" data-del-inc="${i.id}" type="button">Delete</button>
        </td>
      </tr>
    `).join('') || `<tr><td colspan="6" class="text-center text-muted">No incidents found.</td></tr>`;

    document.querySelectorAll('[data-del-inc]').forEach(b => {
      b.addEventListener('click', async () => {
        const id = Number(b.dataset.delInc);
        const ok = await App.confirmDialog({
          title: `Delete incident #${id}?`,
          message: 'This permanently removes the incident record, timeline history, and attached evidence file.',
          confirmLabel: 'Delete incident'
        });
        if (!ok) return;

        try {
          await API.deleteIncident(id);
          await loadIncidents();
          App.showAlert('adminAlert', `Incident #${id} deleted.`, 'success');
        } catch (err) {
          App.showAlert('adminAlert', err.message || 'Failed to delete incident.', 'error');
        }
      });
    });
  }

  async function loadMessages() {
    const tbody = document.getElementById('contactMessagesBody');
    if (!tbody) return;
    try {
      messages = await API.getContactMessages();
      tbody.innerHTML = messages.map(m => `
        <tr>
          <td class="cell-id">#${m.id}</td>
          <td>${Utils.esc(m.fullName)}<span class="cell-sub">${Utils.esc(m.email)}</span></td>
          <td>${Utils.esc(m.subject)}</td>
          <td class="cell-msg">${Utils.esc(m.message)}</td>
          <td class="tabular">${Utils.fmtDateTime(m.createdAt)}</td>
        </tr>
      `).join('') || `<tr><td colspan="5" class="text-center text-muted">No contact messages yet.</td></tr>`;
    } catch (err) {
      App.showAlert('adminAlert', err.message || 'Failed to load contact messages.', 'error');
    }
  }
});
