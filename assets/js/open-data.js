/* Badge code picker on open-data.html: builds the embed snippet for the chosen company and style. */
(function () {
  "use strict";
  var box = document.querySelector(".badge-picker");
  if (!box) return;
  var site = box.getAttribute("data-site");
  var select = document.getElementById("badge-company");
  var code = document.getElementById("badge-code");
  var copy = document.getElementById("badge-copy");
  var status = document.getElementById("badge-status");

  function style() {
    var r = box.querySelector('input[name="badge-style"]:checked');
    return r ? r.value : "light";
  }
  function update() {
    code.value = '<a href="' + site + "alternatives.html#c-" + select.value + '">' +
      '<img src="' + site + "assets/badge/listed-" + style() + '.svg" alt="Listed on EU Tech Compass" width="200" height="44"></a>';
    status.textContent = "";
  }
  select.addEventListener("change", update);
  box.querySelectorAll('input[name="badge-style"]').forEach(function (r) { r.addEventListener("change", update); });
  copy.addEventListener("click", function () {
    code.select();
    var done = function () { status.textContent = box.getAttribute("data-copied"); };
    if (navigator.clipboard) navigator.clipboard.writeText(code.value).then(done, function () { document.execCommand("copy"); done(); });
    else { document.execCommand("copy"); done(); }
  });
  update();
})();
