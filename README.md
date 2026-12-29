# dfa-ride
Cycling training governed by DFA alpha 1. One static page, `index.html`, for Chrome on Android with a Bluetooth heart rate strap.

Experimental. Not a medical device. Control of a trainer has only been tested with a pretend one.

## Tests
- `node regression.cjs`: calculation, controller and guard. No packages needed.
- `python3 test/browser.py`: the page itself in Chromium with a pretend trainer and strap. Needs `pip install playwright` and `python3 -m playwright install chromium`. Add part of a test's name to run only that one, or a path to another `index.html` to test that version.

Both exit with 1 when something fails.

Heartbeat repair and Bluetooth formats are adapted from [Kurbelwerk](https://github.com/auckenth/kurbelwerk), MIT License. The notice is in `index.html`.
- CORE body temperature (optional) is shown and recorded only; the app never writes to the sensor and never uses it for the power. The data format follows the specification at https://github.com/CoreBodyTemp/CoreBodyTemp.
