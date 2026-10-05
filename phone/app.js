// Phone app logic: read GPS, pack the 16-byte frame (phone/frame.js), send it to the gateway.
// Old-browser safe (no async/await, optional catch, padStart): spare phones without
// internet never update Chrome.

var FIELDS = ["injury", "mobility", "people", "hazard", "needs"];
var DEMO_LOCATION = { lat: 30.4165, lon: 77.968 };   // fallback if GPS is unavailable
var codebook = null;

function $(id) { return document.getElementById(id); }

function showError(text) {
  $("result").innerHTML = '<span class="err"></span>';
  $("result").firstChild.textContent = text;
}

// Each phone needs a stable device id (0-1023) and a message counter (0-255).
function stored(key, makeDefault) {
  try {
    var v = localStorage.getItem(key);
    if (v === null) { v = String(makeDefault()); localStorage.setItem(key, v); }
    return Number(v);
  } catch (e) { return makeDefault(); }
}
var deviceId = stored("dm-device", function () { return Math.floor(Math.random() * 1024); });
function nextSeq() {
  var seq = (stored("dm-seq", function () { return 0; }) + 1) % 256;
  try { localStorage.setItem("dm-seq", String(seq)); } catch (e) {}
  return seq;
}

function fillSelect(id, labels) {
  var sel = $(id);
  for (var code = 0; code < labels.length; code++) sel.add(new Option(labels[code], code));
}

function currentChoice() {
  var msg = {};
  for (var i = 0; i < FIELDS.length; i++) msg[FIELDS[i]] = Number($(FIELDS[i]).value);
  return msg;
}

function updatePreview() {
  var c = currentChoice();
  var label = codebook.priority[triage(c.injury, c.mobility, codebook.injury_priority).priority];
  $("preview").innerHTML = 'This report will be sent as <span class="tag ' + label + '">' + label + "</span>";
}

function getLocation() {
  $("lat").value = DEMO_LOCATION.lat;
  $("lon").value = DEMO_LOCATION.lon;
  if (!navigator.geolocation) {
    $("gps").textContent = "GPS not available - using demo location (editable).";
    return;
  }
  navigator.geolocation.getCurrentPosition(
    function (pos) {
      $("lat").value = pos.coords.latitude.toFixed(6);
      $("lon").value = pos.coords.longitude.toFixed(6);
      $("gps").textContent = "GPS fix, accurate to about " + Math.round(pos.coords.accuracy) + " m.";
    },
    function (err) { $("gps").textContent = "GPS failed (" + err.message + ") - using demo location (editable)."; },
    { enableHighAccuracy: true, timeout: 15000 }
  );
}

function toHex(frame) {
  var parts = [];
  for (var i = 0; i < frame.length; i++) parts.push(("0" + frame[i].toString(16)).slice(-2));
  return parts.join(" ");
}

function send() {
  var msg = currentChoice();
  var t = triage(msg.injury, msg.mobility, codebook.injury_priority);
  var now = new Date();
  msg.device = deviceId;
  msg.seq = nextSeq();
  msg.hops = 0;
  msg.priority = t.priority;
  msg.confidence = t.confidence;
  msg.time = now.getUTCHours() * 60 + now.getUTCMinutes();
  msg.lat = Number($("lat").value);
  msg.lon = Number($("lon").value);

  var frame;
  try {
    frame = encodeFrame(msg);
  } catch (e) {
    showError("Could not build frame: " + e.message);
    return;
  }
  var hex = toHex(frame);

  $("send").disabled = true;
  fetch("/frame", {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream" },
    body: frame
  }).then(function (res) {
    return res.json().then(function (body) {
      var status = res.ok
        ? '<span class="ok">Delivered' + (body.duplicate ? " (duplicate ignored)" : "") + ".</span>"
        : '<span class="err">Rejected: ' + body.detail + "</span>";
      $("result").innerHTML = status + "<br>" + frame.length + " bytes sent (device " + deviceId +
        ", seq " + msg.seq + '):<br><span class="hex">' + hex + "</span>";
    });
  }).catch(function () {
    showError("Gateway unreachable - is the phone on the laptop's hotspot?");
  }).then(function () {
    $("send").disabled = false;
  });
}

function init() {
  if (!window.fetch || !window.Uint8Array) {
    $("preview").textContent = "This browser is too old. Update Chrome or use another phone.";
    return;
  }
  fetch("/codebook").then(function (res) { return res.json(); }).then(function (cb) {
    codebook = cb;
    for (var i = 0; i < FIELDS.length; i++) {
      fillSelect(FIELDS[i], codebook[FIELDS[i]]);
      $(FIELDS[i]).addEventListener("change", updatePreview);
    }
    $("send").addEventListener("click", send);
    $("send").disabled = false;
    updatePreview();
    getLocation();
  }).catch(function () {
    $("preview").textContent = "Cannot reach the gateway.";
  });
}

init();
