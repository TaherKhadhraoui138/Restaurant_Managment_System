const state = {
  currentUser: null,
  currentView: "dashboard",
  products: [],
  orders: [],
  users: [],
  stats: {
    total_orders: 0,
    total_customers: 0,
    total_revenue: 0,
    active_orders: 0,
    counts_by_status: { pending: 0, accepted: 0, preparing: 0, ready: 0, completed: 0, cancelled: 0 },
  },
  cart: [],
  selectedCategory: "All",
  historyStatusFilter: "all",
  historySearch: "",
  isLoading: false,
};

const ROLE_DEFAULT_VIEW = {
  EMPLOYEE: "dashboard",
  ADMIN: "kitchen",
  SUPER_ADMIN: "users",
};

const ROLE_ALLOWED_VIEWS = {
  EMPLOYEE: ["dashboard", "new-order", "orders", "history"],
  ADMIN: ["kitchen", "completed", "menu", "history"],
  SUPER_ADMIN: ["users", "kitchen", "completed", "menu", "history"],
};

const VIEW_TITLES = {
  dashboard: "Dashboard",
  "new-order": "New Order",
  orders: "Orders",
  kitchen: "Kitchen Dashboard",
  completed: "Completed Orders",
  menu: "Menu Management",
  users: "User Management",
  history: "Order History",
};

function formatCurrency(amount) {
  return `$${Number(amount || 0).toFixed(2)}`;
}

function formatTime(unixSeconds) {
  if (!unixSeconds) return "-";
  return new Date(unixSeconds * 1000).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });
}

function escapeHtml(value) {
  const div = document.createElement("div");
  div.textContent = value ?? "";
  return div.innerHTML;
}

function showToast(message, type = "success") {
  const container = document.getElementById("toast-container");
  const toast = document.createElement("div");
  toast.className = `toast toast-${type}`;
  toast.textContent = message;
  container.appendChild(toast);
  setTimeout(() => toast.remove(), 3200);
}

function openModal(title, htmlContent) {
  document.getElementById("modal-title").textContent = title;
  document.getElementById("modal-body").innerHTML = htmlContent;
  document.getElementById("modal-backdrop").classList.remove("hidden");
}

function closeModal() {
  document.getElementById("modal-backdrop").classList.add("hidden");
}

function updateKitchenBadge() {
  const activeCount = state.orders.filter((o) =>
    ["pending", "accepted", "preparing", "ready"].includes(o.status)
  ).length;
  const badge = document.getElementById("kitchen-badge");
  if (badge) badge.textContent = String(activeCount);
}

function setConnectionIndicator(ok, text) {
  const pill = document.getElementById("ws-status");
  const label = document.getElementById("ws-status-text");
  if (!pill || !label) return;
  const dot = pill.querySelector(".dot");
  if (dot) {
    dot.className = `dot ${ok ? "dot-ok" : "dot-err"}`;
  }
  label.textContent = text;
}

async function refreshAllData() {
  state.isLoading = true;
  try {
    const requests = [
      window.api.listProducts(),
      window.api.listOrders(),
      window.api.getOrderStats(),
    ];
    if (state.currentUser?.role === "SUPER_ADMIN") {
      requests.push(window.api.listUsers());
    }
    const [products, orders, stats, users] = await Promise.all(requests);
    state.products = products;
    state.orders = orders;
    state.stats = stats;
    if (users) state.users = users;
    setConnectionIndicator(true, "API & Redis Connected");
    renderCurrentView();
  } catch (err) {
    setConnectionIndicator(false, "API Disconnected");
    showToast(`Failed to load data: ${err.message}`, "error");
  } finally {
    state.isLoading = false;
  }
}

function switchView(view) {
  const role = state.currentUser?.role;
  const allowed = ROLE_ALLOWED_VIEWS[role] || [];
  if (!allowed.includes(view)) {
    showToast("You do not have permission to access that section.", "error");
    const fallback = ROLE_DEFAULT_VIEW[role] || "history";
    if (view !== fallback) {
      switchView(fallback);
    }
    return;
  }

  state.currentView = view;
  document.getElementById("page-title").textContent = VIEW_TITLES[view] || "Dashboard";
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === view);
  });
  document.getElementById("sidebar").classList.remove("open");
  renderCurrentView();
}

function renderCurrentView() {
  updateKitchenBadge();
  const root = document.getElementById("app-content");
  if (!state.currentUser) return;
  if (state.currentView === "dashboard") renderDashboard(root);
  else if (state.currentView === "new-order") renderNewOrder(root);
  else if (state.currentView === "orders") renderOrders(root);
  else if (state.currentView === "kitchen") renderKitchen(root);
  else if (state.currentView === "completed") renderCompletedOrders(root);
  else if (state.currentView === "menu") renderMenu(root);
  else if (state.currentView === "users") renderUsers(root);
  else if (state.currentView === "history") renderHistory(root);
}

