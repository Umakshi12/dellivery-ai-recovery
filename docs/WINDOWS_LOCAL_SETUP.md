# Windows local setup and troubleshooting

## Why the backend failed to start

The reported log shows a pip installation stopped with `OSError: [Errno 28] No space left on device`. The install command was running under Python 3.15, while the Uvicorn traceback shows Python 3.13. This means installation and startup were using different interpreters, and the interrupted install may have left dependencies incomplete. The resulting `ModuleNotFoundError: No module named 'langgraph.checkpoint.sqlite'` is consistent with the LangGraph SQLite checkpointer not being available to the interpreter running the backend.

The repository already declares `langgraph-checkpoint-sqlite` in the root `requirements.txt`, and `workflow.py` imports `AsyncSqliteSaver` from `langgraph.checkpoint.sqlite.aio`. Do not change that import to work around a partial or cross-interpreter installation.

## Clean setup (PowerShell)

Run from the repository root:

```powershell
# List installed Python interpreters. Python 3.12 is the project/Render target.
py -0p

# Create an isolated environment with Python 3.12.
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install all requirements into the active environment.
python -m pip install --upgrade pip
python -m pip install --no-cache-dir -r requirements.txt

# Confirm the interpreter and required import.
python -c "import sys; print(sys.executable); from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver; print('LangGraph SQLite checkpointer: OK')"

# Start through that same interpreter.
python -m uvicorn app.main:app --app-dir backend/app --reload
```

If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` and activate again. This changes policy only for the current PowerShell process.

## Resolve disk-space failure

1. Stop the failed install and stop any running backend/reloader process with `Ctrl+C`.
2. Check free space on the drive hosting the Python user site and temporary directory.
3. Purge pip's disposable cache with `py -3.12 -m pip cache purge`.
4. Free additional Windows disk space if needed.
5. Re-run the install using `python -m pip` from the activated `.venv`, with `--no-cache-dir`.

Do not remove the project's SQLite database or source files to clear pip's cache. Do not use a global `pip` or `uvicorn` command; use `python -m pip` and `python -m uvicorn` so both commands target the same interpreter.

## Verify the backend

After the import check passes, start the server and open:

- API docs: `http://localhost:8000/docs`
- Health: `http://localhost:8000/health`

For the synthetic chat flow, use `POST /api/chat/start` with `{"awb":"DLV-DEMO-001"}` and then send messages using the returned conversation ID. The local demo does not prove live TMS or Telegram connectivity; those require their own credentials and sandbox tests.

## Common messages

- `No module named 'langgraph.checkpoint.sqlite'`: activate the intended `.venv`, reinstall root requirements there, and run the import verification command before starting Uvicorn.
- `No space left on device`: clear pip cache and free Windows disk space, then rerun with `--no-cache-dir`.
- `uvicorn is not recognized`: use `python -m uvicorn`; do not add a global Scripts directory to PATH as a substitute for activating the virtual environment.
- `py -3.12` is not found: install Python 3.12 and confirm it appears in `py -0p`.
