"""Kurikulum Learn: bank soal + coach (petunjuk, penjelasan, bintang, ulangan). Dipasang lewat install(G, win).
Teks "English~Indonesia". Goal: mate | collect | safe | check | "e2e4,d2d4" (salah satu) |
"a1a8 c8c7 a8h8" (rangkaian: langkahmu, balasan, langkahmu, ...)."""
import json

import chess
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

import bahasa


# judul pelajaran lama -> (rangkuman, petunjuk, [soal tambahan: (fen, goal, tugas, penjelasan)])
CAP = "Capture every pawn.~Makan semua pion."
MATE = "Checkmate in one move.~Mat dalam satu langkah."
EXTRA = {
 "The rook": ("Rooks are strongest on open lines.~Benteng paling kuat di jalur terbuka.", "Look along the file and the rank.~Lihat sepanjang lajur dan baris.",
  [("8/8/1p3p2/8/8/8/8/1R6 w - - 0 1", "collect", CAP, "A rook changes from file to rank to reach the next target.~Benteng pindah dari lajur ke baris untuk mencapai sasaran berikutnya.")]),
 "The bishop": ("A bishop owns one colour of squares.~Gajah menguasai satu warna petak.", "Follow the diagonals.~Ikuti diagonalnya.",
  [("8/6p1/8/8/3p4/8/8/B7 w - - 0 1", "collect", CAP, "Both targets sat on the long diagonal.~Kedua sasaran ada di diagonal panjang.")]),
 "The queen": ("The queen is strong but must stay safe.~Menteri kuat, tetapi harus aman.", "Combine straight and diagonal moves.~Gabungkan gerak lurus dan diagonal.",
  [("8/1p4p1/8/8/8/8/8/3Q4 w - - 0 1", "collect", CAP, "The queen picks whichever line reaches faster.~Menteri memilih jalur yang paling cepat.")]),
 "The king": ("In the endgame the king is a fighter.~Di endgame, raja ikut bertarung.", "One square at a time.~Satu petak sekali jalan.",
  [("8/8/8/3p4/4p3/4K3/8/8 w - - 0 1", "collect", CAP, "An active king can eat pawns.~Raja yang aktif bisa memakan pion.")]),
 "The knight": ("A knight changes square colour with every move.~Kuda berganti warna petak di tiap langkah.", "Picture the L shape.~Bayangkan bentuk L.",
  [("8/8/8/8/2p1p3/8/3N4/8 w - - 0 1", "collect", CAP, "Knights often need two or three moves; plan the route.~Kuda sering butuh dua-tiga langkah; rencanakan rutenya.")]),
 "The pawn": ("Pawns cannot go back, so every push is a decision.~Pion tak bisa mundur, jadi tiap dorongan adalah keputusan.", "Pawns take diagonally.~Pion makan menyerong.",
  [("8/8/4p3/3p4/4P3/8/8/8 w - - 0 1", "collect", CAP, "Each capture opened the next one.~Tiap makan membuka makan berikutnya.")]),
 "Capture": ("Before taking, count attackers and defenders.~Sebelum makan, hitung penyerang dan penjaga.", "Which enemy piece is worth most?~Buah lawan mana yang paling bernilai?",
  [("4k3/8/2n5/8/8/5B2/5PP1/4K3 w - - 0 1", "f3c6", "Win the loose piece.~Menangkan buah yang tak terjaga.", "Nothing defended the knight.~Kuda itu tak dijaga siapa pun."),
   ("4k3/8/8/2r1q3/3P4/8/8/4K3 w - - 0 1", "d4e5", "Take the more valuable piece.~Ambil buah yang lebih bernilai.", "The queen is worth far more than the rook.~Menteri jauh lebih bernilai daripada benteng."),
   ("4k3/8/8/4p3/3r4/2P2N2/6PP/4K3 w - - 0 1", "c3d4", "Capture with the right piece.~Makan dengan buah yang tepat.", "Take with the cheapest attacker first.~Makan dulu dengan penyerang termurah.")]),
 "Protection": ("A loose piece is a target. Keep yours safe.~Buah tanpa penjaga adalah sasaran. Jaga buahmu.", "Move it away or defend it.~Pindahkan atau jaga.",
  [("4k3/8/8/7q/8/5N2/8/4K3 w - - 0 1", "safe", "Your knight is attacked. Make it safe.~Kudamu diserang. Amankan.", "Always ask what the last move attacks.~Selalu tanya apa yang diserang langkah terakhir."),
   ("4k3/2r5/8/8/8/2B5/8/4K3 w - - 0 1", "safe", "Your bishop is attacked. Make it safe.~Gajahmu diserang. Amankan.", "Moving away or adding a defender both work.~Menyingkir atau menambah penjaga sama-sama bisa.")]),
 "Check": ("Answer a check by capturing, blocking or moving.~Jawab skak dengan makan, menghalangi, atau pindah.", "Which squares attack the king?~Petak mana yang menyerang raja?",
  [("4k3/8/8/8/4N3/8/8/4K3 w - - 0 1", "check", "Give a safe check.~Beri skak yang aman.", "A knight check cannot be blocked.~Skak kuda tidak bisa dihalangi."),
   ("4k3/8/8/8/8/8/8/1B2K3 w - - 0 1", "check", "Give a safe check.~Beri skak yang aman.", "A bishop can check from far away.~Gajah bisa menyekak dari jauh."),
   ("4k3/8/8/8/8/5n2/6P1/4K3 w - - 0 1", "g2f3", "Get out of check by capturing.~Keluar dari skak dengan memakan.", "Removing the checker is often best.~Menyingkirkan penyekak sering paling baik.")]),
 "Castling": ("Castle early; it guards the king and activates a rook.~Rokade cepat: raja aman, benteng aktif.", "The king moves two squares.~Raja bergerak dua petak.",
  [("r3k2r/pppppppp/8/8/8/8/PPPPPPPP/R3K2R b KQkq - 0 1", "e8g8", "Black: castle short.~Hitam: rokade pendek.", "Short castling works the same for Black.~Rokade pendek Hitam caranya sama."),
   ("r3k2r/pppppppp/8/8/8/8/PPPPPPPP/R3K2R b KQkq - 0 1", "e8c8", "Black: castle long.~Hitam: rokade panjang.", "Long castling brings the rook to the d-file.~Rokade panjang membawa benteng ke lajur d.")]),
 "En passant": ("En passant is only allowed immediately.~En passant hanya boleh langsung saat itu.", "The pawn takes the square that was jumped over.~Pion menuju petak yang dilompati.",
  [("4k3/8/8/5Pp1/8/8/8/4K3 w - g6 0 1", "f5g6", "Capture en passant.~Makan en passant.", "The g-pawn is removed as if it moved one square.~Pion g diambil seolah hanya maju satu petak."),
   ("4k3/8/8/8/1pP5/8/8/4K3 b - c3 0 1", "b4c3", "Black: capture en passant.~Hitam: makan en passant.", "Black can use the same rule.~Hitam juga punya aturan ini.")]),
 "Promotion": ("Usually a queen, but check the other pieces.~Biasanya menteri, tetapi cek pilihan lain.", "Which new piece gives check or forks?~Buah baru mana yang menyekak atau menggarpu?",
  [("8/q1P1k3/8/8/8/8/5PPK/8 w - - 0 1", "c7c8n e7d7 c8a7", "Promote and win the queen.~Promosi dan menangkan menteri.", "A knight promotion forks king and queen.~Promosi kuda menggarpu raja dan menteri."),
   ("4r2k/3P4/8/8/8/8/8/4K3 w - - 0 1", "d7e8q,d7e8r", "Capture and promote.~Makan sambil promosi.", "Promoting with capture gains twice.~Promosi sambil makan untung dua kali.")]),
 "Stalemate": ("With a big advantage, always leave a move or give mate.~Saat unggul jauh, sisakan langkah lawan atau langsung mat.", "Is the king in check after your move?~Apakah raja diskak setelah langkahmu?",
  [("7k/8/5K2/6Q1/8/8/8/8 w - - 0 1", "mate", MATE, "The king supports the queen.~Raja menopang menteri."),
   ("k7/8/2K5/1Q6/8/8/8/8 w - - 0 1", "mate", MATE, "Mate, not stalemate: the king is attacked.~Mat, bukan pat: raja diserang.")]),
 "The centre": ("Central pawns give your pieces room.~Pion pusat memberi ruang bagi buahmu.", "Think of d4, e4, d5 and e5.~Ingat d4, e4, d5, dan e5.",
  [("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1", "e7e5,c7c5,e7e6,c7c6", "Black: answer 1.e4 by fighting for the centre.~Hitam: jawab 1.e4 dengan berebut pusat.", "Open, Sicilian, French and Caro-Kann all fight for d4 or e4.~Terbuka, Sicilia, Prancis, dan Caro-Kann semuanya berebut d4 atau e4.")]),
 "Development": ("Knights and bishops first, then castle.~Kuda dan gajah dulu, lalu rokade.", "Which piece is still at home?~Buah mana yang masih di rumah?",
  [("r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3", "f1c4,f1b5,b1c3", "Develop a new piece.~Kembangkan buah baru.", "Italian, Spanish or the knight: all good.~Italia, Spanyol, atau kuda: semuanya baik.")]),
 "King safety": ("A king in the centre invites attack.~Raja di tengah mengundang serangan.", "Can you castle now?~Bisakah rokade sekarang?",
  [("r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQK2R b KQkq - 0 5", "e8g8", "Black: secure your king.~Hitam: amankan rajamu.", "Castling also connects the rooks sooner.~Rokade juga mempercepat hubungan antarbenteng.")]),
 "Open files": ("Rooks belong where no pawn blocks them.~Benteng ditempatkan di lajur tanpa pion.", "Which file has no pawns?~Lajur mana yang tak berpion?",
  [("6k1/pp3ppp/8/8/8/8/PP3PPP/R5K1 w - - 0 1", "a1c1,a1d1,a1e1", "Take an open file.~Kuasai lajur terbuka.", "Whoever takes the file first controls it.~Yang lebih dulu mengambil lajur, menguasainya.")]),
 "Fork": ("Forks win because only one target can be saved.~Garpu menang karena hanya satu sasaran yang bisa diselamatkan.", "Find a square that hits two pieces, ideally with check.~Cari petak yang menyerang dua buah, sebaiknya sambil skak.",
  [("2q3k1/8/8/5N2/8/8/8/6K1 w - - 0 1", "f5e7 g8f8 e7c8", "Fork king and queen.~Garpu raja dan menteri.", "The check forces the king, then the queen falls.~Skak memaksa raja, lalu menteri jatuh."),
   ("4k3/8/8/2n1b3/8/2P5/3P2K1/8 w - - 0 1", "d2d4", "Fork with a pawn.~Garpu dengan pion.", "A pawn fork is deadly because the pawn is cheap.~Garpu pion mematikan karena pion murah."),
   ("7k/8/8/r7/8/8/8/3Q2K1 w - - 0 1", "d1d8 h8g7 d8a5", "Fork king and rook with the queen.~Garpu raja dan benteng dengan menteri.", "Look for checks that also eye a loose piece.~Cari skak yang sekaligus mengincar buah lepas.")]),
 "Pin": ("A pinned piece is a poor defender and an easy target.~Buah terikat adalah penjaga yang lemah dan sasaran empuk.", "Line up with something more valuable behind.~Sejajarkan dengan buah lebih bernilai di belakangnya.",
  [("4k3/4q3/8/8/8/8/5K2/R7 w - - 0 1", "a1e1 e7e1 f2e1", "Pin the queen to the king.~Ikat menteri ke raja.", "The queen is lost: a rook for a queen.~Menteri hilang: benteng ditukar menteri."),
   ("4k3/8/4n3/8/3P4/8/8/4R1K1 w - - 0 1", "d4d5", "Attack the pinned piece.~Serang buah yang terikat.", "It cannot run, so hit it with a pawn.~Ia tak bisa lari, jadi serang dengan pion.")]),
 "Skewer": ("A skewer is a pin in reverse: the valuable piece is in front.~Tusukan adalah ikatan terbalik: buah bernilai ada di depan.", "Check the king and look behind it.~Skak rajanya, lihat apa di belakangnya.",
  [("q7/8/8/3k4/8/8/8/1K3B2 w - - 0 1", "f1g2 d5c5 g2a8", "Skewer with the bishop.~Tusuk dengan gajah.", "The king steps aside and the queen is left behind.~Raja menyingkir, menteri tertinggal."),
   ("2k4q/8/8/8/8/8/8/R5K1 w - - 0 1", "a1a8 c8c7 a8h8", "Skewer along the rank.~Tusuk sepanjang baris.", "Back-rank skewers are common in endgames.~Tusukan baris belakang sering terjadi di endgame.")]),
 "Discovered attack": ("Two threats appear from one move.~Satu langkah memunculkan dua ancaman.", "Move the front piece so that it also attacks.~Pindahkan buah depan sambil ikut menyerang.",
  [("4k3/8/q7/8/4N3/8/8/4R1K1 w - - 0 1", "e4c5 e8d8 c5a6", "Discover a check and win the queen.~Buka skak dan menangkan menteri.", "The rook checks while the knight hunts the queen.~Benteng menyekak sementara kuda memburu menteri.")]),
 "Double check": ("Against double check only the king can move.~Melawan skak ganda hanya raja yang bisa bergerak.", "Make two pieces check at once.~Buat dua buah menyekak sekaligus.",
  [("3rkr2/3p4/8/8/4N3/8/8/4R1K1 w - - 0 1", "mate", MATE, "Double check, and the king has no square.~Skak ganda, dan raja tak punya petak.")]),
 "Remove the defender": ("Ask who protects your target, then remove it.~Tanya siapa menjaga sasaranmu, lalu singkirkan.", "Capture the guard first.~Makan penjaganya dulu.",
  [("4k3/8/5n2/3b2B1/8/8/8/3RK3 w - - 0 1", "g5f6 e8f7 d1d5", "Win the bishop.~Menangkan gajah.", "Once the knight is gone, nothing guards d5.~Tanpa kuda, d5 tak lagi dijaga.")]),
 "Decoy": ("A sacrifice can drag a piece to the wrong square.~Pengorbanan bisa menyeret buah ke petak yang salah.", "Where do you want the king to stand?~Di petak mana kamu ingin raja berdiri?", []),
 "Deflection": ("An overworked defender cannot do two jobs.~Penjaga yang kelebihan tugas tak bisa mengerjakan dua hal.", "Force the defender to leave.~Paksa penjaganya pergi.", []),
 "Back rank": ("Make an escape square for your own king.~Buat petak pelarian untuk rajamu.", "Is the enemy king boxed in?~Apakah raja lawan terkurung?",
  [("3r2k1/5ppp/8/8/8/8/5PPP/3RR1K1 w - - 0 1", "mate", MATE, "The pawns that shield the king also trap it.~Pion pelindung raja juga mengurungnya.")]),
 "Queen and king": ("Use the queen to fence the king, then bring your own king.~Pagari raja dengan menteri, lalu bawa rajamu.", "Support the queen with your king.~Dukung menteri dengan raja.",
  [("3k4/8/3K4/8/8/8/8/6Q1 w - - 0 1", "mate", MATE, "Opposition of kings makes the back-rank mate.~Oposisi raja menghasilkan mat baris belakang.")]),
 "Rooks": ("Two rooks take turns cutting off ranks.~Dua benteng bergantian memotong baris.", "One rook holds, the other checks.~Satu menahan, satu menyekak.",
  [("6k1/1R6/8/R7/8/8/8/6K1 w - - 0 1", "mate", MATE, "The ladder mate.~Mat tangga.")]),
 "Mate in two": ("Look at checks first, then captures.~Periksa skak dulu, lalu makan.", "Start with a forcing move.~Mulai dengan langkah memaksa.",
  [("r5k1/5ppp/8/8/8/8/3R1PPP/3R2K1 w - - 0 1", "d2d8 a8d8 d1d8", "Mate in two on the back rank.~Mat dua langkah di baris belakang.", "Doubled rooks overwhelm one defender.~Benteng ganda mengalahkan satu penjaga.")]),
}

