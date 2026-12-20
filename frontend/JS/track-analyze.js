// Track & Analyze page — displays anonymized public aggregates from /api/reports/public-summary.
document.addEventListener('layout:ready', async () => {
  const setText = (id, v) => {
    const el = document.getElementById(id);
    if (el) el.textContent = v;
  };

  let summary;
  try {
    summary = await API.getPublicSummary();
  } catch (err) {
    App.showAlert('taAlert', err.message || 'Could not load live summary data.', 'error');
    ['taTotal', 'taOpen', 'taResolved', 'taRate'].forEach(id => setText(id, '—'));
    const bars = document.getElementById('taCategoryBars');
    if (bars) bars.innerHTML = '<p class="text-muted">Unable to load category breakdown.</p>';
    return;
  }

  const total = summary.total || 0;
  const open = summary.open || 0;
  const resolved = summary.resolved || 0;
  const rate = total ? `${Math.round((resolved / total) * 100)}%` : '0%';

  setText('taTotal', total);
  setText('taOpen', open);
  setText('taResolved', resolved);
  setText('taRate', rate);

  const byStatus = summary.byStatus || {};
  document.querySelectorAll('[data-status-count]').forEach(el => {
    el.textContent = byStatus[el.dataset.statusCount] || 0;
  });

  const byCategory = summary.byCategory || {};
  const rows = Object.entries(byCategory).sort((a, b) => b[1] - a[1]).slice(0, 6);
  const maxCat = Math.max(1, ...rows.map(([, n]) => n));

  const bars = document.getElementById('taCategoryBars');
  if (bars) {
    bars.innerHTML = rows.length
      ? rows.map(([cat, n]) => Utils.barRow(cat, n, maxCat)).join('')
      : '<p class="text-muted">No incident data yet.</p>';
  }
});
