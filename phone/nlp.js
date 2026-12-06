var NLP_WORD = /[a-z0-9ऀ-ॿ]+/g;
var NLP_CHAR_N = [3, 4];

function nlpWords(text) {
  return text.normalize("NFC").toLowerCase().match(NLP_WORD) || [];
}

function nlpAnalyze(text) {
  var ws = nlpWords(text);
  var tokens = [];
  var i, n, k;
  for (i = 0; i < ws.length; i++) tokens.push("w:" + ws[i]);
  for (i = 0; i + 1 < ws.length; i++) tokens.push("b:" + ws[i] + " " + ws[i + 1]);
  for (i = 0; i < ws.length; i++) {
    var padded = " " + ws[i] + " ";
    for (k = 0; k < NLP_CHAR_N.length; k++) {
      n = NLP_CHAR_N[k];
      for (var j = 0; j + n <= padded.length; j++) tokens.push("c:" + padded.slice(j, j + n));
    }
  }
  return tokens;
}

function nlpVectorize(model, text) {
  var counts = {};
  var tokens = nlpAnalyze(text);
  for (var i = 0; i < tokens.length; i++) {
    var idx = model.vocab[tokens[i]];
    if (idx !== undefined) counts[idx] = (counts[idx] || 0) + 1;
  }
  var vec = {};
  var norm = 0;
  for (var key in counts) {
    var v = (1 + Math.log(counts[key])) * model.idf[key];
    vec[key] = v;
    norm += v * v;
  }
  norm = Math.sqrt(norm);
  if (norm > 0) for (var k2 in vec) vec[k2] = vec[k2] / norm;
  return vec;
}

function nlpSoftmax(z) {
  var top = Math.max.apply(null, z);
  var e = z.map(function (v) { return Math.exp(v - top); });
  var total = e.reduce(function (a, b) { return a + b; }, 0);
  return e.map(function (v) { return v / total; });
}

function nlpPrepare(model) {
  for (var name in model.fields) {
    model.fields[name].rows.forEach(function (row) {
      row.lookup = {};
      for (var i = 0; i < row.idx.length; i++) row.lookup[row.idx[i]] = row.w[i];
    });
  }
  return model;
}

function nlpFieldProbs(model, name, vec) {
  var f = model.fields[name];
  var z = f.rows.map(function (row, r) {
    var s = f.intercept[r];
    for (var key in vec) {
      var w = row.lookup[key];
      if (w !== undefined) s += vec[key] * w;
    }
    return s;
  });
  return nlpSoftmax(z);
}

function nlpTriage(model, x) {
  var total = [0, 0, 0];
  for (var t = 0; t < model.forest.length; t++) {
    var tree = model.forest[t];
    var node = 0;
    while (tree.left[node] !== -1) {
      node = Math.fround(x[tree.feature[node]]) <= tree.threshold[node] ? tree.left[node] : tree.right[node];
    }
    for (var k = 0; k < 3; k++) total[k] += tree.value[node][k];
  }
  return total.map(function (v) { return v / model.forest.length; });
}

function nlpArgmax(a) {
  var best = 0;
  for (var i = 1; i < a.length; i++) if (a[i] > a[best]) best = i;
  return best;
}

function nlpUnderstand(model, text) {
  var vec = nlpVectorize(model, text);
  var out = {};
  var stacked = [];
  model.field_order.forEach(function (name) {
    var probs = nlpFieldProbs(model, name, vec);
    stacked = stacked.concat(probs);
    out[name] = nlpArgmax(probs);
  });
  var probs = nlpTriage(model, stacked);
  var predicted = nlpArgmax(probs);
  var confidence = Math.round(probs[predicted] * 15);
  var promoted = predicted !== 0 && confidence < model.threshold;
  out.model_priority = predicted;
  out.priority = promoted ? predicted - 1 : predicted;
  out.confidence = confidence;
  out.promoted = promoted;
  out.triage_probs = probs;
  out.known_words = Object.keys(vec).length;
  return out;
}

if (typeof module !== "undefined") module.exports = { nlpPrepare: nlpPrepare, nlpUnderstand: nlpUnderstand, nlpAnalyze: nlpAnalyze };
