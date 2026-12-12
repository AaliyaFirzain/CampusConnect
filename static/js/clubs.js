
import {
  apiGet,
  apiPost,
  apiPut,
  apiPatch,
  apiDelete,
} from "/static/js/api.js";

const addBtn = document.getElementById("add-club-btn");
const tableBody = document.getElementById("clubs-report-body");
const countEl = document.getElementById("clubs-report-count");
const feedbackEl = document.getElementById("clubs-feedback");
const errorEl = document.getElementById("clubs-error");

const modal = document.getElementById("club-modal");
const form = document.getElementById("club-form");
const modalTitle = document.getElementById("club-modal-title");
const modalError = document.getElementById("club-modal-error");
const closeBtn = document.getElementById("close-club-modal-btn");
const cancelBtn = document.getElementById("cancel-club-btn");
const saveBtn = document.getElementById("save-club-btn");

const nameInput = document.getElementById("club-name");
const facultyInput = document.getElementById("club-faculty");
const descriptionInput = document.getElementById("club-description");

let clubs = [];
let editingClubId = null;
let saving = false;

function showError(message) {
  errorEl.textContent = message;
  errorEl.hidden = false;
  feedbackEl.hidden = true;
}

function showFeedback(message) {
  feedbackEl.textContent = message;
  feedbackEl.hidden = false;
  errorEl.hidden = true;
}

function clearMessages() {
  errorEl.textContent = "";
  errorEl.hidden = true;
  feedbackEl.textContent = "";
  feedbackEl.hidden = true;
}

function showModalError(message) {
  modalError.textContent = message;
  modalError.hidden = false;
}

function closeModal() {
  if (saving) return;

  modal.hidden = true;
  form.reset();
  modalError.hidden = true;
  editingClubId = null;
}

function openCreateModal() {
  editingClubId = null;
  form.reset();
  modalError.hidden = true;
  modalTitle.textContent = "Add Club";
  saveBtn.textContent = "Create Club";
  modal.hidden = false;
  nameInput.focus();
}

function openEditModal(club) {
  editingClubId = club.club_id;

  form.reset();
  modalError.hidden = true;

  modalTitle.textContent = "Edit Club";
  saveBtn.textContent = "Save Changes";

  nameInput.value = club.club_name || "";
  facultyInput.value = club.faculty_incharge || "";
  descriptionInput.value = club.description || "";

  modal.hidden = false;
  nameInput.focus();
}

function createCell(value, className = "") {
  const td = document.createElement("td");
  td.textContent = value ?? "—";

  if (className) td.className = className;

  return td;
}

function createActionButton(label, className, callback) {
  const button = document.createElement("button");

  button.type = "button";
  button.className = className;
  button.textContent = label;
  button.addEventListener("click", callback);

  return button;
}

function renderClubs() {
  if (!tableBody) return;

  tableBody.textContent = "";

  if (countEl) {
    countEl.textContent =
      `${clubs.length} ${clubs.length === 1 ? "club" : "clubs"}`;
  }

  if (clubs.length === 0) {
    const tr = document.createElement("tr");
    const td = createCell("No clubs found.");

    td.colSpan = 5;
    td.className = "table-placeholder";

    tr.appendChild(td);
    tableBody.appendChild(tr);
    return;
  }

  for (const club of clubs) {
    const tr = document.createElement("tr");

    tr.appendChild(
      createCell(club.club_name, "cell-strong")
    );

    tr.appendChild(
      createCell(club.faculty_incharge || "—")
    );

    tr.appendChild(
      createCell(club.description || "—", "cell-desc")
    );

    tr.appendChild(
      createCell(String(club.member_count ?? 0), "num-col")
    );

    const actionsTd = document.createElement("td");
    actionsTd.className = "actions-col";

    const actions = document.createElement("div");
    actions.className = "row-actions";

    actions.appendChild(
      createActionButton(
        "Edit",
        "btn btn-secondary btn-xs",
        () => openEditModal(club)
      )
    );

    actions.appendChild(
      createActionButton(
        "Members",
        "btn btn-secondary btn-xs",
        () => manageMembers(club)
      )
    );

    actions.appendChild(
      createActionButton(
        "Delete",
        "btn btn-danger-outline btn-xs",
        () => deleteClub(club)
      )
    );

    actionsTd.appendChild(actions);
    tr.appendChild(actionsTd);

    tableBody.appendChild(tr);
  }
}

async function loadClubs() {
  try {
    const response = await apiGet("/api/clubs");

    clubs = Array.isArray(response?.clubs)
      ? response.clubs
      : [];

    renderClubs();
  } catch (err) {
    if (err?.status === 401 || err?.status === 403) {
      window.location.replace(
        err.status === 401
          ? "/app?reason=session_expired"
          : "/app?reason=auth_required"
      );
      return;
    }

    showError(err?.message || "Unable to load clubs.");
  }
}

