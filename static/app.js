const $ = (selector, root = document) => root.querySelector(selector);
const LOAN_DAYS = window.LOAN_DAYS || 14;

const state = { books: [], members: [], records: [], loanFilter: "all", borrowingBookId: null };

const GENRE_COLORS = {
  "Technology": "#2f5d8a", "Fiction": "#8a3b5c", "Self-Help": "#b9741c",
  "Biography": "#2f7a58", "History": "#7a5a3c", "Science": "#4b3f8f", "Finance": "#2a7a7a",
};

// ---------------------------------------------------------- helpers
const esc = (text) => String(text).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtDate = (iso) => new Date(iso + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
const colorFor = (genre) => GENRE_COLORS[genre] || "#44506e";
const initials = (name) => name.split(" ").map((w) => w[0]).slice(0, 2).join("").toUpperCase();

async function api(url, options) {
  const response = await fetch(url, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.message || `Request failed (${response.status}). Check the VS Code terminal.`);
  }
  return data;
}
const post = (url, body) => api(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

let toastTimer;
function toast(message, isError = false) {
  const el = $("#toast");
  el.textContent = message;
  el.classList.toggle("error", isError);
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 3800);
}

// ---------------------------------------------------------- navigation
document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("is-active", t === tab));
    document.querySelectorAll(".view").forEach((v) => v.classList.toggle("is-active", v.id === "view-" + tab.dataset.view));
    if (tab.dataset.view === "loans") loadRecords();
    if (tab.dataset.view === "members") loadMembers();
  });
});

// ---------------------------------------------------------- stats
async function loadStats() {
  const s = await api("/api/stats");
  $("#stats").innerHTML = `
    <div class="stat"><strong>${s.titles}</strong><span>titles</span></div>
    <div class="stat"><strong>${s.available_copies}</strong><span>copies on the shelf</span></div>
    <div class="stat"><strong>${s.active_loans}</strong><span>on loan</span></div>
    <div class="stat ${s.overdue > 0 ? "warn" : ""}"><strong>${s.overdue}</strong><span>overdue</span></div>
    <div class="stat"><strong>${s.members}</strong><span>members</span></div>`;
  const badge = $("#overdueBadge");
  badge.hidden = s.overdue === 0;
  badge.textContent = s.overdue;
}

// ---------------------------------------------------------- catalog
async function loadGenres() {
  const genres = await api("/api/genres");
  $("#genreSelect").innerHTML = '<option value="All">All genres</option>' + genres.map((g) => `<option>${esc(g)}</option>`).join("");
}

async function loadBooks() {
  const params = new URLSearchParams({
    q: $("#searchInput").value.trim(),
    genre: $("#genreSelect").value,
    available: $("#availableOnly").checked ? "1" : "0",
  });
  state.books = await api("/api/books?" + params);
  renderBooks();
}

function renderBooks() {
  const grid = $("#bookGrid");
  if (state.books.length === 0) {
    grid.innerHTML = '<div class="empty"><strong>No books match</strong>Try a shorter title, another author or turn off "Available now".</div>';
    return;
  }
  grid.innerHTML = state.books.map((b) => {
    const out = b.available_copies === 0;
    return `
    <article class="book">
      <div class="cover ${out ? "out" : ""}" style="background:${colorFor(b.genre)}">
        <h3>${esc(b.title)}</h3>
        <span class="author">${esc(b.author)}</span>
      </div>
      <div class="meta">
        <span class="genre">${esc(b.genre)}</span>
        <span class="avail ${out ? "none" : ""}">${out ? "All lent out" : `${b.available_copies} of ${b.total_copies} in`}</span>
      </div>
      <button class="btn primary small" data-borrow="${b.book_id}" ${out ? "disabled" : ""}>${out ? "Unavailable" : "Borrow"}</button>
    </article>`;
  }).join("");
}

let searchTimer;
$("#searchInput").addEventListener("input", () => { clearTimeout(searchTimer); searchTimer = setTimeout(loadBooks, 250); });
$("#genreSelect").addEventListener("change", loadBooks);
$("#availableOnly").addEventListener("change", loadBooks);

// ---------------------------------------------------------- borrow dialog
const dialog = $("#borrowDialog");

$("#bookGrid").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-borrow]");
  if (!button) return;
  const book = state.books.find((b) => b.book_id === Number(button.dataset.borrow));
  if (!book) {
    toast("That book is no longer in the current list. Refresh the page.", true);
    return;
  }
  state.borrowingBookId = book.book_id;
  try {
    if (state.members.length === 0) state.members = await api("/api/members");
  } catch (error) {
    toast(error.message, true);
    return;
  }

  $("#dialogBook").textContent = `${book.title} by ${book.author}`;
  $("#memberSelect").innerHTML = '<option value="">Choose a member</option>' +
    state.members.map((m) => `<option value="${m.member_id}">${esc(m.name)} – ${esc(m.department)}</option>`).join("");

  const due = new Date();
  due.setDate(due.getDate() + LOAN_DAYS);
  $("#dialogDue").textContent = `Due back on ${due.toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" })}.`;
  dialog.showModal();
});

