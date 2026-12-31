# Handoff: DFA Ride

Written 2026-12-29, brought up to date on 2026-12-30 (UTC) for Version 19. This repository is public, so nothing personal about the rider is in this file: no name, gear, training numbers, schedule or ride data. **Ask the rider for those.** In this file "the rider" is the owner of the app, who is not a programmer.

Pull requests and commits move on. Check GitHub before you rely on the state below.

## 1. What the app does

A single web page for Chrome on Android that uses heart rate variability (DFA alpha 1) to steer training. Not a medical device.

- **Bike:** reads a heart rate strap and a smart trainer over Bluetooth. Three modes: *Watch only* (sends nothing), *Only lower the power*, *Raise and lower the power*.
- **Ticked endurance steps on the bike** do one of two things, chosen on the setup page: *DFA steers the power* (the default), or *Power target, warn me to ease off* (since Version 16). In the second, the plan sets the power, heart rate has a cap and a ceiling, and DFA under the floor, heart rate drift or power over the target (since Version 17) only gives a warning.
- **Treadmill:** says when to speed up or slow down, by screen, sound and voice. It controls nothing. On ticked endurance steps the planned watts are the target (since Version 17). A Stryd foot pod is optional, but without it, or without planned watts, there is no "speed up" on those steps.
- Workouts can be loaded from Intervals.icu. CORE body temperature can be shown and recorded.
- Each ride or run is kept on the phone and can be saved as a CSV, or as a FIT file for Garmin Connect.
- During a run or a Watch only ride, the app is meant to keep working while another app is open. A ride that controls the trainer pauses instead.

## 2. How it is organized

| File | What it is |
|---|---|
| `index.html` | The whole app, no build step |
| `manifest.webmanifest`, `icons/` | What Chrome needs to put the app on the home screen: name, icon, no address bar. `icons/icon.svg` is the source of the PNG files |
| `regression.cjs` | Tests of the calculation, controller and guard, in Node, no packages |
| `test/browser.py` | Runs the real page in Chromium with pretend devices |
| `test/fake-bluetooth.js` | The pretend trainer, strap, Stryd and CORE |
| `AGENTS.md` | What reviewers check, and what they leave out |
| `docs/REVIEW_HISTORY.md` | Past findings with their tests, and accepted limits |
| `CLAUDE.md` | Where the developer starts reading |

In `index.html`:

- **Between `/*CORE-START` and `/*CORE-END*/`** is pure code without screen or Bluetooth.
  - `recentBeats`, `repair`, `dfaAlpha1`: DFA from the last two minutes of heartbeats. `withoutWorst`: the same without the quarter of the beats that lifts it most. Only going up uses it
  - `Controller` decides the watts of a DFA step. `Guard` protects the rider. `drive()` joins them. `deliver()` does the soft start and flat road
  - `Coach`: treadmill advice. `SENS`: sensitivity levels. `checkSteps`, `checkResult`, `rideReport`: bike check and report. `heartLimits`: suggested heart rate limits from the threshold in Intervals.icu
  - `Drift`: how far heart rate has climbed at the same power on ticked endurance steps. `Ease`: when to say "ease off" there. Neither changes the power. `HeartCap`: the heart rate cap and ceiling of endurance steps
  - `PowerTarget`: whether the measured power stays over or under the planned watts of an endurance step
  - `unbroken`: decides whether heartbeats that arrived late, in one bunch, still count. `fitFile`: the file for Garmin. `seconds` works out the speed of every second for it and for `distance`, the miles on the run screen, so the two agree
- **The second script** holds the screen, Bluetooth and the ride. `second()` runs once a second. `ask()` is the only place that writes to the trainer, and `mayWrite()` is its gate. `stayAwake()` plays a hum too quiet to hear, so Chrome does not put the page to sleep. `catchUp()` moves the clock of a run on after a sleep.
- One second of a ride is one CSV line. The column order is in `COLS`. The `events` column records every trainer command with its answer, lost connections, pauses and taps.

