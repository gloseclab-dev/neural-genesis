<p align="center">
  <img src="assets/logo.svg" width="88" alt="Neural Genesis logo">
</p>
<h1 align="center">NEURAL GENESIS</h1>
<p align="center"><strong>Life begins with an algorithm.</strong></p>
<p align="center">A local-first computational artificial life laboratory · Alpha 0.1.0</p>
<p align="center"><img src="assets/social-preview.png" alt="Neural Genesis laboratory artwork" width="800"></p>

NEURAL GENESIS simulates a population of digital organisms with inherited neural networks, mutation, resource consumption and reproduction. Observe the world through a procedural microscope, inspect individual decisions, and compare isolated seeded experiments.

This is a computational simulation. It makes no claim of biological life, artificial consciousness, or demonstrated learning. Discoveries describe recorded simulation measurements and require careful interpretation.

## See the laboratory

![Live ecosystem microscope](screenshots/01-microscope.jpg)

![Cinematic observation](screenshots/02-cinema.jpg)

| Organism inspection | Neural brain viewer |
| --- | --- |
| ![Organism inspector](screenshots/03-organism-inspector.jpg) | ![Neural network](screenshots/04-neural-brain.jpg) |

![Scientist workspace](screenshots/05-scientist.jpg)

[View the sampled application demonstration](assets/demo.gif). The animation uses actual browser captures of the running application.

## Features

- Seeded native simulation with bounded populations, resources and inherited feedforward networks.
- Procedural genome visual encodings, pan, zoom, tracking, trails, sensory ranges, density and fullscreen cinema.
- Organism inspection with lineage, traits, connection weights and recorded neural activations when available.
- Optional Cortex strategies through local Ollama, a deterministic mock, or explicitly authorized cloud providers.
- Read-only Scientist observations, lineage exploration, isolated paired experiments and Markdown/JSON reports.
- Local SQLite research export and deletion, with bounded retention.

## Architecture

```mermaid
flowchart LR
  UI[React microscope and Scientist] <-->|HTTP / WebSocket| API[FastAPI]
  API --> World[Seeded world and native networks]
  World --> Observer[Read-only observer]
  API --> Cortex[Cortex validation and fallback]
  Cortex --> Provider[Local Ollama or consented provider]
  Cortex -->|bounded strategy| World
  API --> Worker[Isolated experiment process]
  Observer --> Store[(Local SQLite)]
  Worker --> Store
```

The observer never changes the world. The Cortex can apply only validated, bounded movement adjustments. Experiments run in a separate process with their own worlds.

## Install and start

Prerequisites

- Python 3.11 or newer with venv and pip
- Node.js 20.19+ on the 20.x line, or 22.12+ and npm
- A modern browser with WebGL for the accelerated view, with Canvas 2D fallback
- Git for cloning the repository

From a terminal in the repository root, use the appropriate command.

**Windows PowerShell**

```powershell
git clone https://github.com/gloseclab-dev/neural-genesis.git
Set-Location neural-genesis
.\scripts\start.ps1
```

**Linux**

```bash
git clone https://github.com/gloseclab-dev/neural-genesis.git
cd neural-genesis
sh scripts/start.sh
```

The launcher validates the environment, creates a Python virtual environment, installs dependencies when needed, and starts the loopback backend and frontend. The first installation needs internet access for package downloads. Native operation needs no API keys or network services.

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). Press **Ctrl+C** in the launcher terminal to stop both services. Use `--skip-install` for an already installed offline environment or `--install` to refresh dependencies.

