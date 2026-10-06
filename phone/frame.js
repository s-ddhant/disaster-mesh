var LAYOUT = [
  ["version", 2], ["device", 10], ["seq", 8], ["hops", 4],
  ["priority", 2], ["confidence", 4], ["injury", 4], ["mobility", 2],
  ["people", 3], ["hazard", 3], ["needs", 3], ["time", 11],
  ["lat", 24], ["lon", 25], ["reserved", 7]
];
var DATA_BYTES = 14;

function crc16(bytes, length) {
  var crc = 0xffff;
  for (var i = 0; i < length; i++) {
    crc ^= bytes[i] << 8;
    for (var k = 0; k < 8; k++) {
      crc = crc & 0x8000 ? ((crc << 1) ^ 0x1021) & 0xffff : (crc << 1) & 0xffff;
    }
  }
  return crc;
}

function latToSteps(lat) { return Math.round(((lat + 90) / 180) * (Math.pow(2, 24) - 1)); }
function lonToSteps(lon) { return Math.round(((lon + 180) / 360) * (Math.pow(2, 25) - 1)); }

function encodeFrame(msg) {
  var fields = { version: 0, reserved: 0 };
  for (var key in msg) fields[key] = msg[key];
  fields.lat = latToSteps(msg.lat);
  fields.lon = lonToSteps(msg.lon);

  var frame = new Uint8Array(DATA_BYTES + 2);
  var pos = 0;
  for (var f = 0; f < LAYOUT.length; f++) {
    var name = LAYOUT[f][0], width = LAYOUT[f][1];
    var number = fields[name];
    if (typeof number !== "number" || number % 1 !== 0 || number < 0 || number >= Math.pow(2, width)) {
      throw new Error(name + "=" + number + " does not fit in " + width + " bits");
    }
    for (var bit = width - 1; bit >= 0; bit--) {
      if (Math.floor(number / Math.pow(2, bit)) % 2) frame[pos >> 3] |= 0x80 >> (pos & 7);
      pos++;
    }
  }
  var crc = crc16(frame, DATA_BYTES);
  frame[DATA_BYTES] = crc >> 8;
  frame[DATA_BYTES + 1] = crc & 0xff;
  return frame;
}

function triage(injury, mobility, injuryPriorities) {
  var priority = injuryPriorities[injury];
  if (mobility === 2) priority = Math.max(0, priority - 1);
  return { priority: priority, confidence: 15 };
}

if (typeof module !== "undefined") module.exports = { encodeFrame: encodeFrame, crc16: crc16, triage: triage, LAYOUT: LAYOUT };
