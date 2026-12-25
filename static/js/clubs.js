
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

const membersModal = document.getElementById("club-members-modal");
const membersModalTitle = document.getElementById("club-members-modal-title");
const closeMembersBtn = document.getElementById("close-club-members-modal-btn");
const doneMembersBtn = document.getElementById("done-club-members-btn");
const membersFeedbackEl = document.getElementById("club-members-modal-feedback");
const membersErrorEl = document.getElementById("club-members-modal-error");
const memberForm = document.getElementById("club-member-form");
const memberStudentSelect = document.getElementById("club-member-student");
const memberRoleSelect = document.getElementById("club-member-role");
const addMemberBtn = document.getElementById("add-club-member-btn");
const membersCountEl = document.getElementById("club-members-modal-count");
const membersTableBody = document.getElementById("club-members-table-body");
const refreshBtn = document.getElementById("refresh-btn");

let clubs = [];
let editingClubId = null;
let saving = false;
let activeMembersClub = null;
let savingMembership = false;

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
      window.location.replace("/app");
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
    showError(err?.message || "Unable to delete club.");
  }
}

function redirectOnAuthError(err) {
  if (err?.status === 401 || err?.status === 403) {
    window.location.replace("/app");
    return true;
  }
  return false;
}

function showMembersFeedback(message) {
  if (!membersFeedbackEl || !membersErrorEl) return;
  membersFeedbackEl.textContent = message;
  membersFeedbackEl.hidden = false;
  membersErrorEl.hidden = true;
}

function showMembersError(message) {
  if (!membersErrorEl || !membersFeedbackEl) return;
  membersErrorEl.textContent = message;
  membersErrorEl.hidden = false;
  membersFeedbackEl.hidden = true;
}

function clearMembersMessages() {
  if (membersFeedbackEl) {
    membersFeedbackEl.textContent = "";
    membersFeedbackEl.hidden = true;
  }
  if (membersErrorEl) {
    membersErrorEl.textContent = "";
    membersErrorEl.hidden = true;
  }
}

function closeMembersModal() {
  if (savingMembership || !membersModal) return;

  membersModal.hidden = true;
  activeMembersClub = null;
  if (memberForm) memberForm.reset();
  clearMembersMessages();
}

function renderMemberStudentOptions(allStudents, currentMembers) {
  if (!memberStudentSelect) return;

  const existingIds = new Set(
    currentMembers.map((m) => Number(m.user_id ?? m.student_id))
  );
  const available = allStudents.filter(
    (s) => !existingIds.has(Number(s.user_id))
  );

  memberStudentSelect.textContent = "";

  if (allStudents.length === 0) {
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = "No registered students found";
    memberStudentSelect.appendChild(opt);
    memberStudentSelect.disabled = true;
    if (addMemberBtn) addMemberBtn.disabled = true;
    return;
  }

  if (available.length === 0) {
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = "All registered students are already members";
    memberStudentSelect.appendChild(opt);
    memberStudentSelect.disabled = true;
    if (addMemberBtn) addMemberBtn.disabled = true;
    return;
  }

  memberStudentSelect.disabled = false;
  if (addMemberBtn) addMemberBtn.disabled = false;

  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = "Select a student";
  memberStudentSelect.appendChild(placeholder);

  for (const student of available) {
    const opt = document.createElement("option");
    opt.value = String(student.user_id);
    const deptPart = student.department ? ` — ${student.department}` : "";
    const rollPart = student.roll_number ? `Roll: ${student.roll_number}` : `ID: ${student.user_id}`;
    opt.textContent = `${student.name} (${rollPart}${deptPart})`;
    memberStudentSelect.appendChild(opt);
  }
}

function renderClubMembersTable(club, currentMembers) {
  if (membersCountEl) {
    membersCountEl.textContent = `${currentMembers.length} ${
      currentMembers.length === 1 ? "member" : "members"
    }`;
  }

  if (!membersTableBody) return;
  membersTableBody.textContent = "";

  if (currentMembers.length === 0) {
    const tr = document.createElement("tr");
    const td = createCell("No members assigned to this club yet.");
    td.colSpan = 5;
    td.className = "table-placeholder";
    tr.appendChild(td);
    membersTableBody.appendChild(tr);
    return;
  }

  for (const member of currentMembers) {
    const studentId = Number(member.user_id ?? member.student_id);
    const currentRole = member.membership_role || member.role || "Member";
    const tr = document.createElement("tr");

    tr.appendChild(createCell(member.roll_number || "—", "cell-strong"));
    tr.appendChild(createCell(member.name || "Student", "cell-strong"));
    tr.appendChild(createCell(member.department || "—"));

    const roleTd = document.createElement("td");
    const roleSelect = document.createElement("select");
    roleSelect.className = "form-input inline-role-select";
    roleSelect.setAttribute(
      "aria-label",
      `Membership role for ${member.name || "student"}`
    );

    ["Member", "Coordinator"].forEach((roleName) => {
      const opt = document.createElement("option");
      opt.value = roleName;
      opt.textContent = roleName;
      if (roleName === currentRole) {
        opt.selected = true;
      }
      roleSelect.appendChild(opt);
    });

    roleSelect.addEventListener("change", () =>
      updateMemberRole(club, studentId, roleSelect.value, currentRole, roleSelect)
    );
    roleTd.appendChild(roleSelect);
    tr.appendChild(roleTd);

    const actionsTd = document.createElement("td");
    actionsTd.className = "actions-col";
    actionsTd.appendChild(
      createActionButton(
        "Remove",
        "btn btn-danger-outline btn-xs",
        () => removeMember(club, studentId, member.name || "this student")
      )
    );
    tr.appendChild(actionsTd);

    membersTableBody.appendChild(tr);
  }
}

