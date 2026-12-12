import {
  apiGet,
  apiPatch,
  apiPost,
  getCurrentUser,
  logout,
} from "/static/js/api.js";

const LOGIN_URL = "/app";

const $ = (id) => document.getElementById(id);

const studentNameEl = $("student-name");
const studentSubmetaEl = $("student-submeta");
const welcomeHeadingEl = $("welcome-heading");
const statusEl = $("dashboard-status");
const dashboardErrorEl = $("dashboard-error");
const refreshBtn = $("refresh-btn");
const logoutBtn = $("logout-btn");

const profileEls = {
  roll_number: $("profile-roll-number"),
  department: $("profile-department"),
  year: $("profile-year"),
  email: $("profile-email"),
  phone: $("profile-phone"),
};

const statEls = {
  upcoming_events: $("stat-upcoming-events"),
  total_registrations: $("stat-total-registrations"),
  confirmed_registrations: $("stat-confirmed-registrations"),
  cancelled_registrations: $("stat-cancelled-registrations"),
  total_clubs: $("stat-total-clubs"),
};

const eventsCountEl = $("events-count");
const eventsFeedbackEl = $("events-feedback");
const eventsErrorEl = $("events-error");
const eventsGridEl = $("events-grid");

const registrationsCountEl = $("registrations-count");
const registrationsFeedbackEl = $("registrations-feedback");
const registrationsErrorEl = $("registrations-error");
const registrationsBodyEl = $("registrations-table-body");

const clubsCountEl = $("clubs-count");
const clubsErrorEl = $("clubs-error");
const clubsGridEl = $("clubs-grid");

let isLoading = false;
let activeEventId = null;
let activeRegistrationId = null;

function redirectToLogin(reason = null) {
  const destination = reason
    ? `${LOGIN_URL}?reason=${encodeURIComponent(reason)}`
    : LOGIN_URL;
  window.location.replace(destination);
}

function redirectIfAuthError(err) {
  if (err && (err.status === 401 || err.status === 403)) {
    redirectToLogin(err.status === 401 ? "session_expired" : "auth_required");
    return true;
  }
  return false;
}

function setStatus(text, state) {
  if (!statusEl) return;
  statusEl.textContent = text;
  statusEl.className = "status-pill";
  if (state) {
    statusEl.classList.add(`status-${state}`);
  }
}

function showAlert(el, message) {
  if (!el) return;
  el.textContent = message;
  el.hidden = false;
}

function hideAlert(el) {
  if (!el) return;
  el.textContent = "";
  el.hidden = true;
}

function formatDateTime(value) {
  if (!value) return "—";
  const normalized = String(value).replace(" ", "T");
  const parsed = new Date(normalized);
  if (Number.isNaN(parsed.getTime())) {
    return String(value);
  }
  return parsed.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function createEl(tag, className = "", text = null) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== null && text !== undefined) {
    el.textContent = String(text);
  }
  return el;
}

function createMetaRow(label, value) {
  const row = createEl("div", "portal-meta-row");
  row.appendChild(createEl("span", "portal-meta-key", label));
  row.appendChild(createEl("span", "portal-meta-val", value || "—"));
  return row;
}

function renderProfile(user) {
  if (studentNameEl) studentNameEl.textContent = user.name || "Student";
  if (studentSubmetaEl) {
    studentSubmetaEl.textContent = user.roll_number || user.email || "";
  }
  if (welcomeHeadingEl) {
    welcomeHeadingEl.textContent = user.name
      ? `Welcome, ${user.name}`
      : "Welcome to CampusConnect";
  }

  if (profileEls.roll_number) {
    profileEls.roll_number.textContent = user.roll_number || "—";
  }
  if (profileEls.department) {
    profileEls.department.textContent = user.department || "—";
  }
  if (profileEls.year) {
    profileEls.year.textContent =
      user.year !== undefined && user.year !== null ? `Year ${user.year}` : "—";
  }
  if (profileEls.email) {
    profileEls.email.textContent = user.email || "—";
  }
  if (profileEls.phone) {
    profileEls.phone.textContent = user.phone || "Not provided";
  }
}

