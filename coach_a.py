"""Coach A: offline, deterministic, no LLM. Engine facts + small intent classifier + JSON templates.
Text files live in the "coach" folder next to the app, so wording changes need no rebuild."""
import csv
import json
import math
import random
import re
from collections import Counter, deque

import chess

THRESHOLD = 0.55  # below this the intent is not trusted and FALLBACK is used
PIECE_VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}
INTENTS = ("menyerang", "bertahan", "garpu", "kembangkan", "pusat", "rokade", "makan", "skak")
KEY = dict(zip(INTENTS, ("ATTACK", "DEFEND", "FORK", "DEVELOP", "CENTER", "CASTLE", "CAPTURE", "CHECK")))
FALLBACK_TEXT = "{move} ({eval}). {pv}"


# built-in copies, so the coach still speaks when the "coach" folder is missing
DEFAULTS = {'en': {'greeting': "I'm {name}. Type your reason (optional), then move.",
        'pieces': {},
        'placeholder': 'Why this move? (optional)',
        'praise': {'Nara': {'bad': ['Oh no.', 'Wait.', 'Hmm.'], 'good': ['Nice!', 'Lovely.', 'Well played.']},
                   'Tama': {'bad': ['Whoa!', 'Hold on.', 'Careful!'], 'good': ['Yes!', 'Sharp.', "That's it."]}},
        'templates': {'ATTACK_ALIGNED': 'Right, {move} really is an attack.\nEval {eval}  |  Line: {pv}',
                      'ATTACK_UNVERIFIED': 'You meant an attack, but {move} does not show it yet.\n'
                                           'Eval {eval}  |  Line: {pv}',
                      'BLUNDER': 'Careful, {move} loses a lot. {best} was better.\nEval {eval}  |  Reply: {pv}',
                      'CAPTURE_ALIGNED': 'Right, {move} really is a capture.\nEval {eval}  |  Line: {pv}',
                      'CAPTURE_UNVERIFIED': 'You meant a capture, but {move} does not show it yet.\n'
                                            'Eval {eval}  |  Line: {pv}',
                      'CASTLE_ALIGNED': 'Right, {move} really is castling.\nEval {eval}  |  Line: {pv}',
                      'CASTLE_UNVERIFIED': 'You meant castling, but {move} does not show it yet.\n'
                                           'Eval {eval}  |  Line: {pv}',
                      'CENTER_ALIGNED': 'Right, {move} really is central control.\nEval {eval}  |  Line: {pv}',
                      'CENTER_UNVERIFIED': 'You meant central control, but {move} does not show it yet.\n'
                                           'Eval {eval}  |  Line: {pv}',
                      'CHECK_ALIGNED': 'Right, {move} really is a check.\nEval {eval}  |  Line: {pv}',
                      'CHECK_UNVERIFIED': 'You meant a check, but {move} does not show it yet.\n'
                                          'Eval {eval}  |  Line: {pv}',
                      'DEFEND_ALIGNED': 'Right, {move} really is a defence.\nEval {eval}  |  Line: {pv}',
                      'DEFEND_UNVERIFIED': 'You meant a defence, but {move} does not show it yet.\n'
                                           'Eval {eval}  |  Line: {pv}',
                      'DEVELOP_ALIGNED': 'Right, {move} really is development.\nEval {eval}  |  Line: {pv}',
                      'DEVELOP_UNVERIFIED': 'You meant development, but {move} does not show it yet.\n'
                                            'Eval {eval}  |  Line: {pv}',
                      'FACT_ATTACK': '{move} makes a threat your opponent has to answer.\n'
                                     'Eval {eval}  |  Line: {pv}',
                      'FACT_CAPTURE': '{move} takes material. Check whether it can be recaptured.\n'
                                      'Eval {eval}  |  Line: {pv}',
                      'FACT_CASTLE': '{move}: your king is safe and the rook joins in.\n'
                                     'Eval {eval}  |  Line: {pv}',
                      'FACT_CENTER': '{move} takes space in the centre and opens lines for your pieces.\n'
                                     'Eval {eval}  |  Line: {pv}',
                      'FACT_CHECK': '{move} is check! See where the king can run.\nEval {eval}  |  Line: {pv}',
                      'FACT_DEFEND': '{move} keeps your material safe. Tidy.\nEval {eval}  |  Line: {pv}',
                      'FACT_DEVELOP': '{move} brings a piece into the game. Keep going, then tuck your king '
                                      'away.\n'
                                      'Eval {eval}  |  Line: {pv}',
                      'FACT_FORK': '{move} hits two targets at once!\nEval {eval}  |  Line: {pv}',
                      'FALLBACK': 'Okay, {move}. Now look at what your opponent threatens.\n'
                                  'Eval {eval}  |  Line: {pv}',
                      'FORK_ALIGNED': 'Right, {move} really is a fork.\nEval {eval}  |  Line: {pv}',
                      'FORK_UNVERIFIED': 'You meant a fork, but {move} does not show it yet.\n'
                                         'Eval {eval}  |  Line: {pv}',
                      'INACCURACY': '{move} is inaccurate; try {best}.\nEval {eval}  |  Line: {pv}',
                      'MATE': '{move}: checkmate!'}},
 'id': {'greeting': 'Saya {name}. Ketik alasanmu (opsional), lalu jalankan langkah.',
        'pieces': {'B': 'G', 'K': 'R', 'N': 'K', 'Q': 'M', 'R': 'B'},
        'placeholder': 'Alasan langkah (opsional)',
        'praise': {'Nara': {'bad': ['Aduh.', 'Tunggu dulu.', 'Hmm.'], 'good': ['Bagus!', 'Cantik.', 'Mantap.']},
                   'Tama': {'bad': ['Waduh!', 'Eits.', 'Hati-hati!'], 'good': ['Sip!', 'Tajam!', 'Nah, itu.']}},
        'templates': {'ATTACK_ALIGNED': 'Tepat, {move} memang menyerang.\nEvaluasi {eval}  |  Lanjutan: {pv}',
                      'ATTACK_UNVERIFIED': 'Niatmu menyerang, tetapi itu belum terlihat pada {move}.\n'
                                           'Evaluasi {eval}  |  Lanjutan: {pv}',
                      'BLUNDER': 'Awas, {move} rugi besar. Lebih baik {best}.\nEvaluasi {eval}  |  Balasan: {pv}',
                      'CAPTURE_ALIGNED': 'Tepat, {move} memang memakan.\nEvaluasi {eval}  |  Lanjutan: {pv}',
                      'CAPTURE_UNVERIFIED': 'Niatmu memakan, tetapi itu belum terlihat pada {move}.\n'
                                            'Evaluasi {eval}  |  Lanjutan: {pv}',
                      'CASTLE_ALIGNED': 'Tepat, {move} memang rokade.\nEvaluasi {eval}  |  Lanjutan: {pv}',
                      'CASTLE_UNVERIFIED': 'Niatmu rokade, tetapi itu belum terlihat pada {move}.\n'
                                           'Evaluasi {eval}  |  Lanjutan: {pv}',
                      'CENTER_ALIGNED': 'Tepat, {move} memang menguasai pusat.\n'
                                        'Evaluasi {eval}  |  Lanjutan: {pv}',
                      'CENTER_UNVERIFIED': 'Niatmu menguasai pusat, tetapi itu belum terlihat pada {move}.\n'
                                           'Evaluasi {eval}  |  Lanjutan: {pv}',
                      'CHECK_ALIGNED': 'Tepat, {move} memang skak.\nEvaluasi {eval}  |  Lanjutan: {pv}',
                      'CHECK_UNVERIFIED': 'Niatmu skak, tetapi itu belum terlihat pada {move}.\n'
                                          'Evaluasi {eval}  |  Lanjutan: {pv}',
                      'DEFEND_ALIGNED': 'Tepat, {move} memang bertahan.\nEvaluasi {eval}  |  Lanjutan: {pv}',
                      'DEFEND_UNVERIFIED': 'Niatmu bertahan, tetapi itu belum terlihat pada {move}.\n'
                                           'Evaluasi {eval}  |  Lanjutan: {pv}',
                      'DEVELOP_ALIGNED': 'Tepat, {move} memang mengembangkan perwira.\n'
                                         'Evaluasi {eval}  |  Lanjutan: {pv}',
                      'DEVELOP_UNVERIFIED': 'Niatmu mengembangkan perwira, tetapi itu belum terlihat pada '
                                            '{move}.\n'
                                            'Evaluasi {eval}  |  Lanjutan: {pv}',
                      'FACT_ATTACK': '{move} membuat ancaman. Lawan harus menanggapinya.\n'
                                     'Evaluasi {eval}  |  Lanjutan: {pv}',
                      'FACT_CAPTURE': '{move} memakan buah lawan. Cek dulu apakah bisa dibalas.\n'
                                      'Evaluasi {eval}  |  Lanjutan: {pv}',
                      'FACT_CASTLE': '{move}: raja aman dan benteng ikut aktif.\n'
                                     'Evaluasi {eval}  |  Lanjutan: {pv}',
                      'FACT_CENTER': '{move} merebut ruang di pusat dan membuka jalan bagi perwiramu.\n'
                                     'Evaluasi {eval}  |  Lanjutan: {pv}',
                      'FACT_CHECK': '{move} skak! Lihat ke mana raja lawan bisa lari.\n'
                                    'Evaluasi {eval}  |  Lanjutan: {pv}',
                      'FACT_DEFEND': '{move} mengamankan buahmu. Rapi.\nEvaluasi {eval}  |  Lanjutan: {pv}',
                      'FACT_DEVELOP': '{move} mengeluarkan perwira ke permainan. Lanjutkan, lalu amankan raja.\n'
                                      'Evaluasi {eval}  |  Lanjutan: {pv}',
                      'FACT_FORK': '{move} menyerang dua sasaran sekaligus!\nEvaluasi {eval}  |  Lanjutan: {pv}',
                      'FALLBACK': 'Oke, {move}. Sekarang periksa apa yang diancam lawan.\n'
                                  'Evaluasi {eval}  |  Lanjutan: {pv}',
                      'FORK_ALIGNED': 'Tepat, {move} memang garpu.\nEvaluasi {eval}  |  Lanjutan: {pv}',
                      'FORK_UNVERIFIED': 'Niatmu garpu, tetapi itu belum terlihat pada {move}.\n'
                                         'Evaluasi {eval}  |  Lanjutan: {pv}',
                      'INACCURACY': '{move} kurang akurat; coba {best}.\nEvaluasi {eval}  |  Lanjutan: {pv}',
                      'MATE': '{move}: skakmat!'}}}
