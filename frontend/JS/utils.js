window.Utils = {
  fmtDate(iso) {
    if (!iso) return '—';
    let d;
    if (/^\d{4}-\d{2}-\d{2}$/.test(iso)) {
      const [y, m, day] = iso.split('-').map(Number);
      d = new Date(y, m - 1, day);
    } else {
      d = new Date(iso);
    }
    if (Number.isNaN(d.getTime())) return '—';
    return d.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: '2-digit' });
  },
  fmtDateTime(iso) {
    if (!iso) return '—';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return '—';
    return d.toLocaleString(undefined, {
      year: 'numeric', month: 'short', day: '2-digit',
      hour: '2-digit', minute: '2-digit'
    });
  },
  initials(name = '') {
    return name.split(' ').filter(Boolean).slice(0, 2).map(p => p[0].toUpperCase()).join('');
  },
  statusClass(s) {
    const map = {
      'New': 'badge-new',
      'Under Review': 'badge-review',
      'Assigned': 'badge-assigned',
      'In Progress': 'badge-progress',
      'Resolved': 'badge-resolved',
      'Closed': 'badge-closed'
    };
    return map[s] || 'badge-new';
  },
  priorityClass(p) {
    return 'badge-priority-' + (p || 'low').toLowerCase();
  },
  roleClass(r) {
    const map = {
      admin: 'badge-role-admin',
      officer: 'badge-role-officer',
      reporter: 'badge-role-reporter'
    };
    return map[r] || 'badge-role-reporter';
  },
  qs(name) {
    return new URLSearchParams(location.search).get(name);
  },
  esc(str = '') {
    return String(str).replace(/[&<>"']/g, c => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    }[c]));
  },
  icon(id, cls = 'icon') {
    return `<svg class="${cls}" aria-hidden="true"><use href="assets/icons.svg#${id}"></use></svg>`;
  },
  barRow(label, count, max) {
    const pct = max > 0 ? Math.round((count / max) * 100) : 0;
    return `<div class="bar-row">
      <span class="bar-label">${this.esc(label)}</span>
      <progress class="bar-meter" value="${pct}" max="100" aria-label="${this.esc(label)}: ${count}"></progress>
      <span class="bar-count">${count}</span>
    </div>`;
  }
};
