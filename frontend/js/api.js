const api = {
  async request(path, options = {}) {
    const response = await fetch(path, {
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {}),
      },
      ...options,
    });

    if (response.status === 204) {
      return null;
    }

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const message = data.detail || `Request failed (${response.status})`;
      throw new Error(message);
    }
    return data;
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
