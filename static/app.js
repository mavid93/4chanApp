// Theme switch, reply hover preview and the ticked-comment counter.
const root = document.documentElement;
const preferred = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
root.dataset.theme = localStorage.getItem("theme") || preferred;

document.getElementById("theme").addEventListener("click", () => {
  root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
  localStorage.setItem("theme", root.dataset.theme);
});

let preview = null;

function closePreview() {
  preview?.remove();
  preview = null;
}

document.addEventListener("mouseover", (event) => {
  const link = event.target.closest("a.ref");
  if (!link) return;
  const post = document.getElementById(link.hash.slice(1));
  if (!post) return;
  closePreview();
  preview = post.cloneNode(true);
  preview.removeAttribute("id");
  preview.querySelectorAll("input").forEach((input) => input.remove());
  preview.classList.add("preview");
  document.body.append(preview);
  const box = link.getBoundingClientRect();
  preview.style.top = `${box.bottom + scrollY + 6}px`;
  preview.style.left = `${Math.max(8, Math.min(box.left, innerWidth - preview.offsetWidth - 24))}px`;
});

document.addEventListener("mouseout", (event) => {
  if (event.target.closest("a.ref")) closePreview();
});

document.addEventListener("change", (event) => {
  if (event.target.name !== "post") return;
  const ticked = document.querySelectorAll('input[name="post"]:checked').length;
  document.getElementById("count").textContent = ticked ? `(${ticked})` : "";
});
