# Prerequisites (check every item before phase 1; Claude Code runs the checks in phase 0 and reports)

## Accounts, keys and licenses (the user provides; never commit them)

- [ ] Red Hat account with a **Red Hat Satellite subscription** (RHOKP is an add-on to it).
- [ ] **RHOKP portal running and reachable from the Mac** (already running): portal URL -> `config.env` `RHOKP_URL`,
      Solr URL (KB solutions and articles, full text) -> `RHOKP_SOLR_URL`, MCP URL -> `RHOKP_MCP_URL` (all in `config.env`).
- [ ] **registry.redhat.io login** only if an image from it is needed (`podman login`).
- [ ] **MaaS gateway**: base URL, API key, models gpt-oss-120b (answer) and gpt-oss-20b (small calls), and the
      token quota (per day or month) -> base URL and models in `config.env`, keys in `.env` (`LLM_API_KEY`, `SMALL_LLM_API_KEY`; same base URL and key).
- [ ] MaaS access request for **claude-sonnet-4-5** (judge, D20); until then qwen3-14b -> `config.env` `JUDGE_*`, `.env` `JUDGE_API_KEY`.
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

Verified 2026-12-20 (the user on the box; Claude Code over HTTP). No SSH for Claude Code.

- [x] NVIDIA driver 580.82.07: `nvidia-smi` shows 2x RTX 3090 (24 GB each).
- [x] podman 5.4.0. GPU access in containers works (TEI runs on GPU 0).
- [x] Ollama 0.30.2 with bge-m3 (the embedder, D7), systemd service enabled. `override.conf`: `OLLAMA_VULKAN=0`,
      `CUDA_DEVICE_ORDER=PCI_BUS_ID`, `CUDA_VISIBLE_DEVICES=0`, `OLLAMA_KEEP_ALIVE=-1`.
- [x] TEI 1.8.3 with BAAI/bge-reranker-v2-m3 (port 8082), Quadlet unit `tei-rerank` (generated, starts at boot),
      pinned to GPU 0 by UUID (`GPU-74c5a0e8-d23f-2f09-854b-16d132756b04`). Max 32 texts per `/rerank` call.
- [x] Layout (D7): **GPU 0** runs Ollama bge-m3 and TEI; **GPU 1** is free.
- [x] SELinux: `container_use_devices --> on`.
- [x] Linger enabled for the TEI user (`Linger=yes`).
- [x] Disk: 1.4 TB free on /home.
- [x] Ports 11434 (Ollama) and 8082 (TEI) open; reached from the Mac over HTTP.
- [x] Embed check: a 2,000-word input with `num_ctx`/`num_batch` 8192 returns a 1024-dim vector; 8,192 tokens
      embed, 8,200 fail (D7).
- [ ] Firewall limited to the Mac only (ports are open; source restriction not confirmed).

## Data for the golden set

- No past transcripts (D4): cases are generated from KB documents and drafted with the user as scenarios.
- [ ] The v1 10-turn flow case (included: `eval/cases/flow_v1.toml`).
- [ ] The user's time to verify drafted cases (about 1-2 minutes per case; target 40-60 cases).

## Files Claude Code creates from this pack

- `config.env` from `config.env.example` (non-secret settings; committed, Claude Code reads it).
- `.env` from `.env.example` (secrets only; the user fills it in; Claude Code never reads the values).
- `docs/DISCOVERY.md` (RHOKP structure), `docs/DECISIONS.md` updates, `eval/cases/*.toml`.
