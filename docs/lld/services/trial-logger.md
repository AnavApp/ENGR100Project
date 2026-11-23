# LLD: Trial Logger

| Field | Value |
|---|---|
| Category | services |
| File | `final project code/follow_line.py` (`log_trial`, `read_trials`, `current_commit`, `ask`) |
| Output | `final project code/trial_logs/trials.csv` |
| Tests | `test_follow_line.py` (`TrialLogTests`, `test_stats_*`) |

## Overview

After each delivery in `follow_line.py`, the logger asks the operator whether it counts as a success and for notes. It then appends **one CSV row** and prints the running total ("Successful deliveries so far: 7 of 8"). This is the evidence for the 9-of-10 target (D18). `basic_follow.py` does not log.

```mermaid
classDiagram
    class trial_logger {
        <<functions>>
        +log_trial(stats, color, payload, course, interactive, path) dict
        +read_trials(path) list
        +current_commit() str
        +ask(prompt, default) str
    }
    class TrialRow {
        trial
        date
        start_time
        commit
        route
        payload
        course
        ended_by
        time_to_arrival_s
        run_time_s
        tape_lost_count
        success
        notes
    }
    trial_logger ..> TrialRow : appends
```

## Fields

| Column | Source |
|---|---|
| `trial` | Existing rows + 1 |
| `date`, `start_time` | `stats["run_start"]` |
| `commit` | `git rev-parse --short HEAD`, plus `-modified` if `final project code/` has uncommitted edits |
| `route`, `payload`, `course` | Chosen color; `--payload`, `--course` |
| `ended_by` | `ARRIVED`, `QUIT`, `CAMERA_LOST`, `CONNECTION_LOST`, `CTRL_C`, `ERROR` |
| `time_to_arrival_s` | From first driving to the arrival stop (blank if it didn't arrive) |
| `run_time_s` | From route start to end |
| `tape_lost_count` | Number of `LOST` stops |
| `success` | Operator answer. Enter accepts the default: yes if it arrived, otherwise no |
| `notes` | Operator text. **Write obstacle stops here**: the Nano does not report them |

## Flow

```mermaid
sequenceDiagram
    participant M as main
    participant F as follow_line
    participant T as log_trial
    actor Op as Operator

    M->>F: follow_line(sock, color, stats)
    F-->>M: again or quit, stats filled
    M->>T: log_trial(stats, color, payload, course)
    T->>Op: successful delivery? [Y/n]
    Op-->>T: answer, notes
    T->>T: append row, print running total
```

On `CTRL_C`, `ERROR` or `CONNECTION_LOST`, the row is written without asking (`interactive=False`). `--no-log` skips logging.

## Related

- [follow-line](../controllers/follow-line.md)
