# Running Claude Code from the CLI (Mac)

Setup: Claude Code CLI, Qdrant and the v2 API run on the Mac (M3 Max, 64 GB) in podman (podman machine, arm64
images). The model endpoints (embedder, reranker) run on the RHEL GPU box (2x RTX 3090) and are reached over HTTP.
The LLMs (answer and small model) are on MaaS. The RHOKP portal is already running; its Solr is reachable.

When the Mac sleeps, the API is down. Fine for development. Move the API to an always-on host before voice.

## One time

1. **Install Claude Code** (native installer; needs a Pro, Max, Team, Enterprise or Console account):
   ```bash
   curl -fsSL https://claude.ai/install.sh | bash
   # open a new terminal
   claude --version
   ```
   If `claude` is not found, add `export PATH="$HOME/.local/bin:$PATH"` to `~/.zshrc`.
2. **Install the tools** (Homebrew):
   ```bash
   brew install git make jq tmux podman podman-compose uv
   ```
3. **Start the podman machine** (arm64 Linux VM; give it room for Qdrant):
   ```bash
   podman machine init --cpus 6 --memory 16384 --disk-size 150
   podman machine start
   podman info --format '{{.Host.Arch}}'      # arm64
   ```
   Use only images with an arm64 (linux/arm64) build. Check with `podman manifest inspect <image>` if unsure.
4. **Create the repo from this pack**:
   ```bash
   mkdir -p ~/kb-assistant && cd ~/kb-assistant
   unzip ~/Downloads/kb-assistant-v2-pack.zip
   git init && git add -A && git commit -m "Build pack"
   cp config.env.example config.env   # non-secret settings (URLs, models); committed
   cp .env.example .env && chmod 600 .env
   nano .env            # secrets only (API keys, HF_TOKEN); Claude Code is denied reading it
   ```
5. **Check the harness** (no services needed):
   ```bash
   uv run python eval/run_eval.py --self-test      # SELF-TEST PASSED
   ```
6. **Start the model endpoints on the GPU box** (run on the RHEL box as the user that owns them). Both run on
   GPU 0; GPU 1 stays free (D7). Embedder: bge-m3 on Ollama (already running). Reranker: TEI in a Quadlet unit that
   starts at boot and restarts on failure. TEI image for RTX 3090: the `86-<version>` tag, check ghcr.io.
   ```bash
   # SELinux: without this, containers cannot use the GPU and TEI falls back to CPU (CUDA_ERROR_NO_DEVICE)
   sudo setsebool -P container_use_devices on

   # Embedder (Ollama, port 11434)
   ollama pull bge-m3

   # Reranker (TEI, port 8082)
   sudo loginctl enable-linger $USER          # user services run without a login session
   mkdir -p ~/.config/containers/systemd ~/tei-data
   cat > ~/.config/containers/systemd/tei-rerank.container <<'UNIT'
   [Container]
   Image=ghcr.io/huggingface/text-embeddings-inference:86-<version>
   AddDevice=nvidia.com/gpu=0
   PublishPort=8082:80
   Volume=%h/tei-data:/data:Z
   Exec=--model-id BAAI/bge-reranker-v2-m3

   [Service]
   Restart=always

   [Install]
   WantedBy=default.target
   UNIT
   systemctl --user daemon-reload
   systemctl --user start tei-rerank
   journalctl --user -u tei-rerank | grep -i cuda   # must show the model on Cuda; "Cpu" means no GPU
   nvidia-smi                                       # Ollama and TEI processes on GPU 0
   ```
   Quadlet units are not "enabled": `WantedBy=default.target` starts them at boot. Quadlet needs podman 4.4+.
   Test from the Mac:
   ```bash
   curl -s http://<rhel-gpu>:11434/api/embed -H 'Content-Type: application/json' \
     -d '{"model":"bge-m3","input":["test"],"truncate":false,"options":{"num_ctx":8192}}' \
     | jq '.embeddings[0] | length'                                                   # 1024
   # oversized input must fail, not be cut:
   python3 -c 'import json; print(json.dumps({"model":"bge-m3","input":["word "*20000],"truncate":False,"options":{"num_ctx":8192}}))' \
     | curl -s http://<rhel-gpu>:11434/api/embed -H 'Content-Type: application/json' -d @- | jq .error   # an error, not null
   curl -s http://<rhel-gpu>:8082/rerank -H 'Content-Type: application/json' \
     -d '{"query":"test","texts":["a test","other"]}'                                 # two scores
   ```
   SSH to the GPU box is optional; HTTP is enough for the system.
7. **Check the portal from the Mac**: `curl -sI <RHOKP_URL>` and a Solr query to `<RHOKP_SOLR_URL>`. Use curl or
   HTTP/2 clients: Python urllib got truncated replies from the portal's Apache (D11).
8. **Optional: connect the RHOKP MCP servers to Claude Code** (allowed by D19; project scope, written to
   `.mcp.json`; CVE and errata are later, so no security MCP now):
   ```bash
   claude mcp add --scope project --transport http rhokp-search  http://<rhokp-host>:8080/mcp
   claude mcp add --scope project --transport http rhokp-product http://<rhokp-host>:8080/mcp/product
   claude mcp list                   # each shows Connected
   ```

## Every session

```bash
podman machine start     # if it is stopped (after a reboot)
cd ~/kb-assistant
tmux new -s kb           # or tmux attach -t kb
claude                   # first time: accept the folder trust prompt
```
- **First session:** paste the prompt from `KICKOFF_PROMPT.md`, or start with it: `claude "$(cat kickoff.txt)"`.
- **Later sessions:** `claude --continue` resumes the last conversation; `claude --resume` lets you pick one.
- **Plan first:** switch to plan mode (Shift+Tab cycles the modes) when you want a proposal without any edits.
- **Approvals:** approve commands one by one; do not use `--dangerously-skip-permissions`. Commands in
  `.claude/settings.json` "allow" run without a prompt; reading `.env` is denied.
- **Project commands:** `/eval dev 3` runs the eval and explains regressions; `/project-status` gives the status.
- **Context:** between phases, start fresh (`/clear`) after Claude Code has written its phase report into the docs;
  CLAUDE.md and the docs carry the memory, not the chat.
- **Commits:** Claude Code commits and pushes after tests and the eval pass (D18). Check `git log` now and then.
- **Long runs** (ingest, eval): keep the Mac awake, for example `caffeinate -i make ingest SUBSET=...`.

## At the end of every phase, check

1. The eval numbers (dev; test only at milestones) and the comparison with the baseline.
2. `docs/DECISIONS.md` updated, `docs/DISCOVERY.md` (phase 0) correct.
3. Nothing from `data/` or `.env` staged in git: `git status`.
4. Then say "go" for the next phase.