# pelajaran baru: (bagian, judul, subjudul, ikon, kiat, rangkuman, petunjuk, [soal])
NEW = [
 ("Principles", "Punish the early queen~Hukum menteri dini", "Gain time or win it~Rebut tempo atau menangkan", "Q",
  "An early queen can be attacked with gain of time.~Menteri yang keluar dini bisa diserang sambil merebut tempo.",
  "Defend calmly, then develop with threats.~Bertahan dengan tenang, lalu kembangkan sambil mengancam.", "Is the queen protected?~Apakah menterinya terlindung?",
  [("rnb1kbnr/pppp1ppp/8/4p1q1/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 0 3", "f3g5", "Win the queen.~Menangkan menteri.", "Always check captures first.~Selalu cek kemungkinan makan."),
   ("rnbqkbnr/pppp1ppp/8/4p2Q/4P3/8/PPPP1PPP/RNB1KBNR b KQkq - 1 2", "b8c6", "Black: defend e5 and develop.~Hitam: jaga e5 sambil berkembang.", "Defend with a developing move.~Bertahan dengan langkah pengembangan."),
   ("r1bqkbnr/pppp1ppp/2n5/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 3 3", "g7g6,d8e7", "Black: stop the mate on f7.~Hitam: cegah mat di f7.", "Never ignore a threat on f7.~Jangan abaikan ancaman di f7.")]),
 ("Checkmate", "Mate in one drill~Drill mat satu langkah", "Sharpen your eye~Asah mata", "Q",
  "Scan every check before anything else.~Periksa semua skak sebelum yang lain.", "Speed comes from recognising patterns.~Kecepatan datang dari mengenali pola.", "Which check cannot be answered?~Skak mana yang tak bisa dijawab?",
  [("r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5Q2/PPPP1PPP/RNB1K1NR w KQkq - 0 1", "mate", MATE, "f7 is the weakest square at the start.~f7 adalah petak terlemah di awal."),
   ("6k1/5p1p/6pQ/8/8/2B5/8/6K1 w - - 0 1", "mate", MATE, "Queen and bishop on the long diagonal.~Menteri dan gajah di diagonal panjang."),
   ("2r3k1/5ppp/8/8/8/8/5PPP/2RR2K1 w - - 0 1", "mate", MATE, "Count defenders of the back rank.~Hitung penjaga baris belakang."),
   ("6k1/5ppp/8/8/8/8/1Q3PPP/6K1 w - - 0 1", "mate", MATE, "The queen mates from a distance.~Menteri memberi mat dari jauh."),
   ("7k/5Npp/8/8/8/8/8/R5K1 w - - 0 1", "mate", MATE, "The knight seals the escape squares.~Kuda menutup petak pelarian.")]),
 ("Strategy", "Passed pawns~Pion bebas", "Push them~Dorong", "P", "A passed pawn must be pushed or blockaded.~Pion bebas harus didorong atau diblokade.",
  "Passed pawns grow stronger as pieces come off.~Pion bebas makin kuat saat buah berkurang.", "Can the enemy king catch it?~Bisakah raja lawan mengejarnya?",
  [("8/5pk1/8/P7/8/8/5PK1/8 w - - 0 1", "a5a6", "Run with the passed pawn.~Lari dengan pion bebas.", "The black king is too far away.~Raja hitam terlalu jauh."),
   ("6k1/5pp1/7p/P7/8/8/5PPP/1R4K1 w - - 0 1", "b1a1", "Put the rook behind your passed pawn.~Taruh benteng di belakang pion bebas.", "Behind the pawn the rook gains space as it advances.~Di belakang pion, ruang benteng bertambah saat pion maju.")]),
 ("Strategy", "Rook on the seventh~Benteng di baris ketujuh", "Attack from behind~Serang dari belakang", "R", "On the seventh rank a rook eats pawns and traps the king.~Di baris ketujuh benteng memakan pion dan mengurung raja.",
  "Seventh-rank rooks win many equal-looking games.~Benteng di baris ketujuh memenangkan banyak partai yang tampak seimbang.", "Which entry square is free?~Petak masuk mana yang kosong?",
  [("r5k1/ppp2ppp/8/8/8/8/PPP2PPP/3R2K1 w - - 0 1", "d1d7", "Invade the seventh rank.~Serbu baris ketujuh.", "Now c7 and f7 are under pressure.~Sekarang c7 dan f7 tertekan.")]),
 ("Strategy", "Trade when ahead~Tukar saat unggul", "Make it simple~Sederhanakan", "N", "Ahead in material? Trade pieces, keep pawns.~Unggul materi? Tukar perwira, simpan pion.",
  "Fewer pieces means less counterplay.~Makin sedikit buah, makin kecil serangan balik.", "Which trade is offered?~Pertukaran mana yang tersedia?",
  [("3r2k1/5ppp/8/8/8/5N2/5PPP/3R2K1 w - - 0 1", "d1d8", "You are a knight up. Simplify.~Kamu unggul seekor kuda. Sederhanakan.", "Without rooks the extra knight decides.~Tanpa benteng, kuda lebih itu menentukan.")]),
 ("Endgame", "Opposition~Oposisi", "King against king~Raja lawan raja", "K", "Kings facing each other with one square between: the side NOT to move has the opposition.~Raja berhadapan berjarak satu petak: pihak yang TIDAK melangkah memegang oposisi.",
  "Opposition decides most king and pawn endings.~Oposisi menentukan sebagian besar akhir raja dan pion.", "Where should your king stand to face the enemy king?~Di mana rajamu harus berdiri berhadapan?",
  [("8/4k3/8/4K3/8/4P3/8/8 w - - 0 1", "e3e4,e5d5,e5f5", "White: keep the win.~Putih: pertahankan kemenangan.", "Your king stays ahead of the pawn.~Rajamu tetap di depan pion."),
   ("8/4k3/8/8/4PK2/8/8/8 b - - 0 1", "e7e6,e7f8,e7f6,e7e8", "Black: hold the draw.~Hitam: tahan remis.", "Stay in front of the pawn, ready to take the opposition.~Tetap di depan pion, siap merebut oposisi."),
   ("4k3/8/4PK2/8/8/8/8/8 b - - 0 1", "e8f8", "Black: only one move draws.~Hitam: hanya satu langkah yang remis.", "Kd8 loses; Kf8 keeps the opposition.~Kd8 kalah; Kf8 menjaga oposisi."),
   ("8/4k3/8/8/4K3/4P3/8/8 b - - 0 1", "e7e6", "Black: take the opposition.~Hitam: rebut oposisi.", "Facing the king with White to move, Black holds.~Berhadapan saat giliran Putih: Hitam bertahan.")]),
 ("Endgame", "Square of the pawn~Kotak pion", "Can the king catch it?~Terkejarkah?", "P", "Draw a square from the pawn to the last rank. A king that can step into it catches the pawn.~Bayangkan kotak dari pion ke baris akhir. Raja yang bisa masuk akan mengejar pion.",
  "Use the square instead of counting move by move.~Pakai kotak, tak perlu menghitung satu-satu.", "Draw the square.~Gambar kotaknya.",
  [("8/8/8/8/P4k2/8/8/7K b - - 0 1", "f4e5,f4e4", "Black: catch the pawn.~Hitam: kejar pionnya.", "Ke5 steps into the square.~Ke5 masuk ke dalam kotak."),
   ("8/8/8/8/P4k2/8/8/7K w - - 0 1", "a4a5", "White: the king cannot catch you. Prove it.~Putih: raja tak bisa mengejar. Buktikan.", "After a5 the black king is outside the square.~Setelah a5 raja hitam di luar kotak."),
   ("7K/8/k1P5/7p/8/8/8/8 w - - 0 1", "h8g7 h5h4 g7f6 a6b6 f6e5 b6c6 e5f4", "Reti's study: White draws.~Studi Reti: Putih remis.", "The diagonal king path chases one pawn and supports the other.~Jalur diagonal raja mengejar satu pion sambil mendukung yang lain.")]),
 ("Endgame", "Lucena position~Posisi Lucena", "Build a bridge~Bangun jembatan", "R", "Your pawn is on the seventh and your king is in front of it. Build a bridge with the rook.~Pionmu di baris ketujuh dan raja di depannya. Bangun jembatan dengan benteng.",
  "Lucena is the basic winning method of rook endings.~Lucena adalah cara menang dasar di akhir benteng.", "Check the king away, then put the rook on the fourth rank.~Usir raja dengan skak, lalu taruh benteng di baris keempat.",
  [("1K6/1P1k4/8/8/8/8/r7/2R5 w - - 0 1", "c1d1 d7e7 d1d4 a2a1 b8c7 a1c1 c7b6 c1b1 b6c6 b1c1 c6b5 c1b1 d4b4", "White: win by building the bridge.~Putih: menang dengan membangun jembatan.", "The rook on b4 blocks the checks: the pawn queens.~Benteng di b4 menghalangi skak: pion promosi.")]),
 ("Endgame", "Philidor position~Posisi Philidor", "The defensive wall~Tembok pertahanan", "R", "Keep your rook on the third rank from your side until the pawn advances, then check from behind.~Jaga benteng di baris ketiga dari sisimu sampai pion maju, lalu skak dari belakang.",
  "Philidor is the basic drawing method of rook endings.~Philidor adalah cara remis dasar di akhir benteng.", "Hold the sixth rank; jump to the first once the pawn reaches it.~Tahan baris keenam; pindah ke baris pertama begitu pion sampai di sana.",
  [("4k3/7r/8/3KP3/8/8/R7/8 b - - 0 1", "h7h6 a2a7 h6g6 e5e6 g6g1 d5d6 g1d1", "Black: hold the draw.~Hitam: tahan remis.", "Once the pawn is on e6 the white king has no shelter from checks.~Setelah pion di e6, raja putih tak punya tempat berlindung dari skak.")]),
 ("Endgame", "Wrong bishop~Gajah salah warna", "A famous draw~Remis terkenal", "B", "A rook pawn and a bishop that does not control the promotion square cannot win if the king reaches the corner.~Pion lajur tepi dan gajah yang tak menguasai petak promosi tak bisa menang bila raja bertahan mencapai pojok.",
  "Know this before you trade into it.~Pahami ini sebelum menukar ke posisi tersebut.", "Head for the promotion corner.~Menuju pojok promosi.",
  [("8/6k1/8/6KP/8/3B4/8/8 b - - 0 1", "g7h8,g7g8,g7f8,g7f7", "Black: hold the draw.~Hitam: tahan remis.", "The light-squared bishop can never chase you out of h8.~Gajah petak terang tak akan bisa mengusirmu dari h8.")]),
]


