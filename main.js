const menuToggle = document.getElementById("menuToggle");
const mainNav = document.getElementById("mainNav");
if (menuToggle && mainNav) menuToggle.addEventListener("click", () => mainNav.classList.toggle("open"));

const filters = [...document.querySelectorAll(".filter")];
const search = document.getElementById("newsSearch");
const cards = [...document.querySelectorAll(".news-card")];
const empty = document.getElementById("emptyState");
let activeFilter = "ALL";

function updateStories() {
  const query = (search?.value || "").trim().toLowerCase();
  let visible = 0;
  cards.forEach(card => {
    const categoryMatch = activeFilter === "ALL" || card.dataset.category === activeFilter;
    const textMatch = !query || card.dataset.title.includes(query) || card.textContent.toLowerCase().includes(query);
    const show = categoryMatch && textMatch;
    card.hidden = !show;
    if (show) visible++;
  });
  if (empty) empty.hidden = visible !== 0;
}
filters.forEach(button => button.addEventListener("click", () => {
  activeFilter = button.dataset.filter;
  filters.forEach(item => item.classList.toggle("active", item === button));
  updateStories();
}));
if (search) search.addEventListener("input", updateStories);
