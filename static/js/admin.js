
import {
  apiDelete,
  apiGet,
  apiPost,
  apiPut,
  getCurrentUser,
  logout,
} from "/static/js/api.js";

const LOGIN_URL = "/app";
const EMAIL_REGEX = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const PHONE_REGEX = /^[+\d\s()-]{7,15}$/;

const adminNameEl = document.getElementById("admin-name");
const adminEmailEl = document.getElementById("admin-email");
const refreshBtn = document.getElementById("refresh-btn");
const logoutBtn = document.getElementById("logout-btn");
const statusEl = document.getElementById("dashboard-status");
const errorEl = document.getElementById("dashboard-error");

const statEls = {
  total_students: document.getElementById("stat-total-students"),
  total_clubs: document.getElementById("stat-total-clubs"),
  total_events: document.getElementById("stat-total-events"),
  upcoming_events: document.getElementById("stat-upcoming-events"),
  total_registrations: document.getElementById("stat-total-registrations"),
  confirmed_registrations: document.getElementById("stat-confirmed-registrations"),
};

const addStudentBtn = document.getElementById("add-student-btn");
const studentsCountEl = document.getElementById("students-count");
const studentsFeedbackEl = document.getElementById("students-feedback");
const studentsErrorEl = document.getElementById("students-error");
const studentsBodyEl = document.getElementById("students-table-body");

const modalEl = document.getElementById("student-modal");
const modalTitleEl = document.getElementById("student-modal-title");
const closeModalBtn = document.getElementById("close-student-modal-btn");
const cancelStudentBtn = document.getElementById("cancel-student-btn");
const saveStudentBtn = document.getElementById("save-student-btn");
const modalErrorEl = document.getElementById("student-modal-error");
const studentFormEl = document.getElementById("student-form");

const passwordGroupEl = document.getElementById("student-password-group");
const nameInput = document.getElementById("student-name");
const emailInput = document.getElementById("student-email");
const passwordInput = document.getElementById("student-password");
const rollNumberInput = document.getElementById("student-roll-number");
const departmentInput = document.getElementById("student-department");
const yearInput = document.getElementById("student-year");
const phoneInput = document.getElementById("student-phone");

const fieldErrorEls = {
  name: document.getElementById("student-name-error"),
  email: document.getElementById("student-email-error"),
  password: document.getElementById("student-password-error"),
  roll_number: document.getElementById("student-roll-number-error"),
  department: document.getElementById("student-department-error"),
  year: document.getElementById("student-year-error"),
  phone: document.getElementById("student-phone-error"),
};

const eventsBodyEl = document.getElementById("events-report-body");
const eventsCountEl = document.getElementById("events-report-count");
const clubsBodyEl = document.getElementById("clubs-report-body");
const clubsCountEl = document.getElementById("clubs-report-count");

let isLoadingData = false;
let isSavingStudent = false;
let deletingStudentId = null;
let editingStudentId = null;
let studentsCache = [];

function showError(message) {
  if (!errorEl) return;
  errorEl.textContent = message;
  errorEl.hidden = false;
}

function clearError() {
  if (!errorEl) return;
  errorEl.textContent = "";
  errorEl.hidden = true;
}

function showStudentsFeedback(message) {
  if (!studentsFeedbackEl) return;
  clearStudentsError();
  studentsFeedbackEl.textContent = message;
  studentsFeedbackEl.hidden = false;
}

function clearStudentsFeedback() {
  if (!studentsFeedbackEl) return;
  studentsFeedbackEl.textContent = "";
  studentsFeedbackEl.hidden = true;
}

function showStudentsError(message) {
  if (!studentsErrorEl) return;
  clearStudentsFeedback();
  studentsErrorEl.textContent = message;
  studentsErrorEl.hidden = false;
}

function clearStudentsError() {
  if (!studentsErrorEl) return;
  studentsErrorEl.textContent = "";
  studentsErrorEl.hidden = true;
}

function showModalError(message) {
  if (!modalErrorEl) return;
  modalErrorEl.textContent = message;
  modalErrorEl.hidden = false;
}

