document.addEventListener("DOMContentLoaded", () => {
  const sidebar = document.querySelector("#app-sidebar");
  const sidebarToggle = document.querySelector("#sidebar-toggle");
  const sidebarScrim = document.querySelector("#sidebar-scrim");

  const setSidebarOpen = (open) => {
    if (!sidebar || !sidebarToggle || !sidebarScrim) return;
    sidebar.classList.toggle("sidebar-open", open);
    sidebarScrim.hidden = !open;
    sidebarToggle.setAttribute("aria-expanded", String(open));
    sidebarToggle.setAttribute("aria-label", open ? "Tutup navigasi" : "Buka navigasi");
    document.body.classList.toggle("nav-drawer-open", open);
    if (open) sidebar.querySelector(".side-link")?.focus();
  };

  sidebarToggle?.addEventListener("click", () => {
    setSidebarOpen(sidebarToggle.getAttribute("aria-expanded") !== "true");
  });
  sidebarScrim?.addEventListener("click", () => setSidebarOpen(false));
  sidebar?.querySelectorAll(".side-link").forEach((link) => {
    link.addEventListener("click", () => setSidebarOpen(false));
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && sidebar?.classList.contains("sidebar-open")) {
      setSidebarOpen(false);
      sidebarToggle?.focus();
    }
  });

  const confirmModalElement = document.querySelector("#confirm-modal");
  const confirmButton = document.querySelector("#confirm-modal-accept");
  const confirmMessage = document.querySelector("#confirm-modal-message");
  let pendingForm = null;
  const confirmModal = confirmModalElement && window.bootstrap
    ? window.bootstrap.Modal.getOrCreateInstance(confirmModalElement)
    : null;

  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (form.dataset.confirmed === "true") {
        delete form.dataset.confirmed;
        return;
      }
      event.preventDefault();
      if (!confirmModal || !confirmMessage) {
        if (window.confirm(form.dataset.confirm)) {
          form.dataset.confirmed = "true";
          form.requestSubmit();
        }
        return;
      }
      pendingForm = form;
      confirmMessage.textContent = form.dataset.confirm;
      confirmModal.show();
    });
  });

  confirmButton?.addEventListener("click", () => {
    if (!pendingForm) return;
    const form = pendingForm;
    pendingForm = null;
    form.dataset.confirmed = "true";
    confirmModal?.hide();
    form.requestSubmit();
  });
  confirmModalElement?.addEventListener("hidden.bs.modal", () => {
    pendingForm = null;
  });

  const filter = document.querySelector("#gantt-filter");
  if (filter) {
    filter.addEventListener("change", () => {
      document.querySelectorAll(".gantt-row[data-critical]").forEach((row) => {
        row.hidden = filter.value !== "all" && row.dataset.critical !== filter.value;
      });
    });
  }

  const pertForm = document.querySelector("[data-auto-submit]");
  pertForm?.querySelectorAll("input[name='target'], select[name='path']").forEach((field) => {
    field.addEventListener("change", () => pertForm.requestSubmit());
  });

  const distributionWrap = document.querySelector(".distribution-chart-wrap");
  const centerDistributionTarget = () => {
    if (!distributionWrap || window.innerWidth > 600) return;
    const svg = distributionWrap.querySelector(".distribution-svg");
    const marker = svg?.querySelector(".distribution-target");
    if (!svg || !marker || !svg.viewBox.baseVal.width) return;
    const scale = svg.getBoundingClientRect().width / svg.viewBox.baseVal.width;
    const targetX = Number(marker.getAttribute("x1")) * scale;
    const desiredScroll = targetX - distributionWrap.clientWidth * 0.7;
    distributionWrap.scrollLeft = Math.max(
      0,
      Math.min(desiredScroll, distributionWrap.scrollWidth - distributionWrap.clientWidth)
    );
  };
  centerDistributionTarget();
  window.addEventListener("resize", centerDistributionTarget, { passive: true });

  const filterRows = (input, rowSelector, statusSelector, emptyLabel) => {
    const scope = input.closest(".panel, .form-card, section") || document;
    const rows = Array.from(scope.querySelectorAll(rowSelector));
    const status = scope.querySelector(statusSelector);
    const apply = () => {
      const query = input.value.trim().toLowerCase();
      let visible = 0;
      rows.forEach((row) => {
        const text = (row.dataset.searchText || "").toLowerCase();
        const match = !query || text.includes(query);
        row.hidden = !match;
        if (match) visible += 1;
      });
      if (status) {
        status.textContent = query
          ? `${visible} dari ${rows.length} ${emptyLabel} cocok dengan “${input.value.trim()}”.`
          : "";
      }
    };
    input.addEventListener("input", apply);
    apply();
  };

  document.querySelectorAll("[data-activity-search]").forEach((input) => {
    filterRows(input, "tr[data-search-text]", "[data-search-status]", "aktivitas");
  });
  document.querySelectorAll("[data-project-search]").forEach((input) => {
    filterRows(input, "[data-project-search-text]", "[data-project-search-status]", "proyek");
  });

  const scenarioForm = document.querySelector("#scenario-form");
  document.querySelectorAll("[data-preset]").forEach((button) => {
    button.addEventListener("click", () => {
      if (!scenarioForm) return;
      let preset;
      try {
        preset = JSON.parse(button.dataset.preset);
      } catch {
        return;
      }
      const nameField = scenarioForm.querySelector("[data-scenario-name]");
      const descriptionField = scenarioForm.querySelector("[data-scenario-description]");
      if (nameField) nameField.value = preset.name;
      if (descriptionField) descriptionField.value = preset.description;

      scenarioForm.querySelectorAll("tr.preset-applied").forEach((row) => {
        row.classList.remove("preset-applied");
      });
      const row = scenarioForm.querySelector(
        `tr[data-activity-code="${CSS.escape(preset.code)}"]`
      );
      if (row) {
        row.classList.add("preset-applied");
        const setValue = (field, value) => {
          const input = row.querySelector(`[data-field="${field}"]`);
          if (input && value !== null && value !== undefined) input.value = value;
        };
        setValue("cpm", preset.duration);
        if (Array.isArray(preset.estimates)) {
          setValue("a", preset.estimates[0]);
          setValue("m", preset.estimates[1]);
          setValue("b", preset.estimates[2]);
        }
        row.scrollIntoView({ block: "center", behavior: "smooth" });
      }
      nameField?.focus({ preventScroll: true });
    });
  });

  document.querySelectorAll("[data-reset-baseline]").forEach((button) => {
    button.addEventListener("click", () => {
      const form = button.closest("form") || document;
      form.querySelectorAll("tr.preset-applied").forEach((row) => {
        row.classList.remove("preset-applied");
      });
      form.querySelectorAll("input[data-baseline]").forEach((input) => {
        input.value = input.dataset.baseline;
      });
    });
  });
});
