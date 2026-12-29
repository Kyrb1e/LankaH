import json, random, time, html, uuid
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QDialog, QComboBox, QCheckBox, QPushButton, QLabel, QMenu,
                               QTextBrowser, QPlainTextEdit, QHBoxLayout, QVBoxLayout,
                               QListWidget, QListWidgetItem, QFileDialog, QMessageBox, QInputDialog, QWidget)

DAYS = [0, 1, 2, 4, 7, 14]  # interval Leitner, dipadatkan untuk persiapan turnamen
CUR = "Repertoire yang sedang dimuat"


def install(G, win):
    chess, key = G["chess"], G["key"]
    store = win.user_dir() / "flashcards.json"
    try:
        data = json.loads(store.read_text("utf-8"))
    except (OSError, ValueError):
        data = {}

    def save():
        tmp = store.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
        tmp.replace(store)

    def library():
        names, traps = {}, {}
        try:
            entries = json.loads(G["LIB"].read_text("utf-8"))
        except (OSError, ValueError):
            return names, traps
        for e in entries:
            b, path = chess.Board(), []
            try:
                for u in e["moves"]:
                    path.append(key(b))
                    b.push_uci(u)
            except ValueError:
                continue
            names[key(b)] = f"{e['eco']} {e['name']}"
            if "trap" in e["name"].lower() or "gambit" in e["name"].lower():
                for k in path[6:]:
                    traps.setdefault(k, set()).add(e["name"])
        return names, traps

    def cards_from(rep, side, book, cp, short):
        target, seen, trans, out = cp * 2, set(), set(), {}

        def walk(b):
            k, n = key(b), len(b.move_stack)
            if k in seen:
                trans.add(k)
                return
            seen.add(k)
            moves = [m for m in book.get(k, []) if m in b.legal_moves]
            if n == target or (short and not moves and 12 <= n < target):
                out[k] = dict(rep=rep, side=side, cp=cp, board=b.copy(), book=book, trans=trans,
                              id=f"{side}|{cp}|{k}")
                return
            for m in moves:
                b.push(m)
                walk(b)
                b.pop()

        walk(chess.Board())
        return list(out.values())

    def san(board, moves):
        return board.variation_san(moves) if moves else "-"

    def facts(b, color):
        """Rencana heuristik dari struktur posisi."""
        out, sq = [], chess.square_name
        home = 0 if color else 7
        minors = [sq(s) for s in b.pieces(2, color) | b.pieces(3, color) if chess.square_rank(s) == home]
        if minors:
            out.append("Selesaikan pengembangan perwira di " + ", ".join(minors) + ".")
        if b.has_castling_rights(color):
            out.append("Raja belum rokade: amankan raja sebelum membuka pusat.")
        breaks = []
        probe = b.copy(stack=False)
        probe.turn, probe.ep_square = color, None
        for m in probe.legal_moves:
            if probe.piece_type_at(m.from_square) == chess.PAWN and not probe.is_capture(m):
                hit = chess.SquareSet(chess.BB_PAWN_ATTACKS[color][m.to_square]) & b.pieces(1, not color)
                if hit and 2 <= chess.square_file(m.to_square) <= 5:
                    breaks.append(sq(m.to_square)[0:2])
        if breaks:
            out.append("Dobrakan pion yang perlu disiapkan: " + ", ".join(sorted(set(breaks))) + ".")
        files = []
        for f in range(8):
            if not any(chess.square_file(s) == f for s in b.pieces(1, color)):
                files.append("abcdefgh"[f])
        if files and b.pieces(4, color):
            out.append("Lajur terbuka/setengah terbuka untuk benteng: " + ", ".join(files) + ".")
        if len(b.pieces(3, color)) == 2 and len(b.pieces(3, not color)) < 2:
            out.append("Anda punya pasangan gajah: buka posisi.")
        return out or ["Perbaiki perwira paling pasif dan awasi dobrakan lawan."]

    def tactics(b):
        out = []
        for m in b.legal_moves:
            victim = b.piece_type_at(m.to_square)
            loose = victim and (not b.is_attacked_by(not b.turn, m.to_square)
                                or victim > b.piece_type_at(m.from_square))
            if b.gives_check(m) or loose:
                out.append(b.san(m))
        return ", ".join(out[:8]) or "tidak ada skak atau tangkapan menguntungkan yang langsung"

    class Review(QDialog):
        def __init__(self):
            super().__init__(win)
            self.setWindowTitle("Tournament Flashcard Review")
            self.setWindowFlags(Qt.Window)  # title bar normal: minimize, maximize, tutup
            area = win.screen().availableGeometry()
            self.resize(min(1000, area.width() - 40), min(680, area.height() - 60))
            self.move(area.x() + 20, area.y() + 10)
            self.names, self.traps = library()
            self.queue, self.card, self.rated = [], None, 0
            self.rep, self.side, self.cp = QComboBox(), QComboBox(), QComboBox()
            self.rep.addItems(["Semua repertoire", CUR] + sorted(win.custom))
            self.side.addItems(["Semua sisi", "Putih", "Hitam"])
            self.cp.addItems(["10 & 20 langkah", "10 langkah", "20 langkah"])
            self.short = QCheckBox("Sertakan line pendek (min. 6 langkah)")
            top = QHBoxLayout()
            for w in (self.rep, self.side, self.cp, self.short):
                top.addWidget(w)
            top.addWidget(self.button("Mulai review", lambda: self.start(False)))
            top.addWidget(self.button("Pemanasan cepat (10 acak)", lambda: self.start(True)))
            self.view = G["BoardWidget"](chess.Board())
            self.view.locked = True
            self.view.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.head = QLabel("Pilih filter, lalu mulai.")
            self.head.setWordWrap(True)
            self.back = QTextBrowser()
            self.note = QPlainTextEdit()
            self.note.setPlaceholderText("Catatan Anda: rencana, jebakan, ide lawan (tersimpan per posisi)")
            self.note.setMaximumHeight(90)
            self.flip = self.button("Buka kartu (Spasi)", self.reveal, "Space")
            grades = QHBoxLayout()
            self.grades = [self.button(t, lambda _=False, g=g: self.grade(g), str(g + 1))
                           for g, t in enumerate(["1 · Lupa", "2 · Ragu", "3 · Lancar"])]
            for w in self.grades:
                grades.addWidget(w)
            right = QVBoxLayout()
            for w in (self.head, self.flip, self.back, self.note):
                right.addWidget(w)
            right.addLayout(grades)
            body = QHBoxLayout()
            body.addWidget(self.view, 3)
            body.addLayout(right, 2)
            top.addWidget(self.button("✕ Tutup", self.close))
            root = QVBoxLayout(self)
            root.addLayout(top)
            root.addLayout(body, 1)
            self.show_front(False)

        def button(self, text, fn, shortcut=None):
            b = QPushButton(text)
            b.setAutoDefault(False)
            b.clicked.connect(fn)
            if shortcut:
                b.setShortcut(QKeySequence(shortcut))
            return b

        def show_front(self, on):
            self.flip.setVisible(on)
            self.back.setVisible(False)
            self.note.setVisible(False)
            for w in self.grades:
                w.setEnabled(False)

        def pool(self):
            want = self.rep.currentText()
            sources = []
            if want in ("Semua repertoire", CUR) and win.book:
                side = "Black" if win.side.currentText().startswith("B") else "White"
                sources.append((win.rep or CUR, side, win.book))
            for nm, r in win.custom.items():
                if want in ("Semua repertoire", nm) and r.get("lines"):
                    sources.append((nm, r["side"], win._book_from_lines(r["lines"])))
            cps = [[10, 20], [10], [20]][self.cp.currentIndex()]
            side_want = [None, "White", "Black"][self.side.currentIndex()]
            cards = {}
            for rep, side, book in sources:
                if side_want in (None, side):
                    for cp in cps:
                        for c in cards_from(rep, side, book, cp, self.short.isChecked()):
                            cards.setdefault(c["id"], c)
            return list(cards.values())

        def start(self, quick):
            cards, now = self.pool(), time.time()
            state = lambda c: data.get(c["id"], {})
            if quick:  # acak berbobot: kartu box rendah lebih sering terpilih
                cards.sort(key=lambda c: random.random() ** (1 + state(c).get("box", 1)), reverse=True)
                self.queue = cards[:10]
            else:
                due = [c for c in cards if state(c).get("due", 0) <= now]
                random.shuffle(due)
                due.sort(key=lambda c: state(c).get("box", 1))
                self.queue = due
            self.rated = 0
            self.next(f"Tidak ada kartu jatuh tempo ({len(cards)} kartu cocok dengan filter). "
                      "Muat repertoire, ubah filter, atau pakai Pemanasan cepat.")

        def next(self, empty="Sesi selesai."):
            if not self.queue:
                self.card = None
                self.head.setText(f"{empty} Dinilai: {self.rated}.")
                self.show_front(False)
                return
            c = self.card = self.queue.pop(0)
            b = c["board"]
            self.view.board = b
            self.view.flipped = c["side"] == "Black"
            self.view.last = b.peek() if b.move_stack else None
            self.view.update()
            name, walk = c["rep"], chess.Board()
            for m in b.move_stack:
                walk.push(m)
                name = self.names.get(key(walk), name)
            turn = "Putih" if b.turn else "Hitam"
            who = "giliran Anda" if turn == ("Putih" if c["side"] == "White" else "Hitam") else "giliran lawan"
            self.head.setText(f"<h3>{html.escape(name)}</h3>{html.escape(c['rep'])} · checkpoint {c['cp']} · "
                              f"{len(b.move_stack) / 2:g} langkah dimainkan<br><b>{turn} jalan ({who})</b> · "
                              f"sisa {len(self.queue)}")
            self.show_front(True)

        def reveal(self):
            c = self.card
            if not c or self.back.isVisible():
                return
            b, book = c["board"], c["book"]
            color = c["side"] == "White"
            esc = html.escape
            line, probe = [], b.copy()
            while len(line) < 8 and book.get(key(probe)):
                m = book[key(probe)][0]
                if m not in probe.legal_moves:
                    break
                line.append(m)
                probe.push(m)
            alts = [b.san(m) for m in book.get(key(b), []) if m in b.legal_moves]
            traps, walk = set(), chess.Board()
            for m in b.move_stack:
                walk.push(m)
                traps |= self.traps.get(key(walk), set())
            parts = ["<h4>Rencana utama (otomatis)</h4><ul>"]
            parts += [f"<li>{esc(t)}</li>" for t in facts(b, color)]
            parts.append(f"</ul><h4>Lanjutan repertoire</h4>{esc(san(b, line))}")
            if len(alts) > 1:
                parts.append(f"<br>Pilihan di posisi ini: {esc(', '.join(alts))}")
            if line:
                why = G["coach_line"](b, line[0], book=True)[1]  # (mood, sentence)
                parts.append(f"<p>{why}</p>")
            parts.append(f"<h4>Ide taktis ({'Putih' if b.turn else 'Hitam'})</h4>{esc(tactics(b))}")
            eng = self.engine_line(b)
            if eng:
                parts.append(f"<br>Engine: {esc(eng)}")
            parts.append("<h4>Jebakan & transposisi</h4>")
            if key(b) in c["trans"]:
                parts.append("Posisi ini juga tercapai lewat urutan langkah lain.<br>")
            parts.append(esc("; ".join(sorted(traps)[:6])) or "Tidak ada gambit/jebakan bernama di pustaka untuk jalur ini.")
            parts.append(f"<h4>Jalur ke posisi</h4>{esc(san(chess.Board(), list(b.move_stack)))}")
            self.back.setHtml("".join(parts))
            self.note.setPlainText(data.get(c["id"], {}).get("note", ""))
            self.back.setVisible(True)
            self.note.setVisible(True)
            self.flip.setVisible(False)
            for w in self.grades:
                w.setEnabled(True)

        def engine_line(self, b):
            if not win.engine_path:
                return ""
            try:
                flags = {"creationflags": G["NO_WINDOW"]} if isinstance(G["NO_WINDOW"], int) else G["NO_WINDOW"]
                with chess.engine.SimpleEngine.popen_uci(win.engine_path, **flags) as e:
                    pv = e.analyse(b, chess.engine.Limit(time=0.6)).get("pv", [])
                return san(b, pv[:8])
            except Exception as ex:
                G["log_error"](f"flashcard engine: {ex}")
                return ""

        def grade(self, g):
            c = self.card
            if not c or not self.back.isVisible():
                return
            s = data.setdefault(c["id"], {"box": 1})
            s["box"] = [0, max(1, s["box"] - 1), min(5, s["box"] + 1)][g]
            s["due"] = time.time() + DAYS[s["box"]] * 86400
            s["note"] = self.note.toPlainText()
            save()
            self.rated += 1
            if g < 2:  # Lupa muncul lagi setelah 2 kartu, Ragu setelah 6
                self.queue.insert([2, 6][g], c)
            self.next()

    act = QAction("Tournament Flashcard Review\tCtrl+Shift+T", win)
    act.setShortcut(QKeySequence("Ctrl+Shift+T"))
    opened = []

    def open_review():  # non-modal: jendela utama (dan tombol X-nya) tetap bisa dipakai
        if not opened or not opened[0].isVisible():
            opened[:] = [Review()]
        opened[0].show()
        opened[0].raise_()
        opened[0].activateWindow()

    act.triggered.connect(open_review)
    win.addAction(act)
    for m in win.findChildren(QMenu):
        if m.parent() == win and not m.title():
            m.addAction(act)
    btn = QPushButton("Flashcard")
    btn.clicked.connect(act.trigger)
    corner = QWidget()  # di kanan tab Overview / Engine, agar bar atas tidak sesak
    bar = QHBoxLayout(corner)
    bar.setContentsMargins(0, 0, 0, 4)
    bar.addWidget(btn)
    win.right_tabs.setCornerWidget(corner, Qt.TopRightCorner)

    # ---------- Export / Import repertoire ----------
    def book_lines(book):
        out, b = [], chess.Board()

        def walk(seen):
            k = key(b)
            moves = [] if k in seen or len(b.move_stack) >= 80 else \
                [m for m in book.get(k, []) if m in b.legal_moves]
            if not moves:
                if b.move_stack and len(out) < 5000:
                    out.append([m.uci() for m in b.move_stack])
                return
            for m in moves:
                if len(out) >= 5000:
                    break
                b.push(m)
                walk(seen | {k})
                b.pop()

        walk(frozenset())
        return out

    def sources():
        found = {n: (r["side"], r["lines"]) for n, r in win.custom.items() if r.get("lines")}
        if win.book and not win.rep.startswith("Custom: "):
            side = "Black" if win.side.currentText().startswith("B") else "White"
            found[win.rep or CUR] = (side, None)
        return found

    def replay(line):
        """(board sebelum langkah, move) untuk setiap langkah legal."""
        b = chess.Board()
        for u in line:
            m = chess.Move.from_uci(u)
            if m not in b.legal_moves:
                raise ValueError("langkah ilegal: " + u)
            yield b, m
            b.push(m)

    def pack(names, progress):
        win._note_flush()
        have, reps, notes, cards = sources(), [], {}, {}
        for n in names:
            side, lines = have[n]
            lines = book_lines(win.book) if lines is None else lines
            reps.append(dict(name=n, side=side, lines=lines))
            for line in lines:
                for b, m in replay(line):
                    k = f"{key(b)}|{m.uci()}"
                    if k in win.notes:
                        notes[k] = win.notes[k]
                    after = b.copy(stack=False)
                    after.push(m)
                    for cp in (10, 20):
                        cid = f"{side}|{cp}|{key(after)}"
                        if cid in data:
                            cards[cid] = data[cid] if progress else {"note": data[cid].get("note", "")}
        return dict(format="lankeshwara-reps", version=1, reps=reps, notes=notes, cards=cards)

    def write_pgn(bundle, path):
        with open(path, "w", encoding="utf-8") as f:
            for r in bundle["reps"]:
                for line in r["lines"]:
                    game = node = chess.pgn.Game()
                    game.headers["Event"] = game.headers[r["side"]] = r["name"]
                    for b, m in replay(line):
                        node = node.add_variation(m)
                        text = bundle["notes"].get(f"{key(b)}|{m.uci()}", "").replace("{", "(").replace("}", ")")
                        if hasattr(node, "comments"):  # python-chess versi baru
                            node.comments = [text] if text else []
                        else:
                            node.comment = text
                    print(game, file=f, end="\n\n")

    def read_pgn(path, name, side):
        lines, notes = [], {}
        with open(path, encoding="utf-8", errors="replace") as f:
            while len(lines) < 5000:
                game = chess.pgn.read_game(f)
                if game is None:
                    break
                if game.board().fen() != chess.STARTING_FEN:
                    continue
                todo = [(game, [])]
                while todo and len(lines) < 5000:
                    node, path_uci = todo.pop()
                    if not node.variations and path_uci:
                        lines.append(path_uci)
                    for c in reversed(node.variations):
                        text = " ".join(c.comments) if hasattr(c, "comments") else c.comment
                        if text.strip():
                            notes[f"{key(node.board())}|{c.move.uci()}"] = text.strip()
                        todo.append((c, path_uci + [c.move.uci()]))
        return dict(format="lankeshwara-reps", reps=[dict(name=name, side=side, lines=lines)], notes=notes, cards={})

    def unpack(bundle, on_conflict):
        """Gabungkan bundle; catatan dan progres milik sendiri tidak pernah ditimpa."""
        if bundle.get("format") != "lankeshwara-reps":
            raise ValueError("bukan file repertoire Lankeshwara")
        clean = []  # validasi semua dulu, baru ubah data
        for r in bundle["reps"]:
            lines = [list(line) for line in r["lines"][:5000] if line]
            for line in lines:
                list(replay(line))
            if r["side"] not in ("White", "Black"):
                raise ValueError("sisi tidak dikenal")
            if lines:
                clean.append((str(r["name"]).strip()[:60] or "Import", r["side"], lines))
        notes = {str(k): v for k, v in bundle.get("notes", {}).items() if isinstance(v, str)}
        cards = {}
        for k, v in bundle.get("cards", {}).items():
            cards[str(k)] = {"box": min(5, max(0, int(v.get("box", 1)))), "due": float(v.get("due", 0)),
                             "note": str(v.get("note", ""))}
        win._note_flush()
        done = []
        for name, side, lines in clean:
            if name in win.custom:
                choice = on_conflict(name, win.custom[name]["side"] == side)
                if choice == "skip":
                    continue
                if choice == "copy":
                    base, i = name, 2
                    while name in win.custom:
                        name, i = f"{base} ({i})", i + 1
            r = win.custom.setdefault(name, dict(id=uuid.uuid4().hex[:8], side=side,
                                                 created=time.strftime("%Y-%m-%d"), lines=[]))
            for line in lines:
                G["merge_line"](r["lines"], line)
            done.append(name)
        if done:
            for k, v in notes.items():
                win.notes.setdefault(k, v)
            for k, v in cards.items():
                data.setdefault(k, v)
            save()
            win._store(win.custom_path(), win.custom)
            win._store(win.notes_path(), win.notes)
            for n in done:
                if win.rep == f"Custom: {n}":
                    win._reload_custom_book(n)
            win.refresh_note(force=True)
        return done

    def share_dialog():
        d = QDialog(win)
        d.setWindowTitle("Export / Import Reps")
        d.resize(460, 420)
        box = QVBoxLayout(d)
        box.addWidget(QLabel("Centang repertoire yang akan di-export:"))
        lst = QListWidget()
        box.addWidget(lst)
        prog = QCheckBox("Sertakan progres flashcard (untuk backup pribadi)")
        box.addWidget(prog)

        def fill():
            lst.clear()
            for n, (side, _) in sorted(sources().items()):
                it = QListWidgetItem(f"{n}  [{'Putih' if side == 'White' else 'Hitam'}]", lst)
                it.setData(Qt.UserRole, n)
                it.setCheckState(Qt.Checked)

        def export():
            names = [lst.item(i).data(Qt.UserRole) for i in range(lst.count())
                     if lst.item(i).checkState() == Qt.Checked]
            if not names:
                return
            path, kind = QFileDialog.getSaveFileName(d, "Export", "reps.lreps",
                                                     "Lankeshwara Reps (*.lreps);;PGN (*.pgn)")
            if not path:
                return
            try:
                bundle = pack(names, prog.isChecked())
                if "pgn" in kind or path.lower().endswith(".pgn"):
                    write_pgn(bundle, path)
                else:
                    with open(path, "w", encoding="utf-8") as f:
                        json.dump(bundle, f, ensure_ascii=False)
                QMessageBox.information(d, "Export", f"{len(names)} repertoire disimpan ke {path}")
            except (OSError, ValueError) as ex:
                QMessageBox.warning(d, "Export gagal", str(ex))

        def conflict(name, same_side):
            m = QMessageBox(d)
            m.setTextFormat(Qt.PlainText)
            m.setText(f"'{name}' sudah ada.")
            merge = m.addButton("Gabungkan", QMessageBox.AcceptRole) if same_side else None
            copy = m.addButton("Simpan sebagai salinan", QMessageBox.ActionRole)
            skip = m.addButton("Lewati", QMessageBox.RejectRole)
            m.setEscapeButton(skip)
            m.exec()
            return "merge" if m.clickedButton() == merge and merge else "copy" if m.clickedButton() == copy else "skip"

        def load():
            path, _ = QFileDialog.getOpenFileName(d, "Import", "", "Reps (*.lreps *.pgn)")
            if not path:
                return
            try:
                if path.lower().endswith(".pgn"):
                    side, ok = QInputDialog.getItem(d, "Import PGN", "Anda melatih sisi:", ["White", "Black"], 0, False)
                    if not ok:
                        return
                    bundle = read_pgn(path, Path(path).stem, side)
                else:
                    if Path(path).stat().st_size > 20_000_000:
                        raise ValueError("file terlalu besar")
                    bundle = json.loads(Path(path).read_text("utf-8"))
                done = unpack(bundle, conflict)
                QMessageBox.information(d, "Import", f"{len(done)} repertoire diimport. "
                                                     "Buka lewat Menu > Custom Repertoires.")
                fill()
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as ex:
                QMessageBox.warning(d, "Import gagal", str(ex))

        row = QHBoxLayout()
        for text, fn in (("Export...", export), ("Import...", load), ("Tutup", d.close)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        box.addLayout(row)
        fill()
        d.exec()

    share = QAction("Export / Import Reps", win)
    share.triggered.connect(share_dialog)
    for m in win.findChildren(QMenu):
        if m.parent() == win and not m.title():
            m.addAction(share)
    sbtn = QPushButton("Export/Import")
    sbtn.clicked.connect(share.trigger)
    bar.addWidget(sbtn)
    corner.adjustSize()
    win.share_api = (pack, unpack, write_pgn, read_pgn)

    # ---------- Perbaikan tampilan ----------
    original_history, original_note = win.refresh_history, win._note_html

    def refresh_history():
        original_history()
        h = win.history
        for i in range(h.count()):  # kolom sejajar (font monospace): nomor, Putih, Hitam
            number, white, *black = h.item(i).text().split()
            h.item(i).setText(f"{number:>4} {white:<8}{black[0] if black else ''}")
        h.ensurePolished()
        need = max(h.sizeHintForColumn(0), h.fontMetrics().horizontalAdvance("99.  Nbxd7+   Nbxd7+") + 24)
        h.setMinimumWidth(need + 2 * h.frameWidth() + h.verticalScrollBar().sizeHint().width() + 8)

    def note_html(before, mv):
        return original_note(before, mv).replace(" Opening: ", "<br><br>Opening: ", 1).replace(" Pembukaan: ", "<br><br>Pembukaan: ", 1)

    win.refresh_history, win._note_html = refresh_history, note_html
    win.refresh_history()
    win.refresh_note(force=True)
