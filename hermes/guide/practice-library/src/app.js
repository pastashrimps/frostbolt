"use strict";
const shelf = library(initialTitles);
const entry = document.querySelector("#book");
const message = document.querySelector("#message");
let filter = "all";
function paint() {
  drawBooks(shelf, filter, id => {
    shelf.toggle(id);
    paint();
    const button = document.querySelector('[data-book="' + id + '"]') || document.querySelector('[data-view="' + filter + '"]');
    button.focus();
  });
}
document.querySelector("form").addEventListener("submit", event => {
  event.preventDefault();
  if (shelf.add(entry.value)) {
    message.textContent = "Added " + entry.value.trim() + ".";
    entry.value = "";
    filter = "all";
    paint();
  } else message.textContent = "Enter a title with at least one visible character.";
  entry.focus();
});
for (const button of document.querySelectorAll("[data-view]")) {
  button.addEventListener("click", () => {
    filter = button.dataset.view;
    message.textContent = "";
    paint();
  });
}
paint();