For manual setup on Windows

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
Set-Location frontend
npm ci
npm run build
Set-Location ..
.\.venv\Scripts\python.exe -m uvicorn neural_genesis.api.app:app --host 127.0.0.1 --port 8000
```

In a second terminal, run `cd frontend` then `npm run dev`. For Linux, use `python3`, `.venv/bin/python`, and the same npm commands. To serve the production build locally, run `npm run build` and `npm run preview` from `frontend`, then open port 4173 with the backend running.

## Intelligence modes

**Native** is the default. Each organism uses its inherited 5-input, 8-hidden, 4-output network. The outputs influence direction, intensity and rest.

**Local** supports Ollama on a loopback HTTP origin. Install and start Ollama separately, select an already installed model in Cortex, test the connection and apply the configuration. Model quality and latency vary. The deterministic mock is for testing only.

**Cloud** supports provider-specific adapters for OpenAI, Gemini, Anthropic, Groq, OpenRouter and custom HTTPS endpoints. Cloud requests require explicit consent and may incur charges. Wire-format tests use simulated responses. Real cloud providers have not been verified for this release.

## Artificial life mechanics

The world advances in fixed 0.1-second ticks. Organisms sense nearby resources and density, use their neural outputs to move, expend energy and collect resources. Reproduction transfers energy to an offspring with copied and bounded mutated traits and weights. Depleted organisms die. Seeded runs are reproducible within the same code and numerical environment.

Creature appearance encodes genome values. Speed affects elongation, sensory range affects appendages, metabolism affects symmetry, efficiency and weights affect color, and the reproduction threshold affects brightness. These encodings are visual conventions. The simulation remains two-dimensional.

## Scientist workflow

1. Press **Play** to collect observations, then open **Scientist**.
2. Review the discovery feed, measurements, limitations and lineage tree.
3. In **Experiments**, configure baseline and experimental arms, seeds and duration. Propose the experiment, then explicitly approve and start it.
4. Compare paired results and standard errors where available. Export completed reports as Markdown or JSON.
5. Use **Storage** to export or delete persisted research records.

Experiments support up to three paired seeds, 1,000 ticks, 150 initial organisms and 250 resources per arm. One worker runs at a time and has a five-minute limit. Single-run differences do not establish causation. Optional AI interpretations are labeled and use the configured Cortex provider.

## Configuration and performance

Use **Configuration** to set seed, world size, population limits, mutation rate and resources. Applying it creates a new paused world. **Frame** fits the view, **Track** follows a selection, and the mouse wheel and drag control zoom and pan. **Cinema** opens a fullscreen HUD.

Low, Balanced and High target 30, 45 and 60 FPS. Low is the default. Trails and density add rendering work. The renderer uses instanced geometry, bounded histories and a Canvas fallback. See [release QA](docs/RELEASE_QA.md) for measured conditions and results. Run the local graphics benchmark at `/benchmark.html` on the development server.

SQLite defaults to `neural-genesis-research.sqlite3` in the backend working directory. Set `NEURAL_GENESIS_RESEARCH_DB` to choose another path. Stored research survives restarts and can be exported. The active world and experiment list start fresh after restart. Retention limits can evict older records.

## Security and privacy

The supplied launcher binds services to loopback. The API checks local hosts and origins. Provider keys are held in backend memory, redacted from responses and excluded from research storage. Cloud consent is required before cloud use. Custom HTTPS endpoints are restricted to public addresses. Do not expose the development server to the internet. See [SECURITY.md](SECURITY.md) for reporting guidance.

## Verify

```powershell
.\.venv\Scripts\python.exe -m pytest -q
Set-Location frontend
npm test
npm run build
Set-Location ..
```

On Linux, replace the Python command with `.venv/bin/python`. Optional real Ollama verification uses an installed model.

```bash
.venv/bin/python scripts/smoke_ollama.py --model YOUR_INSTALLED_MODEL
.venv/bin/python scripts/stability.py --ticks 2000 --population 50
```

## Current limitations

- Scientific observations are descriptive, with small bounded samples and heuristic genome clusters.
- Live cloud integrations are unverified against real accounts.
- Ollama can time out or produce invalid proposals. The Cortex falls back to native decisions.
- Research history is available through JSON export after restart. The active world is not restored.
- The interface visualizes a 2D world. Graphics performance depends on the browser and hardware.
- MIT is recommended for this alpha. The owner must approve the license before public distribution.

## Roadmap

- Broader hardware and browser validation
- Larger, carefully controlled experiment studies
- Improved browsing of archived research sessions
- Additional provider verification with owner-authorized accounts

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) for development and review guidance. See [CHANGELOG.md](CHANGELOG.md) for release notes. Licensing remains pending owner approval.
