import json
import random
from pathlib import Path

from protocol.codebook import CANNOT_MOVE, GREEN, INJURY, RED

FIELDS = ["injury", "mobility", "people", "hazard", "needs", "cue"]
CUES = ["none", "severe", "mild"]
NONE_CUE, SEVERE, MILD = 0, 1, 2
NEVER_SOFTEN = {1, 11, 12}
LANG_WEIGHTS = {"en": 0.5, "hg": 0.3, "hi": 0.2}
DATA_DIR = Path(__file__).resolve().parent / "data"

INJURY_TEXT = {
    0: {"en": ["i am not hurt", "no injuries", "nobody is injured", "we are okay physically"],
        "hg": ["mujhe chot nahi lagi", "koi ghayal nahi hai", "hum theek hain"],
        "hi": ["मुझे चोट नहीं लगी", "कोई घायल नहीं है"]},
    1: {"en": ["he is not breathing properly", "she can't breathe", "choking on dust", "struggling to breathe"],
        "hg": ["saans nahi aa rahi", "dhool se dam ghut raha hai", "saans lene mein dikkat"],
        "hi": ["साँस नहीं आ रही", "धूल से दम घुट रहा है"]},
    2: {"en": ["bleeding heavily", "there is a lot of blood", "deep cut bleeding badly", "the blood won't stop"],
        "hg": ["bahut khoon beh raha hai", "khoon ruk nahi raha", "gehra kat gaya khoon nikal raha"],
        "hi": ["बहुत खून बह रहा है", "खून रुक नहीं रहा"]},
    3: {"en": ["hit my head", "head injury", "my head is bleeding", "got hit on the head"],
        "hg": ["sar pe chot lagi", "sir fat gaya", "sar par patthar gira"],
        "hi": ["सिर पर चोट लगी", "सिर फट गया"]},
    4: {"en": ["trapped under debris", "stuck under the rubble", "legs crushed under a wall", "pinned under concrete"],
        "hg": ["malbe ke neeche fase hain", "deewar ke neeche dab gaye", "mitti ke neeche fasa hu"],
        "hi": ["मलबे के नीचे फँसे हैं", "दीवार के नीचे दब गए"]},
    5: {"en": ["buried in snow", "covered by the avalanche", "stuck under the snow", "snow on top of us"],
        "hg": ["barf ke neeche dabe hain", "barf mein fas gaye", "avalanche mein dab gaye"],
        "hi": ["बर्फ के नीचे दबे हैं", "बर्फ में फँस गए"]},
    6: {"en": ["freezing cold", "can't stop shivering", "hypothermia", "body is numb from the cold"],
        "hg": ["bahut thand lag rahi hai", "thand se kaanp rahe hain", "thand se sharir sunn ho gaya"],
        "hi": ["बहुत ठंड लग रही है", "ठंड से काँप रहे हैं"]},
    7: {"en": ["chest pain", "i think it is a heart attack", "pain in my chest", "his heart is racing badly"],
        "hg": ["seene mein dard", "dil ka daura pada lagta hai", "chhati mein dard ho raha"],
        "hi": ["सीने में दर्द", "दिल का दौरा"]},
    8: {"en": ["badly burned", "burns on my arms", "got burnt by the fire", "serious burns"],
        "hg": ["buri tarah jal gaye", "aag se jal gaya", "haath jal gaye"],
        "hi": ["बुरी तरह जल गए", "आग से जल गया"]},
    9: {"en": ["broken leg", "my arm is fractured", "i think my ankle is broken", "a bone is broken"],
        "hg": ["pair toot gaya", "haddi toot gayi", "haath fracture ho gaya"],
        "hi": ["पैर टूट गया", "हड्डी टूट गई"]},
    10: {"en": ["neck injury", "hurt my back badly", "can't feel my legs", "spine injury"],
         "hg": ["gardan mein chot", "kamar mein bahut dard", "reedh ki haddi mein chot"],
         "hi": ["गर्दन में चोट", "रीढ़ की हड्डी में चोट"]},
    11: {"en": ["he is unconscious", "she fainted and won't wake up", "passed out", "he is not waking up"],
         "hg": ["behosh ho gaya", "hosh nahi aa raha", "uth nahi raha"],
         "hi": ["बेहोश हो गया", "होश नहीं आ रहा"]},
    12: {"en": ["his hand got cut off", "leg severed", "lost a finger", "a limb was cut off"],
         "hg": ["haath kat gaya", "pair kat gaya", "ungli kat gayi"],
         "hi": ["हाथ कट गया", "पैर कट गया"]},
    13: {"en": ["she is pregnant", "diabetic and need insulin", "asthma attack", "he needs his heart medicine"],
         "hg": ["garbhvati hai", "sugar ki dawai chahiye", "dama ka attack"],
         "hi": ["गर्भवती है", "दमा का दौरा"]},
    14: {"en": ["minor scratches", "small injuries only", "in shock but okay", "just bruises"],
         "hg": ["thodi si chot hai", "bas kharonch hai", "dar gaye hain par theek"],
         "hi": ["थोड़ी सी चोट है", "बस खरोंच है"]},
    15: {"en": ["someone is hurt", "injured but not sure how", "something is wrong with him", "he is hurt"],
         "hg": ["koi ghayal hai", "chot lagi hai pata nahi kaise", "kuch gadbad hai"],
         "hi": ["कोई घायल है", "चोट लगी है"]},
}

