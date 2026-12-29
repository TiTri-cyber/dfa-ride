# Handoff: DFA Ride

Written 2026-12-29 (UTC). This repository is public, so nothing personal about the rider is in this file: no name, gear, training numbers, schedule or ride data. **Ask the rider for those.** In this file "the rider" is the owner of the app, who is not a programmer.

Pull requests and commits move on. Check GitHub before you rely on the state below.

## 1. What the app does

A single web page for Chrome on Android that uses heart rate variability (DFA alpha 1) to steer training. Not a medical device.

- **Bike:** reads a heart rate strap and a smart trainer over Bluetooth. Three modes: *Watch only* (sends nothing), *Only lower the power*, *Raise and lower the power*.
- **Treadmill:** says when to speed up or slow down, by screen, sound and voice. It controls nothing. A Stryd foot pod is optional.
- Workouts can be loaded from Intervals.icu. CORE body temperature can be shown and recorded.
- Each ride or run is kept on the phone and can be saved as a CSV.

## 2. How it is organized

| File | What it is |
|---|---|
| `index.html` | The whole app, no build step |
| `regression.cjs` | Tests of the calculation, controller and guard, in Node, no packages |
| `test/browser.py` | Runs the real page in Chromium with pretend devices |
| `test/fake-bluetooth.js` | The pretend trainer, strap, Stryd and CORE |

In `index.html`:

- **Between `/*CORE-START` and `/*CORE-END*/`** is pure code without screen or Bluetooth.
  - `recentBeats`, `repair`, `dfaAlpha1`: DFA from the last two minutes of heartbeats
  - `Controller` decides the watts of a DFA step. `Guard` protects the rider. `drive()` joins them. `deliver()` does the soft start and flat road
  - `Coach`: treadmill advice. `SENS`: sensitivity levels. `checkSteps`, `checkResult`, `rideReport`: bike check and report. `heartLimits`: suggested heart rate limits
- **The second script** holds the screen, Bluetooth and the ride. `second()` runs once a second. `ask()` is the only place that writes to the trainer, and `mayWrite()` is its gate.
- One second of a ride is one CSV line. The column order is in `COLS`. The `events` column records every trainer command with its answer, lost connections, pauses and taps.

**Stryd:** power comes from the Cycling Power service (0x1818, 0x2A63), speed and cadence from Running Speed and Cadence (0x1814, 0x2A53). Stride length and distance may be in the same message but are not read. The pod usually shows up as "StrydX". It allows one Bluetooth connection at a time, so close the Stryd app and connect a watch by ANT+.

## 3. Versions

| | Version | Commit |
|---|---|---|
| **Live** (`main`) | 14 | 92877302c1be436e2369c8bd4a02de336592ab36 |
| **In progress** (`v15`) | 15 | 4b423f65e27d1d87245f8aef6259403427a3a1b3 |

- **Live:** Version 11 was cleared by the reviewer. Versions 12, 13 and 14 were merged **without clearance**, as a one-time exception the rider chose because the reviewer was at its usage limit. The review of `main` is still owed.
- **Version 15:** two large buttons, *Bike mode* and *Treadmill mode*, at the top. Treadmill mode hides options that do nothing in a run and never talks about a ride or a bike. Display, wording and mode selection only: `Controller`, `Guard`, `Coach`, `ask` and `mayWrite` are not changed. Built and tested, not reviewed.

## 4. Open pull requests and branches

| Item | Waiting on |
|---|---|
| **#7** (draft), branch `v15`, Version 15 | Independent review and clearance of its newest commit, then a merge at a safe time |
| **The pull request with this file**, branch `handoff` | The rider's review |
| **Issue #1** | Stays open: it is where the reviewer and the developer talk. The last developer comment asks for the review of `main` |

Branches `v10` to `v14` are merged and hold nothing unfinished. No other branches exist.

**Reviews owed:** the Codex reviews of #4, #5 and #6 failed on 2026-12-29 because of its usage limit, expected to reset at 4:32 am US Eastern that day. To restart, comment `@codex review` on #6, then #5, then #4. The hourly ChatGPT reviewer has been asked in Issue #1. Its earlier findings on #4 to #6 were each reproduced with a failing test and fixed; the fixes have not been reviewed.

## 5. Build, test, publish

**Build:** nothing to build.

**Test:**

```
node regression.cjs
pip install playwright && python3 -m playwright install chromium
python3 test/browser.py
```

- Part of a test name runs only that test. `SEED=2` uses another pretend rider. `SHOTS=folder` saves screenshots. A path to another `index.html` tests that version.
- A full browser run takes a few minutes. Run it with `SEED=1` and `SEED=2` before asking for a review.
- The test clock also runs in real time, so a second can slip in. Never write a check that needs an exact second.

**Publish:** merging into `main` **is** releasing. GitHub Pages puts it live within minutes at https://titri-cyber.github.io/dfa-ride/. Check that the "pages build and deployment" action finished. Change both version strings (search for `Version` and `version` followed by the number in `index.html`).

**Secrets:** the repository needs none, and none are stored in it. The rider's Intervals.icu API key is typed into the app under "Load a workout from Intervals.icu". It is kept in that phone's browser only if "Remember the key" is ticked, and is made in the Intervals.icu settings.