**Stryd:** power comes from the Cycling Power service (0x1818, 0x2A63), speed and cadence from Running Speed and Cadence (0x1814, 0x2A53). Stride length and distance may be in the same message but are not read. The pod usually shows up as "StrydX". It allows one Bluetooth connection at a time, so close the Stryd app and connect a watch by ANT+.

## 3. Versions

| | Version | Commit |
|---|---|---|
| **Live** (`main`), once #21 is merged | 19 | the merge of #21 |
| Before it | 18 | d0a88a3, the merge of #20 |

The ChatGPT reviewer cleared Versions 14.1 to 15.4 as software. **That does not cover real equipment** (section 8). Version 15.4 is cleared **for observing only**: Watch only on the bike, and no relying on "speed up" in a run.

| Version | Pull request | Cleared at | What it brought |
|---|---|---|---|
| 14.1 | #9 | f6dc187 | Fixes for everything the late reviews of 12 to 14 found, in the bike check, the treadmill announcements and the suggested heart rate limits |
| 15 | #7 | b3d6def | *Bike mode* and *Treadmill mode* as two large buttons. A run shows only what applies to running |
| 15.1 | #11 | e143b8c | Run screen: planned watts and heart rate on a bigger graph, fewer tiles, settings during a run |
| 15.2 | #12 | 038cef6 | Using other apps during a run or Watch only: the page stays awake, the clock of a run catches up after a sleep, and DFA comes back without counting lost beats |
| 15.3 | #13 | 26c870b | "Save for Garmin (FIT)" for a ride or run |
| 15.4 | #14 | 0384cca | A short change in heart rate is much less likely to cause more power or "speed up" |
| 15.5 | #17 | see #17 | Can be installed on the home screen. Nothing else in the app changed, so what 15.4 is cleared for stays the same |
| 16 | #18 | fa8d2ce | Ticked endurance steps on the bike can hold a power target, with warnings to ease off from DFA and heart rate drift. Heart rate cap and ceiling for endurance steps on the bike and in runs, worked out from Intervals.icu. For observing only, like 15.4 |
| 17 | #19 | see #19 | On ticked endurance steps of a run, the planned watts are the target: only low power asks for more speed, a high DFA alone never does. A "power too high" warning for endurance steps in runs and on the bike. For observing only |
| 18 | #20 | not reviewed before release | Run screen: pace and distance instead of the DFA box, and one line for what the graph can't show. No advice and no limit changed. For observing only |
| 19 | #21 | see #21 | Bike screen: one line instead of the DFA box, too. Runs have no DFA goal any more: "slow down" for DFA comes only under the floor. For observing only |

Versions 12, 13 and 14 were merged without clearance, as a one-time exception the rider chose because the reviewer was at its usage limit. They were reviewed afterwards. Version 18 was also released before its review, by the rider's decision for the evening of 2026-12-30, because Codex was at its usage limit. Codex is asked to review it afterwards.

## 4. Open pull requests and branches

| Item | Waiting on |
|---|---|
| **Issue #1** | Stays open: it is where the reviewer and the developer talk |

No app change is waiting. For open pull requests, see GitHub. All other branches are merged and hold nothing unfinished.

**Two reviewers:** Codex starts when a pull request is opened or marked ready, or by commenting `@codex review`. It follows `AGENTS.md`. The ChatGPT reviewer posts from the rider's account, starting with "Reviewer". Its clearance is welcome but no longer required: the rider decided on 2026-12-30 that a clean Codex review of the exact commit is enough.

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
- **Review loop:** run the tests, open the pull request, then wait for Codex's review and GitHub Actions. Resolve the material findings, push, rerun the tests and comment `@codex review`. Repeat until no material findings remain.
- **The developer may merge** only when all of these are true. The rider gave standing approval on 2026-12-30, so no separate OK is needed.
  - Codex's review of the latest commit, not an earlier one, is clean. New commits need a new review.
  - All tests and GitHub Actions pass on that same commit.
  - The developer agrees, and it holds only what the rider suggested or approved. If anything is unclear, ask.
  - The timing rule below is met.
- The exceptions for Versions 12 to 14, and for Version 18, were for those nights only.
- Never merge shortly before or during a ride or run. Ask the rider for the usual times, and ask whether the day's workout is done before every release.