SEED = [('mau menyerang raja', 'menyerang'), ('tekan menterinya', 'menyerang'), ('ancam kudanya', 'menyerang'),
 ('serang sayap raja', 'menyerang'), ('buat ancaman', 'menyerang'), ('attack the king', 'menyerang'),
 ('threaten his queen', 'menyerang'), ('put pressure on him', 'menyerang'), ('incar pion lemah', 'menyerang'),
 ('mau menekan lawan', 'menyerang'), ('melindungi pion', 'bertahan'), ('jaga kuda saya', 'bertahan'),
 ('bertahan dulu', 'bertahan'), ('amankan menteri', 'bertahan'), ('hindari ancaman', 'bertahan'),
 ('defend my pawn', 'bertahan'), ('protect the knight', 'bertahan'), ('move it to safety', 'bertahan'),
 ('selamatkan gajah', 'bertahan'), ('tutup serangan lawan', 'bertahan'), ('garpu kuda', 'garpu'),
 ('serang dua buah sekaligus', 'garpu'), ('fork', 'garpu'), ('mau garpu menteri dan benteng', 'garpu'),
 ('fork the king and rook', 'garpu'), ('double attack', 'garpu'), ('kena dua duanya', 'garpu'),
 ('serangan ganda', 'garpu'), ('kuda menyerang dua', 'garpu'), ('hit two pieces', 'garpu'),
 ('kembangkan kuda', 'kembangkan'), ('keluarkan gajah', 'kembangkan'), ('pengembangan perwira', 'kembangkan'),
 ('aktifkan buah', 'kembangkan'), ('develop my knight', 'kembangkan'), ('get the bishop out', 'kembangkan'),
 ('development', 'kembangkan'), ('keluarkan buah dulu', 'kembangkan'), ('siapkan perwira', 'kembangkan'),
 ('activate a piece', 'kembangkan'), ('kuasai pusat', 'pusat'), ('rebut tengah', 'pusat'),
 ('kontrol petak tengah', 'pusat'), ('dorong pion ke tengah', 'pusat'), ('control the center', 'pusat'),
 ('take the centre', 'pusat'), ('central control', 'pusat'), ('mengisi pusat papan', 'pusat'),
 ('perkuat pusat', 'pusat'), ('fight for d4 e4', 'pusat'), ('rokade', 'rokade'),
 ('amankan raja dengan rokade', 'rokade'), ('castle', 'rokade'), ('castle for king safety', 'rokade'),
 ('rokade pendek', 'rokade'), ('rokade panjang', 'rokade'), ('raja masuk sudut', 'rokade'),
 ('sembunyikan raja', 'rokade'), ('get my king safe', 'rokade'), ('hubungkan benteng', 'rokade'),
 ('makan pion', 'makan'), ('ambil kudanya', 'makan'), ('tukar gajah', 'makan'), ('makan gratis', 'makan'),
 ('capture the pawn', 'makan'), ('take the knight', 'makan'), ('win material', 'makan'), ('dapat materi', 'makan'),
 ('ambil buah lawan', 'makan'), ('trade pieces', 'makan'), ('skak raja', 'skak'), ('kasih skak', 'skak'),
 ('cek raja', 'skak'), ('skak dulu', 'skak'), ('check the king', 'skak'), ('give check', 'skak'),
 ('skak biar raja pindah', 'skak'), ('paksa raja bergerak', 'skak'), ('mau skak', 'skak'), ('check him', 'skak')]