MOBILITY_TEXT = {
    0: {"en": ["i can walk", "we can walk out", "able to walk"],
        "hg": ["chal sakte hain", "chal paa raha hu"],
        "hi": ["चल सकते हैं", "चल पा रहे हैं"]},
    1: {"en": ["can crawl but not walk", "can move a little", "can't stand up"],
        "hg": ["ghisat sakte hain par chal nahi sakte", "thoda hil sakte hain"],
        "hi": ["थोड़ा हिल सकते हैं", "खड़े नहीं हो पा रहे"]},
    2: {"en": ["i can't move", "cannot move at all", "unable to move", "completely stuck and can't move"],
        "hg": ["hil nahi sakte", "bilkul hil nahi pa raha"],
        "hi": ["हिल नहीं सकते", "बिल्कुल हिल नहीं पा रहे"]},
}

PEOPLE_RANGES = {1: (1, 1), 2: (2, 2), 3: (3, 3), 4: (4, 5), 5: (6, 10), 6: (11, 20), 7: (21, 60)}
NUMBER_WORDS = {
    "en": ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"],
    "hg": ["shunya", "ek", "do", "teen", "char", "paanch", "chhe", "saat", "aath", "nau", "das"],
    "hi": ["शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ", "दस"],
}
PEOPLE_TEXT = {
    "en": ["we are {n} people", "{n} of us here", "there are {n} people with me", "{n} persons trapped"],
    "hg": ["hum {n} log hain", "{n} log fase hain", "yahan {n} log hain"],
    "hi": ["हम {n} लोग हैं", "{n} लोग फँसे हैं"],
}
ALONE_TEXT = {"en": ["i am alone", "just me here", "only one person"],
              "hg": ["main akela hu", "sirf main hu"],
              "hi": ["मैं अकेला हूँ", "सिर्फ मैं हूँ"]}
MANY_TEXT = {"en": ["more than twenty people", "a big crowd is trapped", "many many people"],
             "hg": ["bees se zyada log", "bahut saare log fase hain"],
             "hi": ["बीस से ज़्यादा लोग", "बहुत सारे लोग फँसे हैं"]}

