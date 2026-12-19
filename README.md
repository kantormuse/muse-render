# muse-render

Render farm Kantor Muse — rakitan video via GitHub Actions (repo privat).

## Cara pakai

1. Letakkan bahan + `build-config.json` di `test/<job>/` (lihat `test/shorts13/`).
2. Jalankan workflow **render** dari tab Actions → Run workflow → pilih `job`.
3. Unduh hasilnya dari artifact `video-<job>` (tersimpan 7 hari).

## File penting

- `build_shorts.py` — rakit Shorts 9:16 via ffmpeg (zoompan Ken Burns + xfade
  + caption .ass + VO + BGM + whoosh), port dari pipeline lokal Kantor Muse.
- `prep_long.py` — siapkan uji 5 menit dari bahan Shorts 13 (VO + caption di-loop 5x).
- `.github/workflows/render.yml` — workflow render (ubuntu-latest, trigger manual).

## Batasan

- Repo ini privat: menit Actions gratis dibatasi 2.000/bulan. Satu render
  5 menit ≈ 10 menit runner.
- Jangan pernah menulis kredensial/API key ke repo ini.
- File >100 MB ditolak GitHub — bahan besar dipecah atau di-host di luar repo.