function renderStats(events, registrations, clubs) {
  const confirmedCount = registrations.filter(
    (reg) => reg.status === "Confirmed"
  ).length;
  const cancelledCount = registrations.filter(
    (reg) => reg.status === "Cancelled"
  ).length;

  if (statEls.upcoming_events) {
    statEls.upcoming_events.textContent = String(events.length);
  }
  if (statEls.total_registrations) {
    statEls.total_registrations.textContent = String(registrations.length);
  }
  if (statEls.confirmed_registrations) {
    statEls.confirmed_registrations.textContent = String(confirmedCount);
  }
  if (statEls.cancelled_registrations) {
    statEls.cancelled_registrations.textContent = String(cancelledCount);
  }
  if (statEls.total_clubs) {
    statEls.total_clubs.textContent = String(clubs.length);
  }
}

function statusBadgeClass(status) {
  if (status === "Confirmed") return "badge badge-confirmed";
  if (status === "Pending") return "badge badge-pending";
  if (status === "Cancelled") return "badge badge-cancelled";
  return "badge badge-info";
}

function renderEvents(events, registrations) {
  if (eventsCountEl) {
    eventsCountEl.textContent = `${events.length} ${
      events.length === 1 ? "event" : "events"
    }`;
  }
  if (!eventsGridEl) return;

  eventsGridEl.textContent = "";

  if (events.length === 0) {
    eventsGridEl.appendChild(
      createEl("div", "portal-empty-card", "No upcoming events are scheduled right now.")
    );
    return;
  }

  const regByEventId = new Map(
    registrations.map((reg) => [Number(reg.event_id), reg])
  );

  const fragment = document.createDocumentFragment();

  for (const ev of events) {
    const card = createEl("article", "portal-card");

    const body = createEl("div");
    const top = createEl("div", "portal-card-top");
    top.appendChild(createEl("h3", "portal-card-title", ev.title || "Untitled Event"));
    if (ev.club_name) {
      top.appendChild(createEl("span", "badge badge-info", ev.club_name));
    }
    body.appendChild(top);

    const desc = createEl(
      "p",
      "portal-card-desc",
      ev.description || "No event description provided."
    );
    desc.style.marginTop = "8px";
    body.appendChild(desc);

    const meta = createEl("div", "portal-meta-list");
    meta.style.marginTop = "12px";
    meta.appendChild(createMetaRow("Date & Time", formatDateTime(ev.event_date)));
    meta.appendChild(createMetaRow("Venue", ev.venue || "—"));
    meta.appendChild(createMetaRow("Organizer", ev.organizer_name || "—"));
    meta.appendChild(
      createMetaRow(
        "Seats Available",
        `${Number(ev.available_seats ?? 0)} / ${Number(ev.max_participants ?? 0)}`
      )
    );
    body.appendChild(meta);
    card.appendChild(body);

    const footer = createEl("div", "portal-card-footer");
    const existingReg = regByEventId.get(Number(ev.event_id));
    const availableSeats = Number(ev.available_seats ?? 0);

    if (existingReg && existingReg.status === "Confirmed") {
      footer.appendChild(createEl("span", "badge badge-confirmed", "Confirmed"));
      const btn = createEl("button", "btn btn-outline btn-compact", "Registered");
      btn.type = "button";
      btn.disabled = true;
      footer.appendChild(btn);
    } else if (existingReg && existingReg.status === "Pending") {
      footer.appendChild(createEl("span", "badge badge-pending", "Pending"));
      const btn = createEl("button", "btn btn-outline btn-compact", "Pending");
      btn.type = "button";
      btn.disabled = true;
      footer.appendChild(btn);
    } else if (availableSeats <= 0) {
      footer.appendChild(createEl("span", "badge badge-full", "Full"));
      const btn = createEl("button", "btn btn-outline btn-compact", "Event Full");
      btn.type = "button";
      btn.disabled = true;
      footer.appendChild(btn);
    } else {
      const labelBadge =
        existingReg && existingReg.status === "Cancelled"
          ? createEl("span", "badge badge-cancelled", "Previously Cancelled")
          : createEl("span", "badge badge-info", `${availableSeats} seats left`);
      footer.appendChild(labelBadge);

      const isSubmitting = activeEventId === Number(ev.event_id);
      const btnLabel = isSubmitting
        ? "Registering..."
        : existingReg && existingReg.status === "Cancelled"
        ? "Re-register"
        : "Register";
      const btn = createEl("button", "btn btn-primary btn-compact", btnLabel);
      btn.type = "button";
      btn.disabled = isSubmitting;
      btn.addEventListener("click", () => registerForEvent(Number(ev.event_id), btn));
      footer.appendChild(btn);
    }

    card.appendChild(footer);
    fragment.appendChild(card);
  }

  eventsGridEl.appendChild(fragment);
}