HAZARD_TEXT = {
    0: {"en": ["no fire or gas", "no other danger"], "hg": ["aur koi khatra nahi", "aag nahi hai"],
        "hi": ["और कोई खतरा नहीं", "आग नहीं है"]},
    1: {"en": ["there is a fire", "smoke everywhere", "flames nearby"], "hg": ["aag lagi hai", "dhuan bhar raha hai"],
        "hi": ["आग लगी है", "धुआँ भर रहा है"]},
    2: {"en": ["smell of gas", "gas leak", "a cylinder is leaking"], "hg": ["gas leak ho rahi hai", "gas ki badboo"],
        "hi": ["गैस लीक हो रही है", "गैस की बदबू"]},
    3: {"en": ["water is rising", "flooding here", "water coming in"], "hg": ["paani badh raha hai", "baadh aa gayi"],
        "hi": ["पानी बढ़ रहा है", "बाढ़ आ गई"]},
    4: {"en": ["the building may collapse more", "walls are cracking", "the roof could fall"],
        "hg": ["building aur gir sakti hai", "chhat girne wali hai"],
        "hi": ["इमारत और गिर सकती है", "छत गिरने वाली है"]},
    5: {"en": ["more snow could slide", "another avalanche is coming", "the snow above looks unstable"],
        "hg": ["aur barf gir sakti hai", "phir se avalanche aa sakta hai"],
        "hi": ["और बर्फ गिर सकती है", "फिर से हिमस्खलन आ सकता है"]},
    6: {"en": ["live wires around", "electric wires sparking", "current in the water"],
        "hg": ["bijli ke taar gire hain", "taaron mein current hai"],
        "hi": ["बिजली के तार गिरे हैं", "तारों में करंट है"]},
    7: {"en": ["something dangerous here", "it is not safe here", "danger nearby"],
        "hg": ["yahan khatra hai", "jagah safe nahi hai"],
        "hi": ["यहाँ खतरा है", "जगह सुरक्षित नहीं है"]},
}

NEEDS_TEXT = {
    1: {"en": ["need a doctor", "need first aid", "send medical help"], "hg": ["doctor chahiye", "dawai chahiye"],
        "hi": ["डॉक्टर चाहिए", "दवाई चाहिए"]},
    2: {"en": ["need water", "no food or water", "we are hungry and thirsty"],
        "hg": ["paani chahiye", "khana paani khatam"], "hi": ["पानी चाहिए", "खाना पानी खत्म"]},
    3: {"en": ["need blankets", "need shelter", "need warm clothes"], "hg": ["kambal chahiye", "garam kapde chahiye"],
        "hi": ["कंबल चाहिए", "गर्म कपड़े चाहिए"]},
    4: {"en": ["need people to dig us out", "bring digging tools", "need a crane to lift the slab"],
        "hg": ["khudai karne wale bhejo", "malba hatane ke liye machine chahiye"],
        "hi": ["खुदाई के लिए लोग भेजो", "मलबा हटाने की मशीन चाहिए"]},
    5: {"en": ["please evacuate us", "need a helicopter", "take us out of here"],
        "hg": ["humein yahan se nikalo", "helicopter bhejo"], "hi": ["हमें यहाँ से निकालो", "हेलीकॉप्टर भेजो"]},
    6: {"en": ["need a torch", "phone battery is dying", "it is completely dark"],
        "hg": ["torch chahiye", "phone ki battery khatam ho rahi"],
        "hi": ["टॉर्च चाहिए", "फोन की बैटरी खत्म हो रही है"]},
    7: {"en": ["need baby supplies", "need a wheelchair", "need milk for the baby"],
        "hg": ["bachche ke liye doodh chahiye", "wheelchair chahiye"],
        "hi": ["बच्चे के लिए दूध चाहिए", "व्हीलचेयर चाहिए"]},
}

CUE_TEXT = {
    SEVERE: {"en": ["getting weaker", "lips turning blue", "breathing very fast", "skin is cold and pale",
                    "fading fast"],
             "hg": ["kamzor hota ja raha hai", "honth neele pad rahe", "saans bahut tez chal rahi"],
             "hi": ["कमज़ोर होता जा रहा है", "होंठ नीले पड़ रहे हैं"]},
    MILD: {"en": ["the bleeding has stopped", "it's not too bad", "can talk normally", "stable for now"],
           "hg": ["khoon ruk gaya hai", "zyada bura nahi hai", "baat kar pa raha hai"],
           "hi": ["खून रुक गया है", "ज़्यादा बुरा नहीं है"]},
}

