# CAMHF scheduler for Windows

The scheduler runs in a PowerShell or Command Prompt window using Python 3.9 or newer. It has no additional Python dependencies. Set up each project's virtual environment and credentials using that project's instructions.

Clone this repository into your CAMHF folder alongside the project folders it
will run. The examples below assume the scheduler checkout is named
`CAMHF-scheduler`. Open PowerShell in that checkout and run:

```powershell
Copy-Item jobs.example.json jobs.json
notepad jobs.json
.\camhf-scheduler.cmd list
.\camhf-scheduler.cmd start
```

The example runs the real Hope Notes collector at 8:00 AM every day. Edit or replace it before starting if you want a different job. Leave the window open and press Ctrl+C to stop. Start it again after signing out or restarting Windows. The computer must be awake for a job to run.

To run a configured job immediately, use its name from `list`:

```powershell
.\camhf-scheduler.cmd run hope-notes
```

This executes the real command and returns its exit code. Run it while the scheduler is stopped if the same job could be due. Keep one scheduler window open to avoid duplicate runs.

## Configure a job

Each entry in `jobs.json` uses these fields:

| Field | Value |
| --- | --- |
| `name` | A unique name for the job |
| `at` | A 24-hour time such as `08:00`, using the Windows local time zone |
| `folder` | The job's working directory, relative to the CAMHF checkout or absolute |
| `command` | An executable followed by its arguments, with one JSON string per item |
| `days` | Optional weekday list such as `["mon", "wed", "fri"]`. Defaults to every day |

Use forward slashes in paths inside JSON. For Python jobs, `.venv/Scripts/python.exe` uses the project's virtual environment directly. The working directory lets the project find any files it normally loads there, such as `.env`. Use one-shot commands, such as `collect`, that exit after doing their work. Restart the scheduler after editing the configuration.

Jobs run one at a time. If a job becomes due while another is running or while Windows is asleep, the scheduler can run it later that same day if the scheduler was already open. It skips earlier times when started and skips dates that have passed. A failed job is attempted again at its next scheduled time.

The scheduler writes local timestamps, job names, manual or scheduled triggers, scheduled times, and outcomes to `scheduler.log` in this folder. Failures include the exit code or the reason the command could not start. The log rotates at 1 MiB and keeps three previous files. Job output appears in the console.

To follow the current log from another PowerShell window in this folder, run `Get-Content .\scheduler.log -Tail 30 -Wait`.