function renderRegistrations(registrations) {
  if (registrationsCountEl) {
    registrationsCountEl.textContent = `${registrations.length} ${
      registrations.length === 1 ? "registration" : "registrations"
    }`;
  }
  if (!registrationsBodyEl) return;

  registrationsBodyEl.textContent = "";

  if (registrations.length === 0) {
    const tr = document.createElement("tr");
    const td = createEl(
      "td",
      "table-placeholder",
      "You have not registered for any events yet."
    );
    td.colSpan = 6;
    tr.appendChild(td);
    registrationsBodyEl.appendChild(tr);
    return;
  }

  const fragment = document.createDocumentFragment();

  for (const reg of registrations) {
    const tr = document.createElement("tr");

    tr.appendChild(createEl("td", "cell-strong", reg.event_title || "—"));
    tr.appendChild(createEl("td", "", formatDateTime(reg.event_date)));
    tr.appendChild(createEl("td", "", reg.venue || "—"));

    const statusTd = document.createElement("td");
    statusTd.appendChild(
      createEl("span", statusBadgeClass(reg.status), reg.status || "Unknown")
    );
    tr.appendChild(statusTd);

    tr.appendChild(createEl("td", "", formatDateTime(reg.registration_date)));

    const actionTd = createEl("td", "actions-col");
    if (reg.status === "Confirmed" || reg.status === "Pending") {
      const isCancelling =
        activeRegistrationId === Number(reg.registration_id);
      const cancelBtn = createEl(
        "button",
        "btn btn-danger-outline btn-xs",
        isCancelling ? "Cancelling..." : "Cancel"
      );
      cancelBtn.type = "button";
      cancelBtn.disabled = isCancelling;
      cancelBtn.addEventListener("click", () => cancelRegistration(reg, cancelBtn));
      actionTd.appendChild(cancelBtn);
    } else {
      actionTd.textContent = "—";
    }
    tr.appendChild(actionTd);

    fragment.appendChild(tr);
  }

  registrationsBodyEl.appendChild(fragment);
}

function renderClubs(clubs) {
  if (clubsCountEl) {
    clubsCountEl.textContent = `${clubs.length} ${
      clubs.length === 1 ? "club" : "clubs"
    }`;
  }
  if (!clubsGridEl) return;

  clubsGridEl.textContent = "";

  if (clubs.length === 0) {
    clubsGridEl.appendChild(
      createEl("div", "portal-empty-card", "No campus clubs are available right now.")
    );
    return;
  }

  const fragment = document.createDocumentFragment();

  for (const club of clubs) {
    const card = createEl("article", "portal-card");

    const body = createEl("div");
    const top = createEl("div", "portal-card-top");
    top.appendChild(createEl("h3", "portal-card-title", club.club_name || "Club"));
    const members = Number(club.member_count ?? 0);
    top.appendChild(
      createEl(
        "span",
        "badge badge-info",
        `${members} ${members === 1 ? "member" : "members"}`
      )
    );
    body.appendChild(top);

    const desc = createEl(
      "p",
      "portal-card-desc",
      club.description || "No description provided."
    );
    desc.style.marginTop = "8px";
    body.appendChild(desc);

    const meta = createEl("div", "portal-meta-list");
    meta.style.marginTop = "12px";
    meta.appendChild(
      createMetaRow("Faculty In-Charge", club.faculty_incharge || "Not assigned")
    );
    body.appendChild(meta);

    card.appendChild(body);
    fragment.appendChild(card);
  }

  clubsGridEl.appendChild(fragment);
}

async function verifyStudentSession() {
  const meData = await getCurrentUser();
  const user = meData && meData.user ? meData.user : null;

  if (!user || user.role !== "student") {
    redirectToLogin("auth_required");
    return null;
  }

  renderProfile(user);
  return user;
}