OPENERS = {"en": ["help", "sos", "please help", "urgent", "hello is anyone there"],
           "hg": ["bachao", "madad karo", "help karo"], "hi": ["बचाओ", "मदद करो"]}
CLOSERS = {"en": ["please hurry", "come fast", "please"], "hg": ["jaldi aao", "jaldi karo"],
           "hi": ["जल्दी आओ", "कृपया जल्दी"]}


def triage_label(injury: int, mobility: int, cue: int) -> int:
    if cue == SEVERE:
        return RED
    priority = INJURY[injury][1]
    if cue == MILD and injury not in NEVER_SOFTEN:
        priority = min(GREEN, priority + 1)
    if mobility == CANNOT_MOVE:
        priority = max(RED, priority - 1)
    return priority


def pick(options: list, split: str, rng: random.Random) -> str:
    if len(options) == 1 or split == "all":
        return rng.choice(options)
    return options[-1] if split == "test" else rng.choice(options[:-1])


def typo(word: str, rng: random.Random) -> str:
    if len(word) < 4 or not word.isascii():
        return word
    i = rng.randrange(1, len(word) - 1)
    kind = rng.randrange(3)
    if kind == 0:
        return word[:i] + word[i + 1:]
    if kind == 1:
        return word[:i] + word[i] + word[i:]
    return word[:i - 1] + word[i] + word[i - 1] + word[i + 1:]


def people_phrase(bucket: int, lang: str, split: str, rng: random.Random) -> str:
    if bucket == 1:
        return pick(ALONE_TEXT[lang], split, rng)
    if bucket == 7 and rng.random() < 0.5:
        return pick(MANY_TEXT[lang], split, rng)
    lo, hi = PEOPLE_RANGES[bucket]
    n = rng.randint(lo, hi)
    words = NUMBER_WORDS[lang]
    shown = words[n] if n < len(words) and rng.random() < 0.5 else str(n)
    return pick(PEOPLE_TEXT[lang], split, rng).format(n=shown)


def sample_labels(rng: random.Random) -> dict:
    injury = rng.randrange(16)
    if injury in (4, 5, 11):
        mobility = rng.choice([1, 2, 2, 3])
    else:
        mobility = rng.choices(range(4), weights=[3, 2, 2, 3])[0]
    return {
        "injury": injury,
        "mobility": mobility,
        "people": rng.choices(range(8), weights=[3, 4, 3, 2, 2, 2, 1, 1])[0],
        "hazard": rng.choices(range(8), weights=[10, 2, 2, 2, 2, 2, 2, 1])[0],
        "needs": rng.choices(range(8), weights=[8, 3, 2, 2, 2, 2, 2, 1])[0],
        "cue": rng.choices(range(3), weights=[6, 2, 2])[0],
    }


