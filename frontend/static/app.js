function addDays(iso, n) {
  const d = new Date(iso + "T00:00:00");
  d.setDate(d.getDate() + n);
  return d.toISOString().slice(0, 10);
}

// Keep check-out after check-in on every form that has both fields.
document.querySelectorAll("form").forEach((form) => {
  const cin = form.querySelector('[name="check_in"]');
  const cout = form.querySelector('[name="check_out"]');
  if (!cin || !cout) return;

  const sync = () => {
    if (!cin.value) return;
    const min = addDays(cin.value, 1);
    cout.min = min;
    if (!cout.value || cout.value < min) cout.value = min;
  };
  cin.addEventListener("change", sync);
  sync();
});

// Live price summary on the room page.
const box = document.querySelector("[data-price]");
if (box) {
  const price = parseFloat(box.dataset.price);
  const cin = document.querySelector('.booking [name="check_in"]');
  const cout = document.querySelector('.booking [name="check_out"]');
  const nightsEl = document.getElementById("calc-nights");
  const totalEl = document.getElementById("calc-total");

  const update = () => {
    const nights = Math.round((new Date(cout.value) - new Date(cin.value)) / 86400000);
    if (nights > 0) {
      nightsEl.textContent = `$${price.toFixed(0)} × ${nights} night${nights > 1 ? "s" : ""}`;
      totalEl.textContent = `$${(nights * price).toFixed(2)}`;
    } else {
      nightsEl.textContent = "Select dates";
      totalEl.textContent = "—";
    }
  };
  [cin, cout].forEach((el) => el.addEventListener("change", update));
  update();
}
