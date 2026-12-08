/* RailReserve AI — Minimal Client Interactions */

document.addEventListener("DOMContentLoaded", () => {
  if (window.lucide && typeof window.lucide.createIcons === "function") {
    window.lucide.createIcons();
  }

  // Interactive seat selection on booking page
  const seatButtons = document.querySelectorAll("[data-seat-select]");
  const preferredInput = document.getElementById("preferred_seat_id");
  const selectedLabel = document.getElementById("selected-seat-label");

  if (seatButtons.length && preferredInput) {
    seatButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        if (btn.classList.contains("booked") || btn.classList.contains("blocked")) {
          return;
        }
        const wasSelected = btn.classList.contains("selected");
        seatButtons.forEach((b) => b.classList.remove("selected"));
        if (wasSelected) {
          preferredInput.value = "";
          if (selectedLabel) selectedLabel.textContent = "Auto-assign best available";
        } else {
          btn.classList.add("selected");
          preferredInput.value = btn.getAttribute("data-seat-select") || "";
          if (selectedLabel) {
            selectedLabel.textContent = btn.getAttribute("data-seat-label") || "Selected seat";
          }
        }
      });
    });
  }

  // Swap source/destination stations in search form
  const swapBtn = document.getElementById("swap-stations-btn");
  if (swapBtn) {
    swapBtn.addEventListener("click", () => {
      const src = document.getElementById("source_id");
      const dst = document.getElementById("destination_id");
      if (src && dst) {
        const tmp = src.value;
        src.value = dst.value;
        dst.value = tmp;
      }
    });
  }
});