def compose(labels: dict, split: str, rng: random.Random) -> str:
    base_lang = rng.choices(list(LANG_WEIGHTS), weights=list(LANG_WEIGHTS.values()))[0]

    def lang():
        return base_lang if rng.random() > 0.2 else rng.choice(list(LANG_WEIGHTS))

    chunks = []
    if labels["injury"] or rng.random() < 0.5:
        chunks.append(pick(INJURY_TEXT[labels["injury"]][lang()], split, rng))
    if labels["mobility"] != 3:
        chunks.append(pick(MOBILITY_TEXT[labels["mobility"]][lang()], split, rng))
    if labels["people"]:
        chunks.append(people_phrase(labels["people"], lang(), split, rng))
    if labels["hazard"] or rng.random() < 0.15:
        chunks.append(pick(HAZARD_TEXT[labels["hazard"]][lang()], split, rng))
    if labels["needs"]:
        chunks.append(pick(NEEDS_TEXT[labels["needs"]][lang()], split, rng))
    if labels["cue"]:
        chunks.append(pick(CUE_TEXT[labels["cue"]][lang()], split, rng))
    if rng.random() < 0.3:
        chunks.append(rng.choice(CONTEXT[lang()]))
    rng.shuffle(chunks)
    if rng.random() < 0.6:
        chunks.insert(0, rng.choice(OPENERS[lang()]))
    if rng.random() < 0.3:
        chunks.append(rng.choice(CLOSERS[lang()]))
    if not chunks:
        chunks.append(rng.choice(OPENERS[base_lang]))
    text = rng.choice([", ", ". ", " ", " - "]).join(chunks)
    if rng.random() < 0.3:
        words = text.split(" ")
        for _ in range(rng.randint(1, 3)):
            k = rng.randrange(len(words))
            words[k] = typo(words[k], rng)
        text = " ".join(words)
    if rng.random() < 0.2:
        text = text.upper()
    return text


def generate(n: int, split: str, seed: int) -> list[dict]:
    rng = random.Random(seed)
    rows = []
    for _ in range(n):
        labels = sample_labels(rng)
        labels["triage"] = triage_label(labels["injury"], labels["mobility"], labels["cue"])
        rows.append({"text": compose(labels, split, rng), **labels})
    return rows


def load_handwritten() -> list[dict]:
    path = DATA_DIR / "handwritten.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    for row in rows:
        row.setdefault("triage", triage_label(row["injury"], row["mobility"], row["cue"]))
    return rows


def splits() -> dict:
    return {
        "train": generate(8000, "train", 1),
        "val": generate(2000, "train", 2),
        "test": generate(2000, "test", 3),
        "final_train": generate(10000, "all", 4),
        "final_val": generate(2000, "all", 5),
        "handwritten": load_handwritten(),
    }


