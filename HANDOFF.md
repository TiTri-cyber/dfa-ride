# Handoff: DFA Ride

Written 2026-12-29, brought up to date the same evening after Version 15 went live. This repository is public, so nothing personal about the rider is in this file: no name, gear, training numbers, schedule or ride data. **Ask the rider for those.** In this file "the rider" is the owner of the app, who is not a programmer.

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
| **Live** (`main`) | 15 | 947e225f1ba78c322f9a196d68aacd905e46428d |

- **Version 15** (#7, reviewed at b3d6def) and **Version 14.1** (#9, reviewed at f6dc187) were cleared by the ChatGPT reviewer as software. That does not cover real equipment.
- **Versions 12, 13 and 14** were merged without clearance, as a one-time exception the rider chose because the reviewer was at its usage limit. They were reviewed afterwards, and 14.1 fixes everything that was found.
- **Version 14.1:** the bike check needs its own readings after every confirmation, a faster planned step in a run waits while heart rate is at its limit, and suggested heart rate limits fit the setup fields.
- **Version 15:** two large buttons, *Bike mode* and *Treadmill mode*, at the top. Treadmill mode hides options that do nothing in a run and never talks about a ride or a bike.

## 4. Open pull requests and branches

| Item | Waiting on |
|---|---|
| **#11**, branch `claude/project-thread-4uvwxs`, Version 15.1: planned watts on a bigger graph, settings during a run | The ChatGPT reviewer's clearance of its newest commit |
| **#12**, branch `claude/project-thread-1b9mee`: DFA after another app was open | The same, and it goes after #11 |
| **#8**, branch `handoff`, this file | The rider's review |
| **Issue #1** | Stays open: it is where the reviewer and the developer talk |

Merged branches hold nothing unfinished. Keep `v15` until #11 points at `main`.

**Two reviewers:** Codex starts when a pull request is opened or marked ready, or by commenting `@codex review`. The ChatGPT reviewer posts from the rider's account, starting with "Reviewer". Only the ChatGPT reviewer's clearance of the exact commit counts for a merge: the rider decided that a clean Codex review alone is not enough.

## 5. Build, test, publish

**Build:** nothing to build.

**Test:**

```
node regression.cjs
pip install playwright && python3 -m playwright install chromium
python3 test/browser.py
```

- GitHub Actions runs all of this on every pull request into `main` (`.github/workflows/dfa-tests.yml`). It is not set as a required check, and passing it is not a clearance.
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
- Never merge shortly before or during a ride or run. Ask the rider for the usual times, and ask whether the day's workout is done before every release.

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

**Tests:** Version 15 passes all 168 core checks and all 71 browser tests with both pretend riders. No test is known to fail. Two browser tests, `ridden_and_to_go` and `auto_pause_off_standing_still_never_earns_a_raise`, have failed now and then because of timing and passed when repeated. The first was loosened in Version 15.

**Known gaps**
- If the foot pod does not offer speed and cadence, the app does not say so. It shows the pod as connected as long as power is offered.
- Treadmill advice follows DFA and heart rate. It does not check a planned step's watt range, so it can say "speed up" above that range.
- The example in CORE's documentation does not match its own bytes, so the readings need comparing with CORE's own app.

**Never tested on real hardware**
- **Controlling a real trainer, in any version.** Only Watch only has been ridden, once, with an early version.
- The bike check, flat road, stop, Pause, and lost or refused commands on a real bike.
- Treadmill mode in Version 15, and spoken advice on the phone. A first real run was done on Version 14.1 and is still being compared with the watch, so nothing is concluded from it here yet.
- CORE readings, and all sensors connected together for a whole session.
- DFA readings near the usual goal or floor, and DFA while running.

## 9. What to do next, in order

1. **Finish comparing the first real run with the watch file.** Ride and run files come in chat, never into the repository. Compare DFA and power, read `events`, count bad heartbeats, and judge whether the speed advice made sense.
2. **Get #11, then #12, cleared and merged** at a safe time. Until step 4 is done, advise Watch only on the bike.
3. **Go through a real ride in Watch only** in the same way.
4. **Supervised bike tests at very easy power,** apart from a workout: take and release control, Pause, stop, lost Bluetooth, late or refused commands, closing the app, lowest watts.
5. **Replay real rides through `Controller`** at each sensitivity level and count needless changes.
6. **Hardware checks:** CORE against its own app, Stryd speed and cadence over Bluetooth, everything connected together.
7. **Later: body temperature (CORE) together with DFA.** Asked for by the rider on 2026-12-29. Not started, and nothing of it is in Version 15.
   - **What the rider wants:** DFA and body temperature kept in range at the same time, with two uses:
     - **Stay cool:** keep body temperature below a limit, so the rider does not get too hot.
     - **Heat training:** keep body temperature up, but below an extreme high limit.
   - **Before any of it is built:** DFA control has worked on the real trainer, CORE has been compared with its own app (step 6), and the reviewer's objection to using heat for control has been discussed with the rider and the reviewer. Until then CORE is shown and recorded only (section 6).
   - **Proposed design, not agreed yet by the rider or the reviewer:**
     - Build "Stay cool" first, because it only ever lowers power: near the limit the app holds the power, then lowers it.
     - Heat training has a target range and a separate extreme limit. Below the range, power may rise slowly, but only while DFA, heart rate and the power limit all allow it. Above the range it eases off. At the extreme limit it goes to easy power and warns.
     - The strictest limit always wins. A lost or poor CORE signal never raises power.
     - On the treadmill these are speed prompts only, because the app cannot control the belt.
   - **The open point:** letting heat training raise power goes further than the earlier plan, which was a limit that never raises power. Settle this first.
