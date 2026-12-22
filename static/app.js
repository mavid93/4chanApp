// Theme switch, reply hover preview, ticked-comment counter,
// enlarging pictures in place and confirming deletes.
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

function showMessage(link, text) {
  const note = document.createElement("div");
  note.className = "muted missing";
  note.textContent = text;
  link.parentElement.querySelector(".missing")?.remove();
  link.after(note);
}

function toggleVideo(link) {
  const open = link.parentElement.querySelector(".player");
  if (open) {
    open.remove();
    return;
  }
  const player = document.createElement("div");
  player.className = "player";
  const video = document.createElement("video");
  video.controls = true;
  video.autoplay = true;
  video.loop = true;
  video.src = link.href;
  video.addEventListener("error", () => showMessage(link, "This video is no longer available."));
  const close = document.createElement("button");
  close.type = "button";
  close.className = "quiet";
  close.textContent = "Close video";
  close.addEventListener("click", () => player.remove());
  player.append(video, close);
  link.after(player);
}

function togglePicture(link) {
  const image = link.querySelector("img");
  if (image.classList.contains("expanded")) {
    image.classList.remove("expanded");
    image.src = image.dataset.thumb;
    return;
  }
  image.dataset.thumb ||= image.getAttribute("src");
  image.classList.add("expanded");
  image.referrerPolicy = "no-referrer";
  image.onerror = () => {
    image.onerror = null;
    image.classList.remove("expanded");
    image.src = image.dataset.thumb;
    showMessage(link, "The full picture is no longer available.");
  };
  image.src = link.href;
}

document.addEventListener("click", (event) => {
  const link = event.target.closest("a.pic");
  // Ctrl, Shift or Cmd click still opens a new tab
  if (!link || event.ctrlKey || event.metaKey || event.shiftKey) return;
  if (/\.(webm|mp4)$/i.test(link.pathname)) {
    event.preventDefault();
    toggleVideo(link);
  } else if (/\.(jpe?g|png|gif)$/i.test(link.pathname)) {
    event.preventDefault();
    togglePicture(link);
  }
});

document.addEventListener("submit", (event) => {
  const question = event.target.dataset.confirm;
  if (question && !confirm(question)) event.preventDefault();
});

document.addEventListener("change", (event) => {
  if (event.target.name !== "post") return;
  const ticked = document.querySelectorAll('input[name="post"]:checked').length;
  document.getElementById("count").textContent = ticked ? `(${ticked})` : "";
});
