"""Fitur pelatih: posisi yang perlu diulang, waktu mengingat, laporan progres, rencana pembukaan + partai contoh.
Dipasang lewat install(G, win) sebelum win.build_shell()."""
import base64
import datetime
import html
import json
import time

import chess
import chess.pgn
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QImage, QPainter, QPdfWriter, QPen, QTextDocument
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget,
                               QPushButton, QSpinBox, QTextBrowser, QVBoxLayout, QWidget)

import bahasa

WEEKS = 8

# (nama, langkah, ide Putih "en~id", ide Hitam "en~id", dorongan pion kunci "en~id")
PLANS = [
    ("Italian Game", "e4 e5 Nf3 Nc6 Bc4",
     "Prepare c3 and d4; reroute the queenside knight via d2-f1-g3 and attack on the kingside.~Siapkan c3 dan d4; putar kuda sayap menteri lewat d2-f1-g3 lalu serang sayap raja.",
     "Keep e5 solid with d6, play a6 to save the dark bishop, and answer d4 by hitting e4.~Jaga e5 dengan d6, mainkan a6 untuk menyelamatkan gajah gelap, dan balas d4 dengan menekan e4.",
     "White: d4. Black: d5.~Putih: d4. Hitam: d5."),
    ("Ruy Lopez", "e4 e5 Nf3 Nc6 Bb5",
     "Pressure the knight that defends e5, build the centre with c3 and d4, then use Nbd2-f1-g3.~Tekan kuda penjaga e5, bangun pusat dengan c3 dan d4, lalu Nbd2-f1-g3.",
     "Gain space with a6 and b5, hold e5, and counter on the queenside with c5.~Rebut ruang dengan a6 dan b5, pertahankan e5, dan balas di sayap menteri dengan c5.",
     "White: d4. Black: c5 or d5.~Putih: d4. Hitam: c5 atau d5."),
    ("Scotch Game", "e4 e5 Nf3 Nc6 d4",
     "Open the centre early and use the space and free piece play before Black coordinates.~Buka pusat sejak awal, manfaatkan ruang dan perwira yang leluasa sebelum Hitam terkoordinasi.",
     "Develop with threats against e4 and strike back with d5.~Berkembang sambil mengancam e4 dan balas dengan d5.",
     "Black: d5.~Hitam: d5."),
    ("Sicilian Defence", "e4 c5",
     "Open with d4 for fast development, or keep it closed; in open lines castle long and storm the kingside.~Buka dengan d4 untuk perkembangan cepat, atau tetap tertutup; di varian terbuka rokade panjang lalu serbu sayap raja.",
     "Trade the c-pawn for the d-pawn, use the half-open c-file and push a6-b5 against White's king or queenside.~Tukar pion c dengan pion d, pakai lajur c setengah terbuka, dorong a6-b5.",
     "Black: d5 or b5.~Hitam: d5 atau b5."),
    ("French Defence", "e4 e6",
     "Use the e5 space wedge to attack the kingside; protect d4, the base of the chain.~Pakai baji ruang di e5 untuk menyerang sayap raja; lindungi d4, dasar rantai pion.",
     "Attack the chain with c5 and f6; find a job for the light-squared bishop.~Serang rantai pion dengan c5 dan f6; carikan tugas untuk gajah petak terang.",
     "Black: c5, f6.~Hitam: c5, f6."),
    ("Caro-Kann Defence", "e4 c6",
     "Take space with e5 or exchange and develop quickly; chase the light-squared bishop.~Rebut ruang dengan e5 atau tukar lalu cepat berkembang; kejar gajah petak terang.",
     "Bring the light-squared bishop out before e6, then hit the centre with c5.~Keluarkan gajah petak terang sebelum e6, lalu hantam pusat dengan c5.",
     "Black: c5.~Hitam: c5."),
    ("Scandinavian Defence", "e4 d5",
     "Gain time on the early queen and use the extra central space.~Rebut tempo dari menteri yang keluar dini dan manfaatkan ruang pusat.",
     "Build a solid Caro-Kann-like shape with c6, Bf5 or Bg4 and e6.~Bangun susunan kokoh mirip Caro-Kann: c6, Bf5 atau Bg4, dan e6.",
     "Black: c5 later.~Hitam: c5 belakangan."),
    ("Pirc / Modern Defence", "e4 d6",
     "Occupy the centre and consider Be3, Qd2 and a kingside attack.~Kuasai pusat; pertimbangkan Be3, Qd2, dan serangan sayap raja.",
     "Let White build, then undermine with e5 or c5 helped by the g7 bishop.~Biarkan Putih membangun, lalu gerogoti dengan e5 atau c5 dibantu gajah g7.",
     "Black: e5 or c5.~Hitam: e5 atau c5."),
    ("Queen's Gambit Declined", "d4 d5 c4 e6",
     "Minority attack with b4-b5 in the exchange structure, or central play with e4.~Serangan minoritas b4-b5 di struktur pertukaran, atau main pusat dengan e4.",
     "Hold d5, free the position with c5 or e5, and activate the light-squared bishop.~Pertahankan d5, bebaskan posisi dengan c5 atau e5, aktifkan gajah petak terang.",
     "White: e4 or b5. Black: c5.~Putih: e4 atau b5. Hitam: c5."),
    ("Slav Defence", "d4 d5 c4 c6",
     "Regain the pawn if taken, then aim for e4.~Ambil kembali pion bila dimakan, lalu incar e4.",
     "Keep the light-squared bishop free (Bf5 or Bg4) behind a firm d5.~Gajah petak terang tetap bebas (Bf5 atau Bg4) dengan d5 yang kokoh.",
     "White: e4. Black: c5 or e5.~Putih: e4. Hitam: c5 atau e5."),
    ("London System", "d4 d5 Bf4",
     "Set up e3, c3, Nbd2 and Bd3; plant a knight on e5 and attack the kingside.~Susun e3, c3, Nbd2, dan Bd3; tempatkan kuda di e5 lalu serang sayap raja.",
     "Challenge with c5 and Qb6 against b2, and trade the good London bishop with Bd6.~Lawan dengan c5 dan Qb6 yang mengincar b2, tukar gajah London dengan Bd6.",
     "White: e4. Black: c5.~Putih: e4. Hitam: c5."),
    ("King's Indian Defence", "d4 Nf6 c4 g6",
     "Use the big centre and play on the queenside with b4 and c5.~Manfaatkan pusat besar dan main di sayap menteri dengan b4 dan c5.",
     "Strike with e5; if the centre closes, push f5-f4 and attack the king.~Hantam dengan e5; bila pusat tertutup, dorong f5-f4 dan serang raja.",
     "Black: e5 or c5, then f5.~Hitam: e5 atau c5, lalu f5."),
    ("Nimzo-Indian Defence", "d4 Nf6 c4 e6 Nc3 Bb4",
     "Use the bishop pair and open the position when ready.~Manfaatkan pasangan gajah dan buka posisi saat siap.",
     "Control e4; often give up the bishop to double White's c-pawns and keep things closed.~Kuasai e4; sering menukar gajah agar pion c Putih ganda dan posisi tetap tertutup.",
     "White: e4. Black: c5 or e5.~Putih: e4. Hitam: c5 atau e5."),
    ("English Opening", "c4",
     "Control d5, fianchetto the king's bishop and expand on the queenside.~Kuasai d5, fianchetto gajah raja, dan ekspansi di sayap menteri.",
     "Choose a setup: e5 as a reversed Sicilian, or c5 / e6 with d5.~Pilih susunan: e5 (Sisilia terbalik), atau c5 / e6 dengan d5.",
     "White: b4, d4. Black: d5.~Putih: b4, d4. Hitam: d5."),
]