$("#cancelBorrow").addEventListener("click", () => dialog.close());

$("#borrowForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const submitButton = $('#borrowForm button[type="submit"]');
  const memberId = $("#memberSelect").value;
  if (!state.borrowingBookId || !memberId) {
    toast("Please choose a member before lending the book.", true);
    return;
  }
  submitButton.disabled = true;
  try {
    const result = await post("/api/borrow", {
      book_id: state.borrowingBookId,
      member_id: Number(memberId)
    });
    dialog.close();
    toast(result.message);
    state.members = [];
    // A refresh problem must not make a successfully saved loan look like a failed borrow.
    try {
      await Promise.all([loadBooks(), loadStats()]);
    } catch (refreshError) {
      toast("Borrow was saved. The page could not refresh: " + refreshError.message, true);
    }
  } catch (error) {
    toast(error.message, true);
  } finally {
    submitButton.disabled = false;
  }
});

// ---------------------------------------------------------- loans
const LOAN_FILTERS = [
  { key: "all", label: "All" }, { key: "active", label: "On loan" },
  { key: "overdue", label: "Overdue", danger: true }, { key: "returned", label: "Returned" },
];

function renderChips() {
  $("#loanChips").innerHTML = LOAN_FILTERS.map((f) =>
    `<button class="chip ${f.danger ? "danger" : ""} ${state.loanFilter === f.key ? "is-active" : ""}" data-filter="${f.key}">${f.label}</button>`).join("");
}

async function loadRecords() {
  renderChips();
  state.records = await api("/api/records?status=" + state.loanFilter);
  const rows = $("#loanRows");
  if (state.records.length === 0) {
    rows.innerHTML = '<tr><td colspan="6" class="empty"><strong>Nothing here</strong>No loans match this filter.</td></tr>';
    return;
  }
  rows.innerHTML = state.records.map((r) => `
    <tr class="${r.status === "Overdue" ? "is-overdue" : ""}">
      <td><div class="title">${esc(r.title)}</div><div class="sub">${esc(r.author)}</div></td>
      <td>${esc(r.member_name)}</td>
      <td>${fmtDate(r.borrow_date)}</td>
      <td>${fmtDate(r.due_date)}${r.days_overdue > 0 ? `<span class="late">${r.days_overdue} day${r.days_overdue > 1 ? "s" : ""} late · fine Rs. ${r.fine_amount}</span>` : ""}</td>
      <td><span class="pill ${r.status}">${r.status}</span>${r.status === "Returned" && r.fine_amount > 0 ? `<span class="late">Fine paid Rs. ${r.fine_amount}</span>` : ""}</td>
      <td>${r.status !== "Returned" ? `<button class="btn ghost small" data-return="${r.record_id}">Return</button>` : ""}</td>
    </tr>`).join("");
}

$("#loanChips").addEventListener("click", (event) => {
  const chip = event.target.closest("[data-filter]");
  if (!chip) return;
  state.loanFilter = chip.dataset.filter;
  loadRecords();
});

$("#loanRows").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-return]");
  if (!button) return;
  button.disabled = true;
  try {
    const result = await post("/api/return", { record_id: Number(button.dataset.return) });
    toast(result.message);
    state.members = [];
    try {
      await Promise.all([loadRecords(), loadStats(), loadBooks()]);
    } catch (refreshError) {
      toast("Return was saved. The page could not refresh: " + refreshError.message, true);
    }
  } catch (error) {
    toast(error.message, true);
    button.disabled = false;
  }
});

// ---------------------------------------------------------- members
async function loadMembers() {
  state.members = await api("/api/members");
  $("#memberGrid").innerHTML = state.members.map((m) => `
    <article class="member">
      <div class="avatar" style="background:${colorFor(["Technology", "Fiction", "Biography", "Science", "History", "Finance"][m.member_id % 6])}">${esc(initials(m.name))}</div>
      <div>
        <h3>${esc(m.name)}</h3>
        <p>${esc(m.department)}</p>
        <p>${esc(m.email)}</p>
        <div class="loans">${m.active_loans} book${m.active_loans === 1 ? "" : "s"} on loan${m.overdue_loans > 0 ? ` · <span class="bad">${m.overdue_loans} overdue</span>` : ""}</div>
      </div>
    </article>`).join("");
}

// ---------------------------------------------------------- start
(async function init() {
  try {
    await Promise.all([loadGenres(), loadStats()]);
    await loadBooks();
  } catch (error) {
    toast(error.message, true);
  }
})();