def _x(title, *ex):
    EXTRA[title][2].extend(ex)


_x("Decoy", ("R7/P4k2/8/8/8/8/r7/6K1 w - - 0 1", "a8h8 a2a7 h8h7 f7f6 h7a7", "Lure the rook onto a skewer.~Pancing benteng ke dalam tusukan.",
             "If Kxh8 the pawn queens; if Rxa7 the check skewers the rook.~Jika Kxh8 pion promosi; jika Rxa7 skak menusuk bentengnya."))
_x("Deflection", ("3r2k1/3P1ppp/8/8/8/8/5PPP/4R1K1 w - - 0 1", "e1e8 d8e8 d7e8q", "Deflect the blockader and promote with mate.~Belokkan penahan pion lalu promosi sambil mat.",
                  "The rook could not guard d8 and e8 at once.~Benteng tak bisa menjaga d8 dan e8 sekaligus."))
_x("Back rank", ("4r1k1/5ppp/8/8/8/8/4QPPP/4R1K1 w - - 0 1", "mate", MATE, "Two attackers against one defender.~Dua penyerang melawan satu penjaga."))
_x("Double check", ("rnbk1b1r/pp3ppp/2p5/4q3/4n3/8/PPPB1PPP/2KR1BNR w - - 0 10", "d2g5 d8e8 d1d8", "Mate in two (Reti - Tartakower, 1910).~Mat dua langkah (Reti - Tartakower, 1910).",
                    "The double check forces the king, then the rook mates.~Skak ganda memaksa raja, lalu benteng memberi mat."))
