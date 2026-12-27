window.API = {
  BASE: '/api',

  async _request(path, options = {}) {
    const opts = {
      credentials: 'same-origin',
      ...options
    };
    const headers = { ...(opts.headers || {}) };

    if (opts.body && !(opts.body instanceof FormData) && typeof opts.body === 'object') {
      headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(opts.body);
    }
    opts.headers = headers;

    const res = await fetch(this.BASE + path, opts);
    let data = null;
    const ct = res.headers.get('content-type') || '';
    if (ct.includes('application/json')) {
      try { data = await res.json(); } catch { data = null; }
    }

    if (!res.ok) {
      const err = new Error(data?.error || `Request failed (${res.status})`);
      err.status = res.status;
      throw err;
    }
    return data;
  },

  // Auth
  async login(email, password) {
    const data = await this._request('/auth/login', {
      method: 'POST',
      body: { email, password }
    });
    return data.user;
  },

  async register(payload) {
    const data = await this._request('/auth/register', {
      method: 'POST',
      body: payload
    });
    return data.user;
  },

  async logout() {
    return this._request('/auth/logout', { method: 'POST' });
  },

  async session() {
    const data = await this._request('/auth/session');
    return data.user || null;
  },

  async me() {
    const data = await this._request('/auth/me');
    return data.user;
  },

  async updateProfile(payload) {
    const data = await this._request('/auth/profile', {
      method: 'PUT',
      body: payload
    });
    return data.user;
  },

  // Incidents
  async getIncidents(params = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v) qs.set(k, v);
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    const data = await this._request(`/incidents${suffix}`);
    return data.incidents || [];
  },

  async getIncident(id) {
    const data = await this._request(`/incidents/${encodeURIComponent(id)}`);
    return data.incident || null;
  },

  async createIncident(formData) {
    const data = await this._request('/incidents', {
      method: 'POST',
      body: formData
    });
    return data.incident;
  },

  async updateIncident(id, changes) {
    const data = await this._request(`/incidents/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      body: changes
    });
    return data.incident;
  },

  async deleteIncident(id) {
    return this._request(`/incidents/${encodeURIComponent(id)}`, {
      method: 'DELETE'
    });
  },

  // Users & Officers
  async getUsers() {
    const data = await this._request('/users');
    return data.users || [];
  },

  async getOfficers() {
    const data = await this._request('/users/officers');
    return data.users || [];
  },

  async createUser(payload) {
    const data = await this._request('/users', {
      method: 'POST',
      body: payload
    });
    return data.user;
  },

  async deleteUser(id) {
    return this._request(`/users/${encodeURIComponent(id)}`, {
      method: 'DELETE'
    });
  },

  // Summaries & Contact
  async getSummary() {
    return this._request('/reports/summary');
  },

  async getPublicSummary() {
    return this._request('/reports/public-summary');
  },

  async submitContact(payload) {
    const data = await this._request('/contact', {
      method: 'POST',
      body: payload
    });
    return data.message;
  },

  async getContactMessages() {
    const data = await this._request('/contact');
    return data.messages || [];
  }
};
