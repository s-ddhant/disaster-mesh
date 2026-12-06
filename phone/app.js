var FIELDS = ["injury", "mobility", "people", "hazard", "needs"];
var DEMO_LOCATION = { lat: 30.4165, lon: 77.968 };
var codebook = null;
var nlpModel = null;
var aiResult = null;

function $(id) { return document.getElementById(id); }

function showError(text) {
  $("result").innerHTML = '<span class="err"></span>';
  $("result").firstChild.textContent = text;
}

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

function sameAsAi(c) {
  if (!aiResult) return false;
  for (var i = 0; i < FIELDS.length; i++) if (c[FIELDS[i]] !== aiResult[FIELDS[i]]) return false;
  return true;
}

function decidePriority(c) {
  if (sameAsAi(c)) return { priority: aiResult.priority, confidence: aiResult.confidence, source: "ai" };
  var t = triage(c.injury, c.mobility, codebook.injury_priority);
  return { priority: t.priority, confidence: t.confidence, source: "rule" };
}

function updatePreview() {
  var c = currentChoice();
  var d = decidePriority(c);
  var label = codebook.priority[d.priority];
  var how = d.source === "ai"
    ? " (AI triage, confidence " + d.confidence + "/15" + (aiResult.promoted ? ", raised one level because the AI was unsure" : "") + ")"
    : " (rule from the menus)";
  $("preview").innerHTML = 'This report will be sent as <span class="tag ' + label + '">' + label + "</span>" + how;
}

function understandText() {
  var text = $("story").value.trim();
  if (!nlpModel || !text) return;
  var t0 = Date.now();
  var out = nlpUnderstand(nlpModel, text);
  aiResult = out;
  for (var i = 0; i < FIELDS.length; i++) $(FIELDS[i]).value = String(out[FIELDS[i]]);
  $("ai").textContent = out.known_words
    ? "Filled the form on this phone in " + (Date.now() - t0) + " ms. Check the menus below and correct anything wrong."
    : "Could not recognise those words - please use the menus below.";
  updatePreview();
}

function setupSpeech() {
  var Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Rec) { $("speak").textContent = "Speech not supported"; return; }
  $("speak").disabled = false;
  $("speak").addEventListener("click", function () {
    var rec = new Rec();
    rec.lang = /[\u0900-\u097f]/.test($("story").value) ? "hi-IN" : "en-IN";
    rec.interimResults = false;
    $("speak").textContent = "Listening...";
    rec.onresult = function (e) {
      $("story").value = ($("story").value + " " + e.results[0][0].transcript).trim();
      understandText();
    };
    rec.onend = function () { $("speak").textContent = "Speak"; };
    rec.onerror = function (e) { $("ai").textContent = "Speech failed (" + e.error + "). Please type instead."; };
    rec.start();
  });
}

function loadModel() {
  fetch("model.json").then(function (res) { return res.json(); }).then(function (m) {
    nlpModel = nlpPrepare(m);
    $("understand").disabled = false;
    $("ai").textContent = "Language model ready. It runs on this phone - your words are never sent, only the 16-byte code.";
  }).catch(function () {
    $("ai").textContent = "Language model unavailable - use the menus below.";
  });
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
  var t = decidePriority(msg);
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
    $("understand").addEventListener("click", understandText);
    setupSpeech();
    loadModel();
    $("send").disabled = false;
    updatePreview();
    getLocation();
  }).catch(function () {
    $("preview").textContent = "Cannot reach the gateway.";
  });
}

init();