async function loadPortalData() {
  if (isLoading) return;
  isLoading = true;

  if (refreshBtn) refreshBtn.disabled = true;
  hideAlert(dashboardErrorEl);
  hideAlert(eventsErrorEl);
  hideAlert(registrationsErrorEl);
  hideAlert(clubsErrorEl);
  setStatus("Loading...", "loading");

  try {
    const [eventsRes, regsRes, clubsRes] = await Promise.all([
      apiGet("/api/events", { upcoming: "true" }),
      apiGet("/api/registrations"),
      apiGet("/api/clubs"),
    ]);

    const events = Array.isArray(eventsRes?.events) ? eventsRes.events : [];
    const registrations = Array.isArray(regsRes?.registrations)
      ? regsRes.registrations
      : [];
    const clubs = Array.isArray(clubsRes?.clubs) ? clubsRes.clubs : [];

    renderStats(events, registrations, clubs);
    renderEvents(events, registrations);
    renderRegistrations(registrations);
    renderClubs(clubs);

    setStatus("Up to date", "ready");
  } catch (err) {
    if (redirectIfAuthError(err)) return;

    setStatus("Error", "error");
    showAlert(
      dashboardErrorEl,
      (err && err.message) || "Failed to load student portal data."
    );
  } finally {
    isLoading = false;
    if (refreshBtn) refreshBtn.disabled = false;
  }
}

async function registerForEvent(eventId, button = null) {
  if (activeEventId !== null) return;

  hideAlert(eventsFeedbackEl);
  hideAlert(eventsErrorEl);
  hideAlert(registrationsFeedbackEl);
  hideAlert(registrationsErrorEl);

  activeEventId = eventId;
  if (button) {
    button.disabled = true;
    button.textContent = "Registering...";
  }

  try {
    const res = await apiPost("/api/registrations", { event_id: eventId });
    activeEventId = null;
    await loadPortalData();
    showAlert(
      eventsFeedbackEl,
      (res && res.message) || "Registered for event successfully."
    );
  } catch (err) {
    activeEventId = null;
    if (redirectIfAuthError(err)) return;
    await loadPortalData();
    showAlert(
      eventsErrorEl,
      (err && err.message) || "Unable to register for this event."
    );
  }
}

async function cancelRegistration(registration, button = null) {
  if (!registration || activeRegistrationId !== null) return;

  const confirmed = window.confirm(
    `Cancel your registration for "${registration.event_title || "this event"}"?`
  );
  if (!confirmed) return;

  hideAlert(registrationsFeedbackEl);
  hideAlert(registrationsErrorEl);
  hideAlert(eventsFeedbackEl);
  hideAlert(eventsErrorEl);

  activeRegistrationId = Number(registration.registration_id);
  if (button) {
    button.disabled = true;
    button.textContent = "Cancelling...";
  }

  try {
    const res = await apiPatch(
      `/api/registrations/${registration.registration_id}`,
      { status: "Cancelled" }
    );
    activeRegistrationId = null;
    await loadPortalData();
    showAlert(
      registrationsFeedbackEl,
      (res && res.message) || "Registration cancelled."
    );
  } catch (err) {
    activeRegistrationId = null;
    if (redirectIfAuthError(err)) return;
    await loadPortalData();
    showAlert(
      registrationsErrorEl,
      (err && err.message) || "Unable to cancel registration."
    );
  }
}

if (refreshBtn) {
  refreshBtn.addEventListener("click", () => {
    hideAlert(eventsFeedbackEl);
    hideAlert(registrationsFeedbackEl);
    loadPortalData();
  });
}

if (logoutBtn) {
  logoutBtn.addEventListener("click", async () => {
    if (refreshBtn) refreshBtn.disabled = true;
    if (logoutBtn) logoutBtn.disabled = true;

    try {
      await logout();
    } catch {
      // Redirect even if session already expired.
    }

    redirectToLogin();
  });
}

async function init() {
  setStatus("Loading...", "loading");

  try {
    const student = await verifyStudentSession();
    if (!student) return;
    await loadPortalData();
  } catch (err) {
    if (redirectIfAuthError(err)) return;

    setStatus("Error", "error");
    showAlert(
      dashboardErrorEl,
      (err && err.message) || "Unable to verify your session."
    );
  }
}

init();