def t(en, ind, **kw):
    return (ind if bahasa.LANG == "id" else en).format(**kw)


def pick(pair):
    en, _, ind = pair.partition("~")
    return ind if bahasa.LANG == "id" and ind else en


def plan_board(moves):
    b = chess.Board()
    for san in moves.split():
        b.push_san(san)
    return b


def match_plan(played):
    """Indeks rencana dengan awalan terpanjang yang cocok dengan posisi yang dilalui."""
    seen, b = {chess.Board().epd()}, chess.Board()
    for mv in played:
        b.push(mv)
        seen.add(b.epd())
    hits = [(len(p[1].split()), i) for i, p in enumerate(PLANS) if plan_board(p[1]).epd() in seen]
    return max(hits)[1] if hits else None


def install(G, win):
    key, T, BoardWidget = G["key"], G["T"], G["BoardWidget"]
    state = {"key": None, "t0": 0.0, "box": 0, "typed": False}

    # ---------- catatan harian ----------
    def log_path():
        return win.user_dir() / "training_log.json"

    def read_log():
        try:
            return json.loads(log_path().read_text("utf-8"))
        except (OSError, ValueError):
            return {}

    def write_log(data):
        tmp = log_path().with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
        tmp.replace(log_path())

    def slow_secs():
        return int(win.cfg.value("slow_secs", 10))

    # ---------- waktu mengingat ----------
    original_advance, original_score, original_coach_move = win.advance, win.score, win.coach_move

    def advance():
        original_advance()
        if win.active and win.mode.currentText() == "Train" and win.board.turn == win.user and not win.bw.locked:
            k = key(win.board)
            state.update(key=k, t0=time.monotonic(), typed=False,
                         box=win.prog.data["pos"].get(k, {}).get("box", 0) if win.prog else 0)

    def coach_move(before, mv):
        state["typed"] = bool(win.persona.reason.text().strip())
        return original_coach_move(before, mv)

    def score(k, ok):
        original_score(k, ok)
        secs = time.monotonic() - state["t0"] if state["key"] == k else None
        state["key"] = None
        slow = bool(ok and secs and secs > slow_secs() and not state["typed"])
        if slow and state["box"] > 0 and win.prog:  # benar tapi lambat: jangan naik kotak
            p = win.prog.data["pos"][k]
            p["box"], p["due"] = state["box"], win.prog.session + 1
            win.prog.save()
            win.say(t("Correct, but slow ({s} s): this position returns next session.",
                      "Benar, tetapi lambat ({s} dtk): posisi ini muncul lagi di sesi berikutnya.", s=round(secs)))
        data = read_log()
        day = data.setdefault(datetime.date.today().isoformat(), {"n": 0, "ok": 0, "slow": 0, "open": {}})
        day["n"] += 1
        day["ok"] += int(ok)
        day["slow"] += int(slow)
        name, b = None, chess.Board()
        for mv in win.board.move_stack:
            b.push(mv)
            name = win.name_of(key(b)) or name
        entry = day["open"].setdefault(name or "-", [0, 0])
        entry[0] += 1
        entry[1] += int(not ok)
        if win.prog:
            day["mastered"] = sum(p.get("box", 0) >= 3 for p in win.prog.data["pos"].values())
        write_log(data)

    win.advance, win.score, win.coach_move = advance, score, coach_move

    # ---------- posisi yang perlu diulang ----------
    def review_counts():
        """(perlu diulang pada sesi berikutnya, belum pernah dilatih) untuk warna yang sedang dipilih."""
        if not (win.book and win.prog):
            return 0, 0
        user = win.side.currentText() == "White"
        due = new = 0
        seen, todo = set(), [chess.Board()]
        while todo:
            b = todo.pop()
            k = key(b)
            if k in seen or len(seen) > 20000:
                continue
            seen.add(k)
            moves = win.book.get(k, [])
            if moves and b.turn == user:
                p = win.prog.data["pos"].get(k)
                new += p is None
                due += p is not None and p.get("due", 0) <= win.prog.session + 1
            for mv in moves:
                if mv in b.legal_moves:
                    c = b.copy(stack=False)
                    c.push(mv)
                    todo.append(c)
        return due, new

    def train_now():
        win.show_work("Train")
        win.start()
        win._mark_nav()

    original_home = win.show_home

    def show_home():
        original_home()
        area = win.home.layout().itemAt(win.home.layout().count() - 1).widget()
        col = area.widget().layout()
        due, new = review_counts()
        card = QFrame(objectName="kpi")
        row = QHBoxLayout(card)
        label = QLabel(
            f"<span style='font-size:22px; color:{T()['gold']}'>{due}</span> "
            + t("positions to review", "posisi perlu diulang")
            + f" \u00b7 {new} " + t("new", "baru"))
        label.setToolTip(t("Counted for your next training session and the colour now selected.",
                           "Dihitung untuk sesi latihan berikutnya dan warna yang sedang dipilih."))
        row.addWidget(label, 1)
        for text, fn, kind in ((t("Train now", "Latih sekarang"), train_now, "primary"),
                               (t("Progress report", "Laporan progres"), report_dialog, ""),
                               (t("Plans && model games", "Rencana && partai contoh"), plans_dialog, "")):
            b = QPushButton(text, objectName=kind)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, fn=fn: fn())
            row.addWidget(b)
            if fn is train_now:
                b.setEnabled(bool(win.book))
        col.insertWidget(1, card)

    win.show_home = show_home

    # ---------- laporan progres ----------
    def weekly():
        data, today = read_log(), datetime.date.today()
        monday = today - datetime.timedelta(today.weekday())
        weeks, openings = [], {}
        for i in range(WEEKS - 1, -1, -1):
            start = monday - datetime.timedelta(7 * i)
            days = [data[d] for d in sorted(data)
                    if start <= datetime.date.fromisoformat(d) < start + datetime.timedelta(7)]
            mastered = [d["mastered"] for d in days if "mastered" in d]
            weeks.append({"start": start, "n": sum(d["n"] for d in days), "ok": sum(d["ok"] for d in days),
                          "slow": sum(d["slow"] for d in days), "mastered": mastered[-1] if mastered else None})
            for d in days:
                for name, (n, bad) in d["open"].items():
                    o = openings.setdefault(name, [0, 0])
                    o[0] += n
                    o[1] += bad
        weak = sorted(((bad / n, bad, n, name) for name, (n, bad) in openings.items() if bad), reverse=True)[:5]
        return weeks, weak

    def chart_image(weeks, ink, muted, back, bar, line):
        w, h = 760, 280
        img = QImage(w * 2, h * 2, QImage.Format_ARGB32)
        img.fill(QColor(back))
        p = QPainter(img)
        p.scale(2, 2)
        p.setRenderHint(QPainter.Antialiasing)
        left, top, bottom, step = 44, 30, h - 36, (w - 60) / WEEKS
        for pct in (0, 50, 100):
            y = bottom - (bottom - top) * pct / 100
            p.setPen(QPen(QColor(muted), 0.5))
            p.drawLine(QPointF(left, y), QPointF(w - 16, y))
            p.drawText(QRectF(0, y - 8, left - 6, 16), Qt.AlignRight, f"{pct}%")
        top_mastered, points = max([x["mastered"] or 0 for x in weeks] + [1]), []
        for i, x in enumerate(weeks):
            cx = left + step * i + step / 2
            if x["n"]:
                height = (bottom - top) * x["ok"] / x["n"]
                p.fillRect(QRectF(cx - 18, bottom - height, 36, height), QColor(bar))
                p.setPen(QColor(ink))
                p.drawText(QRectF(cx - 40, bottom - height - 18, 80, 16), Qt.AlignCenter,
                           f"{x['ok'] / x['n']:.0%}")
            if x["mastered"] is not None:
                points.append((QPointF(cx, bottom - (bottom - top) * x["mastered"] / top_mastered), x["mastered"]))
            p.setPen(QColor(muted))
            p.drawText(QRectF(cx - 40, bottom + 6, 80, 16), Qt.AlignCenter, x["start"].strftime("%d/%m"))
        p.setPen(QPen(QColor(line), 2.5))
        for (a, _), (b, _) in zip(points, points[1:]):
            p.drawLine(a, b)
        p.setBrush(QColor(line))
        for pt, _n in points:
            p.drawEllipse(pt, 4, 4)
        p.setPen(QColor(ink))
        p.drawText(QRectF(left, 4, w - left, 18), Qt.AlignLeft,
                   t("Bars: accuracy per week.  Line: mastered positions (highest {n}).",
                     "Batang: akurasi per minggu.  Garis: posisi dikuasai (tertinggi {n}).", n=top_mastered))
        p.end()
        return img

    def report_html(weeks, weak):
        name = html.escape(str(win.cfg.value("player_name", "") or t("Player", "Pemain")))
        rows = "".join(
            f"<tr><td>{x['start']:%d/%m/%Y}</td><td align='right'>{x['n']}</td><td align='right'>"
            f"{format(x['ok'] / x['n'], '.0%') if x['n'] else '-'}</td><td align='right'>{x['slow']}</td>"
            f"<td align='right'>{x['mastered'] if x['mastered'] is not None else '-'}</td></tr>" for x in weeks)
        items = "".join(f"<li>{html.escape(o)}: {bad}/{n} " + t("wrong", "salah") + "</li>"
                        for _r, bad, n, o in weak) or "<li>-</li>"
        head = "".join(f"<th>{x}</th>" for x in (
            t("Week", "Minggu"), t("Answers", "Jawaban"), t("Accuracy", "Akurasi"),
            t("Slow", "Lambat"), t("Mastered", "Dikuasai")))
        return (f"<h2>{t('Training report', 'Laporan latihan')} - {name}</h2>"
                f"<p>{datetime.date.today():%d/%m/%Y}</p><img src='chart.png' width='700'>"
                f"<table border='1' cellpadding='5' cellspacing='0'><tr>{head}</tr>{rows}</table>"
                f"<h3>{t('Weakest openings', 'Pembukaan terlemah')}</h3><ul>{items}</ul>")

    def export(kind):
        path, _ = QFileDialog.getSaveFileName(
            win, t("Export report", "Ekspor laporan"),
            str(win.user_dir() / f"report-{datetime.date.today()}.{kind}"), f"{kind.upper()} (*.{kind})")
        if path:
            save_report(path)

    def save_report(path):
        weeks, weak = weekly()
        img = chart_image(weeks, "#111111", "#777777", "#ffffff", "#b8893a", "#7d2432")
        body = report_html(weeks, weak)
        if path.lower().endswith(".pdf"):
            doc = QTextDocument()
            doc.addResource(QTextDocument.ImageResource, QUrl("chart.png"), img)
            doc.setHtml(body)
            writer = QPdfWriter(path)
            doc.print_(writer)
        else:
            raw = QByteArray()
            buf = QBuffer(raw)
            buf.open(QIODevice.WriteOnly)
            img.save(buf, "PNG")
            uri = "data:image/png;base64," + base64.b64encode(bytes(raw)).decode()
            with open(path, "w", encoding="utf-8") as f:
                f.write("<meta charset='utf-8'>" + body.replace("chart.png", uri))

    def report_dialog(show=True):
        weeks, weak = weekly()
        tk = T()
        d = QDialog(win)
        d.setWindowTitle(t("Progress report", "Laporan progres"))
        v = QVBoxLayout(d)
        view = QTextBrowser()
        img = chart_image(weeks, tk["text"], tk["muted"], tk["panel"], tk["gold"], tk["good"])
        view.document().addResource(QTextDocument.ImageResource, QUrl("chart.png"), img)
        view.setHtml(report_html(weeks, weak))
        v.addWidget(view)
        row = QHBoxLayout()
        spin = QSpinBox()
        spin.setRange(3, 120)
        spin.setValue(slow_secs())
        spin.setSuffix(t(" s", " dtk"))
        spin.valueChanged.connect(lambda n: win.cfg.setValue("slow_secs", n))
        row.addWidget(QLabel(t("A correct answer counts as slow after", "Jawaban benar dianggap lambat setelah")))
        row.addWidget(spin)
        row.addStretch(1)
        for kind in ("pdf", "html"):
            b = QPushButton(t("Export ", "Ekspor ") + kind.upper())
            b.clicked.connect(lambda _=False, kind=kind: export(kind))
            row.addWidget(b)
        v.addLayout(row)
        d.resize(780, 640)
        if show:
            d.exec()
        return d

    # ---------- rencana pembukaan + partai contoh ----------
    def load_games(path, limit=2000):
        games = []
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                while len(games) < limit:
                    g = chess.pgn.read_game(f)
                    if g is None:
                        break
                    games.append(g)
        except OSError:
            pass
        return games

    def reaches(game, target):
        b = game.board()
        for i, mv in enumerate(game.mainline_moves()):
            if i >= 20:
                break
            b.push(mv)
            if b.epd() == target:
                return True
        return False

    def plans_dialog(show=True):
        d = QDialog(win)
        d.setWindowTitle(t("Plans and model games", "Rencana dan partai contoh"))
        row = QHBoxLayout(d)
        left, right = QVBoxLayout(), QVBoxLayout()
        view = BoardWidget(chess.Board())
        view.themed = True
        view.setFixedSize(420, 420)
        choice = QComboBox()
        choice.addItems([p[0] for p in PLANS])
        text = QLabel()
        text.setWordWrap(True)
        text.setMinimumWidth(380)
        text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        games_box, move_label = QListWidget(), QLabel()
        d.games, d.shown, d.line, d.ply = load_games(str(win.cfg.value("model_pgn", ""))), [], [], 0
        d.start = chess.Board()

        def render():
            b = d.start.copy()
            sans, comment = [], ""
            for node in d.line[:d.ply]:
                sans.append((f"{b.fullmove_number}." if b.turn else "") + b.san(node.move))
                b.push(node.move)
                c = getattr(node, "comment", None) or getattr(node, "comments", "")
                comment = c if isinstance(c, str) else " ".join(c)
            view.board.set_fen(b.fen())
            view.flipped = False
            view.clear_view(d.line[d.ply - 1].move if d.ply else None)
            view.update()
            move_label.setText(" ".join(sans[-8:]) + (f"<br><i>{html.escape(comment)}</i>" if comment else ""))

        def show_plan(i):
            name, moves, white, black, breaks = PLANS[i]
            text.setText(
                f"<h2>{name}</h2><p>{moves}</p>"
                f"<p><b>{t('White', 'Putih')}:</b> {pick(white)}</p><p><b>{t('Black', 'Hitam')}:</b> {pick(black)}</p>"
                f"<p><b>{t('Key pawn breaks', 'Dorongan pion kunci')}:</b> {pick(breaks)}</p>")
            board = plan_board(moves)
            d.shown = [g for g in d.games if reaches(g, board.epd())]
            games_box.clear()
            games_box.addItems([f"{g.headers.get('White', '?')} - {g.headers.get('Black', '?')}  "
                                f"{g.headers.get('Result', '')}  {g.headers.get('Date', '')[:4].strip('?')}" for g in d.shown])
            if not d.shown:
                games_box.addItem(t("No model game for this opening yet. Import a PGN file.",
                                    "Belum ada partai contoh untuk pembukaan ini. Impor file PGN."))
            d.line, d.ply, d.start = [], 0, board
            render()

        def open_game(i):
            if 0 <= i < len(d.shown):
                game = d.shown[i]
                d.start, d.line, d.ply = game.board(), list(game.mainline()), 0
                render()

        def step(n):
            d.ply = max(0, min(len(d.line), d.ply + n))
            render()

        def import_pgn():
            path, _ = QFileDialog.getOpenFileName(d, t("Model games", "Partai contoh"), "", "PGN (*.pgn)")
            if path:
                win.cfg.setValue("model_pgn", path)
                d.games = load_games(path)
                show_plan(choice.currentIndex())

        choice.currentIndexChanged.connect(show_plan)
        games_box.currentRowChanged.connect(open_game)
        left.addWidget(view)
        nav = QHBoxLayout()
        for label, n in (("\u23ee", -999), ("\u25c0", -1), ("\u25b6", 1), ("\u23ed", 999)):
            b = QPushButton(label)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=False, n=n: step(n))
            nav.addWidget(b)
        left.addLayout(nav)
        left.addWidget(move_label)
        left.addStretch(1)
        right.addWidget(choice)
        right.addWidget(text)
        right.addWidget(games_box, 1)
        imp = QPushButton(t("Import model games (PGN)", "Impor partai contoh (PGN)"))
        imp.setAutoDefault(False)
        imp.clicked.connect(lambda _=False: import_pgn())
        right.addWidget(imp)
        row.addLayout(left)
        row.addLayout(right, 1)
        here = match_plan(win.board.move_stack)
        choice.setCurrentIndex(here or 0)
        show_plan(choice.currentIndex())
        d.resize(900, 620)
        d.choice, d.open_game, d.step = choice, open_game, step
        if show:
            d.exec()
        return d

    win.trainer_api = {"report": report_dialog, "plans": plans_dialog, "save": save_report,
                       "counts": review_counts, "state": state}
