# Prerequisites (check every item before phase 1; Claude Code runs the checks in phase 0 and reports)

## Accounts, keys and licenses (the user provides; never commit them)

- [ ] Red Hat account with a **Red Hat Satellite subscription** (RHOKP is an add-on to it).
- [ ] **RHOKP portal running and reachable from the Mac** (already running): portal URL -> `.env` `RHOKP_URL`,
      Solr URL (KB solutions and articles, full text) -> `RHOKP_SOLR_URL`, MCP URL -> `RHOKP_MCP_URL`.
- [ ] **registry.redhat.io login** only if an image from it is needed (`podman login`).
- [ ] **MaaS gateway**: base URL, API key, models gpt-oss-120b (answer) and gpt-oss-20b (small calls), and the
      token quota (per day or month) -> `.env` `LLM_*` and `SMALL_LLM_*` (same base URL and key).
- [ ] MaaS access request for **claude-sonnet-4-5** (judge, D20); until then qwen3-14b -> `.env` `JUDGE_*`.
- [ ] Optional: **Hugging Face token** for model downloads (bge-m3, rerankers) -> `HF_TOKEN`.
- [ ] Git remote access for Claude Code (D18: Claude Code commits and pushes).
- [x] Q11 answered (D19): Claude Code may read KB content during development.
- [ ] Agreement: RHOKP content is licensed, internal use only. It stays on these two machines and the configured
      model endpoints. No public repos with KB text, chunks or vectors.

## Mac (Claude Code CLI + services: Qdrant, v2 API)

M3 Max, 64 GB. Services run in podman on the Mac. When the Mac sleeps, the API is down: fine for development,
move the API to an always-on host before voice.

- [ ] Claude Code installed and logged in (`claude --version`).
- [ ] Homebrew; git, make, curl, jq, unzip, tmux.
- [ ] Python 3.12 and **uv** (`brew install uv`).
- [ ] **podman** 5+ and podman-compose; **podman machine** running (`podman machine start`), arch arm64
      (`podman info --format '{{.Host.Arch}}'`). Machine resources: about 6 CPUs, 16 GB RAM, 150 GB disk.
- [ ] **arm64 images only** in compose (Qdrant has an arm64 build; check each new image with
      `podman manifest inspect <image>`).
- [ ] Disk: 100 GB free for the vector DB and the docs store.
- [ ] Network: reaches the RHEL box (model ports over HTTP), the RHOKP portal (HTTP and Solr), the MaaS gateway,
      PyPI, Hugging Face (or a mirror). SSH to the RHEL box is optional.

## RHEL GPU box (models)

- [ ] NVIDIA driver and CUDA working: `nvidia-smi` shows 2x RTX 3090 (24 GB each).
- [ ] **NVIDIA Container Toolkit with CDI for podman**: `sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml`,
      then `podman run --rm --device nvidia.com/gpu=all ubi9 nvidia-smi` works.
- [ ] podman; vLLM and/or Hugging Face TEI images can be pulled (or vLLM in a Python venv).
- [ ] Ollama present with bge-m3 (the embedder, D7). TEI serves the reranker.
- [ ] Disk: 150 GB free for model weights and caches.
- [ ] Layout (D7): **GPU 0** runs bge-m3 on Ollama (embedder, port 11434) and TEI bge-reranker-v2-m3 (reranker,
      port 8082); **GPU 1** is free.
- [ ] SELinux allows containers to use the GPU: `sudo setsebool -P container_use_devices on` (else TEI runs on CPU
      with CUDA_ERROR_NO_DEVICE).
- [ ] TEI log shows the model on Cuda: `journalctl --user -u tei-rerank | grep -i cuda`.
- [ ] Linger enabled for the TEI user (`loginctl enable-linger`), Quadlet unit in `~/.config/containers/systemd`. TEI image tag `86-<version>` for RTX 3090.
- [ ] Firewall: open 11434 (Ollama) and 8082 (TEI) to the Mac only.
- [ ] Optional: an SSH user for Claude Code with rights to run podman and read GPU status (sudo only if the user
      agrees). Not needed when the endpoints are started by hand.

## Data for the golden set

- No past transcripts (D4): cases are generated from KB documents and drafted with the user as scenarios.
- [ ] The v1 10-turn flow case (included: `eval/cases/flow_v1.toml`).
- [ ] The user's time to verify drafted cases (about 1-2 minutes per case; target 40-60 cases).

## Files Claude Code creates from this pack

- `.env` from `.env.example` (the user fills in the secrets; Claude Code never reads the values).
- `docs/DISCOVERY.md` (RHOKP structure), `docs/DECISIONS.md` updates, `eval/cases/*.toml`.
