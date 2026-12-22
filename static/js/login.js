import { getCurrentUser, login, logout } from "/static/js/api.js";

const loginForm = document.getElementById("login-form");
const emailInput = document.getElementById("email");
const passwordInput = document.getElementById("password");
const loginButton = document.getElementById("login-button");
const errorMessage = document.getElementById("error-message");
const togglePassword = document.getElementById("toggle-password");
const selectedRole = loginForm.dataset.selectedRole;

function showError(message) {
    errorMessage.textContent = message;
    errorMessage.hidden = false;
}

function clearError() {
    errorMessage.textContent = "";
    errorMessage.hidden = true;
}

function redirectByRole(role) {
    const dashboards = { student: "/app/student", admin: "/app/admin", organizer: "/app/organizer" };
    if (dashboards[role]) window.location.href = dashboards[role];
    else showError("Your account has an unrecognized role.");
}

togglePassword.addEventListener("click", () => {
    const show = passwordInput.type === "password";
    passwordInput.type = show ? "text" : "password";
    togglePassword.textContent = show ? "Hide" : "Show";
});

loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearError();
    const email = emailInput.value.trim().toLowerCase();
    const password = passwordInput.value;
    if (!email || !password) return showError("Please enter your email and password.");

    loginButton.disabled = true;
    loginButton.textContent = "Signing in...";
    try {
        const response = await login(email, password);
        const actualRole = response?.user?.role;
        if (!actualRole) throw new Error("Unexpected login response. Please try again.");
        if (actualRole !== selectedRole) {
            await logout();
            showError(`These credentials are for the ${actualRole} portal. Please select the correct portal.`);
            return;
        }
        redirectByRole(actualRole);
    } catch (error) {
        showError(error.message || "Login failed. Please check your credentials.");
    } finally {
        loginButton.disabled = false;
        loginButton.textContent = "Sign In";
    }
});

async function checkExistingSession() {
    try {
        const response = await getCurrentUser();
        const role = response?.user?.role;
        if (role) {
            if (role === selectedRole) redirectByRole(role);
            else {
                await logout();
            }
        }
    } catch {
        // No active session: remain on the selected portal login page.
    }
}
checkExistingSession();
