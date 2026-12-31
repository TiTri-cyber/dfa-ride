# Instructions for reviewing agents

DFA Ride is one web page for Chrome on Android, with no build step and no packages. It uses heart rate variability (DFA alpha 1) to steer a smart trainer over Bluetooth, or to advise a runner on a treadmill. It is experimental, public and not a medical device.

- `index.html`: the whole app. The pure logic is between `/*CORE-START` and `/*CORE-END*/`; screen, Bluetooth and the ride are in the second script.
- `manifest.webmanifest` and `icons/`: only for installing the page on the home screen. There is no service worker, on purpose.
- `regression.cjs`: core checks in Node. `test/browser.py`: the real page in Chromium with pretend devices.
- `HANDOFF.md`: architecture and test commands (sections 2 and 5), rules and merge conditions (6), decisions (7), known gaps and what was never tried on real equipment (8).
- `docs/REVIEW_HISTORY.md`: defects already found, the tests that guard them, and accepted limits.

## Code Review Rules

Report only defects that affect correctness, reliability, rider safety, data integrity or privacy. A reproducible break of a rule below is **P1**, or **P0** if it can raise the trainer's power or keep it from letting go. Leave out style, naming, the compact code layout, formatting and hypothetical cases without a reachable path.

### Trainer control
- Watch only and treadmill runs send nothing to the trainer. Only `ask()` writes to it, behind `mayWrite()`.
- Nothing after `Guard.approve()` raises the watts. A lost, stale or late signal, or a refused or unconfirmed command, never leads to more watts.
- After flat road (resistance released), watts return only with fresh heart rate and cadence, and after the trainer confirmed flat road.
- Two minutes without heart rate, or 20 seconds without confirmation, pauses a controlled ride until the rider taps Resume. Stopping, pedaling or reconnecting must not reset or bypass that.
- Limits hold in every mode and at every sensitivity: DFA floor, heart rate limits, power limits. A control mode never comes back by itself.
- On endurance steps with a power target, DFA, heart rate drift and power over the target only warn. Only the rider's tap lowers the power for them, and nothing raises it because of them. The heart rate cap and ceiling of these steps are in `HANDOFF.md` section 6.
- CORE temperature is only shown and recorded.

### DFA and advice
- DFA uses only unbroken heartbeats. Lost or late beats, artifacts and gaps are never hidden or counted as good data.
- More power, or "speed up", needs a current reading that is valid and high enough, also without its worst stretch (`dfa_without`). On an endurance step of a run, "speed up" needs measured power under the planned watts too: a high DFA alone, or missing data, never asks for more.
- Advice and queued speech are withdrawn when their reason goes: signal lost, limit reached, floor changed, step changed, Pause, End, or the page slept.

### Time and recording
- The clock, steps, pauses and recovery stay right after a stop, reload, late timer or sleeping page, whichever timer fires first.
- CSV, FIT and saved rides never invent, drop or overstate data. Unknown speed or distance is called unknown. New CSV columns go at the end of `COLS`.
- The app never claims to have saved more than it has, and never erases an unsaved ride without asking.
- Bluetooth, storage, audio and background behavior must work in Chrome on Android, not only on a desktop.

### Tests and evidence
- A meaningful bug fix comes with a regression test that fails without the fix. Report a removed, skipped or weakened test.
- Check the change against `docs/REVIEW_HISTORY.md`: report any earlier defect that is back, whatever its age.
- Tests use pretend devices. Never treat a pass as proof for a real trainer, strap, foot pod or phone, and report any text or code that claims so or that loosens a hardware gate in `HANDOFF.md` sections 8 and 9.

### Privacy
- The repository is public. Report any real name, email, workout recording, heart rate data, device name, credential or signing key.

### Accepted limits
Do not report the limits listed in `docs/REVIEW_HISTORY.md` or `HANDOFF.md` section 8, unless the change makes one worse, relies on it being solved, or removes its warning.

### Each finding
Give the file and line, what should happen and what happens instead, the shortest steps or input that show it, and a recommended fix. Say if you ran it or only read the code. Combine findings with one cause.

## Workflow for changes

Work on a branch and open a pull request. The review loop and the conditions for merging are in `HANDOFF.md` section 6. A review, a passing check or a comment never authorizes a merge, a release or use on a real trainer.
