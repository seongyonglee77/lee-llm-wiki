# Scheduled checks

`scripts/health_check.py` reads the database and writes one report to `logs/checks/` (ignored by git).
It calls no AI, uses no network and changes nothing else.

| Mode | What it looks at | Suggested time |
| --- | --- | --- |
| `--quick` | PDFs waiting in `inbox/` and duplicates; parsed full text or PDFs that git tracks | every day |
| `--full` | also QC (without rewriting `qc/`), figure records, metadata not yet verified | Monday, Wednesday, Friday |

Exit code 1 means something needs you; read the newest report.

## Ask your agent

```text
Run the full database check now and explain only what needs me. Do not fix anything yet.
```

```text
Show what scheduling the database checks would register on this computer. Register them only after I say yes.
Tell me how to see the last run and how to remove the tasks.
```

## Windows

```powershell
powershell -ExecutionPolicy Bypass -File scripts\schedule_checks.ps1
powershell -ExecutionPolicy Bypass -File scripts\schedule_checks.ps1 -Apply
powershell -ExecutionPolicy Bypass -File scripts\schedule_checks.ps1 -Remove
```

The tasks run while you are logged on; a run missed while the computer was off starts when it is next available.
If you use two computers, register on one of them only (the one that stays on). If you move the folder,
remove and register again.

## macOS or Linux (cron)

Add lines like these with `crontab -e`, using your own Python and folder:

```text
0 7 * * *      cd /path/to/llm-wiki && python3 -B scripts/health_check.py --quick
20 7 * * 1,3,5 cd /path/to/llm-wiki && python3 -B scripts/health_check.py --full
```

The scheduled check only finds problems. Fixing them, ingesting and publishing stay with you.