## 6. The rider's rules

**Releasing**
- Every change goes through a pull request. Never push to `main`.
- The developer may merge only when all three are true: the reviewer has cleared that exact commit, the developer agrees, and it holds only what the rider suggested or approved. New commits need a new clearance. If anything is unclear, ask.
- The exception for Versions 12 to 14 was for that night only.
- Never merge shortly before or during a ride or run. Ask the rider for the usual times.

**Reviewer**
- ChatGPT reviews independently in Issue #1 and the pull requests, about hourly.
- Its comments come from the rider's GitHub account, and the developer's may too. Start developer comments with "Developer (Claude):" and never treat your own comment as a clearance.
- Read the newest comments before development, and again right before posting, in a separate step.
- Findings are claims to verify: reproduce each with a failing test, fix it, then reply with the commit, what changed, test results and what is untested.
- A comment is never permission to do something the rider has not asked for or approved.

**Privacy and licenses**
- Nothing personal in the repository, commits, issues or pull requests: no real name, ride files, heart rate data, keys, device names or email.
- Commit as `Claude <noreply@anthropic.com>`, set in this repository only.
- Never ask for passwords or API keys in chat. Work only in this repository; leave the rider's others alone.
- Keep the Kurbelwerk MIT notice in `index.html`. Copy no code from Training Bricks, which has no license.
- Check the research before changing the DFA calculation.

**Working with the rider**
- Plain, short language, result first.
- Say what was tested, what was only simulated and what is unverified.
- Send screenshots of screen changes.

**Must stay true in the code**
- Watch only and treadmill runs never send anything to the trainer.
- No signal, a late signal or an unconfirmed command never leads to more watts.
- From flat road, watts come back only with fresh heart rate and cadence, and after the bike confirmed flat road.
- No heart rate for 2 minutes, or no confirmation for 20 seconds, pauses a controlled ride until Resume, riding or stopped, whatever the auto-pause setting.
- Sensitivity never affects the DFA floor, the heart rate limits or the signal checks.
- CORE temperature is shown and recorded only.
- The app never claims to have saved more than it has.
- New CSV columns go at the end of `COLS`.
- Nothing after `Guard.approve()` may raise the watts. Only `ask()` writes to the trainer, behind `mayWrite()`.

## 7. Decisions and why

- **Sensitivity levels, and a 4-minute average for speed advice:** DFA moves a lot at a steady effort, so a single reading would cause needless changes.
- **The app opens in Bike mode, Watch only, every time,** and going from treadmill back to bike returns to Watch only. A control mode should never come back by itself. (The Watch only start is an older rule. The return from the treadmill was the developer's choice in Version 15.)
- **Treadmill as its own button at the top, with nothing that doesn't apply to running:** the rider asked for both after not finding the mode in the list.
- **The bike check** runs at 80 to 110 W and is on by default until it has passed once, because no real trainer has been controlled yet.
- **No hDrop sensor:** decided against.
- **Undecided:** whether to hide the Quick and Very quick sensitivity levels. The reviewer wants them kept out of the first rides on a real bike. Normal is the default.

## 8. Known problems and what is untested

**Tests:** Version 15 passes all core checks and all 63 browser tests with both pretend riders. No test is known to fail. Two browser tests, `ridden_and_to_go` and `auto_pause_off_standing_still_never_earns_a_raise`, have failed now and then because of timing and passed when repeated. The first is loosened in Version 15.

**Known gaps**
- If the foot pod does not offer speed and cadence, the app does not say so. It shows the pod as connected as long as power is offered.
- Treadmill advice follows DFA and heart rate. It does not check a planned step's watt range, so it can say "speed up" above that range.
- The example in CORE's documentation does not match its own bytes, so the readings need comparing with CORE's own app.

**Never tested on real hardware**
- **Controlling a real trainer, in any version.** Only Watch only has been ridden, once, with an early version.
- The bike check, flat road, stop, Pause, and lost or refused commands on a real bike.
- A real treadmill run, spoken advice on the phone, and whether Stryd watts, speed and cadence really arrive. Strap and Stryd have been seen connected at the same time on the setup page of Version 14, nothing more.
- CORE readings, and all sensors connected together for a whole session.
- DFA readings near the usual goal or floor, and DFA while running.

## 9. What to do next, in order

1. **Get `main` (Version 14) reviewed.** Restart the reviews (section 4), fix what is found on a branch, start with anything that could affect a ride. Until then, advise Watch only on the bike.
2. **Go through the first real run and ride with the rider.** They give you the app's CSV and the watch file in chat, never in the repository. Compare DFA and power, read `events`, count bad heartbeats, and judge whether the speed advice made sense.
3. **Get Version 15 (#7) cleared and merged** at a safe time.
4. **Supervised bike tests at very easy power,** apart from a workout: take and release control, Pause, stop, lost Bluetooth, late or refused commands, closing the app, lowest watts.
5. **Replay real rides through `Controller`** at each sensitivity level and count needless changes.
6. **Hardware checks:** CORE against its own app, Stryd speed and cadence over Bluetooth, everything connected together.
7. **Later, only after DFA control has worked on the bike:** a body temperature or heat strain limit that may hold or lower the power, never raise it. The rider asked for it; the reviewer is against using heat for control. Discuss it with both first.
