"use strict";
function drawBooks(shelf, view, toggle) {
  const items = shelf.visible(view);
  const { finished, total } = shelf.count();
  document.querySelector("#summary").textContent = finished + " of " + total + " finished";
  document.querySelector("#empty").hidden = items.length > 0;
  for (const btn of document.querySelectorAll("[data-view]")) {
    btn.setAttribute("aria-pressed", String(btn.dataset.view === view));
  }
  document.querySelector("#list").replaceChildren(...items.map(book => {
    const row = document.createElement("li");
    const name = document.createElement("span");
    name.textContent = book.title;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.dataset.book = String(book.id);
    btn.textContent = book.finished ? "Finished" : "Mark finished";
    btn.setAttribute("aria-label", "Finished · " + book.title);
    btn.setAttribute("aria-pressed", String(book.finished));
    btn.addEventListener("click", () => toggle(book.id));
    row.append(name, btn);
    return row;
  }));
}
