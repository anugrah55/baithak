// After a form that was not accepted, start at the first answer that needs work.
document.querySelector(".wrong :is(input, textarea, select)")?.focus();

// A double tap must not save the same notes twice.
document.addEventListener("submit", (event) => {
  if (event.target.dataset.sent) event.preventDefault();
  event.target.dataset.sent = "yes";
});

// If Baithak is closed while a page waits for it, say so instead of waiting for ever.
const gone = (hidden) => () => { document.getElementById("gone").hidden = hidden; };
document.addEventListener("htmx:sendError", gone(false));
document.addEventListener("htmx:afterOnLoad", gone(true));
