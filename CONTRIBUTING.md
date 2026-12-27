# Contributing

Bug reports and ideas are welcome as issues.

## Working on the code

You need a Mac with [uv](https://docs.astral.sh/uv/), ffmpeg (`brew install ffmpeg`) and Apple's command line tools (`xcode-select --install`). Node is used only to check the page's format. Start with [how it is built](docs/ARCHITECTURE.md).

```
./check          every check: format, lint, types, and all tests (about two minutes)
./check quick    the same without the tests
```

To try something, give it a TV that is only a file, and a state folder of its own. Then nothing reaches your real TV or your installed CouchPilot:

```
export TV_FAKE=/tmp/tv.json TV_STATE_DIR=/tmp/tv-state TV_PORT=8790
./tv.py play ~/Downloads/film.mp4
./tv.py __remote &     # the service
./tv.py remote         # links that let a browser in
```

One test file: `uv run python -m unittest tests.cast.test_web_video`. Changes to `web/` show on the next visit; changes to Python need a restart of the service.

`./tv.py __remote` also writes the port and key it uses into `extension/config.local.js`. If your Chrome loads the extension from this same folder, start your installed CouchPilot again afterwards.

## Sending code

You may change CouchPilot, and keep a fork of it on GitHub, to send us your change. Please delete the fork when it is merged or declined: publishing a version of your own is not part of that ([what you may do](COMMERCIAL.md)).

If you send code, you confirm that you wrote it and may share it. You keep your copyright, and you allow Kanata Juichiro | SmartFront AI to use, change and distribute it as part of CouchPilot under any terms, including paid commercial licenses. Without this we could not offer CouchPilot both free for personal use and under a paid license.
