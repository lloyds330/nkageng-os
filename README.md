# nkageng-os

Source code, tests and runbooks for AI-Native Nkageng. Same split as the LBA-FS build:

| Lives in | What |
|---|---|
| This repo | Code, tests, versioned rule text and runbooks. No secrets, no customer data, no raw exports. |
| Airtable Nkageng-FS (Agent Register, Agent Rules, Decisions, Release Register, Verification Queue) | The readable record: per agent the Live Prompt copy, Scheduled Task ID, Model, Schedule, Autonomy Level and the Enabled kill switch (ticked by Lloyd only). |
| The scheduler | The executable prompt text. The Airtable copy is for reading; if they differ, the scheduler is what runs. |

## Layout
- `dispatcher/` dispatch logic and its tests (`cd dispatcher && python3 test_dispatcher.py`; it prints one PASS line per case, 25 in all).
- `docs/` reference documents and runbooks.
- `prompts/` copies of scheduled-task prompts, one file per agent, named as in the Agent Register (empty until populated; the Airtable Live Prompt field is the primary copy).

## Rules
- No secrets, tokens, bank details or customer data in this repo.
- Every change is a release in the Release Register (REL-nnn) and, where it writes or reaches a customer, needs a CG outcome first (D31).
- Capacity unit for planning (D35): 8 jobs per truck per day; drop or collection = 1, swap = 2, empty = 2; Dyna scaled by 0.8. The dispatcher still uses the older point model until T1-22 changes it.

Honest limit: the live runtime is an LLM following written rules. Tests here prove the rules and the dispatcher logic, not the scheduled tasks.