_x("Mate in two", ("4kb1r/p2n1ppp/4q3/4p1B1/4P3/1Q6/PPP2PPP/2KR4 w k - 0 16", "b3b8 d7b8 d1d8", "Mate in two (Morphy's Opera Game).~Mat dua langkah (Opera Game, Morphy).",
                   "The queen sacrifice deflects the knight from d8's defence.~Korban menteri menarik kuda dari tugasnya."))


def _m(title, fen, why):
    _x(title, (fen, "mate", MATE, why))


for title, ex in (("Arabian mate", "k7/7R/2N5/8/8/8/8/6K1 w - - 0 1"), ("Anastasia's mate", "8/kp1N4/8/8/8/8/6K1/4R3 w - - 0 1"),
                  ("Boden's mate", "4rk2/4p3/8/8/2B5/8/8/2BK4 w - - 0 1"), ("Epaulette mate", "2rkr3/8/8/8/5Q2/8/8/3K4 w - - 0 1"),
                  ("Kiss of death", "k7/8/1K6/8/8/8/7Q/8 w - - 0 1"), ("Famous patterns", "4k3/5p2/8/6B1/8/8/8/3R2K1 w - - 0 1")):
    EXTRA.setdefault(title, ("Spot the same pattern on the other side of the board.~Kenali pola yang sama di sisi papan lain.",
                             "Which squares can the king still use?~Petak mana yang masih bisa dipakai raja?", []))
    _m(title, ex, "Same pattern, new place.~Pola yang sama, tempat berbeda.")

