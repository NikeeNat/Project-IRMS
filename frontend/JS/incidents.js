document.addEventListener('layout:ready', async () => {
  if (!Auth.requireAuth()) return;

  const tbody = document.getElementById('incidentsBody');
  if (!tbody) return;

  const user = Auth.getUser();
  const canManage = user.role === 'admin' || user.role === 'officer';

  const searchEl = document.getElementById('searchInput');
  const statusEl = document.getElementById('filterStatus');
  const catEl = document.getElementById('filterCategory');
  const priEl = document.getElementById('filterPriority');
  const clearBtn = document.getElementById('clearFiltersBtn');

  statusEl.innerHTML = `<option value="">All statuses</option>` +
    IRMS.statuses.map(s => `<option value="${Utils.esc(s)}">${Utils.esc(s)}</option>`).join('');
  catEl.innerHTML = `<option value="">All categories</option>` +
    IRMS.categories.map(c => `<option value="${Utils.esc(c)}">${Utils.esc(c)}</option>`).join('');
  priEl.innerHTML = `<option value="">All priorities</option>` +
    IRMS.priorities.map(p => `<option value="${Utils.esc(p)}">${Utils.esc(p)}</option>`).join('');

  let list = [];
  let searchTimer = null;
  let reqSeq = 0;

  async function loadAndRender() {
    const seq = ++reqSeq;
    const params = {
      q: searchEl.value.trim(),
      status: statusEl.value,
      category: catEl.value,
      priority: priEl.value,
      limit: 100
    };

    try {
      const data = await API.getIncidents(params);
      if (seq !== reqSeq) return;
      list = data;
      render();
    } catch (err) {
      if (seq !== reqSeq) return;
      App.showAlert('listAlert', err.message || 'Could not load incidents.', 'error');
      tbody.innerHTML = `<tr><td colspan="8"><div class="state-box">${Utils.icon('i-alert')}<h3>Unable to load incidents</h3><p>Check your connection and try again.</p></div></td></tr>`;
    }
  }

  function render() {
    if (!list.length) {
      tbody.innerHTML = `<tr><td colspan="8">
        <div class="state-box">${Utils.icon('i-folder')}<h3>No matching incidents</h3><p>Try adjusting your search or filter selections.</p></div>
      </td></tr>`;
      return;
    }

    tbody.innerHTML = list.map(i => {
      const statusCell = canManage
        ? `<select class="form-control status-quick" data-id="${i.id}" aria-label="Status for incident #${i.id}">
             ${IRMS.statuses.map(s =>
               `<option value="${Utils.esc(s)}" ${s === i.status ? 'selected' : ''}>${Utils.esc(s)}</option>`).join('')}
           </select>`
        : `<span class="badge ${Utils.statusClass(i.status)}">${Utils.esc(i.status)}</span>`;

      return `
        <tr>
          <td class="cell-id"><a class="incident-link" href="incident-details.html?id=${i.id}">#${i.id}</a></td>
          <td>${Utils.esc(i.title)}</td>
          <td>${Utils.esc(i.category)}</td>
          <td>${Utils.esc(i.location || '—')}</td>
          <td><span class="badge ${Utils.priorityClass(i.priority)}">${Utils.esc(i.priority)}</span></td>
          <td>${statusCell}</td>
          <td class="tabular">${Utils.fmtDate(i.incidentDate)}</td>
          <td>${Utils.esc(i.reporterName)}</td>
        </tr>
      `;
    }).join('');

    if (canManage) {
      tbody.querySelectorAll('.status-quick').forEach(sel => {
        sel.addEventListener('change', async () => {
          const id = Number(sel.dataset.id);
          const newStatus = sel.value;
          const inc = list.find(x => x.id === id);
          const oldStatus = inc.status;
          if (oldStatus === newStatus) return;

          sel.disabled = true;
          try {
            const updated = await API.updateIncident(id, { status: newStatus });
            Object.assign(inc, updated);
            App.showAlert('listAlert', `#${id} status updated to "${newStatus}".`, 'success');
            if (statusEl.value && statusEl.value !== newStatus) {
              loadAndRender();
            } else {
              sel.disabled = false;
            }
          } catch (err) {
            sel.value = oldStatus;
            sel.disabled = false;
            App.showAlert('listAlert', err.message || 'Failed to update status.', 'error');
          }
        });
      });
    }
  }

  searchEl.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(loadAndRender, 160);
  });
  [statusEl, catEl, priEl].forEach(el => el.addEventListener('change', loadAndRender));

  clearBtn?.addEventListener('click', () => {
    searchEl.value = '';
    statusEl.value = '';
    catEl.value = '';
    priEl.value = '';
    loadAndRender();
  });

  await loadAndRender();
});
