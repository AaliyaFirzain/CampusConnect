
import {
    getCurrentUser,
    login
} from "/static/js/api.js";

const loginForm = document.getElementById("login-form");
const emailInput = document.getElementById("email");
const passwordInput = document.getElementById("password");
const loginButton = document.getElementById("login-button");
const errorMessage = document.getElementById("error-message");
const togglePassword = document.getElementById("toggle-password");

function showError(message) {
    errorMessage.textContent = message;
    errorMessage.hidden = false;
}

function clearError() {
    errorMessage.textContent = "";
    errorMessage.hidden = true;
}

function redirectByRole(role) {
    const dashboards = {
        student: "/app/student",
        organizer: "/app/organizer",
        admin: "/app/admin"
    };

    const destination = dashboards[role];

    if (!destination) {
        showError("Your account has an unrecognized role.");
        return;
    }

    window.location.href = destination;
}

togglePassword.addEventListener("click", () => {
    const isPassword = passwordInput.type === "password";

    passwordInput.type = isPassword ? "text" : "password";
    togglePassword.textContent = isPassword ? "Hide" : "Show";
});

loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearError();

    const email = emailInput.value.trim().toLowerCase();
    const password = passwordInput.value;

    if (!email || !password) {
        showError("Please enter your email and password.");
        return;
    }

    loginButton.disabled = true;
    loginButton.textContent = "Signing in...";

    try {
        const response = await login(email, password);

        if (!response || !response.user || !response.user.role) {
            throw new Error("Unexpected login response. Please try again.");
        }

        redirectByRole(response.user.role);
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

        if (response && response.user && response.user.role) {
            redirectByRole(response.user.role);
        }
    } catch (error) {
        // No active session: remain on the login page.
    }
}

checkExistingSession();

