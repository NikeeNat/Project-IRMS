window.Auth = {
  _user: null,
  _initialized: false,

  async init() {
    try {
      this._user = await API.session();
    } catch {
      this._user = null;
    }
    this._initialized = true;
    return this._user;
  },

  getUser() {
    return this._user;
  },

  setUser(u) {
    this._user = u || null;
  },

  async logout() {
    try {
      await API.logout();
    } catch {
      // ignore network error on logout
    }
    this._user = null;
    document.documentElement.dataset.auth = 'signed-out';
    location.href = 'index.html';
  },

  isLoggedIn() {
    return !!this._user;
  },

  safeRedirect(target, fallback = 'dashboard.html') {
    if (!target || typeof target !== 'string') return fallback;
    const trimmed = target.trim();
    if (!/^[a-z0-9_-]+\.html(\?[a-zA-Z0-9_=&%-]*)?$/i.test(trimmed)) {
      return fallback;
    }
    const base = trimmed.split('?')[0].toLowerCase();
    if (base === 'login.html' || base === 'register.html') {
      return fallback;
    }
    return trimmed;
  },

  requireAuth(requiredRole) {
    const user = this.getUser();
    if (!user) {
      const page = location.pathname.split('/').pop() || 'dashboard.html';
      const back = page + location.search;
      location.href = `login.html?redirect=${encodeURIComponent(back)}`;
      return false;
    }
    if (requiredRole) {
      const allowed = Array.isArray(requiredRole) ? requiredRole : [requiredRole];
      if (!allowed.includes(user.role)) {
        location.href = 'dashboard.html?notice=forbidden';
        return false;
      }
    }
    return true;
  },

  renderAuthState() {
    const user = this.getUser();
    document.documentElement.dataset.auth = user ? 'signed-in' : 'signed-out';

    const brand = document.querySelector('a.brand');
    if (brand) {
      brand.setAttribute('href', user ? 'dashboard.html' : 'index.html');
    }

    const nav = document.getElementById('mainNav');
    const existingAdmin = document.getElementById('navAdminLink');
    if (existingAdmin) existingAdmin.remove();

    const utility = nav?.querySelector('.nav-utility');
    if (nav && utility && user && user.role === 'admin') {
      const adminLink = document.createElement('a');
      adminLink.href = 'admin.html';
      adminLink.id = 'navAdminLink';
      adminLink.textContent = 'Admin';
      nav.insertBefore(adminLink, utility);
    }

    const box = document.getElementById('navAuth');
    if (!box) return;
    if (!user) {
      box.innerHTML = `
        <a href="login.html" class="nav-auth-link">Sign in</a>
        <a href="report-incident.html" class="nav-auth-cta">Report</a>
      `;
    } else {
      box.innerHTML = `
        <a href="profile.html" class="user-chip" title="View profile (${Utils.esc(user.email)})">
          <span class="user-avatar" aria-hidden="true">${Utils.initials(user.name)}</span>
          <span>${Utils.esc(user.name.split(' ')[0])}</span>
        </a>
        <button class="nav-logout-btn" id="logoutBtn" type="button">Logout</button>
      `;
      document.getElementById('logoutBtn')?.addEventListener('click', () => Auth.logout());
    }
  },

  async login(email, password) {
    const user = await API.login(email, password);
    this.setUser(user);
    return user;
  },

  async register(payload) {
    const user = await API.register(payload);
    this.setUser(user);
    return user;
  }
};
