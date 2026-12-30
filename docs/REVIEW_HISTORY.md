# Review history

Confirmed findings, so that they are not found twice and do not come back. Add a row for each one, with the test that covers it. Details are in the pull requests. All of this was tested in simulation only.

Tests in `code style` are in `test/browser.py`. The others are the first words of checks in `regression.cjs`.

## Fixed

| Pull request | What was wrong | Test |
|---|---|---|
| #2 | Pedaling again with a stale heart rate left flat road and asked for watts | `restart_without_fresh_heart_rate_stays_flat` |
| #2 | Time without heart rate started over when the rider stopped or pedaled | `heart_rate_loss_counts_on_across_stops`, `heart_rate_lost_during_a_stop_pauses` |
| #2 | A refused release while auto-paused got around the 20-second limit | `no_watts_until_release_is_confirmed` |
| #3 | A failed save still moved the saved time forward | `full_storage_is_never_hidden`, `damaged_save_says_so` |
| #3 | CORE readings marked invalid went into the summary | `core_invalid_numbers_are_not_trusted` |
| #3 | "New ride" dropped the unsaved end; a started download counted as saved | `new_ride_never_drops_an_unsaved_end`, `start_asks_before_erasing` |
| #4 | "Speed up" with heart rate over the limit, or after the signal was lost | `run_never_says_speed_up_on_a_bad_heart_rate` |
| #4, #9 | A faster planned step was announced at too high a heart rate, or allowed a later increase | `planned_speed_waits_for_heart_rate`, `a_taken_back_step_allows_nothing_faster` |
| #4, #9 | A run with one step never told its speed | `one_step_run_says_its_speed` |
| #4, #9 | Queued speech went on after Pause or End | `nothing_is_spoken_after_pause_or_end` |
| #5, #9 | Suggested heart rate limits over the maximum, or outside the setup fields | `limits_that_contradict_are_not_suggested`, limits: |
| #6, #9 | The bike check passed a release that the watts contradicted, or with too few or old readings | `bike_check_doubts_a_false_release`, `bike_check_asks_again_after_control_was_lost`, bike check: |
| #6 | The "very easy" bike check could ask for more than 110 W | `bike_check_never_over_110_watts` |
| #6 | The recorder missed the first and last commands | `recorder_has_the_opening_exchange`, `lost_last_words_are_told` |
| #9 | Events at the same rounded time were compared by time, not by order | bike check: light, said just before it was confirmed again |
| #7 | A continued ride or run showed the options of the other sport | `options_fit_what_is_continued` |
| #11 | DFA advice stayed after DFA was turned off or its goal changed in the settings | `plan_instead_of_dfa_takes_back_dfa_advice` |
| #12 | Heartbeats that came in before the first timer after a sleep were lost from the CSV | `run_late_beats_before_the_first_timer_stay_in_the_csv` |
| #12 | Seconds added after a sleep were left out of the DFA share in the summary | `run_clock_catches_up_after_another_app` |
| #12 | Speed advice from before a sleep stayed, or a planned step was forgotten, depending on which timer ran first | `run_speed_advice_from_before_a_sleep_is_gone`, `run_step_told_just_before_a_sleep_is_told_again` |
| #13 | The Garmin file gave an average speed although part of the speed was unknown, also in short laps | `garmin_note_tells_what_the_distance_lacks`, garmin: |
| #13 | A sleeping page counted as riding time on the bike | garmin: a sleeping page is no time on the bike |
| #14 | A short dip in heart rate raised DFA and with it the power or speed advice | `a_short_dip_in_heart_rate_never_asks_for_more`, dip: |
| #18 | The heart rate ceiling of endurance steps warned only after about 28 seconds in a run or Watch only | ceiling: within ten seconds, `run_cap_and_ceiling` |
| #18 | Drift over the heart rate cap stayed allowed when the current DFA without its worst stretch fell under the floor | cap: and right now, not only over the last minute |
| #18 | A new breach of the heart rate ceiling waited for the pause after another warning | ceiling: a new breach warns at once, run: the ceiling does not wait for other advice |
| #18 | "Slow down" for drift or heart rate in a run stayed when its reason was gone | `run_drift_says_slow_down`, `run_cap_and_ceiling` |
| #19 | "Speed up" for low power stayed on the screen when DFA or drift no longer allowed it | run: "speed up" stands only while DFA and drift would still allow it, `run_never_says_speed_up_on_a_bad_heart_rate` |
| #19 | One heart rate reading under the cap let the watts go up while the ten-second average was over it (since #18) | guard: one beat under the cap does not raise the watts |
| #19 | Power from before the page slept counted for "power too high" in Watch only | `endurance_power_over_target_warns` |
| #19 | A new heart rate warning came after heart rate was under the cap again (since #18) | cap: no warning after heart rate has recovered |
| #19 | "Speed up" stayed with heart rate within 5 beats of the limit, where it would not be given | `run_never_says_speed_up_on_a_bad_heart_rate` |
| #19 | "Power too high" held up a new warning in a run: heart rate cap, DFA floor, drift or DFA under the goal | run: "power too high" delays no other warning |
| #19 | Heart rate from before the page slept counted for the cap and the ceiling (since #18) | `run_heart_rate_from_before_a_sleep_does_not_count` |
| #19 | The ceiling of an endurance step did not come down from the hard limit after a hard step, only the cap (since #18) | ceiling: after a hard step it comes down from the hard limit too |

## Accepted limits

Known and accepted for now, for observing only. The full list with the reasons is in `HANDOFF.md` section 8.

- After Version 15.4 a dip in heart rate can still, rarely, cause a wrong rise, and can hide a DFA under the floor for up to two minutes.
- If the value without the worst stretch is missing, `least()` falls back to the plain DFA. This **must** be fixed before any trainer control on real equipment.
- The goal buttons on the main screen do not take back DFA advice given for the old goal.
- Power advice needs planned watts. A run step planned as a speed or heart rate has none.
- "Speed up" for low power accepts a DFA that is only fine, so near that line a dip in heart rate can decide it. It never asks for more than the planned power.
- The app does not say when a foot pod offers no speed and cadence.
- After a hard step, the heart rate limits of the next easy or endurance step come down from the hard limit over three minutes. This is on purpose (`fadedLimit`).
- A ride that controls the trainer pauses when another app is opened. This is on purpose.
- Three browser tests fail now and then because of timing: `ridden_and_to_go`, `sensitivity_changes_during_a_ride` and `auto_pause_off_standing_still_never_earns_a_raise`. Repeat them alone before calling it a defect.
