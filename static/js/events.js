
import {
  apiGet,
  apiPost,
  apiPut,
  apiDelete,
} from "/static/js/api.js";

const $ = (id) => document.getElementById(id);

const eventTableBody = $("events-report-body");
const eventCount = $("events-report-count");

const eventModal = $("event-modal");
const eventForm = $("event-form");
const eventModalTitle = $("event-modal-title");
const eventModalError = $("event-modal-error");

const eventFeedback = $("events-feedback");
const eventError = $("events-error");

const addEventBtn = $("add-event-btn");
const saveEventBtn = $("save-event-btn");
const closeEventBtn = $("close-event-modal-btn");
const cancelEventBtn = $("cancel-event-btn");

const clubSelect = $("event-club");
const organizerGroup = $("event-organizer-group");
const organizerInput = $("event-organizer");

let editingEventId = null;
let events = [];
let clubs = [];
let organizers = [];

function redirectIfAuthError(error) {
  if (error?.status === 401 || error?.status === 403) {
    window.location.replace(
      error.status === 401
        ? "/app?reason=session_expired"
        : "/app?reason=auth_required"
    );
    return true;
  }
  return false;
}

function escapeHTML(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#039;",
  })[char]);
}

function showMessage(element, message) {
  if (!element) return;
  element.textContent = message;
  element.hidden = false;
}

function hideMessage(element) {
  if (!element) return;
  element.textContent = "";
  element.hidden = true;
}

function showFeedback(message) {
  hideMessage(eventError);
  showMessage(eventFeedback, message);

  window.setTimeout(() => {
    hideMessage(eventFeedback);
  }, 4000);
}

function showError(message) {
  hideMessage(eventFeedback);
  showMessage(eventError, message);
}

function showModalError(message) {
  showMessage(eventModalError, message);
}

function hideModalError() {
  hideMessage(eventModalError);
}

