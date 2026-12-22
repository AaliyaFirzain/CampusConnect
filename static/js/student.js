import { apiGet, apiPost, getCurrentUser, logout } from "/static/js/api.js";

const $ = (id) => document.getElementById(id);
const errorBox = $("student-error");
let events = [];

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
  container.innerHTML = items.map((club) => `<article class="student-info-card club-info-card">
    <div class="student-card-topline"><span class="student-card-tag">CAMPUS CLUB</span><span class="student-seat-count">${safe(club.member_count ?? 0)} members</span></div>
    <h3>${safe(club.club_name)}</h3>
    <p>${safe(club.description || "A place to learn, collaborate and grow together.")}</p>
    <div class="student-card-meta"><span>Faculty in-charge: ${safe(club.faculty_incharge || "To be announced")}</span></div>
  </article>`).join("");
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
    const clubs = clubData.clubs || [];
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
$("student-refresh").addEventListener("click", loadDashboard);
$("student-logout").addEventListener("click", async () => {
  try { await logout(); } finally { window.location.href = "/app"; }
});
loadDashboard();