# explicit intent words: used for "not ..." answers and answers that name two plans
STEMS = {"menyerang": r"(?:me)?nyerang|serang|serangan|attack(?:ing)?", "bertahan": r"(?:ber|mem|per)?tahan(?:kan)?|lindungi|melindungi|jaga|menjaga|defend(?:ing)?|protect",
         "garpu": r"(?:meng)?garpu|fork(?:ing)?", "kembangkan": r"(?:me)?(?:nge)?mbangkan|kembangkan|pengembangan|develop(?:ing|ment)?",
         "pusat": r"pusat|cent(?:er|re)", "rokade": r"rokade|castl(?:e|ing)", "makan": r"(?:me)?makan|captur(?:e|ing)",
         "skak": r"skak|check(?:ing)?"}
NEGATORS = r"(?:tidak|nggak|enggak|gak|ga|bukan|tanpa|not|no|don't|dont|without)"
FILLERS = r"(?:(?:mau|ingin|untuk|niat|sedang|bermaksud|want to|trying to|going to|to|the|a)\s+)*"


def parse_reason(text):
    """(text without denied plans, denied intents, intents named by an explicit word)."""
    rest, denied = text.lower().replace("\u2019", "'"), []
    for intent, stem in STEMS.items():
        rest, n = re.subn(rf"\b{NEGATORS}\s+{FILLERS}(?:{stem})\b", " ", rest)
        if n:
            denied.append(intent)
    named = [i for i, stem in STEMS.items() if re.search(rf"\b(?:{stem})\b", rest)]
    if "rokade" in named and "bertahan" in named:
        named.remove("bertahan")
    return rest.strip(), denied, named


