# arlarl-cardnews

- Draft: put `cards.json` in `drafts/<date>/`, run `python3 scripts/render.py drafts/<date>/cards.json <outdir>`. Optional per card: `image` (path relative to cards.json), `credit`.
- Publish: copy the rendered `card*.jpg` and `caption.txt` to `posts/<date>/` and push to main. The push publishes to @arlarl_kor, so do it only after the owner approves.
- Status (2026-12-24): token check passed; first post (drafts/2026-12-24) not yet published, waiting for photos. Daily 5pm schedule not yet created.