/* 1. DASHBOARD VIEW */
function renderDashboard(root) {
  const stats = state.stats;
  const counts = stats.counts_by_status || { pending: 0, accepted: 0, preparing: 0, ready: 0, completed: 0, cancelled: 0 };
  const activeOrders = state.orders.filter((o) =>
    ["pending", "accepted", "preparing", "ready"].includes(o.status)
  );

  root.innerHTML = `
    <div class="stats-grid">
      <div class="card stat-card">
        <span class="stat-label">Active Orders</span>
        <span class="stat-value">${stats.active_orders}</span>
        <span class="stat-sub">${counts.pending} pending · ${counts.accepted || 0} accepted · ${counts.preparing} preparing · ${counts.ready} ready</span>
      </div>
      <div class="card stat-card">
        <span class="stat-label">Total Orders</span>
        <span class="stat-value">${stats.total_orders}</span>
        <span class="stat-sub">${counts.completed} completed · ${counts.cancelled} cancelled</span>
      </div>
      <div class="card stat-card">
        <span class="stat-label">Completed Revenue</span>
        <span class="stat-value">${formatCurrency(stats.total_revenue)}</span>
        <span class="stat-sub">From completed orders</span>
      </div>
      <div class="card stat-card">
        <span class="stat-label">Customers</span>
        <span class="stat-value">${stats.total_customers}</span>
        <span class="stat-sub">Unique customers served</span>
      </div>
    </div>

    <div class="card">
      <div class="section-header">
        <h2 class="section-title">Current Active Orders</h2>
        <button class="btn btn-secondary btn-sm" id="dash-go-orders">Manage Orders</button>
      </div>
      ${
        activeOrders.length === 0
          ? `<div class="empty-state">No active orders right now. Click "+ New Order" to create one.</div>`
          : `<div class="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Order #</th>
                    <th>Customer</th>
                    <th>Table</th>
                    <th>Items</th>
                    <th>Total</th>
                    <th>Status</th>
                    <th>Created</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  ${activeOrders
                    .map(
                      (o) => `
                    <tr>
                      <td><strong>#${escapeHtml(o.id)}</strong></td>
                      <td>${escapeHtml(o.customer_name)}</td>
                      <td>${escapeHtml(o.table_number || "-")}</td>
                      <td>${o.items.reduce((sum, i) => sum + i.quantity, 0)} items</td>
                      <td><strong>${formatCurrency(o.total_amount)}</strong></td>
                      <td><span class="badge badge-${o.status}">${o.status}</span></td>
                      <td>${formatTime(o.created_at)}</td>
                      <td><button class="btn btn-secondary btn-sm view-order-btn" data-id="${escapeHtml(o.id)}">Inspect</button></td>
                    </tr>`
                    )
                    .join("")}
                </tbody>
              </table>
            </div>`
      }
    </div>
  `;

  document.getElementById("dash-go-orders")?.addEventListener("click", () => switchView("orders"));
  root.querySelectorAll(".view-order-btn").forEach((btn) => {
    btn.addEventListener("click", () => showOrderModal(btn.dataset.id));
  });
}

/* SUPER_ADMIN: USER MANAGEMENT VIEW */
function renderUsers(root) {
  root.innerHTML = `
    <div class="card">
      <div class="section-header">
        <h2 class="section-title">User Management</h2>
        <button class="btn btn-primary btn-sm" id="add-user-btn">+ Create User</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Username</th>
              <th>Role</th>
              <th>Status</th>
              <th>Created</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            ${state.users
              .map(
                (u) => `
              <tr>
                <td>#${escapeHtml(u.id)}</td>
                <td><strong>${escapeHtml(u.username)}</strong></td>
                <td><span class="badge badge-accepted">${escapeHtml(u.role)}</span></td>
                <td>
                  <span class="badge ${u.active ? "badge-ready" : "badge-cancelled"}">
                    ${u.active ? "Active" : "Inactive"}
                  </span>
                </td>
                <td>${formatTime(u.created_at)}</td>
                <td>
                  <button class="btn btn-secondary btn-sm edit-user-btn" data-id="${escapeHtml(u.id)}">Edit</button>
                  ${
                    u.id !== state.currentUser?.id
                      ? `<button class="btn btn-secondary btn-sm toggle-user-btn" data-id="${escapeHtml(u.id)}">
                          ${u.active ? "Deactivate" : "Activate"}
                        </button>
                        <button class="btn btn-danger btn-sm delete-user-btn" data-id="${escapeHtml(u.id)}">Delete</button>`
                      : `<span style="color:var(--text-muted); font-size:0.8rem; margin-left:0.25rem;">Current user</span>`
                  }
                </td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;

  document.getElementById("add-user-btn")?.addEventListener("click", openCreateUserModal);
  root.querySelectorAll(".edit-user-btn").forEach((btn) => {
    btn.addEventListener("click", () => openEditUserModal(btn.dataset.id));
  });
  root.querySelectorAll(".toggle-user-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const u = state.users.find((item) => item.id === btn.dataset.id);
      if (!u) return;
      try {
        await window.api.updateUser(u.id, { active: !u.active });
        showToast(`User ${u.username} ${!u.active ? "activated" : "deactivated"}`);
        await refreshAllData();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });
  root.querySelectorAll(".delete-user-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await window.api.deleteUser(btn.dataset.id);
        showToast("User deleted");
        await refreshAllData();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });
}

function openCreateUserModal() {
  openModal(
    "Create User Account",
    `<form id="create-user-form">
      <div class="form-group">
        <label class="form-label">Username *</label>
        <input class="input" id="new-user-name" minlength="3" required placeholder="e.g. server2" />
      </div>
      <div class="form-group">
        <label class="form-label">Password *</label>
        <input class="input" id="new-user-pass" type="password" minlength="6" required placeholder="Min 6 characters" />
      </div>
      <div class="form-group">
        <label class="form-label">Role *</label>
        <select class="select" id="new-user-role">
          <option value="EMPLOYEE">EMPLOYEE (Server / Orders)</option>
          <option value="ADMIN">ADMIN (Kitchen / Menu)</option>
          <option value="SUPER_ADMIN">SUPER_ADMIN (Full + Users)</option>
        </select>
      </div>
      <button type="submit" class="btn btn-primary" style="width:100%;">Create User</button>
    </form>`
  );

  document.getElementById("create-user-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await window.api.createUser({
        username: document.getElementById("new-user-name").value.trim(),
        password: document.getElementById("new-user-pass").value,
        role: document.getElementById("new-user-role").value,
        active: true,
      });
      closeModal();
      showToast("User created");
      await refreshAllData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

