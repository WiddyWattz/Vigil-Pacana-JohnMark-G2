document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".toast").forEach((toast) => {
    const hide = () => { toast.classList.add("hide"); setTimeout(() => toast.remove(), 260); };
    toast.querySelector(".toast-close")?.addEventListener("click", hide);
    setTimeout(hide, 5000);
  });

  const toggle = document.querySelector("[data-sidebar-toggle]");
  const sidebar = document.querySelector(".sidebar");
  toggle?.addEventListener("click", () => {
    const open = sidebar.classList.toggle("open");
    toggle.setAttribute("aria-expanded", open);
  });

  const photoInput = document.querySelector("#id_profile_photo");
  const preview = document.querySelector("[data-photo-preview]");
  photoInput?.addEventListener("change", () => {
    const file = photoInput.files[0];
    if (!file || !preview) return;
    preview.innerHTML = "";
    const img = document.createElement("img");
    img.src = URL.createObjectURL(file);
    img.alt = "New profile photo preview";
    preview.appendChild(img);
  });
});