function formatDate(value) {
  if (!value) return "—";

  const parsed = new Date(value.replace(" ", "T"));

  if (Number.isNaN(parsed.getTime())) {
    return value;
  }

  return parsed.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function toDateTimeLocal(value) {
  if (!value) return "";

  const parsed = new Date(value.replace(" ", "T"));

  if (Number.isNaN(parsed.getTime())) {
    return "";
  }

  const localDate = new Date(
    parsed.getTime() - parsed.getTimezoneOffset() * 60000
  );

  return localDate.toISOString().slice(0, 16);
}

function setLoading(message = "Loading events...") {
  if (!eventTableBody) return;

  eventTableBody.innerHTML = `
    <tr>
      <td colspan="9" class="table-placeholder">
        ${escapeHTML(message)}
      </td>
    </tr>
  `;
}

function renderEvents() {
  if (!eventTableBody) return;

  if (eventCount) {
    eventCount.textContent =
      `${events.length} ${events.length === 1 ? "event" : "events"}`;
  }

  if (events.length === 0) {
    eventTableBody.innerHTML = `
      <tr>
        <td colspan="9" class="table-placeholder">
          No events found. Click Add Event to create your first event.
        </td>
      </tr>
    `;
    return;
  }

  eventTableBody.innerHTML = events.map((event) => {
    const clubName = event.club_name || "—";
    const organizerName = event.organizer_name || "—";

    const capacity = Number(event.max_participants ?? 0);
    const confirmed = Number(event.confirmed_registrations ?? 0);
    const available = Number(event.available_seats ?? 0);

    return `
      <tr>
        <td>${escapeHTML(event.title)}</td>
        <td>${escapeHTML(formatDate(event.event_date))}</td>
        <td>${escapeHTML(event.venue)}</td>
        <td>${escapeHTML(clubName)}</td>
        <td>${escapeHTML(organizerName)}</td>
        <td class="num-col">${capacity}</td>
        <td class="num-col">${confirmed}</td>
        <td class="num-col">${available}</td>
        <td class="actions-col">
          <div class="table-actions">
            <button
              type="button"
              class="btn btn-secondary btn-compact"
              data-action="edit"
              data-id="${Number(event.event_id)}"
            >Edit</button>

            <button
              type="button"
              class="btn btn-outline btn-compact"
              data-action="delete"
              data-id="${Number(event.event_id)}"
            >Delete</button>
          </div>
        </td>
      </tr>
    `;
  }).join("");
}

async function loadEvents() {
  setLoading();

  try {
    const response = await apiGet("/api/events");

    events = Array.isArray(response?.events)
      ? response.events
      : [];

    renderEvents();
    hideMessage(eventError);
  } catch (error) {
    if (redirectIfAuthError(error)) return;
    console.error("Failed to load events:", error);

    events = [];

    if (eventTableBody) {
      eventTableBody.innerHTML = `
        <tr>
          <td colspan="9" class="table-placeholder">
            Unable to load events.
          </td>
        </tr>
      `;
    }

    showError(error.message || "Failed to load events.");
  }
}

async function loadClubs() {
  if (!clubSelect) return;

  try {
    const response = await apiGet("/api/clubs");

    clubs = Array.isArray(response?.clubs)
      ? response.clubs
      : [];

    clubSelect.innerHTML = `
      <option value="">No club</option>
      ${clubs.map((club) => `
        <option value="${Number(club.club_id)}">
          ${escapeHTML(club.club_name)}
        </option>
      `).join("")}
    `;
  } catch (error) {
    if (redirectIfAuthError(error)) return;
    console.error("Failed to load clubs:", error);
    clubs = [];
    clubSelect.innerHTML = `<option value="">No club available</option>`;
  }
}

async function loadOrganizers() {
  if (!organizerInput) return;

  try {
    const response = await apiGet("/api/admin/organizers");

    organizers = Array.isArray(response?.organizers)
      ? response.organizers
      : [];

    if (organizers.length === 0) {
      organizerInput.innerHTML = `<option value="">No organizer account available</option>`;
      return;
    }

    organizerInput.innerHTML = `
      <option value="">Select organizer</option>
      ${organizers.map((org) => `
        <option value="${Number(org.user_id)}">
          ${escapeHTML(org.name)} (ID: ${Number(org.user_id)})
        </option>
      `).join("")}
    `;
  } catch (error) {
    if (redirectIfAuthError(error)) return;
    console.error("Failed to load organizers:", error);
    organizers = [];
    organizerInput.innerHTML = `<option value="">Unable to load organizers</option>`;
  }
}

async function refreshDashboardStats() {
  try {
    const response = await apiGet("/api/admin/dashboard");
    const data = response?.dashboard;

    if (!data) return;

    const mappings = {
      "stat-total-events": data.total_events,
      "stat-upcoming-events": data.upcoming_events,
      "stat-total-registrations": data.total_registrations,
      "stat-confirmed-registrations": data.confirmed_registrations,
    };

    for (const [id, value] of Object.entries(mappings)) {
      const element = $(id);
      if (element && value !== undefined) {
        element.textContent = String(value);
      }
    }
  } catch (error) {
    console.error("Could not refresh dashboard statistics:", error);
  }
}

function openAddModal() {
  editingEventId = null;

  eventForm?.reset();
  hideModalError();

  if (eventModalTitle) {
    eventModalTitle.textContent = "Add Event";
  }

  if (saveEventBtn) {
    saveEventBtn.textContent = "Create Event";
  }

  if (organizerGroup) {
    organizerGroup.hidden = false;
  }

  if (organizerInput) {
    organizerInput.required = true;
    if (organizers.length === 1) {
      organizerInput.value = String(organizers[0].user_id);
    }
  }

  if (eventModal) {
    eventModal.hidden = false;
  }
}

function openEditModal(event) {
  editingEventId = event.event_id;

  eventForm?.reset();
  hideModalError();

  if (eventModalTitle) {
    eventModalTitle.textContent = "Edit Event";
  }

  if (saveEventBtn) {
    saveEventBtn.textContent = "Save Changes";
  }

  if (organizerGroup) {
    organizerGroup.hidden = false;
  }

  if (organizerInput) {
    organizerInput.required = true;
    organizerInput.value = event.organizer_id != null ? String(event.organizer_id) : "";
  }

  $("event-title").value = event.title ?? "";
  $("event-description").value = event.description ?? "";
  $("event-date").value = toDateTimeLocal(event.event_date);
  $("event-venue").value = event.venue ?? "";
  $("event-capacity").value = event.max_participants ?? "";
  $("event-club").value = event.club_id ?? "";

  if (eventModal) {
    eventModal.hidden = false;
  }
}

function closeModal() {
  if (eventModal) {
    eventModal.hidden = true;
  }

  editingEventId = null;
  eventForm?.reset();
  hideModalError();
}

function getEventFormData() {
  const title = $("event-title").value.trim();
  const description = $("event-description").value.trim();
  const eventDate = $("event-date").value;
  const venue = $("event-venue").value.trim();
  const capacityValue = $("event-capacity").value;
  const clubValue = $("event-club").value;
  const organizerValue = organizerInput?.value.trim() ?? "";

  if (!title || !eventDate || !venue || !capacityValue) {
    throw new Error("Please fill in all required event fields.");
  }

  const capacity = Number(capacityValue);

  if (!Number.isSafeInteger(capacity) || capacity <= 0) {
    throw new Error("Maximum participants must be a positive integer.");
  }

  const payload = {
    title,
    description: description || null,
    event_date: eventDate,
    venue,
    max_participants: capacity,
    club_id: clubValue ? Number(clubValue) : null,
  };

  if (organizerValue) {
    const organizerId = Number(organizerValue);

    if (!Number.isSafeInteger(organizerId) || organizerId <= 0) {
      throw new Error("Please select a valid organizer.");
    }

    payload.organizer_id = organizerId;
  } else {
    throw new Error("Please select an organizer.");
  }

  return payload;
}

async function saveEvent(event) {
  event.preventDefault();

  hideModalError();

  let payload;

  try {
    payload = getEventFormData();
  } catch (error) {
    showModalError(error.message);
    return;
  }

  if (saveEventBtn) {
    saveEventBtn.disabled = true;
    saveEventBtn.textContent = "Saving...";
  }

  try {
    if (editingEventId !== null) {
      await apiPut(`/api/events/${editingEventId}`, payload);
      showFeedback("Event updated successfully.");
    } else {
      await apiPost("/api/events", payload);
      showFeedback("Event created successfully.");
    }

    closeModal();
    await loadEvents();
    await refreshDashboardStats();
  } catch (error) {
    if (redirectIfAuthError(error)) return;
    console.error("Failed to save event:", error);
    showModalError(error.message || "Unable to save event.");
  } finally {
    if (saveEventBtn) {
      saveEventBtn.disabled = false;
      saveEventBtn.textContent =
        editingEventId !== null ? "Save Changes" : "Create Event";
    }
  }
}

async function deleteEvent(eventId) {
  const event = events.find(
    (item) => Number(item.event_id) === Number(eventId)
  );

  if (!event) return;

  const confirmed = window.confirm(
    `Are you sure you want to delete "${event.title}"?\n\nEvents with existing registrations cannot be deleted.`
  );

  if (!confirmed) return;

  try {
    await apiDelete(`/api/events/${eventId}`);

    showFeedback("Event deleted successfully.");

    await loadEvents();
    await refreshDashboardStats();
  } catch (error) {
    if (redirectIfAuthError(error)) return;
    console.error("Failed to delete event:", error);
    showError(error.message || "Unable to delete event.");
  }
}

function handleTableAction(event) {
  const button = event.target.closest("button[data-action]");

  if (!button) return;

  const eventId = Number(button.dataset.id);
  const action = button.dataset.action;

  const selectedEvent = events.find(
    (item) => Number(item.event_id) === eventId
  );

  if (!selectedEvent) return;

  if (action === "edit") {
    openEditModal(selectedEvent);
  } else if (action === "delete") {
    deleteEvent(eventId);
  }
}

function bindEvents() {
  addEventBtn?.addEventListener("click", openAddModal);
  closeEventBtn?.addEventListener("click", closeModal);
  cancelEventBtn?.addEventListener("click", closeModal);

  eventForm?.addEventListener("submit", saveEvent);
  eventTableBody?.addEventListener("click", handleTableAction);

  eventModal?.addEventListener("click", (event) => {
    if (event.target === eventModal) {
      closeModal();
    }
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && eventModal && !eventModal.hidden) {
      closeModal();
    }
  });

  $("refresh-btn")?.addEventListener("click", async () => {
    await Promise.all([
      loadEvents(),
      loadClubs(),
      loadOrganizers(),
      refreshDashboardStats(),
    ]);
  });
}

async function initializeEvents() {
  if (!eventTableBody || !eventForm || !eventModal) {
    console.error("Events HTML elements are missing.");
    return;
  }

  bindEvents();

  await Promise.all([
    loadClubs(),
    loadOrganizers(),
    loadEvents(),
    refreshDashboardStats(),
  ]);
}

initializeEvents();