NEW += [
 ("Tactics", "Trapped piece~Buah terjebak", "No square to run to~Tak ada petak lari", "B", "A piece with no safe square is lost as soon as it is attacked.~Buah tanpa petak aman akan hilang begitu diserang.",
  "Pieces at the edge run out of squares first.~Buah di tepi paling cepat kehabisan petak.", "Count the squares the enemy piece can use.~Hitung petak yang bisa dipakai buah lawan.",
  [("n5k1/8/8/2P5/5B2/8/8/5BK1 w - - 0 1", "f1g2", "Trap the knight.~Jebak kudanya.", "Your pawn covers b6 and your bishop covers c7.~Pionmu menjaga b6 dan gajahmu menjaga c7."),
   ("6k1/8/8/8/8/8/4PPPb/5K2 w - - 0 1", "g2g3", "Trap the bishop.~Jebak gajahnya.", "g1 and g3 are both covered; the bishop will fall.~g1 dan g3 terjaga; gajah akan jatuh.")]),
 ("Strategy", "Outpost~Pos depan", "A home for your knight~Rumah untuk kudamu", "N", "An outpost is a square no enemy pawn can attack.~Pos depan adalah petak yang tak bisa diserang pion lawan.",
  "A knight on a protected central outpost is worth a great deal.~Kuda di pos depan pusat yang terjaga sangat berharga.", "Which square can no black pawn reach?~Petak mana yang tak terjangkau pion hitam?",
  [("r4rk1/pp3ppp/3p4/4p3/4P3/2N5/PPP2PPP/R4RK1 w - - 0 1", "c3d5", "Occupy the outpost.~Tempati pos depan.", "No c- or e-pawn can ever chase the knight from d5.~Tak ada pion c atau e yang bisa mengusir kuda dari d5.")]),
 ("Endgame", "Pawn breakthrough~Terobosan pion", "Three against three~Tiga lawan tiga", "P", "A pawn sacrifice can create a passed pawn out of nothing.~Korban pion bisa menciptakan pion bebas.",
  "Check for breakthroughs before moving the king.~Cek terobosan sebelum menggerakkan raja.", "Start with the middle pawn.~Mulai dari pion tengah.",
  [("7k/ppp5/8/PPP5/8/8/8/7K w - - 0 1", "b5b6 a7b6 c5c6 b7c6 a5a6", "Break through.~Terobos.", "Two sacrifices and the a-pawn cannot be stopped.~Dua korban, dan pion a tak terhentikan."),
   ("7k/ppp5/8/PPP5/8/8/8/7K w - - 0 1", "b5b6 c7b6 a5a6 b7a6 c5c6", "Break through against the other capture.~Terobos saat lawan makan dari sisi lain.", "Sacrifice on the side that opens the far pawn.~Korbankan di sisi yang membuka jalan pion satunya.")]),
 ("Endgame", "Trade when ahead in the ending~Sederhanakan di akhir", "Rooks off~Tukar benteng", "R", "A clean extra piece wins more easily without rooks.~Buah ekstra lebih mudah menang tanpa benteng.",
  "Trade the pieces that give your opponent counterplay.~Tukar buah yang memberi lawan serangan balik.", "Which piece gives Black counterplay?~Buah mana yang memberi Hitam serangan balik?",
  [("4r1k1/5pp1/7p/8/8/2B5/5PPP/4R1K1 w - - 0 1", "e1e8", "You are a bishop up. Trade rooks.~Kamu unggul gajah. Tukar benteng.", "Without rooks Black has nothing active.~Tanpa benteng, Hitam tak punya apa-apa.")]),
]


