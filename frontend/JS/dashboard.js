document.addEventListener('layout:ready', async () => {
  if (!Auth.requireAuth()) return;

  if (Utils.qs('notice') === 'forbidden') {
    App.showAlert('dashAlert', 'You do not have permission to view that page.', 'error');
  }

  const user = Auth.getUser();
  const greet = document.getElementById('greet');
  if (greet) greet.textContent = user.name.split(' ')[0];

  function setText(id, v) {
    const el = document.getElementById(id);
    if (el) el.textContent = v;
  }

  const tbody = document.getElementById('recentBody');
  const activity = document.getElementById('activityList');

  try {
    const [summary, list] = await Promise.all([
      API.getSummary(),
      API.getIncidents({ limit: 25 })
    ]);

    setText('statTotal', summary.total ?? list.length);
    setText('statOpen', summary.open ?? 0);
    setText('statResolved', summary.resolved ?? 0);
    setText('statCritical', summary.critical ?? 0);

    if (tbody) {
      tbody.innerHTML = list.slice(0, 5).map(i => `
        <tr>
          <td class="cell-id"><a href="incident-details.html?id=${i.id}">#${i.id}</a></td>
          <td>${Utils.esc(i.title)}</td>
          <td>${Utils.esc(i.category)}</td>
          <td><span class="badge ${Utils.statusClass(i.status)}">${Utils.esc(i.status)}</span></td>
          <td class="tabular">${Utils.fmtDate(i.incidentDate)}</td>
        </tr>
      `).join('') || `<tr><td colspan="5" class="text-center text-muted">No incidents submitted yet.</td></tr>`;
    }

    if (activity) {
      const events = [];
      list.forEach(i => (i.timeline || []).forEach(t => events.push({ ...t, id: i.id })));
      events.sort((a, b) => new Date(b.at) - new Date(a.at));
      activity.innerHTML = events.slice(0, 6).map(e => `
        <li>
          <span>${Utils.esc(e.text)} <a href="incident-details.html?id=${e.id}">#${e.id}</a></span>
          <span class="time">${Utils.fmtDate(e.at)}</span>
        </li>
      `).join('') || '<li class="text-muted">No recent activity.</li>';
    }
  } catch (err) {
    App.showAlert('dashAlert', err.message || 'Unable to load dashboard data. Please refresh.', 'error');
    ['statTotal', 'statOpen', 'statResolved', 'statCritical'].forEach(id => setText(id, '—'));
    if (tbody) {
      tbody.innerHTML = `<tr><td colspan="5" class="text-center text-muted">Could not load incidents.</td></tr>`;
    }
    if (activity) {
      activity.innerHTML = '<li class="text-muted">Could not load activity.</li>';
    }
  }
});
