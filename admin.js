(() => {
  'use strict';
  const tokenInput = document.getElementById('admin-token');
  const connect = document.getElementById('admin-connect');
  const refresh = document.getElementById('admin-refresh');
  const exportButton = document.getElementById('admin-export');
  const status = document.getElementById('admin-status');
  const panel = document.getElementById('admin-panel');
  const empty = document.getElementById('admin-empty');
  const table = document.getElementById('admin-table');
  const rows = document.getElementById('admin-rows');
  const statLeads = document.getElementById('stat-leads');
  const statEvents = document.getElementById('stat-events');
  const statToday = document.getElementById('stat-today');
  const tokenKey = 'stikamafia-admin-token';

  const getToken = () => sessionStorage.getItem(tokenKey) || '';
  const setToken = (value) => sessionStorage.setItem(tokenKey, value);

  function say(message, isError = false) {
    status.textContent = message;
    status.style.color = isError ? '#ffb4a2' : '#d7d5c8';
  }

  async function api(path, options = {}) {
    const token = getToken();
    const response = await fetch(path, {
      ...options,
      headers: {
        ...(options.headers || {}),
        'Authorization': `Bearer ${token}`
      }
    });
    let data = {};
    try { data = await response.json(); } catch (_) { /* response may be empty */ }
    if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
    return { response, data };
  }

  function cell(value) {
    const td = document.createElement('td');
    td.textContent = value == null || value === '' ? '—' : String(value);
    return td;
  }

  function renderLeads(items) {
    rows.replaceChildren();
    items.forEach((item) => {
      const tr = document.createElement('tr');
      const date = item.created_at ? new Date(item.created_at).toLocaleString('en-KE', { dateStyle: 'medium', timeStyle: 'short' }) : '—';
      [date, item.reference, item.full_name, item.phone, item.service, item.quantity, item.description, item.utm_source || item.source || 'website', item.delivery_status].forEach((value) => tr.appendChild(cell(value)));
      rows.appendChild(tr);
    });
    empty.hidden = items.length > 0;
    empty.textContent = items.length ? '' : 'No leads yet. Submit the quotation form to test the pipeline.';
    table.hidden = items.length === 0;
  }

  async function load() {
    if (!getToken()) { say('Enter the admin token first.', true); return; }
    say('Loading…');
    try {
      const [{ data: leadData }, { data: eventData }] = await Promise.all([
        api('/admin/api/leads'),
        api('/admin/api/events')
      ]);
      panel.hidden = false;
      statLeads.textContent = String(leadData.count ?? 0);
      statEvents.textContent = String(eventData.total ?? 0);
      statToday.textContent = String(leadData.today ?? 0);
      renderLeads(leadData.items || []);
      say(`Loaded ${leadData.count || 0} leads and ${eventData.total || 0} tracked events.`);
    } catch (error) {
      panel.hidden = true;
      say(error.message || 'Could not load leads.', true);
    }
  }

  async function exportCsv() {
    if (!getToken()) { say('Enter the admin token first.', true); return; }
    say('Preparing CSV…');
    try {
      const { response } = await api('/admin/api/leads.csv');
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `stikamafia-leads-${new Date().toISOString().slice(0, 10)}.csv`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      say('CSV exported.');
    } catch (error) {
      say(error.message || 'Could not export CSV.', true);
    }
  }

  connect.addEventListener('click', () => {
    const value = tokenInput.value.trim();
    if (!value) { say('Enter a token.', true); return; }
    setToken(value);
    tokenInput.value = '';
    load();
  });
  tokenInput.addEventListener('keydown', (event) => { if (event.key === 'Enter') connect.click(); });
  refresh.addEventListener('click', load);
  exportButton.addEventListener('click', exportCsv);
  if (getToken()) load();
})();