function openEditUserModal(userId) {
  const user = state.users.find((u) => u.id === userId);
  if (!user) return;

  openModal(
    `Edit User: ${user.username}`,
    `<form id="edit-user-form">
      <div class="form-group">
        <label class="form-label">Role</label>
        <select class="select" id="edit-user-role">
          <option value="EMPLOYEE" ${user.role === "EMPLOYEE" ? "selected" : ""}>EMPLOYEE</option>
          <option value="ADMIN" ${user.role === "ADMIN" ? "selected" : ""}>ADMIN</option>
          <option value="SUPER_ADMIN" ${user.role === "SUPER_ADMIN" ? "selected" : ""}>SUPER_ADMIN</option>
        </select>
      </div>
      <div class="form-group">
        <label class="form-label">New Password (leave blank to keep current)</label>
        <input class="input" id="edit-user-pass" type="password" minlength="6" placeholder="Optional new password" />
      </div>
      <button type="submit" class="btn btn-primary" style="width:100%;">Save Changes</button>
    </form>`
  );

  document.getElementById("edit-user-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = { role: document.getElementById("edit-user-role").value };
    const newPass = document.getElementById("edit-user-pass").value;
    if (newPass) payload.password = newPass;
    try {
      await window.api.updateUser(user.id, payload);
      closeModal();
      showToast("User updated");
      await refreshAllData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

/* 2. NEW ORDER VIEW */
function renderNewOrder(root) {
  const availableProducts = state.products.filter((p) => p.available);
  const categories = ["All", ...new Set(availableProducts.map((p) => p.category))];
  const filtered =
    state.selectedCategory === "All"
      ? availableProducts
      : availableProducts.filter((p) => p.category === state.selectedCategory);

  const cartTotal = state.cart.reduce((sum, item) => sum + item.price * item.quantity, 0);

  root.innerHTML = `
    <div class="order-builder-grid">
      <div class="card">
        <div class="section-header">
          <h2 class="section-title">Select Products</h2>
        </div>
        <div class="category-pills">
          ${categories
            .map(
              (cat) => `
            <button class="pill ${state.selectedCategory === cat ? "active" : ""}" data-cat="${escapeHtml(cat)}">
              ${escapeHtml(cat)}
            </button>`
            )
            .join("")}
        </div>
        <div class="products-grid">
          ${
            filtered.length === 0
              ? `<div class="empty-state">No available products in this category.</div>`
              : filtered
                  .map(
                    (p) => `
                <div class="product-card">
                  <div>
                    <div class="product-cat">${escapeHtml(p.category)}</div>
                    <h4>${escapeHtml(p.name)}</h4>
                    <p class="product-desc">${escapeHtml(p.description || "")}</p>
                  </div>
                  <div class="product-footer">
                    <span class="price-tag">${formatCurrency(p.price)}</span>
                    <button class="btn btn-primary btn-sm add-cart-btn" data-id="${escapeHtml(p.id)}">Add</button>
                  </div>
                </div>`
                  )
                  .join("")
          }
        </div>
      </div>

      <div class="card">
        <div class="section-header">
          <h2 class="section-title">Order Summary</h2>
        </div>
        <div class="cart-list">
          ${
            state.cart.length === 0
              ? `<div class="empty-state">Cart is empty. Add items from the menu.</div>`
              : state.cart
                  .map(
                    (item) => `
                <div class="cart-item">
                  <div>
                    <strong>${escapeHtml(item.name)}</strong>
                    <div class="stat-sub">${formatCurrency(item.price)} each</div>
                  </div>
                  <div class="qty-controls">
                    <button class="qty-btn dec-qty" data-id="${escapeHtml(item.product_id)}">-</button>
                    <span>${item.quantity}</span>
                    <button class="qty-btn inc-qty" data-id="${escapeHtml(item.product_id)}">+</button>
                  </div>
                </div>`
                  )
                  .join("")
          }
        </div>

        <div class="cart-total">
          <span>Total</span>
          <span>${formatCurrency(cartTotal)}</span>
        </div>

        <form id="create-order-form">
          <div class="form-group">
            <label class="form-label" for="cust-name">Customer Name *</label>
            <input class="input" id="cust-name" required placeholder="e.g. Amine Benali" />
          </div>
          <div class="form-group">
            <label class="form-label" for="cust-phone">Phone</label>
            <input class="input" id="cust-phone" placeholder="e.g. 0555-123456" />
          </div>
          <div class="form-group">
            <label class="form-label" for="table-num">Table Number</label>
            <input class="input" id="table-num" placeholder="e.g. T4 or Takeaway" />
          </div>
          <div class="form-group">
            <label class="form-label" for="order-notes">Kitchen Notes</label>
            <textarea class="textarea" id="order-notes" rows="2" placeholder="Allergies or special requests..."></textarea>
          </div>
          <button type="submit" class="btn btn-primary" style="width: 100%;" ${state.cart.length === 0 ? "disabled" : ""}>
            Submit Order
          </button>
        </form>
      </div>
    </div>
  `;

  root.querySelectorAll(".pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      state.selectedCategory = pill.dataset.cat;
      renderNewOrder(root);
    });
  });

  root.querySelectorAll(".add-cart-btn").forEach((btn) => {
    btn.addEventListener("click", () => addToCart(btn.dataset.id));
  });

  root.querySelectorAll(".inc-qty").forEach((btn) => {
    btn.addEventListener("click", () => updateCartQty(btn.dataset.id, 1));
  });

  root.querySelectorAll(".dec-qty").forEach((btn) => {
    btn.addEventListener("click", () => updateCartQty(btn.dataset.id, -1));
  });

  document.getElementById("create-order-form")?.addEventListener("submit", (e) => {
    e.preventDefault();
    submitNewOrder();
  });
}

function addToCart(productId) {
  const product = state.products.find((p) => p.id === productId);
  if (!product) return;
  const existing = state.cart.find((i) => i.product_id === productId);
  if (existing) existing.quantity += 1;
  else state.cart.push({ product_id: product.id, name: product.name, price: product.price, quantity: 1 });
  renderCurrentView();
}

function updateCartQty(productId, delta) {
  const idx = state.cart.findIndex((i) => i.product_id === productId);
  if (idx === -1) return;
  state.cart[idx].quantity += delta;
  if (state.cart[idx].quantity <= 0) state.cart.splice(idx, 1);
  renderCurrentView();
}

async function submitNewOrder() {
  if (state.cart.length === 0) return;
  const customer_name = document.getElementById("cust-name").value.trim();
  const customer_phone = document.getElementById("cust-phone").value.trim();
  const table_number = document.getElementById("table-num").value.trim();
  const notes = document.getElementById("order-notes").value.trim();
  if (!customer_name) return;

  try {
    const order = await window.api.createOrder({
      customer_name,
      customer_phone,
      table_number,
      notes,
      items: state.cart.map((c) => ({ product_id: c.product_id, quantity: c.quantity })),
    });
    state.cart = [];
    showToast(`Order #${order.id} created!`);
    await refreshAllData();
    switchView("kitchen");
  } catch (err) {
    showToast(err.message, "error");
  }
}

