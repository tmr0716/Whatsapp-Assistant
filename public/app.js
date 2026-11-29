const state = {
  stats: { orders_count: 0, bookings_count: 0, faqs_count: 0 },
  orders: [],
  bookings: [],
  faqs: [],
  products: [],
  chats: [],
};

document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => {
    const tab = btn.dataset.tab;
    document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b === btn));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tab}`));
  });
});

async function loadDashboard() {
  try {
    const res = await fetch("/api/dashboard");
    if (!res.ok) return;
    const data = await res.json();
    Object.assign(state, data);
    render();
  } catch (err) {
    console.error(err);
  }
}

function render() {
  document.getElementById("stat-orders").textContent = state.stats.orders_count;
  document.getElementById("stat-bookings").textContent = state.stats.bookings_count;
  document.getElementById("stat-faqs").textContent = state.stats.faqs_count;

  const feed = document.getElementById("chat-feed");
  feed.innerHTML = state.chats.map((c) => `
    <div class="bubble ${c.sender_role}">
      <div class="bubble-meta">${c.sender_role === "customer" ? esc(c.customer_phone) : "Assistant"}</div>
      <div>${esc(c.message_text)}</div>
    </div>
  `).join("") || `<div class="item-meta">Start a conversation below to test FAQ, order, or booking replies.</div>`;
  feed.scrollTop = feed.scrollHeight;

  document.getElementById("orders-list").innerHTML = state.orders.map((o) => `
    <div class="item-card">
      <div>
        <div class="item-title">${esc(o.item_name)} × ${o.quantity}</div>
        <div class="item-meta">${esc(o.customer_phone)} • ₹${o.total_inr}</div>
      </div>
      <span class="badge">${esc(o.status)}</span>
    </div>
  `).join("") || `<div class="item-meta">No orders yet.</div>`;

  document.getElementById("bookings-list").innerHTML = state.bookings.map((b) => `
    <div class="item-card">
      <div>
        <div class="item-title">${esc(b.service_name)}</div>
        <div class="item-meta">${esc(b.customer_phone)} • ${esc(b.slot_time)}</div>
      </div>
      <span class="badge">${esc(b.status)}</span>
    </div>
  `).join("") || `<div class="item-meta">No bookings yet.</div>`;

  document.getElementById("faqs-list").innerHTML = state.faqs.map((f) => `
    <div class="item-card">
      <div>
        <div class="item-title">${esc(f.question)}</div>
        <div class="item-meta">${esc(f.answer)}</div>
      </div>
    </div>
  `).join("");

  document.getElementById("products-list").innerHTML = state.products.map((p) => `
    <div class="item-card">
      <div>
        <div class="item-title">${esc(p.name)}</div>
        <div class="item-meta">Stock: ${p.stock_count} units</div>
      </div>
      <span class="badge">₹${p.price_inr}</span>
    </div>
  `).join("");
}

document.getElementById("chat-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = document.getElementById("chat-input");
  const phone = document.getElementById("sim-phone").value.trim() || "+91 98765 43210";
  const msg = input.value.trim();
  if (!msg) return;
  input.value = "";

  await fetch("/api/chat/simulate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ customer_phone: phone, message: msg }),
  });
  await loadDashboard();
});

document.getElementById("order-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  await fetch("/api/orders", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      customer_phone: document.getElementById("o-phone").value.trim(),
      item_name: document.getElementById("o-item").value.trim(),
      quantity: Number(document.getElementById("o-qty").value || 1),
    }),
  });
  e.target.reset();
  await loadDashboard();
});

document.getElementById("booking-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  await fetch("/api/bookings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      customer_phone: document.getElementById("b-phone").value.trim(),
      service_name: document.getElementById("b-service").value.trim(),
      slot_time: document.getElementById("b-slot").value.trim(),
    }),
  });
  e.target.reset();
  await loadDashboard();
});

document.getElementById("faq-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  await fetch("/api/faqs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      question: document.getElementById("f-question").value.trim(),
      answer: document.getElementById("f-answer").value.trim(),
    }),
  });
  e.target.reset();
  await loadDashboard();
});

function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

loadDashboard();
