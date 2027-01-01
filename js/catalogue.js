(function () {
  var q = document.getElementById("q");
  var cat = document.getElementById("cat");
  var cards = Array.prototype.slice.call(document.querySelectorAll("[data-listing]"));
  var count = document.getElementById("shown-count");
  if (!q || !cards.length) return;

  function apply() {
    var text = (q.value || "").trim().toLowerCase();
    var category = cat ? cat.value : "";
    var shown = 0;
    cards.forEach(function (card) {
      var hay = (card.getAttribute("data-q") || "").toLowerCase();
      var c = card.getAttribute("data-cat") || "";
      var ok = (!text || hay.indexOf(text) !== -1) && (!category || c === category);
      card.hidden = !ok;
      if (ok) shown += 1;
    });
    if (count) count.textContent = String(shown);
  }

  q.addEventListener("input", apply);
  if (cat) cat.addEventListener("change", apply);
  apply();
})();