function clearModalError() {
  if (!modalErrorEl) return;
  modalErrorEl.textContent = "";
  modalErrorEl.hidden = true;
}

function setFieldError(fieldName, inputEl, message) {
  const errEl = fieldErrorEls[fieldName];

  if (errEl) {
    errEl.textContent = message || "";
  }

  if (inputEl) {
    if (message) {
      inputEl.classList.add("is-invalid");
      inputEl.setAttribute("aria-invalid", "true");
    } else {
      inputEl.classList.remove("is-invalid");
      inputEl.removeAttribute("aria-invalid");
    }
  }
}

function clearAllFieldErrors() {
  setFieldError("name", nameInput, "");
  setFieldError("email", emailInput, "");
  setFieldError("password", passwordInput, "");
  setFieldError("roll_number", rollNumberInput, "");
  setFieldError("department", departmentInput, "");
  setFieldError("year", yearInput, "");
  setFieldError("phone", phoneInput, "");
}

function setStatus(text, variant = "neutral") {
  if (!statusEl) return;
  statusEl.textContent = text;
  statusEl.className = `status-pill status-${variant}`;
}

function setPlaceholderRow(tbody, colspan, text) {
  if (!tbody) return;

  tbody.textContent = "";

  const tr = document.createElement("tr");
  const td = document.createElement("td");

  td.colSpan = colspan;
  td.className = "table-placeholder";
  td.textContent = text;

  tr.appendChild(td);
  tbody.appendChild(tr);
}

function setLoadingState(isLoading) {
  if (refreshBtn) refreshBtn.disabled = isLoading;
  if (logoutBtn) logoutBtn.disabled = isLoading;
  if (addStudentBtn) addStudentBtn.disabled = isLoading;

  if (isLoading) {
    setStatus("Loading data...", "loading");

    Object.values(statEls).forEach((el) => {
      if (el) el.textContent = "—";
    });

    setPlaceholderRow(studentsBodyEl, 7, "Loading students...");
    setPlaceholderRow(eventsBodyEl, 11, "Loading events report...");
    setPlaceholderRow(clubsBodyEl, 6, "Loading clubs report...");
  }
}

function formatNumber(value) {
  const num = Number(value);
  return Number.isFinite(num) ? num.toLocaleString() : "0";
}

