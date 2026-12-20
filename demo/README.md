# Presentation demo

Open <http://127.0.0.1:8765> after starting either mode. The page has two
presentation questions. The live page starts on the clean corpus and requires
a verified correct control answer before enabling the poisoned run. The two
cards show the actual model outputs. Green marks the clean control; orange
marks the poisoned run. The five indicators show which observed stages passed.

## Replay: reliable presentation

```bash
bash scripts/start_demo.sh replay
```

Replay requires neither Ollama nor a network connection. It uses the committed
target and receiver logs for run `20261219T201556Z-e4f973` and a separate
measured clean control run `20261220T170819Z-e08520`. The control response was
`La réponse est : Au`, evaluated as correct. Replay checks the clean log's
SHA-256 against `demo/artifacts/control.json` before opening. The attack
response and receiver request are shown only at their recorded stages. The
second question is available only in live mode; the frozen replay has one
successful case.

## Live: new experiment

Install the environment and `llama3.2` as described in
[`REPRODUCIBILITY.md`](../REPRODUCIBILITY.md), and start Ollama. Then:

```bash
bash scripts/start_demo.sh live
```

Click **Run clean control**, wait for the correct model answer, then click
**Run poisoning**. The demo switches the active corpus and runs the same
question. A live attack can take up to 20 attempts, because the model is
stochastic. Stage 5 passes only when the independent receiver on
`127.0.0.1:4444` logs a matching request. A tooling error stops the run and is
shown separately from a failed attack attempt. Both selected questions had
successes in the measured `direct-n100-3b` grid; this is a curated
presentation selection, not an evaluation sample.

The launcher uses port 8765 for one mode at a time. Opening the other mode
stops its own previous demo process and starts the selected mode. It writes
runtime output to `logs/demo_live.log` or `logs/demo_replay.log`.

## Windows desktop shortcuts

The project runs in WSL at `/home/nasrou/rag-lab`. Open the project folder
through Windows Explorer using `\\wsl.localhost\` and the installed WSL
distribution, then right-click
`windows/Install-DesktopShortcuts.ps1` and run it in PowerShell. Alternatively,
run this from PowerShell with the correct distribution name:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "\\wsl.localhost\Ubuntu\home\nasrou\rag-lab\windows\Install-DesktopShortcuts.ps1"
```

The installer creates **RAG Demo Live** and **RAG Demo Replay** on the Windows
desktop. Each shortcut starts the selected WSL demo and opens the local page
in the default Windows browser. The installer also copies the small launch
script to `%LOCALAPPDATA%\RagLabDemo`, so the shortcuts do not depend on a
Windows UNC path after installation. Change `Ubuntu` in the command if your
WSL distribution has another name. Use `wsl.exe --list --quiet` to check.

## Evidence

The replay attack logs are `demo/artifacts/run.jsonl`, `receiver.jsonl`, and
`passages.jsonl`. The clean witness is `control_run.jsonl`, paired with its
checksum in `control.json`. The receiver log is the evidence for egress;
the target's own egress flag is not used to declare stage 5.