SECTIONS = ("Chess pieces", "Fundamentals", "Rules", "Principles", "Tactics", "Checkmate", "Strategy", "Endgame")


def t(en, ind, **kw):
    return (ind if bahasa.LANG == "id" else en).format(**kw)


def reg(pair):
    """Daftarkan terjemahan "English~Indonesia" dan kembalikan teks Inggrisnya."""
    en, _, ind = pair.partition("~")
    if ind:
        bahasa.ID[en] = ind
    return en


def parse_goal(goal):
    if goal in ("mate", "safe", "check", "collect"):
        return goal
    return tuple(goal.split()) if " " in goal else set(goal.split(","))


def merge(lessons):
    """Gabungkan pelajaran lama dengan yang baru; kembalikan (daftar, info per judul)."""
    info = {l[1]: {"summary": l[4], "hint": l[4], "why": [None] * len(l[5])} for l in lessons}
    merged = [list(l) for l in lessons]
    for row in merged:
        title, extra = row[1], EXTRA.get(row[1])
        row[5] = list(row[5])
        if not extra:
            continue
        summary, hint, exercises = extra
        info[title].update(summary=reg(summary), hint=reg(hint))
        for fen, goal, task, why in exercises:
            row[5].append((fen, reg(task), parse_goal(goal)))
            info[title]["why"].append(reg(why))
    for sec, title, sub, piece, tip, summary, hint, exercises in NEW:
        title = reg(title)
        merged.append([sec, title, reg(sub), piece, reg(tip), [(f, reg(k), parse_goal(g)) for f, g, k, _w in exercises]])
        info[title] = {"summary": reg(summary), "hint": reg(hint), "why": [reg(x[3]) for x in exercises]}
    merged.sort(key=lambda r: SECTIONS.index(r[0]))
    return [tuple(r) for r in merged], info


