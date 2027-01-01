"use strict";
// Iceblock counts adapter for the practice library. It loads only the local
// library implementation. Every check starts with a fresh reading list.
const assert = require("node:assert/strict");
const { library } = require("../src/library.js");
const checks = [
  function startsEmpty() {
    assert.deepEqual(library([]).count(), {total: 0, finished: 0});
  },
  function rejectsBlankTitles() {
    const books = library(["One"]);
    assert.equal(books.add("  \t  "), false);
    assert.equal(books.count().total, 1);
  },
  function trimsEdges() {
    const books = library([]);
    assert.equal(books.add("  A  Tale  "), true);
    assert.equal(books.visible("all")[0].title, "A  Tale");
  },
  function togglesOnlyTheChosenCopy() {
    const books = library(["Dune", "Dune"]);
    const copies = books.visible("all");
    assert.notEqual(copies[0].id, copies[1].id);
    books.toggle(copies[1].id);
    assert.deepEqual(books.visible("all").map(b => b.finished), [false, true]);
    assert.deepEqual(books.count(), {total: 2, finished: 1});
  },
  function filtersByProgress() {
    const books = library(["One", "Two"]);
    books.toggle(books.visible("all")[0].id);
    assert.deepEqual(books.visible("reading").map(b => b.title), ["Two"]);
    assert.deepEqual(books.visible("finished").map(b => b.title), ["One"]);
  },
  function togglesBack() {
    const books = library(["One"]);
    const id = books.visible("all")[0].id;
    books.toggle(id);
    books.toggle(id);
    assert.equal(books.visible("finished").length, 0);
    assert.equal(books.count().finished, 0);
  }
];
let passed = 0;
for (const check of checks) {
  try { check(); passed++; }
  catch (error) { console.error(check.name, error.message); }
}
console.log(JSON.stringify({passed, failed: checks.length - passed, skipped: 0}));
if (passed !== checks.length) process.exitCode = 1;