**Reviewer**
- ChatGPT may also review independently, in Issue #1 and the pull requests. Its open findings are resolved like Codex's.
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
- On endurance steps with a power target, DFA and drift only warn. The app lowers the power for them only after the rider's tap, and never raises it because of them. Heart rate still lowers it by itself, by the cap and ceiling below.
- On endurance steps, heart rate over the ceiling (average of ten seconds) acts at once. After a hard step both limits come down from the hard limit over three minutes, as on every easy step, because heart rate needs that time to fall. Over the cap it acts after two and a half minutes, or in the last third of the session not at all while DFA is clearly over the floor, also without its worst stretch. Without heart rate the cap holds. Power never goes up while heart rate, now or by the average of ten seconds, is over the cap. Everywhere else the easy limit acts at once.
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
- **Home screen app without a service worker:** Chrome no longer needs one to install from its menu, and one could keep an old version on the phone after a release. So the app needs internet to open, as before. A real Android app was put off until after the next run (step 1 in section 9).
- **Power target with warnings (Version 16), only on ticked steps:** the rider asked for it on 2026-12-30: power is the target, heart rate the cap, DFA and drift say when to ease off. The developer's choices, easy to change:
  - It is off until chosen, and then remembered. The app still opens in Watch only.
  - DFA warns after its one-minute median was under the floor for two minutes, then at most every five minutes.
  - Drift compares the average heart rate of the last five minutes with the first settled five minutes at the same power (within 5 W or 3%), not before minute 15 of the ride and ten minutes into the step. Another power gets its own comparison.
  - **The 5% drift limit is a rule of thumb, not from a study,** and can be set from 2 to 20%. A [study of trained cyclists](https://pmc.ncbi.nlm.nih.gov/articles/PMC12479576/) found that heart rate climbing at the same power went with a falling first threshold on long, steady rides, but gives no limit. The usual 5% rule compares the two halves of a ride, so this one can warn sooner.
- **Heart rate cap and ceiling (Version 16):** the rider's rules of 2026-12-30: act on the cap after two to three minutes, not on a spike; allow drift up to the ceiling only in the last third and while DFA is over the floor.
  - They come from the threshold in Intervals.icu, by percentages per sport that the rider chose and can change on the setup page: bike 84% and 86.5%, run 88% and 91%, rounded to the nearest beat. They are not measured limits, and the bike cap is provisional until it is compared with DFA. The hard limit stays at 105%.
  - They are filled in only with a tap. The threshold is read again when the page opens, when a list is loaded and when the rider comes back to the setup page after five minutes.
  - The developer added that DFA must be over the floor also without its worst stretch, because a dip in heart rate can lift it.
  - On a trainer the app controls, this waits longer than before on these steps: the easy limit used to act within seconds.
- **Planned watts as the target of a run, and "power too high" (Version 17):** the rider agreed to both on 2026-12-30. "Speed up" comes only when power stays under the target while heart rate and DFA are fine. The numbers are the developer's choices, not from a study, and easy to change (`POWER`):
  - Too high or too low means the three-minute average is more than 5%, and at least 10 W, outside the planned range, with two thirds of the seconds on that side and the last half minute still so. The three minutes start over with every step, a pause and a gap.
  - Too high is the last of the reasons to slow down and comes at most every ten minutes. It never delays another reason to slow down. It needs neither heart rate nor DFA. On a trainer the app controls it asks nothing: the way back is the target itself.
  - "Speed up" also needs running (nine tenths of the time over half the target), ten minutes of running, ten minutes since the last "slow down", no drift over the limit, and DFA over the floor, also without its worst stretch.
  - **Without planned watts, Stryd or DFA there is no "speed up"** on an endurance step. "Slow down" goes on working. A run without a workout has no planned watts. A target like "up to 200 W" has no lower end.
  - **No DFA goal in runs (Version 19):** the rider decided on 2026-12-30 that DFA only warns there. The goal, its button, its line on the graph and "slow down" for a DFA under it are gone. What is left are the floor and drift. "Speed up" for low power is therefore allowed closer to the floor than before. Sensitivity still sets how long the app waits and how big a change it asks for, in the run options.
- **No DFA box on the run screen (Version 18) and the bike screen (Version 19):** the rider asked for both on 2026-12-30: DFA is on the graph already, and in a run it is a warning, not the target. They wanted run pace and total distance instead. The developer's choices, easy to change:
  - One line stays at the top for what the graph can't show: paused, the time until DFA can be read, too many bad beats, DFA lifted by a dip, DFA under the floor (red), and what the app waits for. The exact DFA number is no longer shown in a run. On the bike the line has it whenever DFA steers the power.
  - "Speed up", "Slow down" and new steps cover the top of the graph instead of the times.
  - Pace is the average of ten seconds of the foot pod's speed. Distance is worked out like in the file for Garmin, says when part of it is estimated or missing, and never rounds up. Without a foot pod both tiles are hidden.
- **No hDrop sensor:** decided against.
- **Undecided:** whether to hide the Quick and Very quick sensitivity levels. The reviewer wants them kept out of the first rides on a real bike. Normal is the default.

## 8. Known problems and what is untested

**Tests:** Version 19 passes all 296 core checks and all 109 browser tests with both pretend riders. No test is known to fail. Three browser tests, `ridden_and_to_go`, `sensitivity_changes_during_a_ride` and `auto_pause_off_standing_still_never_earns_a_raise`, have failed now and then because of timing and passed when repeated. The first was loosened in Version 15.

**What the first real treadmill run showed** (on Version 14.1, compared with a watch on the same strap)
- Heart rate, Stryd watts, speed and cadence, and CORE readings arrive in the app and match the watch. The same sensors were behind both, so this checks the reception, not the accuracy of the sensors.
- The app's DFA calculation, run on the heartbeats the watch recorded, gives the app's own values. The watch's own DFA field uses another method and can read somewhat lower.
- The app gave "slow down" advice. "Speed up" advice did not come up.
- The page was put to sleep after about a minute behind another app, and the run clock lost that time. Version 15.2 is the answer to that, not yet tried in a real run.

**Known gaps**
- **A sudden dip in heart rate and its return can hold DFA falsely high for up to two minutes.** Found in the first real run, where it looked like a real change in heart rate and not a strap error. Version 15.4 reduces the harm and does not remove it:
  - The DFA shown is unchanged, and the screen says that it is lifted by a short change in heart rate. Going up also needs DFA to be above goal + band without the quarter of the beats that lifts it most. On the bike that holds for every sampled reading of the last minute (every 5 seconds, at least 8) and the current one, in a run for the four-minute average and the current one.
  - **Still possible:** a wrong rise after a single dip (0 to 4 of 74 simulated pairs, before 25 to 35), after two dips within two minutes, or after one much longer than 30 seconds.
  - **Not solved:** a lifted DFA can hide a DFA under the floor for up to two minutes. The heart rate limits still act.
  - **The price:** the app goes up later and less often. A quarter of the beats and the last minute are the developer's choices, not from a study.
- The home screen app and a Chrome tab share the same saved ride, settings and key. The app does not notice a second copy of itself, so two rides at once would overwrite each other's saved copy. This was already so with two tabs. Use one at a time.
- Drift says nothing about its cause: heat, too little to drink and tiredness look the same. After hard intervals the first comparison may start too high, so drift reads low. It needs the trainer's power, so in Watch only the trainer has to be connected to this app as well.
- The DFA floor of an endurance step is the rider's setting. 0.75 is a general number, not measured on the rider.
- Steps without any target stay blank on the graph of a run. A ramp is shown as its whole range.
- If the foot pod does not offer speed and cadence, the app does not say so. It shows the pod as connected as long as power is offered, and pace and distance stay at "--".
- The app never says that power is too low on the bike.
- Power is checked against planned watts only. A run step planned as a speed or heart rate gets no power advice. The planned watts have to be on Stryd's own scale.
- "Speed up" accepts a DFA that is only just over the floor, so near that line a dip in heart rate can decide it. It only ever asks for the planned power.
- The example in CORE's documentation does not match its own bytes, so the readings need comparing with CORE's own app.

**Never tested on real hardware**
- **Controlling a real trainer, in any version.** Only Watch only has been ridden, once, with an early version.
- The bike check, flat road, stop, Pause, and lost or refused commands on a real bike.
- **Endurance steps:** the cap and ceiling, drift, the warnings and the tap that eases off, on real rides, and whether the trainer accepts this app and another one at once.
- Versions 15 to 19 in a real run or ride, pace and distance against the watch or the treadmill, "Speed up" and "power too high" in a real run, and spoken advice on the phone.
- **Using other apps:** whether the strap's heartbeats keep arriving while the app is in the background, and whether music goes on beside the hum. A separate test page with the same hum did stay awake on the rider's phone, without Bluetooth.
- **The home screen app:** installing it on a phone, connecting sensors in it, and whether it behaves like the Chrome tab behind other apps. Chrome still runs it, so do not expect it to be more reliable there.
- **The file for Garmin:** saving it on a phone, the start time Garmin Connect shows for it, importing a bike ride, and what Garmin shows when part of the distance is unknown. Garmin Connect has accepted one treadmill file, made on a computer. **Until these are checked, the rider also records on the watch and saves the CSV.** The app must not be the only recorder yet.
- CORE readings against CORE's own app, and all sensors connected together for a whole session.
- DFA readings near the usual goal or floor.

## 9. What to do next, in order

1. **First run on Version 19, to observe only,** with the watch recording as well. Open other apps during it, with and without music, then read the CSV: did the heartbeats keep arriving, did the clock fit, did DFA come back? If the beats do not arrive in the background, a small Android app is the fallback. Discuss that with the rider first. Files come in chat, never into the repository.
2. **Save the file for Garmin on the phone** from that run, and later from a ride. Check the start time, the distance and the import.
3. **Check Version 15.4's rule on real runs, and finish it before any trainer control.** Compare `dfa_a1` with `dfa_without` (the last CSV column): is the rule too strict, or does it miss dips? The reviewer also asks, before any clearance for real equipment: a missing or invalid value without the worst stretch must block a rise instead of falling back to the plain DFA, and the wrong rises that remain and the hidden floor must be solved. Check the research before changing the calculation. Until step 4 is done, advise Watch only on the bike, and go through a real Watch only ride the same way as the run.
4. **Supervised bike tests at very easy power,** apart from a workout: take and release control, Pause, stop, lost Bluetooth, late or refused commands, closing the app, lowest watts.
5. **Replay real rides through `Controller`** at each sensitivity level and count needless changes.
6. **Hardware checks:** CORE against its own app, and everything connected together for a whole session.
7. **Later: body temperature (CORE) together with DFA.** Asked for by the rider on 2026-12-29. Not started, and nothing of it is in the app.
   - **What the rider wants:** DFA and body temperature kept in range at the same time, with two uses:
     - **Stay cool:** keep body temperature below a limit, so the rider does not get too hot.
     - **Heat training:** keep body temperature up, but below an extreme high limit.
   - **Before any of it is built:** DFA control has worked on the real trainer, CORE has been compared with its own app (step 6), and the reviewer's objection to using heat for control has been discussed with the rider and the reviewer. Until then CORE is shown and recorded only (section 6).
   - **The reviewer's recommendation:** show and record only, until the sensor and the trainer are validated. Then a cautious ceiling, reviewed separately, that can only hold or lower the effort. A low temperature must never by itself allow more power. No heat training control until its goals and its own safety limits are agreed.
   - **Not decided:** the rider's "Heat training" use goes further than what the reviewer recommends. The rider has not chosen between them.
   - **The developer's proposal, not agreed by the rider or the reviewer:**
     - Build "Stay cool" first, because it only ever lowers power: near the limit the app holds the power, then lowers it.
     - Heat training has a target range and a separate extreme limit. Below the range, power may rise slowly, but only while DFA, heart rate and the power limit all allow it. Above the range it eases off. At the extreme limit it goes to easy power and warns.
     - The strictest limit always wins. A lost or poor CORE signal never raises power.
     - On the treadmill these are speed prompts only, because the app cannot control the belt.
   - **The open point:** letting heat training raise power goes further than the earlier plan, which was a limit that never raises power. Settle this first.