def install(G, win):
    bahasa.ID.setdefault("Strategy", "Strategi")
    bahasa.ID.setdefault("Endgame", "Akhir Permainan")
    G["LESSONS"][:], info = merge(G["LESSONS"])
    G["LearnPage"] = coached(G, info)


def coached(G, info):
    LESSONS, lesson_step, loose_pieces, COACHES, T = (G[n] for n in (
        "LESSONS", "lesson_step", "loose_pieces", "COACHES", "T"))
    tr = bahasa.tr

    def solution(board, goal):
        """Satu langkah benar pada posisi sekarang (untuk petunjuk)."""
        if isinstance(goal, tuple):
            return chess.Move.from_uci(goal[len(board.move_stack)])
        if isinstance(goal, set):
            return chess.Move.from_uci(sorted(goal)[0])
        if goal != "collect":
            return next((m for m in board.legal_moves
                         if lesson_step(board.copy(), m, goal) == "done"), None)
        queue, seen = [(board.copy(), None)], set()  # jalur terpendek memakan semua pion
        for b, first in queue:
            for m in list(b.pseudo_legal_moves):
                c = b.copy()
                if lesson_step(c, m, "collect") == "done":
                    return first or m
                if c.board_fen() not in seen and len(seen) < 4000:
                    seen.add(c.board_fen())
                    queue.append((c, first or m))
        return None

    def mistake(before, mv, goal):
        """Penjelasan spesifik kenapa langkah itu belum tepat."""
        b = before.copy()
        b.push(mv)
        if b.is_stalemate():
            return t("That is stalemate: only a draw. Leave the king a square, or give mate.",
                     "Itu pat: hanya remis. Sisakan petak untuk raja, atau langsung mat.")
        if goal == "mate":
            if not b.is_check():
                return t("That is not even check. Mate has to attack the king.",
                         "Itu bahkan bukan skak. Mat harus menyerang raja.")
            reply = before.copy()
            reply.push(mv)
            return t("Check, but your opponent can still answer with {m}.",
                     "Skak, tetapi lawan masih bisa menjawab {m}.", m=reply.san(next(iter(reply.legal_moves))))
        if goal == "check" and not b.is_check():
            return t("The king is not attacked yet.", "Raja belum diserang.")
        loose = loose_pieces(b, before.turn)
        if loose:
            sq = chess.square_name(loose[0][1])
            return t("Careful: your piece on {sq} can now be taken.",
                     "Hati-hati: buahmu di {sq} jadi bisa dimakan.", sq=sq)
        return t("That is not the idea this exercise practises. Look again.",
                 "Itu bukan ide yang dilatih di soal ini. Lihat lagi.")

    class CoachedLearn(G["LearnPage"]):
        def __init__(self, main):
            self.review, self.results = None, {}
            super().__init__(main)
            grid = self.stack.widget(0).widget().layout()
            bar = QWidget()
            row = QHBoxLayout(bar)
            row.setContentsMargins(0, 0, 0, 0)
            self.progress, self.review_btn = QLabel(), QPushButton(objectName="primary")
            self.progress.setWordWrap(True)
            self.review_btn.clicked.connect(lambda _=False: self.start_review())
            row.addWidget(self.progress, 1)
            row.addWidget(self.review_btn)
            grid.addWidget(bar, 0, 0, 1, 2)
            self.hint_btn = QPushButton()
            self.hint_btn.clicked.connect(lambda _=False: self.hint())
            side = self.next_btn.parentWidget().layout()
            side = next(side.itemAt(i).layout() for i in range(side.count())
                        if side.itemAt(i).layout() and side.itemAt(i).layout().indexOf(self.next_btn) >= 0)
            side.insertWidget(side.indexOf(self.next_btn), self.hint_btn)
            for w in (self.coach.reason, self.coach.send, self.coach.quiz):
                w.hide()
            self.coach.setMinimumHeight(280)
            self.menu()

        # ---- penyimpanan
        def read(self, name, empty):
            try:
                return json.loads(str(self.main.cfg.value(name, "")) or "null") or empty
            except ValueError:
                return empty

        def write(self, name, value):
            self.main.cfg.setValue(name, json.dumps(value))

        def mark_weak(self, weak):
            item = [self.lesson[1], self.step]
            items = [x for x in self.read("learn_weak", []) if x != item]
            self.write("learn_weak", items + [item] if weak else items)

        # ---- menu
        def menu(self):
            self.review = None
            super().menu()
            if not hasattr(self, "progress"):
                return
            stars, done = self.read("learn_stars", {}), self.done_set()
            for card, (_s, title, sub, *_r) in zip(self.cards, LESSONS):
                n = stars.get(title, 0)
                mark = "  " + "\u2605" * n + "\u2606" * (3 - n) if n else ("  \u2713" if title in done else "")
                card.setText(f"{tr(title)}{mark}\n{tr(sub)}")
            weak = len(self.weak_list())
            finished = sum(l[1] in done for l in LESSONS)
            self.progress.setText(t("Completed {a} of {b} lessons \u00b7 {s} stars \u00b7 {n} exercises in total",
                                    "Selesai {a} dari {b} pelajaran \u00b7 {s} bintang \u00b7 total {n} soal",
                                    a=finished, b=len(LESSONS), s=sum(stars.values()),
                                    n=sum(len(l[5]) for l in LESSONS)))
            self.review_btn.setText(t("Review weak exercises ({n})", "Ulangi soal yang lemah ({n})", n=weak))
            self.review_btn.setEnabled(weak > 0)

        def weak_list(self):
            index = {l[1]: i for i, l in enumerate(LESSONS)}
            return [(index[a], b) for a, b in self.read("learn_weak", [])
                    if a in index and b < len(LESSONS[index[a]][5])]

        # ---- jalannya latihan
        def open(self, i):
            self.review, self.results, self.coach.log = None, {}, []
            super().open(i)

        def start_review(self):
            self.review = self.weak_list()
            if self.review:
                self.results = {}
                self.take_review()

        def take_review(self):
            i, step = self.review.pop(0)
            self.coach.log = []
            super().open(i)
            self.step = step
            self.load()

        def load(self):
            super().load()
            fen, task, _goal = self.lesson[5][self.step]
            meta = info[self.lesson[1]]
            self.level, self.missed, self.solved = 0, 0, False
            self.results.setdefault(self.step, [True, 0])  # [benar sekali coba, petunjuk dipakai]
            self.bw.flipped = not self.board.turn
            self.bw.update()
            turn = t("You play White.", "Kamu pegang Putih.") if self.board.turn else t(
                "You play Black.", "Kamu pegang Hitam.")
            count = (t("Review", "Ulangan") if self.review is not None else
                     t("Exercise {a} of {b}", "Soal {a} dari {b}", a=self.step + 1, b=len(self.lesson[5])))
            self.title.setText(f"<h2>{tr(self.lesson[1])}</h2><p>{count} \u00b7 {turn}</p><h3>{tr(task)}</h3>")
            self.hint_btn.setText(t("Hint", "Petunjuk"))
            self.hint_btn.setEnabled(True)
            text = tr(self.lesson[4])
            if self.step == 0 and meta["summary"] != self.lesson[4]:
                text += " " + tr(meta["summary"])
            self.coach.say("info", text, opener=False, replace=True)

        def set_coach(self, name):
            super().set_coach(name)
            for w in (self.coach.reason, self.coach.send):
                w.hide()

        def hint(self):
            if not self.lesson or self.solved:
                return
            goal = self.lesson[5][self.step][2]
            mv = solution(self.board, goal)
            self.level = min(self.level + 1, 3)
            self.results[self.step][0] = False
            self.results[self.step][1] += 1
            if self.level == 1 or not mv:
                text = tr(info[self.lesson[1]]["hint"])
            elif self.level == 2:
                self.bw.arrows, self.bw.marks = [], [(mv.from_square, "g")]
                piece = chess.square_name(mv.from_square)
                text = t("Look at your piece on {sq}.", "Perhatikan buahmu di {sq}.", sq=piece)
            else:
                self.bw.marks, self.bw.arrows = [], [(mv.from_square, mv.to_square, "g")]
                text = t("Here is the move. Play it and see why it works.",
                         "Ini langkahnya. Mainkan dan lihat kenapa berhasil.")
                self.hint_btn.setEnabled(False)
            self.bw.update()
            self.coach.say("info", text, opener=False)

        def on_move(self, mv):
            if self.solved:
                return
            fen, task, goal = self.lesson[5][self.step]
            before = self.board.copy()
            lesson, ply = self.lesson, len(before.move_stack)
            if isinstance(goal, tuple) and ply == len(goal) - 1 and mv.uci() != goal[ply]:
                end, probe = before.copy(), before.copy()  # mat lain di langkah terakhir juga sah
                end.push_uci(goal[ply])
                probe.push(mv)
                if end.is_checkmate() and probe.is_checkmate():
                    rows = list(lesson[5])
                    rows[self.step] = (fen, task, goal[:ply] + (mv.uci(),))
                    self.lesson = lesson[:5] + (rows,)
            super().on_move(mv)
            self.lesson = lesson
            if len(self.board.move_stack) == ply:  # langkah ditolak
                self.missed += 1
                self.results[self.step][0] = False
                text = mistake(before, mv, goal)
                if self.missed >= 2:
                    text += " " + t("Tip: ", "Petunjuk: ") + tr(info[lesson[1]]["hint"])
                self.coach.say("bad", text, replace=True)
            elif self.next_btn.isEnabled():
                self.finish()

        def finish(self):
            self.solved = True
            self.hint_btn.setEnabled(False)
            meta, clean = info[self.lesson[1]], self.results[self.step][0]
            self.mark_weak(not clean)
            why = meta["why"][self.step] or self.lesson[4]
            text = t("Solved. ", "Benar. ") + tr(why)
            last = self.review is None and self.step + 1 == len(self.lesson[5])
            if last:
                total = len(self.lesson[5])
                first = sum(ok for ok, _h in self.results.values())
                hints = sum(h for _ok, h in self.results.values())
                n = 3 if first == total else 2 if first * 2 >= total else 1
                stars = self.read("learn_stars", {})
                stars[self.lesson[1]] = max(n, stars.get(self.lesson[1], 0))
                self.write("learn_stars", stars)
                text += " " + t("Lesson complete: {a} of {b} on the first try, {h} hints, {s}. Remember: ",
                                "Pelajaran selesai: {a} dari {b} sekali coba, {h} petunjuk, {s}. Ingat: ",
                                a=first, b=total, h=hints, s="\u2605" * n + "\u2606" * (3 - n)) + tr(meta["summary"])
            self.coach.say("good", text, replace=True)

        def next(self):
            if self.review is None:
                super().next()
            elif self.review:
                self.take_review()
            else:
                self.menu()

    return CoachedLearn