/* 3. KITCHEN ORDERS VIEW */
function renderKitchen(root) {
  const columns = [
    { key: "pending", title: "Pending", next: "accepted", nextLabel: "Accept Order", btnClass: "btn-primary" },
    { key: "accepted", title: "Accepted", next: "preparing", nextLabel: "Start Preparing", btnClass: "btn-primary" },
    { key: "preparing", title: "Preparing", next: "ready", nextLabel: "Mark Ready", btnClass: "btn-warning" },
    { key: "ready", title: "Ready for Pickup", next: "completed", nextLabel: "Complete Order", btnClass: "btn-success" },
  ];

  root.innerHTML = `
    <div class="kanban-grid">
      ${columns
        .map((col) => {
          const colOrders = state.orders.filter((o) => o.status === col.key);
          return `
            <div class="kanban-col">
              <div class="kanban-col-header">
                <span>${col.title}</span>
                <span class="badge badge-${col.key}">${colOrders.length}</span>
              </div>
              <div class="kanban-cards">
                ${
                  colOrders.length === 0
                    ? `<div class="empty-state">No ${col.key} orders</div>`
                    : colOrders
                        .map(
                          (o) => `
                      <div class="order-ticket status-${o.status}">
                        <div class="ticket-top">
                          <span class="ticket-id">Order #${escapeHtml(o.id)}</span>
                          <span class="badge badge-${o.status}">${o.status}</span>
                        </div>
                        <div class="ticket-meta">
                          <strong>${escapeHtml(o.customer_name)}</strong>
                          ${o.table_number ? ` · Table ${escapeHtml(o.table_number)}` : ""}
                          · ${formatTime(o.created_at)}
                        </div>
                        ${o.notes ? `<div class="ticket-meta" style="color:#b45309;">Note: ${escapeHtml(o.notes)}</div>` : ""}
                        <ul class="ticket-items">
                          ${o.items
                            .map(
                              (item) => `
                            <li>
                              <span>${item.quantity}x ${escapeHtml(item.name)}</span>
                              <span>${formatCurrency(item.subtotal)}</span>
                            </li>`
                            )
                            .join("")}
                        </ul>
                        <div class="ticket-actions">
                          <button class="btn ${col.btnClass} btn-sm advance-status-btn" data-id="${escapeHtml(o.id)}" data-next="${col.next}">
                            ${col.nextLabel}
                          </button>
                        </div>
                      </div>`
                        )
                        .join("")
                }
              </div>
            </div>
          `;
        })
        .join("")}
    </div>
  `;

  root.querySelectorAll(".advance-status-btn").forEach((btn) => {
    btn.addEventListener("click", () => changeOrderStatus(btn.dataset.id, btn.dataset.next));
  });
  root.querySelectorAll(".cancel-order-btn").forEach((btn) => {
    btn.addEventListener("click", () => cancelOrder(btn.dataset.id));
  });
}

