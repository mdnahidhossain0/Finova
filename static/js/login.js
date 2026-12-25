/**
 * Finova sign-in and registration pages: avatar animation and show/hide
 * password controls.
 *
 * Password fields are only ever asked for their type and focus. This script
 * never reads what is typed into them: the avatar watches text and email
 * fields only. CSS in login.css does the animating.
 */
(function () {
  "use strict";

  var form = document.querySelector("[data-auth-form]");
  var avatar = document.querySelector("[data-login-avatar]");
  if (!form || !avatar) return;

  var WRAP = "[data-password-wrap]";
  var passwordWraps = Array.prototype.slice.call(form.querySelectorAll(WRAP));
  var watchedFields = Array.prototype.filter.call(form.querySelectorAll("input"), function (input) {
    return (input.type === "text" || input.type === "email") && !input.closest(WRAP);
  });
  var svg = avatar.querySelector("svg");
  var reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  var measure = document.createElement("canvas").getContext("2d");

  function part(selector) { return avatar.querySelector(selector); }

  var parts = {
    eyeL: part(".la-eye-l"), eyeR: part(".la-eye-r"), nose: part(".la-nose"),
    mouth: part(".la-mouth"), chin: part(".la-chin"), face: part(".la-face"),
    brow: part(".la-brow"), hair: part(".la-hair"),
    outerEarL: part(".la-ear-l .la-outer-ear"), outerEarR: part(".la-ear-r .la-outer-ear"),
    earHairL: part(".la-ear-l .la-ear-hair"), earHairR: part(".la-ear-r .la-ear-hair")
  };

  var EYE_REACH = { x: 20, y: 10 };
  var FEATURE_REACH = { x: 23, y: 10 };
  var EYE_SCALE = { small: 1, medium: 0.85, large: 0.65 };
  var eyeOffset = { left: [0, 0], right: [0, 0] };
  var frame = 0;

  function px(value) { return value.toFixed(2) + "px"; }
  function move(x, y) { return "translate(" + px(x) + ", " + px(y) + ")"; }

  function isWatched(element) { return watchedFields.indexOf(element) !== -1; }

  function drawEyes() {
    var scale = " scale(" + EYE_SCALE[avatar.dataset.mouth] + ")";
    parts.eyeL.style.transform = move(eyeOffset.left[0], eyeOffset.left[1]) + scale;
    parts.eyeR.style.transform = move(eyeOffset.right[0], eyeOffset.right[1]) + scale;
  }

  /* Horizontal position of the caret in a watched field, in viewport pixels.
     Email inputs do not report a caret, so the end of the text stands in. */
  function caretX(field) {
    var style = window.getComputedStyle(field);
    var box = field.getBoundingClientRect();
    var caret = field.selectionEnd === null ? field.value.length : field.selectionEnd;
    var text = field.value.slice(0, caret);
    var width = text.length * parseFloat(style.fontSize) * 0.55;
    if (measure) {
      measure.font = [style.fontStyle, style.fontWeight, style.fontSize, style.fontFamily].join(" ");
      width = measure.measureText(text).width;
    }
    var left = box.left + parseFloat(style.borderLeftWidth) + parseFloat(style.paddingLeft);
    return Math.min(box.right, Math.max(box.left, left + width - field.scrollLeft));
  }

  function lookAtCaret() {
    frame = 0;
    var field = document.activeElement;
    if (reducedMotion.matches || !isWatched(field)) return;
    var view = svg.getBoundingClientRect();
    if (!view.width) return;
    var box = field.getBoundingClientRect();
    var unit = 200 / view.width;
    var targetX = (caretX(field) - view.left) * unit;
    var targetY = (box.top + box.height / 2 - view.top) * unit;

    function angleFrom(x, y) { return Math.atan2(y - targetY, x - targetX); }

    var left = angleFrom(84, 76);
    var right = angleFrom(113, 76);
    var nose = angleFrom(97, 81);
    var mouth = angleFrom(100, 100);
    var mouthX = Math.cos(mouth) * FEATURE_REACH.x;
    var mouthY = Math.sin(mouth) * FEATURE_REACH.y;
    var tilt = Math.cos(mouth) * 6;
    var chinScale = 1 - (100 - targetX) * 0.0015;
    if (chinScale > 1) chinScale = 2 - chinScale;
    var faceX = mouthX * 0.3;
    var faceY = mouthY * 0.4;
    var earX = Math.cos(mouth) * 4;
    var earY = Math.cos(mouth) * 5;

    eyeOffset.left = [-Math.cos(left) * EYE_REACH.x, -Math.sin(left) * EYE_REACH.y];
    eyeOffset.right = [-Math.cos(right) * EYE_REACH.x, -Math.sin(right) * EYE_REACH.y];
    drawEyes();
    parts.nose.style.transform = move(-Math.cos(nose) * FEATURE_REACH.x, -Math.sin(nose) * FEATURE_REACH.y) + " rotate(" + tilt.toFixed(2) + "deg)";
    parts.mouth.style.transform = move(-mouthX, -mouthY) + " rotate(" + tilt.toFixed(2) + "deg)";
    parts.chin.style.transform = move(-mouthX * 0.8, -mouthY * 0.5) + " scaleY(" + chinScale.toFixed(3) + ")";
    parts.face.style.transform = move(-faceX, -faceY) + " skewX(" + (-Math.cos(mouth) * 5).toFixed(2) + "deg)";
    parts.brow.style.transform = move(-faceX, -faceY) + " skewX(" + (-Math.cos(mouth) * 25).toFixed(2) + "deg)";
    parts.outerEarL.style.transform = move(earX, -earY);
    parts.outerEarR.style.transform = move(earX, earY);
    parts.earHairL.style.transform = move(-earX, -earY);
    parts.earHairR.style.transform = move(-earX, earY);
    parts.hair.style.transform = move(Math.cos(mouth) * 6, 0) + " scaleY(1.2)";
  }

  function scheduleLook() {
    if (!frame) frame = window.requestAnimationFrame(lookAtCaret);
  }

  function resetFace() {
    eyeOffset.left = [0, 0];
    eyeOffset.right = [0, 0];
    Object.keys(parts).forEach(function (name) { parts[name].style.transform = ""; });
    drawEyes();
  }

  /* The mouth opens as the watched field fills, and widens once it holds an @. */
  function updateMouth(field) {
    var value = field ? field.value : "";
    avatar.dataset.mouth = !value ? "small" : value.indexOf("@") === -1 ? "medium" : "large";
    drawEyes();
  }

  function passwordInput(wrap) { return wrap.querySelector("input"); }
  function toggleFor(wrap) { return wrap.querySelector("[data-password-toggle]"); }

  /* Cover the eyes while focus is inside a password field that is hiding its contents. */
  function shouldCover(element) {
    var wrap = element && element.closest ? element.closest(WRAP) : null;
    return Boolean(wrap) && passwordInput(wrap).type === "password";
  }

  function setCovered(covered) {
    avatar.dataset.cover = covered ? "true" : "false";
  }

  function setRevealed(wrap, revealed) {
    var toggle = toggleFor(wrap);
    passwordInput(wrap).type = revealed ? "text" : "password";
    if (!toggle) return;
    toggle.dataset.revealed = revealed ? "true" : "false";
    toggle.setAttribute("aria-label", revealed ? toggle.dataset.hideLabel : toggle.dataset.showLabel);
  }

  function concealAll() {
    passwordWraps.forEach(function (wrap) { setRevealed(wrap, false); });
  }

  watchedFields.forEach(function (field) {
    field.addEventListener("focus", function () { updateMouth(field); scheduleLook(); });
    field.addEventListener("click", scheduleLook);
    field.addEventListener("keyup", scheduleLook);
    field.addEventListener("input", function () { updateMouth(field); scheduleLook(); });
    field.addEventListener("change", function () { updateMouth(field); });
    field.addEventListener("blur", resetFace);
  });

  passwordWraps.forEach(function (wrap) {
    var toggle = toggleFor(wrap);
    wrap.addEventListener("focusin", function (event) { setCovered(shouldCover(event.target)); });
    wrap.addEventListener("focusout", function (event) { setCovered(shouldCover(event.relatedTarget)); });
    if (!toggle) return;
    toggle.hidden = false;
    /* A mouse press must not pull focus out of the password field. */
    toggle.addEventListener("mousedown", function (event) { event.preventDefault(); });
    toggle.addEventListener("click", function () {
      setRevealed(wrap, passwordInput(wrap).type === "password");
      setCovered(shouldCover(document.activeElement));
    });
  });

  /* Never submit, or leave behind, a field that is showing its contents. */
  form.addEventListener("submit", concealAll);
  window.addEventListener("pagehide", concealAll);

  reducedMotion.addEventListener("change", function () {
    if (reducedMotion.matches) resetFace();
    else scheduleLook();
  });

  /* Match the avatar to whatever has focus. app.js may move focus to the first
     invalid field after this script runs, and a window without focus fires no
     focus events, so this also runs after load and when the window is focused. */
  function syncToFocus() {
    var focused = document.activeElement;
    updateMouth(isWatched(focused) ? focused : watchedFields[0]);
    setCovered(shouldCover(focused));
    scheduleLook();
  }

  document.addEventListener("DOMContentLoaded", syncToFocus);
  window.addEventListener("focus", syncToFocus);
  syncToFocus();
})();