async function saveClub(event) {
  event.preventDefault();

  if (saving) return;

  clearMessages();
  modalError.hidden = true;

  const clubName = nameInput.value.trim();
  const faculty = facultyInput.value.trim();
  const description = descriptionInput.value.trim();

  if (!clubName) {
    showModalError("Club name is required.");
    nameInput.focus();
    return;
  }

  const payload = {
    club_name: clubName,
    faculty_incharge: faculty || null,
    description: description || null,
  };

  saving = true;
  saveBtn.disabled = true;
  closeBtn.disabled = true;
  cancelBtn.disabled = true;
  saveBtn.textContent = "Saving...";

  try {
    if (editingClubId === null) {
      await apiPost("/api/clubs", payload);
    } else {
      await apiPut(`/api/clubs/${editingClubId}`, payload);
    }

    const wasEditing = editingClubId !== null;

    saving = false;
    saveBtn.disabled = false;
    closeBtn.disabled = false;
    cancelBtn.disabled = false;

    closeModal();

    await loadClubs();

    showFeedback(
      wasEditing
        ? "Club updated successfully."
        : "Club created successfully."
    );
  } catch (err) {
    if (err?.status === 401 || err?.status === 403) {
      window.location.replace(
        err.status === 401
          ? "/app?reason=session_expired"
          : "/app?reason=auth_required"
      );
      return;
    }

    showModalError(err?.message || "Unable to save club.");

    saving = false;
    saveBtn.disabled = false;
    closeBtn.disabled = false;
    cancelBtn.disabled = false;

    saveBtn.textContent =
      editingClubId === null ? "Create Club" : "Save Changes";
  }
}

async function deleteClub(club) {
  const confirmed = window.confirm(
    `Delete the club "${club.club_name}"? This action cannot be undone.`
  );

  if (!confirmed) return;

  clearMessages();

  try {
    await apiDelete(`/api/clubs/${club.club_id}`);

    await loadClubs();
    showFeedback("Club deleted successfully.");
  } catch (err) {
    if (err?.status === 401 || err?.status === 403) {
      window.location.replace(
        err.status === 401
          ? "/app?reason=session_expired"
          : "/app?reason=auth_required"
      );
      return;
    }

    showError(err?.message || "Unable to delete club.");
  }
}

async function manageMembers(club) {
  try {
    const response = await apiGet(`/api/clubs/${club.club_id}`);

    const details = response?.club || response;
    const members = Array.isArray(response?.members)
      ? response.members
      : Array.isArray(details?.members)
        ? details.members
        : [];

    let message = `Members of ${club.club_name}:\n\n`;

    if (members.length === 0) {
      message += "No members currently assigned.\n";
    } else {
      members.forEach((member) => {
        message +=
          `${member.name || member.student_name || "Student"} ` +
          `| ID: ${member.student_id} ` +
          `| Role: ${member.role || "Member"}\n`;
      });
    }

    message +=
      "\nEnter a student ID to add a member, or press Cancel to close.";

    const studentId = window.prompt(message);

    if (studentId === null) return;

    if (!studentId.trim()) {
      window.alert("Please enter a valid student ID.");
      return;
    }

    const role = window.prompt(
      "Enter membership role: Member or Coordinator",
      "Member"
    );

    if (role === null) return;

    const cleanRole = role.trim();

    if (!["Member", "Coordinator"].includes(cleanRole)) {
      window.alert("Role must be Member or Coordinator.");
      return;
    }

    await apiPost(
      `/api/clubs/${club.club_id}/members`,
      {
        student_id: Number(studentId),
        role: cleanRole,
      }
    );

    await loadClubs();
    showFeedback("Member added successfully.");
  } catch (err) {
    if (err?.status === 401 || err?.status === 403) {
      window.location.replace(
        err.status === 401
          ? "/app?reason=session_expired"
          : "/app?reason=auth_required"
      );
      return;
    }

    showError(err?.message || "Unable to manage club members.");
  }
}

if (addBtn) {
  addBtn.addEventListener("click", openCreateModal);
}

if (form) {
  form.addEventListener("submit", saveClub);
}

if (closeBtn) {
  closeBtn.addEventListener("click", closeModal);
}

if (cancelBtn) {
  cancelBtn.addEventListener("click", closeModal);
}

if (modal) {
  modal.addEventListener("click", (event) => {
    if (event.target === modal) closeModal();
  });
}

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && modal && !modal.hidden) {
    closeModal();
  }
});

loadClubs();
