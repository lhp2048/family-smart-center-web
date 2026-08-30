(function () {
  var el = document.getElementById('portalVersion');
  if (!el) return;
  fetch('/api/v1/portal/meta', { cache: 'no-store' })
    .then(function (res) {
      return res.json();
    })
    .then(function (body) {
      var version = body && body.data && body.data.portalVersion;
      if (!version) return;
      el.textContent = 'v' + version;
    })
    .catch(function () {});
})();