async function changeOrderStatus(orderId, newStatus) {
  try {
    await window.api.updateOrderStatus(orderId, newStatus);
    showToast(`Order #${orderId} moved to ${newStatus}`);
    await refreshAllData();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function cancelOrder(orderId) {
  try {
    await window.api.cancelOrder(orderId);
    showToast(`Order #${orderId} cancelled`);
    await refreshAllData();
  } catch (err) {
    showToast(err.message, "error");
  }
}

/* 4. MENU MANAGEMENT VIEW */
function renderMenu(root) {
  root.innerHTML = `
    <div class="card">
      <div class="section-header">
        <h2 class="section-title">Menu Products</h2>
        <button class="btn btn-primary btn-sm" id="add-product-btn">+ Add Product</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Name</th>
              <th>Category</th>
              <th>Price</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            ${state.products
              .map(
                (p) => `
              <tr>
                <td>#${escapeHtml(p.id)}</td>
                <td><strong>${escapeHtml(p.name)}</strong></td>
                <td>${escapeHtml(p.category)}</td>
                <td>${formatCurrency(p.price)}</td>
                <td>
                  <span class="badge ${p.available ? "badge-ready" : "badge-cancelled"}">
                    ${p.available ? "Available" : "Unavailable"}
                  </span>
                </td>
                <td>
                  <button class="btn btn-secondary btn-sm edit-prod-btn" data-id="${escapeHtml(p.id)}">Edit</button>
                  <button class="btn btn-secondary btn-sm toggle-avail-btn" data-id="${escapeHtml(p.id)}">
                    ${p.available ? "Disable" : "Enable"}
                  </button>
                  <button class="btn btn-danger btn-sm delete-prod-btn" data-id="${escapeHtml(p.id)}">Delete</button>
                </td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;

  document.getElementById("add-product-btn")?.addEventListener("click", openAddProductModal);
  root.querySelectorAll(".edit-prod-btn").forEach((btn) => {
    btn.addEventListener("click", () => openEditProductModal(btn.dataset.id));
  });
  root.querySelectorAll(".toggle-avail-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const p = state.products.find((item) => item.id === btn.dataset.id);
      if (!p) return;
      try {
        await window.api.updateProduct(p.id, { available: !p.available });
        showToast(`${p.name} ${!p.available ? "enabled" : "disabled"}`);
        await refreshAllData();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });
  root.querySelectorAll(".delete-prod-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await window.api.deleteProduct(btn.dataset.id);
        showToast("Product deleted");
        await refreshAllData();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });
}

function openAddProductModal() {
  openModal(
    "Add Menu Product",
    `<form id="add-product-form">
      <div class="form-group">
        <label class="form-label">Name *</label>
        <input class="input" id="prod-name" required />
      </div>
      <div class="form-group">
        <label class="form-label">Category *</label>
        <input class="input" id="prod-cat" required placeholder="e.g. Pizza, Burgers, Drinks" />
      </div>
      <div class="form-group">
        <label class="form-label">Price ($) *</label>
        <input class="input" id="prod-price" type="number" step="0.01" min="0.01" required />
      </div>
      <div class="form-group">
        <label class="form-label">Description</label>
        <textarea class="textarea" id="prod-desc" rows="2"></textarea>
      </div>
      <button type="submit" class="btn btn-primary" style="width:100%;">Save Product</button>
    </form>`
  );

  document.getElementById("add-product-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await window.api.createProduct({
        name: document.getElementById("prod-name").value.trim(),
        category: document.getElementById("prod-cat").value.trim(),
        price: Number(document.getElementById("prod-price").value),
        description: document.getElementById("prod-desc").value.trim(),
        available: true,
      });
      closeModal();
      showToast("Product added");
      await refreshAllData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

function openEditProductModal(productId) {
  const product = state.products.find((p) => p.id === productId);
  if (!product) return;

  openModal(
    `Edit Product #${product.id}`,
    `<form id="edit-product-form">
      <div class="form-group">
        <label class="form-label">Name *</label>
        <input class="input" id="edit-prod-name" value="${escapeHtml(product.name)}" required />
      </div>
      <div class="form-group">
        <label class="form-label">Category *</label>
        <input class="input" id="edit-prod-cat" value="${escapeHtml(product.category)}" required />
      </div>
      <div class="form-group">
        <label class="form-label">Price ($) *</label>
        <input class="input" id="edit-prod-price" type="number" step="0.01" min="0.01" value="${product.price}" required />
      </div>
      <div class="form-group">
        <label class="form-label">Description</label>
        <textarea class="textarea" id="edit-prod-desc" rows="2">${escapeHtml(product.description || "")}</textarea>
      </div>
      <button type="submit" class="btn btn-primary" style="width:100%;">Update Product</button>
    </form>`
  );

  document.getElementById("edit-product-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await window.api.updateProduct(product.id, {
        name: document.getElementById("edit-prod-name").value.trim(),
        category: document.getElementById("edit-prod-cat").value.trim(),
        price: Number(document.getElementById("edit-prod-price").value),
        description: document.getElementById("edit-prod-desc").value.trim(),
      });
      closeModal();
      showToast("Product updated");
      await refreshAllData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

/* EMPLOYEE: ORDERS MANAGEMENT VIEW */
function renderOrders(root) {
  const activeOrders = state.orders.filter((o) => !["completed", "cancelled"].includes(o.status));
  const cancellableStatuses = ["pending", "accepted"];

  root.innerHTML = `
    <div class="card">
      <div class="section-header">
        <h2 class="section-title">Active Orders</h2>
        <button class="btn btn-primary btn-sm" id="orders-new-btn">+ New Order</button>
      </div>
      ${
        activeOrders.length === 0
          ? `<div class="empty-state">No active orders right now.</div>`
          : `<div class="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Order #</th>
                    <th>Customer</th>
                    <th>Table</th>
                    <th>Items</th>
                    <th>Total</th>
                    <th>Status</th>
                    <th>Created</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  ${activeOrders
                    .map(
                      (o) => `
                    <tr>
                      <td><strong>#${escapeHtml(o.id)}</strong></td>
                      <td>${escapeHtml(o.customer_name)}</td>
                      <td>${escapeHtml(o.table_number || "-")}</td>
                      <td>${o.items.reduce((sum, i) => sum + i.quantity, 0)} items</td>
                      <td><strong>${formatCurrency(o.total_amount)}</strong></td>
                      <td><span class="badge badge-${o.status}">${o.status}</span></td>
                      <td>${formatTime(o.created_at)}</td>
                      <td>
                        <button class="btn btn-secondary btn-sm view-order-btn" data-id="${escapeHtml(o.id)}">Inspect</button>
                        ${
                          cancellableStatuses.includes(o.status)
                            ? `<button class="btn btn-danger btn-sm cancel-emp-order-btn" data-id="${escapeHtml(o.id)}">Cancel</button>`
                            : ""
                        }
                      </td>
                    </tr>`
                    )
                    .join("")}
                </tbody>
              </table>
            </div>`
      }
    </div>
  `;

  document.getElementById("orders-new-btn")?.addEventListener("click", () => switchView("new-order"));
  root.querySelectorAll(".view-order-btn").forEach((btn) => {
    btn.addEventListener("click", () => showOrderModal(btn.dataset.id));
  });
  root.querySelectorAll(".cancel-emp-order-btn").forEach((btn) => {
    btn.addEventListener("click", () => cancelOrder(btn.dataset.id));
  });
}

/* ADMIN: COMPLETED ORDERS VIEW */
function renderCompletedOrders(root) {
  const completed = state.orders.filter((o) => o.status === "completed");
  root.innerHTML = `
    <div class="card">
      <div class="section-header">
        <h2 class="section-title">Completed Orders</h2>
        <span class="badge badge-completed">${completed.length} completed</span>
      </div>
      ${
        completed.length === 0
          ? `<div class="empty-state">No completed orders yet.</div>`
          : `<div class="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Order #</th>
                    <th>Customer</th>
                    <th>Table</th>
                    <th>Total</th>
                    <th>Created</th>
                    <th>Details</th>
                  </tr>
                </thead>
                <tbody>
                  ${completed
                    .map(
                      (o) => `
                    <tr>
                      <td><strong>#${escapeHtml(o.id)}</strong></td>
                      <td>${escapeHtml(o.customer_name)}</td>
                      <td>${escapeHtml(o.table_number || "-")}</td>
                      <td><strong>${formatCurrency(o.total_amount)}</strong></td>
                      <td>${formatTime(o.created_at)}</td>
                      <td><button class="btn btn-secondary btn-sm view-order-btn" data-id="${escapeHtml(o.id)}">View</button></td>
                    </tr>`
                    )
                    .join("")}
                </tbody>
              </table>
            </div>`
      }
    </div>
  `;

  root.querySelectorAll(".view-order-btn").forEach((btn) => {
    btn.addEventListener("click", () => showOrderModal(btn.dataset.id));
  });
}

/* SUPER_ADMIN: USER MANAGEMENT VIEW */
function renderUsers(root) {
  root.innerHTML = `
    <div class="card">
      <div class="section-header">
        <h2 class="section-title">User Management</h2>
        <button class="btn btn-primary btn-sm" id="add-user-btn">+ Create User</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Username</th>
              <th>Role</th>
              <th>Status</th>
              <th>Created</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            ${state.users
              .map(
                (u) => `
              <tr>
                <td>#${escapeHtml(u.id)}</td>
                <td><strong>${escapeHtml(u.username)}</strong></td>
                <td><span class="badge badge-accepted">${escapeHtml(u.role)}</span></td>
                <td>
                  <span class="badge ${u.active ? "badge-ready" : "badge-cancelled"}">
                    ${u.active ? "Active" : "Inactive"}
                  </span>
                </td>
                <td>${formatTime(u.created_at)}</td>
                <td>
                  <button class="btn btn-secondary btn-sm edit-user-btn" data-id="${escapeHtml(u.id)}">Edit</button>
                  ${
                    u.id !== state.currentUser?.id
                      ? `<button class="btn btn-secondary btn-sm toggle-user-btn" data-id="${escapeHtml(u.id)}">
                          ${u.active ? "Deactivate" : "Activate"}
                        </button>
                        <button class="btn btn-danger btn-sm delete-user-btn" data-id="${escapeHtml(u.id)}">Delete</button>`
                      : `<span style="color:var(--text-muted); font-size:0.8rem; margin-left:0.25rem;">Current user</span>`
                  }
                </td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;

  document.getElementById("add-user-btn")?.addEventListener("click", openCreateUserModal);
  root.querySelectorAll(".edit-user-btn").forEach((btn) => {
    btn.addEventListener("click", () => openEditUserModal(btn.dataset.id));
  });
  root.querySelectorAll(".toggle-user-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const u = state.users.find((item) => item.id === btn.dataset.id);
      if (!u) return;
      try {
        await window.api.updateUser(u.id, { active: !u.active });
        showToast(`User ${u.username} ${!u.active ? "activated" : "deactivated"}`);
        await refreshAllData();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });
  root.querySelectorAll(".delete-user-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await window.api.deleteUser(btn.dataset.id);
        showToast("User deleted");
        await refreshAllData();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });
}

