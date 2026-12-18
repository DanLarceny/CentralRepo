"use strict";

(() => {
  const storageKey = "sg-se-hub-theme";
  let theme = "light";
  try {
    const saved = localStorage.getItem(storageKey);
    if (saved === "light" || saved === "dark") theme = saved;
    else if (saved !== null) console.warn("Ignoring an unsupported saved colour theme:", saved);
  } catch (error) {
    if (!(error instanceof DOMException) || error.name !== "SecurityError") throw error;
    console.warn("Saved colour theme is unavailable; using light mode.", error);
  }
  document.documentElement.dataset.theme = theme;

  document.addEventListener("DOMContentLoaded", () => {
    const button = document.getElementById("toggle-theme");
    function applyTheme(value) {
      document.documentElement.dataset.theme = value;
      const label = value === "dark" ? "Switch to light mode" : "Switch to dark mode";
      button.setAttribute("aria-label", label);
      button.title = label;
    }
    applyTheme(theme);
    button.addEventListener("click", () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      applyTheme(next);
      try {
        localStorage.setItem(storageKey, next);
      } catch (error) {
        if (!(error instanceof DOMException) || !["SecurityError", "QuotaExceededError"].includes(error.name)) throw error;
        console.warn("Could not save your colour theme; this choice applies to this page only.", error);
      }
    });
  });
})();