def tip_fits(tip, board, me):
    """False for advice that makes no sense in this position."""
    t = tip.lower()
    if re.search(r"rokade|castl", t):
        connect = re.search(r"sesudah rokade|after castling", t)
        if connect:
            if board.has_castling_rights(me) or len(board.pieces(chess.ROOK, me)) < 2:
                return False
        elif not board.has_castling_rights(me):
            return False
    if re.search(r"pembukaan|opening|before the queen|sebelum menteri", t) and board.fullmove_number > 12:
        return False
    if re.search(r"menteri|queen", t) and not board.queens:
        return False
    if re.search(r"\bkuda|knight", t) and not board.knights:
        return False
    if re.search(r"unggul materi|ahead in material", t):
        lead = sum(v * (len(board.pieces(p, me)) - len(board.pieces(p, not me)))
                   for p, v in PIECE_VALUE.items() if p != chess.KING)
        return lead > 0
    return True


def _features(text):
    words = re.findall(r"[a-zà-ÿ0-9]+", text.lower())
    grams = [f"#{w[i:i + 3]}" for w in (f"^{x}$" for x in words) for i in range(len(w) - 2)]
    return words + grams


class Intent:
    """Multinomial naive Bayes over words and letter trigrams, trained at start-up from a CSV."""

    def __init__(self, path):
        self.counts, self.docs, self.words = {}, Counter(), set()
        try:
            with open(path, encoding="utf-8-sig", newline="") as f:
                rows = csv.DictReader(f)
                names = rows.fieldnames or []
                # accepts "text,intent" or longer Google Form headers that mention these words
                text_col = next(n for n in names if re.search("alasan|text|teks", n, re.I))
                label_col = next(n for n in names if re.search("intent|niat|maksud", n, re.I) and n != text_col)
                pairs = [(r[text_col], r[label_col]) for r in rows]
        except (OSError, StopIteration, csv.Error, UnicodeError):
            pairs = SEED
        for text, label in pairs:
            text, label = (text or "").strip(), (label or "").strip().lower()
            if text and label in KEY:
                feats = _features(text)
                self.counts.setdefault(label, Counter()).update(feats)
                self.docs[label] += 1
                self.words.update(x for x in feats if not x.startswith("#"))
        self.vocab = len({x for c in self.counts.values() for x in c}) or 1

    def predict(self, text):
        """(intent, probability); (None, 0) when not a single word is known."""
        feats = _features(text)
        if not self.counts or not self.words.intersection(feats):
            return None, 0.0
        score = {}
        for label, c in self.counts.items():
            total = sum(c.values()) + self.vocab
            mean = sum(math.log((c[x] + 1) / total) for x in feats) / len(feats)
            score[label] = 8 * mean + math.log(self.docs[label])  # 8: keeps probabilities from saturating
        top = max(score.values())
        z = sum(math.exp(v - top) for v in score.values())
        best = max(score, key=score.get)
        return best, math.exp(score[best] - top) / z


