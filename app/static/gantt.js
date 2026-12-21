// Сворачивание этапов проекта на диаграмме Ганта.
document.querySelectorAll(".gantt .toggle").forEach(function (button) {
  button.addEventListener("click", function () {
    var row = button.closest(".g-row");
    var open = button.getAttribute("aria-expanded") !== "true";
    button.setAttribute("aria-expanded", String(open));
    button.textContent = open ? "▾" : "▸";
    document.querySelectorAll('.g-row.stage[data-project="' + row.dataset.project + '"]').forEach(function (r) {
      r.hidden = !open;
    });
  });
});