EXTRA_INJURY = {
    0: {"en": ["nobody is hurt", "no one injured", "we are fine", "all of us are ok", "not injured"],
        "hg": ["koi chot nahi hai", "sab theek hain", "kisi ko chot nahi"], "hi": ["सब ठीक हैं", "किसी को चोट नहीं"]},
    1: {"en": ["can't breathe properly", "breathing problem", "having trouble breathing", "gasping for air",
               "dust in the lungs"],
        "hg": ["saans lene mein taklif", "saans ruk rahi hai"], "hi": ["साँस लेने में तकलीफ", "दम घुट रहा है"]},
    2: {"en": ["bleeding a lot", "losing a lot of blood", "bad cut bleeding", "blood everywhere"],
        "hg": ["khoon bahut nikal raha hai", "khoon beh raha"], "hi": ["खून निकल रहा है", "बहुत खून"]},
    3: {"en": ["head is hurt", "injured his head", "head wound", "blow to the head"],
        "hg": ["sir mein chot", "sar se khoon"], "hi": ["सिर में चोट", "सिर से खून"]},
    4: {"en": ["trapped under the building", "stuck under a slab", "crushed under the beam", "under the collapsed wall",
               "trapped in the rubble"],
        "hg": ["malbe mein dabe hain", "chhat ke neeche fase"], "hi": ["मलबे में दबे हैं", "छत के नीचे फँसे"]},
    5: {"en": ["under the snow", "avalanche buried us", "snow covered him", "stuck in the snow"],
        "hg": ["barf mein dab gaya", "barf ne dhak diya"], "hi": ["बर्फ में दब गया", "हिमस्खलन में दब गए"]},
    6: {"en": ["very cold", "shivering badly", "frozen", "numb with cold"],
        "hg": ["thand se bura haal", "bahut sardi"], "hi": ["बहुत सर्दी", "ठंड से बुरा हाल"]},
    7: {"en": ["heart problem", "chest is hurting", "pain in the chest and left arm"],
        "hg": ["dil mein dard", "seene mein bahut dard"], "hi": ["दिल में दर्द", "छाती में दर्द"]},
    8: {"en": ["burned", "burnt skin", "burn injuries", "scalded"],
        "hg": ["jal gaya hai", "jalne ki chot"], "hi": ["जल गया है", "जलने की चोट"]},
    9: {"en": ["fractured", "broken arm", "broke my leg", "bone fracture"],
        "hg": ["haddi tooti", "pair ki haddi toot gayi"], "hi": ["हड्डी टूटी", "हाथ टूट गया"]},
    10: {"en": ["back injury", "hurt my spine", "neck is hurt badly"],
         "hg": ["kamar ki haddi mein chot", "gardan mein dard"], "hi": ["कमर में चोट", "गर्दन में दर्द"]},
    11: {"en": ["unconscious", "fainted", "not conscious", "knocked out"],
         "hg": ["behosh hai", "hosh mein nahi"], "hi": ["बेहोश है", "होश में नहीं"]},
    12: {"en": ["arm cut off", "lost his leg", "amputated", "foot cut off"],
         "hg": ["haath alag ho gaya", "pair kat ke alag"], "hi": ["हाथ कट कर अलग", "पैर अलग हो गया"]},
    13: {"en": ["pregnant", "diabetic", "asthma", "needs insulin", "has a medical condition"],
         "hg": ["pet se hai", "sugar ki bimari", "bimar hai"], "hi": ["शुगर की बीमारी", "बीमार है"]},
    14: {"en": ["only scratches", "small cuts", "minor injury", "a few bruises", "just a small cut"],
         "hg": ["halki chot", "chhoti si chot"], "hi": ["हल्की चोट", "छोटी सी चोट"]},
    15: {"en": ["injured", "hurt", "someone is injured", "not sure what injury"],
         "hg": ["chot lagi", "ghayal hai"], "hi": ["घायल है", "चोट लगी"]},
}
EXTRA_MOBILITY = {
    0: {"en": ["we can walk", "walking out now", "can walk out", "able to move and walk"],
        "hg": ["hum chal sakte hain", "chal ke aa sakte"], "hi": ["हम चल सकते हैं", "चलकर आ सकते हैं"]},
    1: {"en": ["can't walk", "can't get up", "cannot stand", "can only crawl", "unable to walk"],
        "hg": ["chal nahi pa rahe", "khade nahi ho pa rahe", "uth nahi pa raha"],
        "hi": ["चल नहीं पा रहे", "उठ नहीं पा रहे"]},
    2: {"en": ["can't move at all", "can't move my body", "pinned and can't move", "not able to move even a little"],
        "hg": ["hil bhi nahi pa rahe", "bilkul hil nahi sakte"], "hi": ["हिल भी नहीं पा रहे", "बिल्कुल नहीं हिल सकते"]},
}
EXTRA_HAZARD = {
    1: {"en": ["fire spreading", "building on fire", "lots of smoke"], "hg": ["aag fail rahi hai", "aag aur dhuan"],
        "hi": ["आग फैल रही है", "धुआँ बहुत है"]},
    2: {"en": ["gas smell", "smells like gas", "leaking gas"], "hg": ["gas ki gandh", "gas nikal rahi"],
        "hi": ["गैस की गंध", "गैस निकल रही है"]},
    3: {"en": ["water level rising", "flood water", "water keeps coming up"], "hg": ["paani bhar raha hai", "baadh ka paani"],
        "hi": ["पानी भर रहा है", "बाढ़ का पानी"]},
    4: {"en": ["cracks in the walls", "ceiling cracking", "it might collapse again"],
        "hg": ["deewar mein daraar", "chhat mein daraar"], "hi": ["दीवार में दरार", "छत में दरार"]},
    5: {"en": ["risk of another avalanche", "unstable snow above", "more slides possible"],
        "hg": ["barf phir gir sakti", "aur avalanche ka khatra"], "hi": ["हिमस्खलन का खतरा", "बर्फ फिर गिर सकती है"]},
    6: {"en": ["sparks from wires", "fallen electric pole", "electricity in the water"],
        "hg": ["bijli ka taar gira", "current aa raha hai"], "hi": ["बिजली का तार गिरा", "करंट आ रहा है"]},
}
EXTRA_NEEDS = {
    1: {"en": ["need medicine", "need medical help", "need an ambulance", "send a doctor"],
        "hg": ["dawai bhejo", "doctor bhejo"], "hi": ["दवाई भेजो", "डॉक्टर भेजो"]},
    2: {"en": ["need food and water", "no drinking water", "need something to eat"],
        "hg": ["khana chahiye", "peene ka paani nahi"], "hi": ["खाना चाहिए", "पीने का पानी नहीं"]},
    3: {"en": ["need a blanket", "need a tent", "need somewhere warm"], "hg": ["tent chahiye", "kambal bhejo"],
        "hi": ["कंबल भेजो", "टेंट चाहिए"]},
    4: {"en": ["need someone to dig", "need rescue team to remove debris", "send diggers"],
        "hg": ["malba hatao", "khodne wale chahiye"], "hi": ["मलबा हटाओ", "खोदने वाले चाहिए"]},
    5: {"en": ["need a boat", "need to get to a hospital", "need rescue out of here", "evacuate us"],
        "hg": ["nikalne ke liye boat chahiye", "hospital le chalo"], "hi": ["अस्पताल ले चलो", "नाव चाहिए"]},
    6: {"en": ["need light", "phone about to die", "need a radio"], "hg": ["roshni chahiye", "battery khatam"],
        "hi": ["रोशनी चाहिए", "बैटरी खत्म"]},
}
EXTRA_CUES = {
    SEVERE: {"en": ["going pale and weak", "face turning blue", "breathing is getting worse", "very weak now"],
             "hg": ["chehra neela pad raha", "bahut kamzor ho gaya"], "hi": ["चेहरा नीला पड़ रहा है", "बहुत कमज़ोर है"]},
    MILD: {"en": ["bleeding stopped now", "feeling okay now", "he is talking fine", "not serious"],
           "hg": ["ab theek lag raha", "baat kar raha hai"], "hi": ["अब ठीक है", "बात कर रहा है"]},
}
EXTRA_PEOPLE = {"en": ["{n} of us", "just the {n} of us", "{n} people here", "about {n} people"],
                "hg": ["hum {n} hain", "{n} aadmi hain"], "hi": ["{n} आदमी हैं", "हम {n} हैं"]}