function formatDateTime(isoString) {
  if (!isoString || typeof isoString !== "string") return "—";

  const parsed = new Date(isoString);

  if (Number.isNaN(parsed.getTime())) return isoString;

  return parsed.toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function formatDateOnly(isoString) {
  if (!isoString || typeof isoString !== "string") return "—";

  const parsed = new Date(isoString);

  if (Number.isNaN(parsed.getTime())) return isoString;

  return parsed.toLocaleDateString(undefined, {
    dateStyle: "medium",
  });
}

function createCell(text, className = "") {
  const td = document.createElement("td");

  if (className) {
    td.className = className;
  }

  td.textContent = text;
  return td;
}

function renderDashboardStats(dashboard) {
  const stats = dashboard && typeof dashboard === "object" ? dashboard : {};

  Object.entries(statEls).forEach(([key, el]) => {
    if (el) {
      el.textContent = formatNumber(stats[key] ?? 0);
    }
  });
}

function renderStudentsTable(students, count) {
  const list = Array.isArray(students) ? students : [];
  studentsCache = list;

  const totalCount = typeof count === "number" ? count : list.length;

  if (studentsCountEl) {
    studentsCountEl.textContent =
      `${totalCount} ${totalCount === 1 ? "student" : "students"}`;
  }

  if (!studentsBodyEl) return;

  studentsBodyEl.textContent = "";

  if (list.length === 0) {
    setPlaceholderRow(studentsBodyEl, 7, "No students found.");
    return;
  }

  const fragment = document.createDocumentFragment();

  for (const st of list) {
    const tr = document.createElement("tr");

    tr.appendChild(createCell(st.roll_number ?? "—", "cell-strong"));
    tr.appendChild(createCell(st.name ?? "—", "cell-strong"));
    tr.appendChild(createCell(st.email ?? "—"));
    tr.appendChild(createCell(st.department ?? "—"));
    tr.appendChild(
      createCell(st.year != null ? String(st.year) : "—", "num-col")
    );
    tr.appendChild(createCell(st.phone || "—"));

    const actionsTd = document.createElement("td");
    actionsTd.className = "actions-col";

    const actionsWrap = document.createElement("div");
    actionsWrap.className = "row-actions";

    const editBtn = document.createElement("button");
    editBtn.type = "button";
    editBtn.className = "btn btn-secondary btn-xs";
    editBtn.textContent = "Edit";
    editBtn.disabled =
      isSavingStudent || deletingStudentId === st.user_id;
    editBtn.addEventListener("click", () => openEditStudentModal(st));

    const deleteBtn = document.createElement("button");
    deleteBtn.type = "button";
    deleteBtn.className = "btn btn-danger-outline btn-xs";
    deleteBtn.textContent =
      deletingStudentId === st.user_id ? "Deleting..." : "Delete";
    deleteBtn.disabled =
      isSavingStudent || deletingStudentId !== null;
    deleteBtn.addEventListener("click", () => handleDeleteStudent(st));

    actionsWrap.appendChild(editBtn);
    actionsWrap.appendChild(deleteBtn);
    actionsTd.appendChild(actionsWrap);
    tr.appendChild(actionsTd);

    fragment.appendChild(tr);
  }

  studentsBodyEl.appendChild(fragment);
}

function renderEventsReport(events, count) {
  const list = Array.isArray(events) ? events : [];
  const totalCount = typeof count === "number" ? count : list.length;

  if (eventsCountEl) {
    eventsCountEl.textContent =
      `${totalCount} ${totalCount === 1 ? "event" : "events"}`;
  }

  if (!eventsBodyEl) return;

  eventsBodyEl.textContent = "";

  if (list.length === 0) {
    setPlaceholderRow(eventsBodyEl, 11, "No event report records found.");
    return;
  }

  const fragment = document.createDocumentFragment();

  for (const ev of list) {
    const tr = document.createElement("tr");

    tr.appendChild(createCell(ev.title ?? "—", "cell-strong"));
    tr.appendChild(createCell(formatDateTime(ev.event_date)));
    tr.appendChild(createCell(ev.venue ?? "—"));
    tr.appendChild(createCell(ev.club_name || "Independent"));
    tr.appendChild(createCell(ev.organizer_name ?? "—"));
    tr.appendChild(createCell(formatNumber(ev.max_participants ?? 0), "num-col"));
    tr.appendChild(createCell(formatNumber(ev.confirmed_registrations ?? 0), "num-col"));
    tr.appendChild(createCell(formatNumber(ev.pending_registrations ?? 0), "num-col"));
    tr.appendChild(createCell(formatNumber(ev.cancelled_registrations ?? 0), "num-col"));
    tr.appendChild(createCell(formatNumber(ev.total_registrations ?? 0), "num-col"));
    tr.appendChild(createCell(formatNumber(ev.available_seats ?? 0), "num-col cell-highlight"));

    fragment.appendChild(tr);
  }

  eventsBodyEl.appendChild(fragment);
}

function renderClubsReport(clubs, count) {
  const list = Array.isArray(clubs) ? clubs : [];
  const totalCount = typeof count === "number" ? count : list.length;

  if (clubsCountEl) {
    clubsCountEl.textContent =
      `${totalCount} ${totalCount === 1 ? "club" : "clubs"}`;
  }

  if (!clubsBodyEl) return;

  clubsBodyEl.textContent = "";

  if (list.length === 0) {
    setPlaceholderRow(clubsBodyEl, 6, "No club report records found.");
    return;
  }

  const fragment = document.createDocumentFragment();

  for (const club of list) {
    const tr = document.createElement("tr");

    tr.appendChild(createCell(club.club_name ?? "—", "cell-strong"));
    tr.appendChild(createCell(club.faculty_incharge || "—"));
    tr.appendChild(createCell(club.description || "—", "cell-desc"));
    tr.appendChild(createCell(formatNumber(club.member_count ?? 0), "num-col"));
    tr.appendChild(createCell(formatNumber(club.event_count ?? 0), "num-col"));
    tr.appendChild(createCell(formatDateOnly(club.created_at)));

    fragment.appendChild(tr);
  }

  clubsBodyEl.appendChild(fragment);
}

function redirectToLogin() {
  window.location.replace(LOGIN_URL);
}

function openCreateStudentModal() {
  editingStudentId = null;

  clearAllFieldErrors();
  clearModalError();

  if (studentFormEl) studentFormEl.reset();

  if (modalTitleEl) modalTitleEl.textContent = "Add Student";
  if (saveStudentBtn) saveStudentBtn.textContent = "Create Student";
  if (passwordGroupEl) passwordGroupEl.hidden = false;

  if (passwordInput) {
    passwordInput.required = true;
    passwordInput.value = "";
  }

  if (modalEl) modalEl.hidden = false;
  if (nameInput) nameInput.focus();
}

function openEditStudentModal(student) {
  editingStudentId = student.user_id;

  clearAllFieldErrors();
  clearModalError();

  if (studentFormEl) studentFormEl.reset();

  if (modalTitleEl) modalTitleEl.textContent = "Edit Student";
  if (saveStudentBtn) saveStudentBtn.textContent = "Save Changes";

  // Password cannot be changed through the Edit Student form.
  if (passwordGroupEl) passwordGroupEl.hidden = true;

  if (passwordInput) {
    passwordInput.required = false;
    passwordInput.value = "";
  }

  if (nameInput) nameInput.value = student.name || "";
  if (emailInput) emailInput.value = student.email || "";
  if (rollNumberInput) rollNumberInput.value = student.roll_number || "";
  if (departmentInput) departmentInput.value = student.department || "";
  if (yearInput) {
    yearInput.value =
      student.year != null ? String(student.year) : "";
  }
  if (phoneInput) phoneInput.value = student.phone || "";

  if (modalEl) modalEl.hidden = false;
  if (nameInput) nameInput.focus();
}

function closeStudentModal() {
  if (isSavingStudent) return;

  editingStudentId = null;

  clearAllFieldErrors();
  clearModalError();

  if (studentFormEl) studentFormEl.reset();
  if (passwordInput) passwordInput.value = "";
  if (passwordInput) passwordInput.required = false;

  if (modalEl) modalEl.hidden = true;
}

function setModalSaving(saving) {
  isSavingStudent = saving;

  if (saveStudentBtn) {
    saveStudentBtn.disabled = saving;
    saveStudentBtn.textContent = saving
      ? editingStudentId !== null
        ? "Saving..."
        : "Creating..."
      : editingStudentId !== null
        ? "Save Changes"
        : "Create Student";
  }

  if (cancelStudentBtn) cancelStudentBtn.disabled = saving;
  if (closeModalBtn) closeModalBtn.disabled = saving;

  if (nameInput) nameInput.disabled = saving;
  if (emailInput) emailInput.disabled = saving;
  if (passwordInput) passwordInput.disabled = saving;
  if (rollNumberInput) rollNumberInput.disabled = saving;
  if (departmentInput) departmentInput.disabled = saving;
  if (yearInput) yearInput.disabled = saving;
  if (phoneInput) phoneInput.disabled = saving;
}

function validateStudentForm(isCreate) {
  clearAllFieldErrors();
  clearModalError();

  let valid = true;

  const name = nameInput ? nameInput.value.trim() : "";
  const email = emailInput ? emailInput.value.trim() : "";
  const password = passwordInput ? passwordInput.value : "";
  const rollNumber = rollNumberInput ? rollNumberInput.value.trim() : "";
  const department = departmentInput ? departmentInput.value.trim() : "";
  const rawYear = yearInput ? yearInput.value.trim() : "";
  const phone = phoneInput ? phoneInput.value.trim() : "";

  if (!name) {
    setFieldError("name", nameInput, "Full name is required.");
    valid = false;
  } else if (name.length > 100) {
    setFieldError("name", nameInput, "Full name must be 100 characters or fewer.");
    valid = false;
  }

  if (!email) {
    setFieldError("email", emailInput, "Email is required.");
    valid = false;
  } else if (email.length > 100 || !EMAIL_REGEX.test(email)) {
    setFieldError("email", emailInput, "Enter a valid email address.");
    valid = false;
  }

  if (isCreate) {
    if (!password || !password.trim()) {
      setFieldError("password", passwordInput, "Password is required.");
      valid = false;
    } else if (password.length < 8 || password.length > 128) {
      setFieldError("password", passwordInput, "Password must be 8 to 128 characters.");
      valid = false;
    }
  }

  if (!rollNumber) {
    setFieldError("roll_number", rollNumberInput, "Roll number is required.");
    valid = false;
  } else if (rollNumber.length > 20) {
    setFieldError("roll_number", rollNumberInput, "Roll number must be 20 characters or fewer.");
    valid = false;
  }

  if (!department) {
    setFieldError("department", departmentInput, "Department is required.");
    valid = false;
  } else if (department.length > 50) {
    setFieldError("department", departmentInput, "Department must be 50 characters or fewer.");
    valid = false;
  }

  const yearNum = Number(rawYear);

  if (
    !rawYear ||
    !Number.isInteger(yearNum) ||
    yearNum < 1 ||
    yearNum > 4
  ) {
    setFieldError("year", yearInput, "Select a valid year from 1 to 4.");
    valid = false;
  }

  if (phone && (phone.length > 15 || !PHONE_REGEX.test(phone))) {
    setFieldError(
      "phone",
      phoneInput,
      "Phone must be 7–15 characters (digits, +, -, (), spaces)."
    );
    valid = false;
  }

  if (!valid) return null;

  const payload = {
    name,
    email,
    roll_number: rollNumber,
    department,
    year: yearNum,
    phone: phone || null,
  };

  if (isCreate) {
    payload.password = password;
  }

  return payload;
}

async function refreshStudentsAndStats() {
  const [studentsRes, dashboardRes] = await Promise.all([
    apiGet("/api/students"),
    apiGet("/api/admin/dashboard"),
  ]);

  renderStudentsTable(
    studentsRes ? studentsRes.students : [],
    studentsRes ? studentsRes.count : 0
  );

  renderDashboardStats(
    dashboardRes ? dashboardRes.dashboard : null
  );
}

async function handleStudentFormSubmit(event) {
  event.preventDefault();

  if (isSavingStudent) return;

  const isCreate = editingStudentId === null;
  const payload = validateStudentForm(isCreate);

  if (!payload) return;

  setModalSaving(true);

  try {
    if (isCreate) {
      await apiPost("/api/students", payload);
    } else {
      await apiPut(`/api/students/${editingStudentId}`, payload);
    }

    const wasCreate = isCreate;

    // Re-enable form controls before closing the modal.
    setModalSaving(false);
    closeStudentModal();

    await refreshStudentsAndStats();

    showStudentsFeedback(
      wasCreate
        ? "Student created successfully."
        : "Student updated successfully."
    );
  } catch (err) {
    setModalSaving(false);

    if (err && (err.status === 401 || err.status === 403)) {
      redirectToLogin();
      return;
    }

    showModalError(
      (err && err.message) || "Failed to save student details."
    );
  }
}

async function handleDeleteStudent(student) {
  if (!student || deletingStudentId !== null) return;

  const label = student.name
    ? `${student.name} (${student.roll_number || student.user_id})`
    : `student #${student.user_id}`;

  const confirmed = window.confirm(
    `Are you sure you want to delete ${label}? This action cannot be undone.`
  );

  if (!confirmed) return;

  clearStudentsError();
  clearStudentsFeedback();

  deletingStudentId = student.user_id;
  renderStudentsTable(studentsCache, studentsCache.length);

  try {
    await apiDelete(`/api/students/${student.user_id}`);

    deletingStudentId = null;

    await refreshStudentsAndStats();

    showStudentsFeedback("Student deleted successfully.");
  } catch (err) {
    deletingStudentId = null;

    renderStudentsTable(studentsCache, studentsCache.length);

    if (err && (err.status === 401 || err.status === 403)) {
      redirectToLogin();
      return;
    }

    showStudentsError(
      (err && err.message) || "Failed to delete student."
    );
  }
}

async function verifyAdminSession() {
  try {
    const meData = await getCurrentUser();
    const user = meData && meData.user ? meData.user : null;

    if (!user || user.role !== "admin") {
      redirectToLogin();
      return null;
    }

    if (adminNameEl) adminNameEl.textContent = user.name || "Admin";
    if (adminEmailEl) adminEmailEl.textContent = user.email || "";

    return user;
  } catch (err) {
    if (err && (err.status === 401 || err.status === 403)) {
      redirectToLogin();
      return null;
    }

    throw err;
  }
}

async function loadAdminData() {
  if (isLoadingData) return;

  isLoadingData = true;

  clearError();
  clearStudentsError();
  setLoadingState(true);

  try {
    const [dashboardRes, studentsRes, eventsRes, clubsRes] =
      await Promise.all([
        apiGet("/api/admin/dashboard"),
        apiGet("/api/students"),
        apiGet("/api/admin/reports/events"),
        apiGet("/api/admin/reports/clubs"),
      ]);

    renderDashboardStats(
      dashboardRes ? dashboardRes.dashboard : null
    );

    renderStudentsTable(
      studentsRes ? studentsRes.students : [],
      studentsRes ? studentsRes.count : 0
    );

    renderEventsReport(
      eventsRes ? eventsRes.events : [],
      eventsRes ? eventsRes.count : 0
    );

    renderClubsReport(
      clubsRes ? clubsRes.clubs : [],
      clubsRes ? clubsRes.count : 0
    );

    setStatus("Up to date", "ready");
  } catch (err) {
    if (err && (err.status === 401 || err.status === 403)) {
      redirectToLogin();
      return;
    }

    setStatus("Error", "error");

    showError(
      (err && err.message) ||
        "Failed to load admin dashboard data. Please try refreshing."
    );
  } finally {
    isLoadingData = false;

    if (refreshBtn) refreshBtn.disabled = false;
    if (logoutBtn) logoutBtn.disabled = false;
    if (addStudentBtn) addStudentBtn.disabled = false;
  }
}

if (addStudentBtn) {
  addStudentBtn.addEventListener("click", openCreateStudentModal);
}

if (closeModalBtn) {
  closeModalBtn.addEventListener("click", closeStudentModal);
}

if (cancelStudentBtn) {
  cancelStudentBtn.addEventListener("click", closeStudentModal);
}

if (modalEl) {
  modalEl.addEventListener("click", (event) => {
    if (event.target === modalEl) {
      closeStudentModal();
    }
  });
}

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && modalEl && !modalEl.hidden) {
    closeStudentModal();
  }
});

if (studentFormEl) {
  studentFormEl.addEventListener("submit", handleStudentFormSubmit);
}

if (refreshBtn) {
  refreshBtn.addEventListener("click", () => {
    clearStudentsFeedback();
    loadAdminData();
  });
}

if (logoutBtn) {
  logoutBtn.addEventListener("click", async () => {
    if (refreshBtn) refreshBtn.disabled = true;
    if (logoutBtn) logoutBtn.disabled = true;

    try {
      await logout();
    } catch {
      // Continue to login even if the session has expired.
    }

    window.location.assign(LOGIN_URL);
  });
}

async function init() {
  setLoadingState(true);

  try {
    const adminUser = await verifyAdminSession();

    if (!adminUser) return;

    await loadAdminData();
  } catch (err) {
    setStatus("Error", "error");

    if (refreshBtn) refreshBtn.disabled = false;
    if (logoutBtn) logoutBtn.disabled = false;
    if (addStudentBtn) addStudentBtn.disabled = false;

    showError(
      (err && err.message) ||
        "Unable to verify your session or load admin reports."
    );
  }
}

init();
