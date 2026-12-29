# LankaH - Chess Trainer

## Menjalankan dari sumber
    pip install PySide6 chess zstandard
    python lankeshwara_reps.py

## Build
- Windows (.exe): jalankan build_exe.bat. Engine: Lankeshwara-avx2.exe (CPU harus mendukung AVX2); sumbernya di Lankeshwara-main/.
- macOS (.app): butuh engine/stockfish (binary macOS), lalu `bash build_app.command`.
- Android (.apk): GitHub Actions, workflow "APK" (.github/workflows/apk.yml).

## Berkas utama
- lankeshwara_reps.py: aplikasi utama
- kurikulum.py, latihan.py, tournament_review.py: fitur tambahan (plugin)
- coach_a.py dan coach/: pelatih serta teksnya
- bahasa.py, bahasa_teks.py: terjemahan ID/EN
- android_ui.py, main.py: penyesuaian Android

## Status
- Build .exe dari paket ini, build macOS, dan build APK belum pernah diuji.
- Tampilan HP/tablet belum diperiksa di perangkat.