EXTRA_ALONE = {"en": ["i'm alone", "by myself"], "hg": ["akela hu"], "hi": ["अकेला हूँ"]}
CONTEXT = {"en": ["near the market", "on the 2nd floor", "behind the school", "at the hotel", "in the basement",
                  "near the bus stand", "on the 3rd floor of the building"],
           "hg": ["market ke paas", "doosri manzil par", "school ke peeche", "basement mein"],
           "hi": ["बाज़ार के पास", "दूसरी मंज़िल पर", "स्कूल के पीछे"]}


def merge(bank: dict, extra: dict):
    for value, langs in extra.items():
        for lang, phrases in langs.items():
            bank[value][lang] = phrases + bank[value][lang]


merge(INJURY_TEXT, EXTRA_INJURY)
merge(MOBILITY_TEXT, EXTRA_MOBILITY)
merge(HAZARD_TEXT, EXTRA_HAZARD)
merge(NEEDS_TEXT, EXTRA_NEEDS)
merge(CUE_TEXT, EXTRA_CUES)
for _lang, _phrases in EXTRA_PEOPLE.items():
    PEOPLE_TEXT[_lang] = _phrases + PEOPLE_TEXT[_lang]
for _lang, _phrases in EXTRA_ALONE.items():
    ALONE_TEXT[_lang] = _phrases + ALONE_TEXT[_lang]
