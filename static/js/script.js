// MindDesk shared interactions and persistent theme handling.
(function () {
  "use strict";

  function applyTheme(isDark) {
    document.documentElement.classList.toggle("dark-mode", isDark);
    document.body.classList.toggle("dark-mode", isDark);
    const toggle = document.getElementById("themeToggle");
    if (!toggle) return;
    const icon = toggle.querySelector("i");
    const label = toggle.querySelector("span");
    if (icon) icon.className = isDark ? "fa-solid fa-sun" : "fa-solid fa-moon";
    if (label) label.textContent = isDark ? "Light" : "Dark";
    toggle.setAttribute("aria-pressed", String(isDark));
  }

  document.addEventListener("DOMContentLoaded", function () {
    let saved = "light";
    try { saved = localStorage.getItem("minddesk-theme") || "light"; } catch (_) {}
    applyTheme(saved === "dark");

    const themeToggle = document.getElementById("themeToggle");
    if (themeToggle) themeToggle.addEventListener("click", function () {
      const nextDark = !document.body.classList.contains("dark-mode");
      try { localStorage.setItem("minddesk-theme", nextDark ? "dark" : "light"); } catch (_) {}
      applyTheme(nextDark);
    });

    const greeting = document.querySelector("[data-local-greeting]");
    if (greeting) {
      const hour = new Date().getHours();
      greeting.textContent = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
    }

    const date = document.getElementById("dashboardDate");
    if (date) date.textContent = new Intl.DateTimeFormat(undefined, {
      weekday: "long", day: "numeric", month: "long"
    }).format(new Date());

    document.querySelectorAll("[data-modal-open]").forEach(trigger => {
      trigger.addEventListener("click", () => {
        const modal = document.getElementById(trigger.dataset.modalOpen);
        if (!modal) return;
        modal.classList.add("modal-visible");
        document.body.classList.add("modal-open");
        const input = modal.querySelector("input:not([type=hidden]), textarea, select");
        if (input) input.focus({preventScroll:true});
      });
    });

    document.querySelectorAll("[data-modal]").forEach(modal => {
      const close = () => {
        modal.classList.remove("modal-visible", "notes-modal-visible");
        document.body.classList.remove("modal-open");
      };
      modal.querySelectorAll("[data-modal-close], .dashboard-modal-overlay, .notes-modal-close").forEach(button => button.addEventListener("click", close));
      modal.addEventListener("click", event => { if (event.target === modal) close(); });
    });

    document.addEventListener("keydown", event => {
      if (event.key !== "Escape") return;
      document.querySelectorAll("[data-modal].modal-visible, [data-modal].notes-modal-visible").forEach(modal => {
        modal.classList.remove("modal-visible", "notes-modal-visible");
      });
      document.body.classList.remove("modal-open");
    });

    document.querySelectorAll(".flash-message").forEach(message => setTimeout(() => message.remove(), 4200));

    document.querySelectorAll(".goal-progress-fill, .dashboard-goal-progress-fill").forEach(bar => {
      const progress = Math.min(100, Math.max(0, Number(bar.dataset.progress) || 0));
      bar.style.width = progress + "%";
    });

    document.querySelectorAll(".toggle-password").forEach(button => button.addEventListener("click", () => {
      const input = document.getElementById(button.dataset.target);
      const icon = button.querySelector("i");
      if (!input) return;
      input.type = input.type === "password" ? "text" : "password";
      if (icon) icon.className = input.type === "password" ? "fa-solid fa-eye" : "fa-solid fa-eye-slash";
    }));

    const signupForm = document.querySelector(".auth-form");
    const confirmPassword = document.getElementById("confirm-password");
    // Apply the strong-password rules only to signup, never to existing logins.
    if (signupForm && confirmPassword) {
      signupForm.addEventListener("submit", event => {
        let valid = true;
        const showError = (id, message) => {
          const node = document.getElementById(id);
          if (node) {
            node.textContent = message;
            node.style.display = message ? "block" : "none";
          }
          if (message) valid = false;
        };
        const email = document.getElementById("email");
        const password = document.getElementById("password");
        // Match the browser's native type=email validation instead of a second regex.
        showError("email-error", email && email.value.trim() && !email.checkValidity() ? "Please enter a valid email address." : "");
        const strong = /^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[!@#$%^&*(),.?":{}|<>]).{8,128}$/;
        showError("password-error", password && !strong.test(password.value) ? "Use 8–128 characters with uppercase, lowercase, a number, and a special character." : "");
        showError("confirm-password-error", password && password.value !== confirmPassword.value ? "Passwords do not match." : "");
        if (!valid) event.preventDefault();
      });
      signupForm.addEventListener("input", event => {
        const target = event.target;
        if (!target || !target.id) return;
        const error = document.getElementById(target.id + "-error");
        if (error) {
          error.textContent = "";
          error.style.display = "none";
        }
        if ((target.id === "password" || target.id === "confirm-password") && confirmPassword.value) {
          const confirmError = document.getElementById("confirm-password-error");
          if (confirmError) {
            const message = document.getElementById("password").value === confirmPassword.value ? "" : "Passwords do not match.";
            confirmError.textContent = message;
            confirmError.style.display = message ? "block" : "none";
          }
        }
      });
    }
  });
})();
