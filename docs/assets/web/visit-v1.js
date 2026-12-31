// 누적 방문자: one browser is counted once per KST day ("visit"). Later that day the
// page only asks for the latest number ("visits"). Nothing else is sent.
(function () {
  var el = document.querySelector("[data-visit]");
  if (!el) return;
  var KEY = "visit";
  var today = new Date(Date.now() + 9 * 3600 * 1000).toISOString().slice(0, 10);
  var saved;
  function ok(n) { return Number.isInteger(n) && n > 0; }
  function show(n) {
    el.querySelector("b").textContent = n.toLocaleString("ko-KR");
    el.hidden = false;
  }
  try {
    saved = JSON.parse(localStorage.getItem(KEY)) || {};
    localStorage.setItem(KEY, JSON.stringify(saved));
  } catch (e) {
    return; // no storage: every page view would count, so do not count at all
  }
  var counted = saved.day === today;
  if (ok(saved.n)) show(saved.n); // until the latest number arrives
  fetch(el.getAttribute("data-visit"), {
    method: "POST",
    body: new URLSearchParams({ action: counted ? "visits" : "visit" }),
    redirect: "follow"
  })
    .then(function (r) { return r.json(); })
    .then(function (d) {
      if (!d || !ok(d.visits)) return;
      localStorage.setItem(KEY, JSON.stringify({ day: today, n: d.visits }));
      show(d.visits);
    })
    .catch(function () {}); // the saved number stays, or the line stays hidden
})();
