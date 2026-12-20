document.addEventListener('layout:ready', async () => {
  if (!Auth.requireAuth()) return;

  const id = Utils.qs('id');
  const wrap = document.getElementById('detailWrap');
  const titleEl = document.getElementById('incTitle');
  const badgesEl = document.getElementById('incBadges');
  if (!wrap) return;

  function renderFatalState(heading, message) {
    if (titleEl) titleEl.textContent = heading;
    if (badgesEl) badgesEl.innerHTML = '';
    wrap.innerHTML = `<div class="card state-box">
      ${Utils.icon('i-alert')}
      <h3>${Utils.esc(heading)}</h3>
      <p class="mt-1">${Utils.esc(message)}</p>
      <a href="incidents.html" class="btn btn-primary mt-2">Back to Incidents</a>
    </div>`;
  }

  if (!id) {
    renderFatalState('Incident not found', 'No incident ID was provided.');
    return;
  }

  let inc = null;
  try {
    inc = await API.getIncident(id);
  } catch (err) {
    renderFatalState(
      err.status === 403 ? 'Access denied' : 'Incident not found',
      err.message || 'Unable to load incident.'
    );
    return;
  }

  if (!inc) {
    renderFatalState('Incident not found', 'The requested report does not exist.');
    return;
  }

  const user = Auth.getUser();
  const canManage = user.role === 'admin' || user.role === 'officer';

  function renderEvidence(item) {
    if (!item.evidence) return '—';
    if (!item.evidenceUrl) return Utils.esc(item.evidence);
    const isImage = /\.(png|jpe?g|gif|webp)$/i.test(item.evidence);
    const link = `<a href="${Utils.esc(item.evidenceUrl)}" target="_blank" rel="noopener">${Utils.esc(item.evidence)}</a>`;
    if (!isImage) return link;
    return `${link}<img src="${Utils.esc(item.evidenceUrl)}" alt="${Utils.esc(item.evidence)}" class="evidence-preview">`;
  }

  function renderDetails(item) {
    if (titleEl) titleEl.textContent = `#${item.id} · ${item.title}`;
    if (badgesEl) {
      badgesEl.innerHTML = `
        <span class="badge ${Utils.statusClass(item.status)}">${Utils.esc(item.status)}</span>
        <span class="badge ${Utils.priorityClass(item.priority)}">${Utils.esc(item.priority)}</span>
      `;
    }

    document.getElementById('incBody').innerHTML = `
      <div class="detail-row"><span class="detail-label">Category</span><span>${Utils.esc(item.category)}</span></div>
      <div class="detail-row"><span class="detail-label">Description</span><span>${Utils.esc(item.description)}</span></div>
      <div class="detail-row"><span class="detail-label">Location</span><span>${Utils.esc(item.location || '—')}</span></div>
      <div class="detail-row"><span class="detail-label">Incident date</span><span class="tabular">${Utils.fmtDate(item.incidentDate)}</span></div>
      <div class="detail-row"><span class="detail-label">People involved</span><span>${Utils.esc(item.peopleInvolved || '—')}</span></div>
      <div class="detail-row"><span class="detail-label">Reported by</span><span>${Utils.esc(item.reporterName)}</span></div>
      <div class="detail-row"><span class="detail-label">Assigned to</span><span>${Utils.esc(item.assignedName || 'Unassigned')}</span></div>
      <div class="detail-row"><span class="detail-label">Evidence</span><span>${renderEvidence(item)}</span></div>
      <div class="detail-row"><span class="detail-label">Created</span><span class="tabular">${Utils.fmtDateTime(item.createdAt)}</span></div>
      <div class="detail-row"><span class="detail-label">Updated</span><span class="tabular">${Utils.fmtDateTime(item.updatedAt)}</span></div>
    `;

    document.getElementById('incTimeline').innerHTML =
      (item.timeline || []).map(t => `
        <li>${Utils.esc(t.text)}
          <span class="timeline-time">${Utils.fmtDateTime(t.at)}</span>
        </li>
      `).join('') || '<li class="text-muted">No history yet.</li>';
  }

  renderDetails(inc);

  const actionPanel = document.getElementById('actionPanel');
  if (canManage && actionPanel) {
    let staff = [];
    try {
      staff = await API.getOfficers();
    } catch {
      staff = [];
    }

    actionPanel.hidden = false;
    actionPanel.innerHTML = `
      <h2 class="section-title">Manage incident</h2>
      <div class="form-group">
        <label for="updStatus">Status</label>
        <select id="updStatus" class="form-control">
          ${IRMS.statuses.map(s => `<option value="${Utils.esc(s)}" ${s === inc.status ? 'selected' : ''}>${Utils.esc(s)}</option>`).join('')}
        </select>
      </div>
      <div class="form-group">
        <label for="updAssignee">Assign to</label>
        <select id="updAssignee" class="form-control">
          <option value="">Unassigned</option>
          ${staff.map(u =>
            `<option value="${u.id}" ${u.id === inc.assignedTo ? 'selected' : ''}>
              ${Utils.esc(u.name)} (${Utils.esc(u.role)})
            </option>`
          ).join('')}
        </select>
      </div>
      <div class="form-group">
        <label for="updNote">Investigation note</label>
        <textarea id="updNote" class="form-control" rows="3" maxlength="2000" placeholder="Optional note to record in history"></textarea>
      </div>
      <button class="btn btn-primary btn-block" id="saveBtn" type="button">Save changes</button>
    `;

    const statusSel = document.getElementById('updStatus');
    const assigneeSel = document.getElementById('updAssignee');
    const noteEl = document.getElementById('updNote');
    const saveBtn = document.getElementById('saveBtn');

    saveBtn.addEventListener('click', async () => {
      const newStatus = statusSel.value;
      const newAssigneeId = assigneeSel.value ? Number(assigneeSel.value) : null;
      const note = noteEl.value.trim();

      const hasChange =
        newStatus !== inc.status ||
        newAssigneeId !== (inc.assignedTo || null) ||
        !!note;

      if (!hasChange) {
        return App.showAlert('detailAlert', 'No changes or note to save.', 'info');
      }

      saveBtn.disabled = true;
      saveBtn.setAttribute('aria-busy', 'true');
      try {
        inc = await API.updateIncident(inc.id, {
          status: newStatus,
          assignedTo: newAssigneeId,
          note
        });
        noteEl.value = '';
        renderDetails(inc);
        App.showAlert('detailAlert', 'Incident updated successfully.', 'success');
      } catch (err) {
        statusSel.value = inc.status;
        assigneeSel.value = inc.assignedTo ? String(inc.assignedTo) : '';
        App.showAlert('detailAlert', err.message || 'Could not update incident.', 'error');
      } finally {
        saveBtn.disabled = false;
        saveBtn.removeAttribute('aria-busy');
      }
    });
  }
});
