import { apiGet, apiPost, getCurrentUser, logout } from "/static/js/api.js";

const $ = (id) => document.getElementById(id);
const errorBox = $("student-error");

function ensureClubModal() {
  let modal = $("student-club-modal");
  if (!modal) {
    modal = document.createElement("div");
    modal.id = "student-club-modal";
    modal.className = "modal-backdrop";
    modal.setAttribute("role", "dialog");
    modal.setAttribute("aria-modal", "true");
    modal.setAttribute("aria-labelledby", "student-club-modal-title");
    modal.hidden = true;
    modal.innerHTML = `
      <div class="modal-card">
        <div class="modal-header">
          <h2 id="student-club-modal-title" class="modal-title">Club Details</h2>
          <button type="button" id="close-student-club-modal-btn" class="modal-close-btn" aria-label="Close modal">&times;</button>
        </div>
        <div id="student-club-modal-error" class="alert alert-error" role="alert" hidden></div>
        <div id="student-club-details-body" class="club-details-body"></div>
        <div class="modal-actions">
          <button type="button" id="done-student-club-modal-btn" class="btn btn-outline btn-compact">Close</button>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
  }
  return modal;
}

const clubModal = ensureClubModal();
const clubModalTitle = $("student-club-modal-title");
const clubModalError = $("student-club-modal-error");
const clubDetailsBody = $("student-club-details-body");
const closeClubModalBtn = $("close-student-club-modal-btn");
const doneClubModalBtn = $("done-student-club-modal-btn");
let events = [];
let clubs = [];

function showError(message) {
  errorBox.textContent = message;
  errorBox.hidden = false;
}
function clearError() {
  errorBox.textContent = "";
  errorBox.hidden = true;
}
function safe(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[char]);
}
function formatDate(value) {
  if (!value) return "Date to be announced";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? safe(value) : date.toLocaleString([], {
    dateStyle: "medium", timeStyle: "short"
  });
}
function renderEvents(items, registeredIds) {
  const container = $("student-events");
  if (!items.length) {
    container.innerHTML = '<p class="empty-state">No upcoming events are available right now.</p>';
    return;
  }
  container.innerHTML = items.map((event) => {
    const registered = registeredIds.has(Number(event.event_id));
    const full = Number(event.available_seats) <= 0;
    return `<article class="student-info-card">
      <div class="student-card-topline"><span class="student-card-tag">CAMPUS EVENT</span><span class="student-seat-count">${full ? "Full" : `${safe(event.available_seats)} seats left`}</span></div>
      <h3>${safe(event.title)}</h3>
      <p>${safe(event.description || "Join this campus event and connect with your community.")}</p>
      <div class="student-card-meta"><span>📅 ${formatDate(event.event_date)}</span><span>📍 ${safe(event.venue || "Venue TBA")}</span><span>🏛️ ${safe(event.club_name || "Campus")}</span></div>
      <button class="btn btn-primary student-register-btn" data-event-id="${Number(event.event_id)}" ${registered || full ? "disabled" : ""}>${registered ? "Already Registered" : full ? "Fully Booked" : "Register for Event"}</button>
    </article>`;
  }).join("");
}
function renderClubs(items) {
  const container = $("student-clubs");
  if (!items.length) {
    container.innerHTML = '<p class="empty-state">No clubs have been added yet.</p>';
    return;
  }
  container.innerHTML = items.map((club) => `<article class="student-info-card club-info-card" data-club-id="${Number(club.club_id)}">
    <div class="student-card-topline"><span class="student-card-tag">CAMPUS CLUB</span><span class="student-seat-count">${safe(club.member_count ?? 0)} members</span></div>
    <h3>${safe(club.club_name)}</h3>
    <p>${safe(club.description || "A place to learn, collaborate and grow together.")}</p>
    <div class="student-card-meta"><span>Faculty in-charge: ${safe(club.faculty_incharge || "To be announced")}</span></div>
    <button type="button" class="btn btn-secondary student-club-details-btn" data-club-id="${Number(club.club_id)}">View Details</button>
  </article>`).join("");
}

function closeClubModal() {
  if (!clubModal) return;
  clubModal.hidden = true;
  if (clubModalError) {
    clubModalError.textContent = "";
    clubModalError.hidden = true;
  }
}

function renderClubDetailsModal(club) {
  const memberCount = Number(club.member_count ?? 0);
  const memberLabel = `${memberCount} ${memberCount === 1 ? "member" : "members"}`;
  const membersList = Array.isArray(club.members) ? club.members : null;
  const clubEvents = Array.isArray(club.events) ? club.events : [];

  if (clubModalTitle) {
    clubModalTitle.textContent = club.club_name || "Club Details";
  }

  let membersMarkup;
  if (membersList !== null) {
    membersMarkup = membersList.length
      ? `<ul class="club-detail-events-list">${membersList
          .map(
            (m) =>
              `<li><strong>${safe(m.name || "Student")}</strong><span>${safe(
                m.membership_role || "Member"
              )}</span></li>`
          )
          .join("")}</ul>`
      : '<p class="club-detail-note">No members are currently assigned to this club.</p>';
  } else {
    membersMarkup = `<p class="club-detail-note">${
      memberCount === 0
        ? "No members are currently assigned to this club."
        : `${safe(memberLabel)} currently enrolled. Individual member details are restricted to club administrators.`
    }</p>`;
  }

  const eventsMarkup = clubEvents.length
    ? `<ul class="club-detail-events-list">${clubEvents
        .map(
          (ev) =>
            `<li><strong>${safe(ev.title)}</strong><span>${formatDate(
              ev.event_date
            )} · ${safe(ev.venue || "Venue TBA")}</span></li>`
        )
        .join("")}</ul>`
    : '<p class="club-detail-note">No events are linked to this club yet.</p>';

  if (clubDetailsBody) {
    clubDetailsBody.innerHTML = `
      <div class="club-detail-grid">
        <div class="club-detail-stat">
          <span class="club-detail-label">Faculty In-Charge</span>
          <span class="club-detail-value">${safe(club.faculty_incharge || "To be announced")}</span>
        </div>
        <div class="club-detail-stat">
          <span class="club-detail-label">Current Members</span>
          <span class="club-detail-value">${safe(memberLabel)}</span>
        </div>
      </div>
      <div class="club-detail-section">
        <span class="club-detail-label">Description</span>
        <p>${safe(club.description || "A place to learn, collaborate and grow together.")}</p>
      </div>
      <div class="club-detail-section">
        <span class="club-detail-label">Members</span>
        ${membersMarkup}
      </div>
      <div class="club-detail-section">
        <span class="club-detail-label">Club Events</span>
        ${eventsMarkup}
      </div>
    `;
  }
}

async function openClubDetails(clubId) {
  if (!clubModal || !clubDetailsBody) return;

  const cached = clubs.find((item) => Number(item.club_id) === Number(clubId));
  if (clubModalTitle) {
    clubModalTitle.textContent = cached?.club_name || "Club Details";
  }
  if (clubModalError) {
    clubModalError.textContent = "";
    clubModalError.hidden = true;
  }
  clubDetailsBody.innerHTML = '<p class="table-placeholder">Loading club details...</p>';
  clubModal.hidden = false;

  try {
    const response = await apiGet(`/api/clubs/${clubId}`);
    const club = response?.club || response;
    if (!club || !club.club_id) {
      throw new Error("Club details could not be loaded.");
    }
    renderClubDetailsModal(club);
  } catch (error) {
    if (error?.status === 401 || error?.status === 403) {
      window.location.href = "/app";
      return;
    }
    clubDetailsBody.innerHTML = "";
    if (clubModalError) {
      clubModalError.textContent = error.message || "Unable to load club details.";
      clubModalError.hidden = false;
    }
  }
}
function renderRegistrations(items) {
  const body = $("student-registrations");
  if (!items.length) {
    body.innerHTML = '<tr><td colspan="4" class="empty-state">You have not registered for any events yet.</td></tr>';
    return;
  }
  body.innerHTML = items.map((item) => `<tr>
    <td>${safe(item.event_title)}</td><td>${formatDate(item.event_date)}</td>
    <td>${safe(item.venue || "—")}</td><td><span class="registration-status">${safe(item.status)}</span></td>
  </tr>`).join("");
}
async function loadDashboard() {
  clearError();
  try {
    const [profile, eventData, clubData, registrationData] = await Promise.all([
      getCurrentUser(), apiGet("/api/events", { upcoming: "true" }),
      apiGet("/api/clubs"), apiGet("/api/registrations")
    ]);
    if (profile?.user?.role !== "student") {
      await logout();
      window.location.href = "/app";
      return;
    }
    const user = profile.user;
    const firstName = (user.name || "Student").split(" ")[0];
    $("student-name").textContent = user.name || "Student";
    $("student-email").textContent = user.email || "";
    $("welcome-name").textContent = firstName;
    $("student-profile-summary").textContent = [user.department, user.year ? `Year ${user.year}` : null, user.roll_number].filter(Boolean).join(" · ") || "Student profile";
    events = eventData.events || [];
    clubs = clubData.clubs || [];
    const registrations = registrationData.registrations || [];
    const registeredIds = new Set(registrations.map((item) => Number(item.event_id)));
    $("student-upcoming-count").textContent = events.length;
    $("student-registration-count").textContent = registrations.length;
    $("student-club-count").textContent = clubs.length;
    renderEvents(events, registeredIds);
    renderClubs(clubs);
    renderRegistrations(registrations);
  } catch (error) {
    if (error.status === 401 || error.status === 403) {
      window.location.href = "/app";
      return;
    }
    showError(error.message || "Unable to load the student dashboard. Please refresh.");
  }
}
$("student-events").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-event-id]");
  if (!button || button.disabled) return;
  button.disabled = true;
  button.textContent = "Registering...";
  try {
    await apiPost("/api/registrations", { event_id: Number(button.dataset.eventId) });
    await loadDashboard();
  } catch (error) {
    showError(error.message || "Registration could not be completed.");
    button.disabled = false;
    button.textContent = "Register for Event";
  }
});
$("student-clubs")?.addEventListener("click", (event) => {
  const trigger = event.target.closest(".student-club-details-btn, .club-info-card[data-club-id]");
  if (!trigger) return;
  const clubId = Number(trigger.dataset.clubId);
  if (Number.isSafeInteger(clubId) && clubId > 0) {
    openClubDetails(clubId);
  }
});
closeClubModalBtn?.addEventListener("click", closeClubModal);
doneClubModalBtn?.addEventListener("click", closeClubModal);
clubModal?.addEventListener("click", (event) => {
  if (event.target === clubModal) closeClubModal();
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && clubModal && !clubModal.hidden) {
    closeClubModal();
  }
});
$("student-refresh").addEventListener("click", loadDashboard);
$("student-logout").addEventListener("click", async () => {
  try { await logout(); } finally { window.location.href = "/app"; }
});
loadDashboard();
