# Contributing

Report bugs and request features in GitHub issues.

## Setup

Requirements:

- macOS
- [uv](https://docs.astral.sh/uv/)
- ffmpeg: `brew install ffmpeg`
- Apple's command line tools: `xcode-select --install`
- Node, for format checks

See [Architecture](docs/ARCHITECTURE.md).

## Checks

```
./check          format, lint, types and tests (about 2 minutes)
./check quick    no tests
```

## Run with a fake TV

This does not affect your real TV or installed CouchPilot:

```
export TV_FAKE=/tmp/tv.json TV_STATE_DIR=/tmp/tv-state TV_PORT=8790
./tv.py play ~/Downloads/film.mp4
./tv.py __remote &     # the service
./tv.py remote         # pairing links
```

- Run one test file: `uv run python -m unittest tests.cast.test_web_video`
- Changes in `web/`: reload the page
- Changes in Python: restart the service

`./tv.py __remote` writes its port and key to `extension/config.local.js`. If Chrome loads the extension from this folder, restart your installed CouchPilot afterwards.

## Pull requests

- You may fork CouchPilot on GitHub only to send changes here.
- Delete the fork after your pull request is merged or closed.
- Do not publish your own version. See [COMMERCIAL.md](COMMERCIAL.md).

By submitting code:

- You confirm that you wrote it and may share it.
- You keep your copyright.
- You allow Kanata Juichiro | SmartFront AI to use, change and distribute it as part of CouchPilot under any terms, including paid commercial licenses.
