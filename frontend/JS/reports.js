document.addEventListener('layout:ready', async () => {
  if (!Auth.requireAuth()) return;

  let summary;
  try {
    summary = await API.getSummary();
  } catch (err) {
    App.showAlert('reportsAlert', err.message || 'Could not load summary reports.', 'error');
    ['statusBars', 'priorityBars', 'categoryBars'].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.innerHTML = '<p class="text-muted">Unable to load data.</p>';
    });
    return;
  }

  const total = summary.total || 0;
  const byStatus = summary.byStatus || {};
  const byPriority = summary.byPriority || {};
  const byCat = summary.byCategory || {};

  document.getElementById('statusBars').innerHTML = IRMS.statuses
    .map(s => Utils.barRow(s, byStatus[s] || 0, total))
    .join('');

  const maxCat = Math.max(1, ...Object.values(byCat));
  document.getElementById('categoryBars').innerHTML =
    Object.entries(byCat)
      .sort((a, b) => b[1] - a[1])
      .map(([c, n]) => Utils.barRow(c, n, maxCat))
      .join('') || '<p class="text-muted">No incidents recorded yet.</p>';

  document.getElementById('priorityBars').innerHTML = IRMS.priorities
    .map(p => Utils.barRow(p, byPriority[p] || 0, total))
    .join('');
});
