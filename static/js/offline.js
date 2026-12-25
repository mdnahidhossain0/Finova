/* Offline fallback page: reload the requested page once the network returns. */
(function () {
  "use strict";
  window.addEventListener("online", function () { window.location.reload(); });
})();