function openCreateUserModal() {
  openModal(
    "Create User Account",
    `<form id="create-user-form">
      <div class="form-group">
        <label class="form-label">Username *</label>
        <input class="input" id="new-user-name" minlength="3" required placeholder="e.g. server2" />
      </div>
      <div class="form-group">
        <label class="form-label">Password *</label>
        <input class="input" id="new-user-pass" type="password" minlength="6" required placeholder="Min 6 characters" />
      </div>
      <div class="form-group">
        <label class="form-label">Role *</label>
        <select class="select" id="new-user-role">
          <option value="EMPLOYEE">EMPLOYEE (Server / Orders)</option>
          <option value="ADMIN">ADMIN (Kitchen / Menu)</option>
          <option value="SUPER_ADMIN">SUPER_ADMIN (Full + Users)</option>
        </select>
      </div>
      <button type="submit" class="btn btn-primary" style="width:100%;">Create User</button>
    </form>`
  );

  document.getElementById("create-user-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await window.api.createUser({
        username: document.getElementById("new-user-name").value.trim(),
        password: document.getElementById("new-user-pass").value,
        role: document.getElementById("new-user-role").value,
        active: true,
      });
      closeModal();
      showToast("User created");
      await refreshAllData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

function openEditUserModal(userId) {
  const user = state.users.find((u) => u.id === userId);
  if (!user) return;

  openModal(
    `Edit User: ${user.username}`,
    `<form id="edit-user-form">
      <div class="form-group">
        <label class="form-label">Role</label>
        <select class="select" id="edit-user-role">
          <option value="EMPLOYEE" ${user.role === "EMPLOYEE" ? "selected" : ""}>EMPLOYEE</option>
          <option value="ADMIN" ${user.role === "ADMIN" ? "selected" : ""}>ADMIN</option>
          <option value="SUPER_ADMIN" ${user.role === "SUPER_ADMIN" ? "selected" : ""}>SUPER_ADMIN</option>
        </select>
      </div>
      <div class="form-group">
        <label class="form-label">New Password (leave blank to keep current)</label>
        <input class="input" id="edit-user-pass" type="password" minlength="6" placeholder="Optional new password" />
      </div>
      <button type="submit" class="btn btn-primary" style="width:100%;">Save Changes</button>
    </form>`
  );

  document.getElementById("edit-user-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = { role: document.getElementById("edit-user-role").value };
    const newPass = document.getElementById("edit-user-pass").value;
    if (newPass) payload.password = newPass;
    try {
      await window.api.updateUser(user.id, payload);
      closeModal();
      showToast("User updated");
      await refreshAllData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

/* 5. ORDER HISTORY VIEW */
function renderHistory(root) {
  const query = state.historySearch.trim().toLowerCase();
  const filtered = state.orders.filter((o) => {
    if (state.historyStatusFilter !== "all" && o.status !== state.historyStatusFilter) return false;
    if (query) {
      const text = `${o.id} ${o.customer_name} ${o.table_number || ""}`.toLowerCase();
      if (!text.includes(query)) return false;
    }
    return true;
  });

  root.innerHTML = `
    <div class="card">
      <div class="section-header">
        <h2 class="section-title">Order History</h2>
        <div class="filters-row">
          <input class="input" id="history-search" placeholder="Search order #, customer, table..." value="${escapeHtml(state.historySearch)}" style="width: 240px;" />
          <select class="select" id="history-status-filter" style="width: 160px;">
            <option value="all" ${state.historyStatusFilter === "all" ? "selected" : ""}>All Statuses</option>
            <option value="completed" ${state.historyStatusFilter === "completed" ? "selected" : ""}>Completed</option>
            <option value="cancelled" ${state.historyStatusFilter === "cancelled" ? "selected" : ""}>Cancelled</option>
            <option value="pending" ${state.historyStatusFilter === "pending" ? "selected" : ""}>Pending</option>
            <option value="accepted" ${state.historyStatusFilter === "accepted" ? "selected" : ""}>Accepted</option>
            <option value="preparing" ${state.historyStatusFilter === "preparing" ? "selected" : ""}>Preparing</option>
            <option value="ready" ${state.historyStatusFilter === "ready" ? "selected" : ""}>Ready</option>
          </select>
        </div>
      </div>

      ${
        filtered.length === 0
          ? `<div class="empty-state">No matching orders found.</div>`
          : `<div class="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Order #</th>
                    <th>Customer</th>
                    <th>Table</th>
                    <th>Total</th>
                    <th>Status</th>
                    <th>Created</th>
                    <th>Details</th>
                  </tr>
                </thead>
                <tbody>
                  ${filtered
                    .map(
                      (o) => `
                    <tr>
                      <td><strong>#${escapeHtml(o.id)}</strong></td>
                      <td>${escapeHtml(o.customer_name)}</td>
                      <td>${escapeHtml(o.table_number || "-")}</td>
                      <td><strong>${formatCurrency(o.total_amount)}</strong></td>
                      <td><span class="badge badge-${o.status}">${o.status}</span></td>
                      <td>${formatTime(o.created_at)}</td>
                      <td><button class="btn btn-secondary btn-sm view-order-btn" data-id="${escapeHtml(o.id)}">View</button></td>
                    </tr>`
                    )
                    .join("")}
                </tbody>
              </table>
            </div>`
      }
    </div>
  `;

  document.getElementById("history-search")?.addEventListener("input", (e) => {
    state.historySearch = e.target.value;
    renderHistory(root);
  });
  document.getElementById("history-status-filter")?.addEventListener("change", (e) => {
    state.historyStatusFilter = e.target.value;
    renderHistory(root);
  });
  root.querySelectorAll(".view-order-btn").forEach((btn) => {
    btn.addEventListener("click", () => showOrderModal(btn.dataset.id));
  });
}

/* SUPER_ADMIN: USER MANAGEMENT VIEW */
function renderUsers(root) {
  root.innerHTML = `
    <div class="card">
      <div class="section-header">
        <h2 class="section-title">User Management</h2>
        <button class="btn btn-primary btn-sm" id="add-user-btn">+ Create User</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Username</th>
              <th>Role</th>
              <th>Status</th>
              <th>Created</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            ${state.users
              .map(
                (u) => `
              <tr>
                <td>#${escapeHtml(u.id)}</td>
                <td><strong>${escapeHtml(u.username)}</strong></td>
                <td><span class="badge badge-accepted">${escapeHtml(u.role)}</span></td>
                <td>
                  <span class="badge ${u.active ? "badge-ready" : "badge-cancelled"}">
                    ${u.active ? "Active" : "Inactive"}
                  </span>
                </td>
                <td>${formatTime(u.created_at)}</td>
                <td>
                  <button class="btn btn-secondary btn-sm edit-user-btn" data-id="${escapeHtml(u.id)}">Edit</button>
                  ${
                    u.id !== state.currentUser?.id
                      ? `<button class="btn btn-secondary btn-sm toggle-user-btn" data-id="${escapeHtml(u.id)}">
                          ${u.active ? "Deactivate" : "Activate"}
                        </button>
                        <button class="btn btn-danger btn-sm delete-user-btn" data-id="${escapeHtml(u.id)}">Delete</button>`
                      : `<span style="color:var(--text-muted); font-size:0.8rem; margin-left:0.25rem;">Current user</span>`
                  }
                </td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;

  document.getElementById("add-user-btn")?.addEventListener("click", openCreateUserModal);
  root.querySelectorAll(".edit-user-btn").forEach((btn) => {
    btn.addEventListener("click", () => openEditUserModal(btn.dataset.id));
  });
  root.querySelectorAll(".toggle-user-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const u = state.users.find((item) => item.id === btn.dataset.id);
      if (!u) return;
      try {
        await window.api.updateUser(u.id, { active: !u.active });
        showToast(`User ${u.username} ${!u.active ? "activated" : "deactivated"}`);
        await refreshAllData();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });
  root.querySelectorAll(".delete-user-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await window.api.deleteUser(btn.dataset.id);
        showToast("User deleted");
        await refreshAllData();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });
}

function openCreateUserModal() {
  openModal(
    "Create User Account",
    `<form id="create-user-form">
      <div class="form-group">
        <label class="form-label">Username *</label>
        <input class="input" id="new-user-name" minlength="3" required placeholder="e.g. server2" />
      </div>
      <div class="form-group">
        <label class="form-label">Password *</label>
        <input class="input" id="new-user-pass" type="password" minlength="6" required placeholder="Min 6 characters" />
      </div>
      <div class="form-group">
        <label class="form-label">Role *</label>
        <select class="select" id="new-user-role">
          <option value="EMPLOYEE">EMPLOYEE (Server / Orders)</option>
          <option value="ADMIN">ADMIN (Kitchen / Menu)</option>
          <option value="SUPER_ADMIN">SUPER_ADMIN (Full + Users)</option>
        </select>
      </div>
      <button type="submit" class="btn btn-primary" style="width:100%;">Create User</button>
    </form>`
  );

  document.getElementById("create-user-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await window.api.createUser({
        username: document.getElementById("new-user-name").value.trim(),
        password: document.getElementById("new-user-pass").value,
        role: document.getElementById("new-user-role").value,
        active: true,
      });
      closeModal();
      showToast("User created");
      await refreshAllData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

function openEditUserModal(userId) {
  const user = state.users.find((u) => u.id === userId);
  if (!user) return;

  openModal(
    `Edit User: ${user.username}`,
    `<form id="edit-user-form">
      <div class="form-group">
        <label class="form-label">Role</label>
        <select class="select" id="edit-user-role">
          <option value="EMPLOYEE" ${user.role === "EMPLOYEE" ? "selected" : ""}>EMPLOYEE</option>
          <option value="ADMIN" ${user.role === "ADMIN" ? "selected" : ""}>ADMIN</option>
          <option value="SUPER_ADMIN" ${user.role === "SUPER_ADMIN" ? "selected" : ""}>SUPER_ADMIN</option>
        </select>
      </div>
      <div class="form-group">
        <label class="form-label">New Password (leave blank to keep current)</label>
        <input class="input" id="edit-user-pass" type="password" minlength="6" placeholder="Optional new password" />
      </div>
      <button type="submit" class="btn btn-primary" style="width:100%;">Save Changes</button>
    </form>`
  );

  document.getElementById("edit-user-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = { role: document.getElementById("edit-user-role").value };
    const newPass = document.getElementById("edit-user-pass").value;
    if (newPass) payload.password = newPass;
    try {
      await window.api.updateUser(user.id, payload);
      closeModal();
      showToast("User updated");
      await refreshAllData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

function showOrderModal(orderId) {
  const order = state.orders.find((o) => o.id === orderId);
  if (!order) return;

  openModal(
    `Order #${order.id}`,
    `
      <div style="display:grid; gap:0.5rem; margin-bottom:1rem; font-size:0.9rem;">
        <div><strong>Customer:</strong> ${escapeHtml(order.customer_name)}</div>
        <div><strong>Table:</strong> ${escapeHtml(order.table_number || "-")}</div>
        <div><strong>Status:</strong> <span class="badge badge-${order.status}">${order.status}</span></div>
        <div><strong>Created:</strong> ${formatTime(order.created_at)}</div>
        ${order.notes ? `<div><strong>Notes:</strong> ${escapeHtml(order.notes)}</div>` : ""}
      </div>
      <ul class="ticket-items">
        ${order.items
          .map(
            (i) => `
          <li>
            <span>${i.quantity}x ${escapeHtml(i.name)} (${formatCurrency(i.unit_price)})</span>
            <strong>${formatCurrency(i.subtotal)}</strong>
          </li>`
          )
          .join("")}
      </ul>
      <div class="cart-total">
        <span>Total</span>
        <span>${formatCurrency(order.total_amount)}</span>
      </div>
    `
  );
}

/* AUTH & SESSION LIFECYCLE */
function showLoginScreen(errorMsg = "") {
  document.getElementById("login-screen").classList.remove("hidden");
  document.getElementById("app-shell").classList.add("hidden");
  const errEl = document.getElementById("login-error");
  if (errorMsg) {
    errEl.textContent = errorMsg;
    errEl.classList.remove("hidden");
  } else {
    errEl.textContent = "";
    errEl.classList.add("hidden");
  }
}

function applyRoleNavigation(user) {
  document.getElementById("current-username").textContent = user.username;
  document.getElementById("current-role").textContent = user.role;

  const quickNewBtn = document.getElementById("quick-new-order-btn");
  if (quickNewBtn) {
    quickNewBtn.classList.toggle("hidden", user.role !== "EMPLOYEE");
  }

  document.querySelectorAll(".nav-item").forEach((btn) => {
    const roles = (btn.dataset.roles || "").split(",").filter(Boolean);
    btn.classList.toggle("hidden", !roles.includes(user.role));
  });
}

async function initializeAuthenticatedSession(user) {
  state.currentUser = user;
  state.cart = [];
  applyRoleNavigation(user);

  document.getElementById("login-screen").classList.add("hidden");
  document.getElementById("app-shell").classList.remove("hidden");

  const defaultView = ROLE_DEFAULT_VIEW[user.role] || "history";
  switchView(defaultView);
  await refreshAllData();

  if (typeof window.connectOrdersWebSocket === "function") {
    window.connectOrdersWebSocket();
  }
}

window.handleUnauthorized = function (message) {
  window.api.clearToken();
  state.currentUser = null;
  if (typeof window.disconnectOrdersWebSocket === "function") {
    window.disconnectOrdersWebSocket();
  }
  showLoginScreen(message || "Session expired. Please sign in again.");
};

async function handleLogout() {
  try {
    if (window.api.getToken()) {
      await window.api.logout();
    }
  } catch {
    // Ignore errors during logout token cleanup
  } finally {
    window.api.clearToken();
    state.currentUser = null;
    if (typeof window.disconnectOrdersWebSocket === "function") {
      window.disconnectOrdersWebSocket();
    }
    document.getElementById("login-password").value = "";
    showLoginScreen();
  }
}

async function bootstrapAuth() {
  const token = window.api.getToken();
  if (!token) {
    showLoginScreen();
    return;
  }
  try {
    const user = await window.api.getMe();
    await initializeAuthenticatedSession(user);
  } catch {
    window.api.clearToken();
    showLoginScreen();
  }
}

/* INIT */
document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("topbar-date").textContent = new Date().toLocaleDateString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
  });

  document.getElementById("login-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const username = document.getElementById("login-username").value.trim();
    const password = document.getElementById("login-password").value;
    const errEl = document.getElementById("login-error");
    const submitBtn = document.getElementById("login-submit-btn");

    if (!username || !password) {
      errEl.textContent = "Please enter both username and password.";
      errEl.classList.remove("hidden");
      return;
    }

    errEl.classList.add("hidden");
    submitBtn.disabled = true;
    submitBtn.textContent = "Signing in...";

    try {
      const res = await window.api.login(username, password);
      window.api.setToken(res.access_token);
      const verifiedUser = await window.api.getMe();
      await initializeAuthenticatedSession(verifiedUser);
    } catch (err) {
      errEl.textContent = err.message || "Login failed.";
      errEl.classList.remove("hidden");
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "Sign In";
    }
  });

  document.getElementById("logout-btn")?.addEventListener("click", handleLogout);

  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  document.getElementById("quick-new-order-btn")?.addEventListener("click", () => switchView("new-order"));
  document.getElementById("mobile-menu-btn")?.addEventListener("click", () => {
    document.getElementById("sidebar").classList.toggle("open");
  });
  document.getElementById("modal-close")?.addEventListener("click", closeModal);
  document.getElementById("modal-backdrop")?.addEventListener("click", (e) => {
    if (e.target.id === "modal-backdrop") closeModal();
  });

  bootstrapAuth();
});

window.handleRealtimeEvent = async function (payload) {
  if (!state.currentUser) return;
  const { event, data } = payload || {};
  if (!event) return;

  if (event === "order_created") {
    showToast(`New order #${data.order_id} (${data.customer_name})`);
  } else if (event === "order_accepted") {
    showToast(`Order #${data.order_id} accepted`);
  } else if (event === "order_preparing") {
    showToast(`Order #${data.order_id} is being prepared`);
  } else if (event === "order_ready") {
    showToast(`Order #${data.order_id} is ready for pickup`);
  } else if (event === "order_completed") {
    showToast(`Order #${data.order_id} completed`);
  } else if (event === "order_cancelled") {
    showToast(`Order #${data.order_id} cancelled`, "error");
  }

  await refreshAllData();
};