async function refreshMembersModal(club) {
  const [clubRes, studentsRes] = await Promise.all([
    apiGet(`/api/clubs/${club.club_id}`),
    apiGet("/api/students"),
  ]);

  const details = clubRes?.club || clubRes;
  const currentMembers = Array.isArray(details?.members)
    ? details.members
    : Array.isArray(clubRes?.members)
      ? clubRes.members
      : [];
  const allStudents = Array.isArray(studentsRes?.students)
    ? studentsRes.students
    : [];

  renderMemberStudentOptions(allStudents, currentMembers);
  renderClubMembersTable(club, currentMembers);
}

async function manageMembers(club) {
  if (!membersModal) return;

  activeMembersClub = club;
  clearMembersMessages();

  if (membersModalTitle) {
    membersModalTitle.textContent = `Manage Members — ${club.club_name}`;
  }
  if (memberForm) {
    memberForm.reset();
  }
  if (membersTableBody) {
    membersTableBody.textContent = "";
    const tr = document.createElement("tr");
    const td = createCell("Loading members...");
    td.colSpan = 5;
    td.className = "table-placeholder";
    tr.appendChild(td);
    membersTableBody.appendChild(tr);
  }

  membersModal.hidden = false;

  try {
    await refreshMembersModal(club);
  } catch (err) {
    if (redirectOnAuthError(err)) return;
    showMembersError(err?.message || "Unable to load club members.");
  }
}

async function addMemberSubmit(event) {
  event.preventDefault();
  if (!activeMembersClub || savingMembership) return;

  clearMembersMessages();

  const rawStudentId = memberStudentSelect?.value || "";
  const selectedRole = memberRoleSelect?.value || "Member";

  if (!rawStudentId) {
    showMembersError("Please select a student to add.");
    memberStudentSelect?.focus();
    return;
  }

  const studentId = Number(rawStudentId);
  if (!Number.isSafeInteger(studentId) || studentId <= 0) {
    showMembersError("Please select a valid student.");
    return;
  }

  savingMembership = true;
  if (addMemberBtn) {
    addMemberBtn.disabled = true;
    addMemberBtn.textContent = "Adding...";
  }

  try {
    await apiPost(`/api/clubs/${activeMembersClub.club_id}/members`, {
      student_id: studentId,
      role: selectedRole,
    });

    savingMembership = false;
    if (addMemberBtn) {
      addMemberBtn.textContent = "Add Member";
    }

    await Promise.all([
      refreshMembersModal(activeMembersClub),
      loadClubs(),
    ]);
    showMembersFeedback("Member added successfully.");
  } catch (err) {
    savingMembership = false;
    if (addMemberBtn) {
      addMemberBtn.disabled = false;
      addMemberBtn.textContent = "Add Member";
    }

    if (redirectOnAuthError(err)) return;
    showMembersError(err?.message || "Unable to add club member.");
  }
}

async function updateMemberRole(club, studentId, newRole, previousRole, selectEl) {
  clearMembersMessages();
  selectEl.disabled = true;

  try {
    await apiPatch(`/api/clubs/${club.club_id}/members/${studentId}`, {
      role: newRole,
    });

    await Promise.all([
      refreshMembersModal(club),
      loadClubs(),
    ]);
    showMembersFeedback("Membership role updated.");
  } catch (err) {
    selectEl.value = previousRole;
    selectEl.disabled = false;

    if (redirectOnAuthError(err)) return;
    showMembersError(err?.message || "Unable to update membership role.");
  }
}

async function removeMember(club, studentId, studentName) {
  const confirmed = window.confirm(
    `Remove ${studentName} from "${club.club_name}"?`
  );
  if (!confirmed) return;

  clearMembersMessages();

  try {
    await apiDelete(`/api/clubs/${club.club_id}/members/${studentId}`);

    await Promise.all([
      refreshMembersModal(club),
      loadClubs(),
    ]);
    showMembersFeedback("Member removed from club.");
  } catch (err) {
    if (redirectOnAuthError(err)) return;
    showMembersError(err?.message || "Unable to remove club member.");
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
  if (event.key === "Escape") {
    if (modal && !modal.hidden) {
      closeModal();
    }
    if (membersModal && !membersModal.hidden) {
      closeMembersModal();
    }
  }
});

if (memberForm) {
  memberForm.addEventListener("submit", addMemberSubmit);
}

if (closeMembersBtn) {
  closeMembersBtn.addEventListener("click", closeMembersModal);
}

if (doneMembersBtn) {
  doneMembersBtn.addEventListener("click", closeMembersModal);
}

if (membersModal) {
  membersModal.addEventListener("click", (event) => {
    if (event.target === membersModal) closeMembersModal();
  });
}

if (refreshBtn) {
  refreshBtn.addEventListener("click", loadClubs);
}

loadClubs();
