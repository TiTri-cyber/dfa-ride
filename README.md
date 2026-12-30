# dfa-ride
Cycling training governed by DFA alpha 1. One static page, `index.html`, for Chrome on Android with a Bluetooth heart rate strap.

To get it as an app with its own icon: open https://titri-cyber.github.io/dfa-ride/ in Chrome on Android, tap the three dots, then "Add to home screen" and "Install". Chrome still runs it, and it needs internet to open.

Experimental. Not a medical device. Control of a trainer has only been tested with a pretend one.

## Tests
- `node regression.cjs`: calculation, controller and guard. No packages needed.
- `python3 test/browser.py`: the page itself in Chromium with a pretend trainer and strap. Needs `pip install playwright` and `python3 -m playwright install chromium`. Add part of a test's name to run only that one, or a path to another `index.html` to test that version.

Both exit with 1 when something fails.

Heartbeat repair and Bluetooth formats are adapted from [Kurbelwerk](https://github.com/auckenth/kurbelwerk), MIT License. The notice is in `index.html`.
- CORE body temperature (optional) is shown and recorded only; the app never writes to the sensor and never uses it for the power. The data format follows the specification at https://github.com/CoreBodyTemp/CoreBodyTemp.
- Treadmill run: the app says when to change the belt speed and controls nothing. A Stryd foot pod is optional and is only read, as a standard Bluetooth power meter (0x1818) and running sensor (0x1814).
- Bike check: about six minutes of ordinary steps at very easy power before a workout, on by default in the control modes until it has passed once. Ride recorder: the `events` column of the CSV holds every trainer command with its answer and time, lost connections, pauses and taps. No device names.
- A short change in heart rate can hold DFA high for two minutes. The DFA shown is not changed, but before the app raises the power or says to speed up, DFA must also be high enough, over the last minutes and right now, without the quarter of the beats that lifts it most (`withoutWorst()`, the `dfa_without` column of the CSV).
- File for Garmin: a finished ride or run can be saved as a FIT activity, next to the CSV. It is written in `fitFile()` from the public FIT format, without Garmin's SDK. It names no Garmin device. Pauses stop its clock. A sleeping page stops it on the bike, but not in a run, because the belt goes on. Speed missing in the middle of a run is estimated for the distance; the page says how much was estimated and how much is unknown.
- Endurance steps with a power target: ticked steps can hold their planned power while DFA under the floor, heart rate climbing at the same power (`Drift`, the `hr_drift_pct` column of the CSV) or power staying over the target (`PowerTarget`) only warns to ease off. The drift limit of 5% is a rule of thumb.
- Heart rate on endurance steps, bike and run: a cap that acts after two and a half minutes and a ceiling that acts at once, both a percentage of the threshold in Intervals.icu (`HeartCap`, `heartLimits`).
- Endurance steps of a run: the planned watts are the target. The app says to speed up only when Stryd's power stays under them while heart rate and DFA are fine, never for a high DFA alone.