def facts(board, mv):
    """What is verifiably true about `mv`, judged on the board alone."""
    me = board.turn
    piece = board.piece_at(mv.from_square)
    after = board.copy(stack=False)
    after.push(mv)
    targets = []
    for sq in after.attacks(mv.to_square):
        p = after.piece_at(sq)
        if p and p.color != me and (p.piece_type == chess.KING or PIECE_VALUE[p.piece_type] > PIECE_VALUE[
                after.piece_type_at(mv.to_square)] or not after.is_attacked_by(not me, sq)):
            targets.append(p)
    saved = board.is_attacked_by(not me, mv.from_square) and not after.is_attacked_by(not me, mv.to_square)
    guards = any(s != mv.to_square and after.color_at(s) == me and after.is_attacked_by(not me, s)
                 and not board.is_attacked_by(me, s) for s in after.attacks(mv.to_square))
    centre = {chess.D4, chess.E4, chess.D5, chess.E5}
    return {
        "skak": after.is_check(),
        "makan": board.is_capture(mv),
        "rokade": board.is_castling(mv),
        "garpu": sum(p.piece_type != chess.PAWN for p in targets) >= 2,
        "kembangkan": piece.piece_type in (chess.KNIGHT, chess.BISHOP)
                      and chess.square_rank(mv.from_square) == (0 if me else 7),
        "pusat": mv.to_square in centre or (piece.piece_type == chess.PAWN
                                            and bool(centre & set(after.attacks(mv.to_square)))),
        "menyerang": bool(targets) or after.is_check(),
        "bertahan": saved or guards,
    }


