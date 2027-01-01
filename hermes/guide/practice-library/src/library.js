"use strict";
function library(initial) {
  let sequence = 0;
  const books = [];
  function add(input) {
    const title = input.trim();
    if (!title) return false;
    books.push({ id: ++sequence, title, finished: false });
    return true;
  }
  initial.forEach(add);
  return {
    add,
    toggle(id) {
      const book = books.find(b => b.id === id);
      if (book) book.finished = !book.finished;
    },
    visible(filter) {
      return books.filter(book => filter === "all" || book.finished === (filter === "finished"));
    },
    count() {
      return { total: books.length, finished: books.filter(book => book.finished).length };
    }
  };
}
if (typeof module !== "undefined" && module.exports) module.exports = { library };
