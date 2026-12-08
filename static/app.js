// Small progressive enhancements (no framework, works offline).
document.addEventListener("DOMContentLoaded", () => {
  // Integration overlay: shows what the agent does while the server processes the batch.
  document.querySelectorAll("form[data-integrate]").forEach((f) => {
    f.addEventListener("submit", () => {
      const ov = document.getElementById("overlay");
      if (!ov) return;
      ov.classList.add("on");
      const items = ov.querySelectorAll("li");
      let i = 0;
      const tick = () => {
        items.forEach((li, j) => { li.classList.toggle("on", j === i); li.classList.toggle("done", j < i); });
        i = Math.min(i + 1, items.length - 1);
      };
      tick();
      setInterval(tick, 380);
    });
  });
  // Confirm destructive actions.
  document.querySelectorAll("[data-confirm]").forEach((el) => {
    el.addEventListener("submit", (e) => { if (!confirm(el.dataset.confirm)) e.preventDefault(); });
  });
  // Clickable rows.
  document.querySelectorAll("tr[data-href]").forEach((tr) => {
    tr.classList.add("click");
    tr.addEventListener("click", (e) => { if (!e.target.closest("a,button,form,input,select")) location.href = tr.dataset.href; });
  });
  // Search playground: highlight the same product in every column.
  document.querySelectorAll(".rank li[data-pid]").forEach((li) => {
    const pid = li.dataset.pid;
    li.addEventListener("mouseenter", () => document.querySelectorAll(`.rank li[data-pid="${pid}"]`).forEach((x) => x.classList.add("hl")));
    li.addEventListener("mouseleave", () => document.querySelectorAll(".rank li.hl").forEach((x) => x.classList.remove("hl")));
  });
  // Catalogue: apply the suggested description into the form.
  const sug = document.getElementById("apply-suggestion");
  if (sug) sug.addEventListener("click", () => {
    document.getElementById("f-name").value = sug.dataset.name;
    document.getElementById("f-description").value = sug.dataset.description;
    document.getElementById("f-description").focus();
  });
  // Example query chips.
  document.querySelectorAll("[data-example]").forEach((b) => b.addEventListener("click", () => {
    const q = document.getElementById("q"); q.value = b.dataset.example; q.form.submit();
  }));
  // Open the requested line.
  const target = document.querySelector("details.line[data-open]");
  if (target) { target.open = true; target.scrollIntoView({ block: "center" }); }
});