class CoachA:
    def __init__(self, folder, lang="id"):
        self.folder = folder
        self.recent = {}  # recently used wordings per pool, so they do not come back soon
        self.chosen = {}  # wording per (position, move, key): the engine refinement keeps the same sentence
        self.persona = "Nara"
        self.intent = Intent(folder / "intents.csv")
        self.load(lang)

    def load(self, lang):
        self.lang = lang
        base = DEFAULTS.get(lang, DEFAULTS["id"])
        try:  # an edited file next to the app overrides the built-in text
            data = json.loads((self.folder / f"{lang}.json").read_text(encoding="utf-8"))
            self.data = {**base, **data, "templates": {**base["templates"], **data.get("templates", {})}}
        except (OSError, ValueError, TypeError, AttributeError):
            self.data = base
        self.base = self.data
        self.pieces = self.data.get("pieces", {})
        self.set_persona(self.persona)

    def set_persona(self, name):
        """Lay this coach's own wording over the shared text of the current language."""
        self.persona = name
        own = self.base.get("personas", {}).get(name, {})
        self.data = {**self.base, **{k: v for k, v in own.items() if k != "templates"}}
        self.templates = {**self.base["templates"], **self._expand(own)}
        self.recent.clear()
        self.chosen.clear()

    def _expand(self, own):
        """Spell out the compact file: one ALIGNED/UNVERIFIED list serves every theme, tails are stored once."""
        out = dict(own.get("templates", {}))
        for kind in ("ALIGNED", "UNVERIFIED"):
            lines = out.pop(kind, [])
            themes = ("ATTACK", "DEFEND", "FORK", "DEVELOP", "CENTER", "CASTLE", "CAPTURE", "CHECK")
            for theme, what in zip(themes, self.base.get("intent_names", [])):
                if lines:
                    out[f"{theme}_{kind}"] = [x.replace("{what}", what) for x in lines]
        tails = own.get("tails", [])
        for key_, lines in out.items():
            tailed = key_.startswith("FACT_") or key_.endswith(("_ALIGNED", "_UNVERIFIED")) \
                or key_ in ("BLUNDER", "INACCURACY", "FALLBACK")
            if tailed and tails:
                out[key_] = [x if "\n" in x else f"{x}\n{tails[i % len(tails)]}" for i, x in enumerate(lines)]
        return out

    def notation(self, san):
        return san.translate(str.maketrans(self.pieces))

    def vary(self, pool, options):
        """A random wording that was not among the last half of this pool."""
        if isinstance(options, str):
            return options
        if not options:
            return ""
        used = self.recent.setdefault((self.lang, pool), deque(maxlen=max(1, len(options) // 2)))
        text = random.choice([t for t in options if t.split("\n")[0] not in used] or options)
        used.append(text.split("\n")[0])
        return text

    def line(self, key_, **values):
        """A stand-alone remark such as NOT_BOOK or THREAT; "" if the language files lack it."""
        try:
            return self.vary(key_, self.templates.get(key_)).format(**values)
        except (KeyError, ValueError, IndexError):
            return ""

    def pick(self, f, reason, loss):
        """(template key, mood). Engine verdicts come first: a bad move is bad whatever the plan was."""
        if loss is not None and loss >= 200:
            return "BLUNDER", "bad"
        if loss is not None and loss >= 80:
            return "INACCURACY", "warn"
        if reason.strip():
            rest, denied, named = parse_reason(reason)
            if len(named) >= 2 and self.templates.get("MIXED"):
                yes = [i for i in named if f[i]]
                if len(yes) == len(named):
                    return "BOTH", "good"
                if yes:
                    return "MIXED", "warn"
                return f"{KEY[named[0]]}_UNVERIFIED", "warn"
            if denied:
                if not named and self.predict_or_none(rest) is None:
                    return "NEGATED", "info"
                reason = rest
            word = reason.strip().lower()  # an answer chip sends the intent itself
            intent, prob = (word, 1.0) if word in KEY else self.intent.predict(reason)
            if intent is None or prob < THRESHOLD:
                return ("UNCLEAR" if self.templates.get("UNCLEAR") else "FALLBACK"), "info"
            return (f"{KEY[intent]}_ALIGNED", "good") if f[intent] else (f"{KEY[intent]}_UNVERIFIED", "warn")
        for intent in ("garpu", "skak", "rokade", "makan", "bertahan", "kembangkan", "pusat", "menyerang"):
            if f[intent]:
                return f"FACT_{KEY[intent]}", "good"
        return "FALLBACK", "info"

    def predict_or_none(self, text):
        intent, prob = self.intent.predict(text)
        return intent if prob >= THRESHOLD else None

    def intent_names(self, intents):
        names = self.data.get("intent_names") or list(INTENTS)
        return [names[INTENTS.index(i)] for i in intents]

    def heard(self, f, reason):
        """Answer to the person's plan when the engine dislikes the move."""
        rest, _denied, named = parse_reason(reason)
        word = rest.strip()
        intent = word if word in KEY else (named[0] if named else self.predict_or_none(word))
        if intent is None:
            return ""
        return self.line("HEARD_OK" if f[intent] else "HEARD_NO", what=self.intent_names([intent])[0])

    def why(self, before, mv, reply=(), best=None):
        """Concrete reasons read off the engine's reply and its preferred move."""
        after, parts = before.copy(stack=False), []
        after.push(mv)
        answer = reply[0] if reply else None
        if answer and answer in after.legal_moves:
            if after.is_capture(answer):
                square = answer.to_square
                if after.is_en_passant(answer):
                    square = mv.to_square
                name = chess.piece_name(after.piece_type_at(square))
                parts.append(self.line("LOSES", piece=self.data.get("piece_names", {}).get(name, name),
                                       square=chess.square_name(square)))
            elif after.gives_check(answer):
                parts.append(self.line("CHECKS"))
        if best and best != mv and best in before.legal_moves:
            found = facts(before, best)
            good = [i for i in INTENTS if found[i]]
            if good:
                parts.append(self.line("BETTER", best=self.notation(before.san(best)),
                                       what=self.intent_names(good[:1])[0]))
        return " ".join(p for p in parts if p) or self.line("WHY_NONE")

    def _compose(self, key_, f, values, board, me, reason):
        """Main sentence, then (for a missed intention) what the move does do, or now and then a tip."""
        text = self.vary(key_, self.templates.get(key_) or self.templates.get("FALLBACK") or FALLBACK_TEXT)
        head, sep, detail = text.partition("\n")
        theme = key_.replace("FACT_", "").split("_")[0]
        names = self.data.get("intent_names") or []
        real = [n for i, n in zip(INTENTS, names) if f[i]]
        kind = ("bad" if key_ == "BLUNDER" else "warn" if key_ in ("INACCURACY", "MIXED") or key_.endswith("_UNVERIFIED")
                else "info" if key_ in ("FALLBACK", "NEGATED", "UNCLEAR") else "good")
        extra = [] if key_ == "MATE" else self.data.get("extra", {}).get(kind, [])
        quip = bool(extra) and random.random() < 0.65  # a coach's aside instead of the shared tip
        if key_ in ("MIXED", "BOTH"):
            named = parse_reason(reason)[2]
            yes = [i for i in named if f[i]]
            other = yes[1:] if key_ == "BOTH" else [i for i in named if not f[i]]
            values["yes"] = " & ".join(self.intent_names(yes[:1]))
            values["no"] = " & ".join(self.intent_names(other))
        elif key_ == "NEGATED":
            values["what"] = " & ".join(self.intent_names(parse_reason(reason)[1]))
        elif key_.endswith("_UNVERIFIED") and real:
            head += " " + self.line("ACTUALLY", what=real[0])
        elif not quip and (theme in ("BLUNDER", "INACCURACY") or random.random() < 0.6):
            tips = [t for t in self.data.get("tips", {}).get(theme, []) if tip_fits(t, board, me)]
            head += " " + self.vary(f"tip {theme}", tips)
        if quip:
            own = self.data.get("theme_extra", {}).get(theme, []) if kind == "good" else []
            if own and random.random() < 0.6:  # a joke about this very idea (castling, fork, check ...)
                head = head.rstrip() + " " + self.vary(f"theme {theme}", own)
            else:
                head = head.rstrip() + " " + self.vary(f"extra {kind}", extra)
        return head.rstrip() + sep + detail

    def comment(self, board, mv, reason="", eval_cp=None, pv=(), best=None, loss=None):
        """eval_cp is from White's view; pv and best are chess.Move objects; loss is in centipawns."""
        after = board.copy(stack=False)
        after.push(mv)
        if after.is_checkmate():
            key_, mood = "MATE", "good"
        else:
            key_, mood = self.pick(facts(board, mv), reason, loss)
        line, b = [], after.copy(stack=False)
        for m in list(pv)[:4]:
            if m not in b.legal_moves:
                break
            line.append(m)
            b.push(m)
        if eval_cp is None:
            ev = "?"
        elif abs(eval_cp) >= 9000:
            ev = f"{'+' if eval_cp > 0 else '-'}M{10000 - abs(eval_cp)}"
        else:
            ev = f"{eval_cp / 100:+.2f}"
        values = {"move": self.notation(board.san(mv)), "eval": ev, "pv": self.notation(after.variation_san(line)) if line else "-",
                  "best": self.notation(board.san(best)) if best and best in board.legal_moves else "-"}
        seed = (self.lang, board.fen(), mv.uci(), key_, reason)
        if seed not in self.chosen:
            if len(self.chosen) > 200:
                self.chosen.clear()
            text = self._compose(key_, facts(board, mv), extra_values := {**values}, after, board.turn, reason)
            if key_ in ("BLUNDER", "INACCURACY") and reason.strip():
                heard = self.heard(facts(board, mv), reason)
                text = f"{heard} {text}" if heard else text
            self.chosen[seed] = text, {k: v for k, v in extra_values.items() if k not in values}
        text, extra = self.chosen[seed]
        values.update(extra)
        missing = [tag for tag, v in (("{eval}", values["eval"] == "?"), ("{pv}", values["pv"] == "-")) if v]
        if missing:  # no engine data (yet): leave those parts out
            rows = [[x for x in row.split("  |  ") if not any(tag in x for tag in missing)] for row in text.split("\n")]
            text = "\n".join("  |  ".join(r) for r in rows if r)
        try:
            return mood, text.format(**values), key_
        except (KeyError, ValueError, IndexError):  # a typo in a hand-edited template
            return mood, FALLBACK_TEXT.format(**values), key_
