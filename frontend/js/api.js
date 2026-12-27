const TOKEN_STORAGE_KEY = "bistroflow_access_token";

const api = {
  getToken() {
    return localStorage.getItem(TOKEN_STORAGE_KEY) || "";
  },

  setToken(token) {
    if (token) {
      localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  },

  clearToken() {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  },

  async request(path, options = {}) {
    const token = this.getToken();
    const headers = {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers || {}),
    };

    const response = await fetch(path, {
      ...options,
      headers,
    });

    if (response.status === 204) {
      return null;
    }

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const message = data.detail || `Request failed (${response.status})`;
      if (response.status === 401 && !options.skipAuthReset && typeof window.handleUnauthorized === "function") {
        window.handleUnauthorized(message);
      }
      const err = new Error(message);
      err.status = response.status;
      throw err;
    }
    return data;
  },

  login(username, password) {
    return this.request("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
      skipAuthReset: true,
    });
  },

  logout() {
    return this.request("/api/auth/logout", {
      method: "POST",
      skipAuthReset: true,
    });
  },

  getMe() {
    return this.request("/api/auth/me", { skipAuthReset: true });
  },

  listUsers() {
    return this.request("/api/auth/users");
  },

  createUser(payload) {
    return this.request("/api/auth/users", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updateUser(id, payload) {
    return this.request(`/api/auth/users/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  deleteUser(id) {
    return this.request(`/api/auth/users/${encodeURIComponent(id)}`, {
      method: "DELETE",
    });
  },

  getHealth() {
    return this.request("/api/health");
  },

  listProducts() {
    return this.request("/api/products");
  },

  createProduct(payload) {
    return this.request("/api/products", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updateProduct(id, payload) {
    return this.request(`/api/products/${encodeURIComponent(id)}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  },

  deleteProduct(id) {
    return this.request(`/api/products/${encodeURIComponent(id)}`, {
      method: "DELETE",
    });
  },

  listOrders(params = {}) {
    const query = new URLSearchParams();
    if (params.status) query.set("status", params.status);
    if (params.search) query.set("search", params.search);
    const qs = query.toString();
    return this.request(`/api/orders${qs ? `?${qs}` : ""}`);
  },

  getOrderStats() {
    return this.request("/api/orders/stats");
  },

  createOrder(payload) {
    return this.request("/api/orders", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updateOrderStatus(id, status) {
    return this.request(`/api/orders/${encodeURIComponent(id)}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
  },

  cancelOrder(id) {
    return this.request(`/api/orders/${encodeURIComponent(id)}/cancel`, {
      method: "POST",
    });
  },

  listCustomers() {
    return this.request("/api/customers");
  },
};

window.api = api;
