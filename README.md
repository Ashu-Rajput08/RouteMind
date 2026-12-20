---
title: RouteMind
emoji: 🚚
colorFrom: green
colorTo: blue
sdk: docker
app_port: 8765
---

# RouteMind

**A parcel route planner that combines reinforcement learning with combinatorial optimization.**

[Run locally](#run-with-docker) · [Deploy on Hugging Face](#deploy-on-hugging-face) · [Deploy on Render](#deploy-on-render) · [Architecture](#architecture) · [API](#api) · [Tests](#tests-and-training)

**Hosted demo** — Deployment pending. The public demo runs a fixed synthetic example. Anyone can upload and optimize compatible JSON files. Only monitoring requires an administrator key.

![RouteMind showing seven color-coded van routes and the initial and improved distances](docs/dashboard.png)

## Why I built this

A dispatcher has to assign every parcel to a van, keep the load under capacity and arrive during the customer's delivery window. Moving a single stop can shorten one route while making a later delivery impossible. Trying every combination quickly becomes impractical.

I wanted to test whether a learned policy could guide a solver toward useful changes under a short time budget. RouteMind starts with a feasible plan, tries small changes, and keeps the best verified plan it finds. It shows where the distance savings come from and when the backup rule has to step in.

## Try the demo

1. Open the dashboard and click **Optimize routes**. The server runs a new search on 70 synthetic customers without asking for a key.
2. Select **Compare** to inspect the initial and optimized routes side by side. Select a van and open **View stop schedule** for arrival, service and departure times.
3. Check **Run details** for validation, search time and fallback use. **Export plan** saves a JSON copy.

The saved example uses seven vans. Its distance fell from **1,250.9 to 1,082.7 units**, a **13.45%** reduction. This compares one plan against its own starting routes. Timed reruns can produce different results.

<details>
<summary>Dashboard at a narrow screen width</summary>

<img src="docs/mobile.png" alt="Narrow RouteMind view with stacked route map and van list" width="370">

</details>

## Architecture

```mermaid
flowchart LR
    UI["Browser dashboard"] --> API["aiohttp API"]
    API --> D["Public synthetic demo"]
    API --> K["Bearer key required"]
    K --> M["Aggregate metrics"]
    API --> I["Validate uploaded JSON"]
    D --> P["Single planning worker"]
    I --> P
    P --> A["Initial route builder"]
    A --> L["Large neighbourhood search"]
    RL["Frozen Maskable PPO"] -->|Choose repair| L
    L --> S["OR-Tools CP-SAT"]
    S --> V["Independent route validator"]
    V -->|Verified plan| UI
    T["Offline synthetic training"] -.->|Reviewed checkpoint| RL
```

### How a delivery plan improves

```mermaid
flowchart TD
    A[Check inputs and build one shared matrix] --> B{Feasible starting plan found?}
    B -->|No| C[Return an explanation]
    B -->|Yes| D{Time and allowed moves left?}
    D -->|No| E[Verify and return best plan]
    D -->|Yes| F{Backup rule active?}
    F -->|No| G[PPO selects strategy, percentage and solver time]
    F -->|Yes| H[Select largest safe worst-removal move]
    G --> I[CP-SAT selects compatible transfers]
    H --> I
    I --> J{Valid and shorter?}
    J -->|Yes| K[Keep improvement]
    J -->|No| L[Keep previous routes]
    K --> M[Update time, safeguards and progress]
    L --> M
    M --> D
```

**PPO decides where to search.** The neural network receives 32 features describing the routes, available transfers, recent outcomes and time left. It ranks 56 combinations of four removal strategies, seven percentages and two solver limits. A mask removes choices that exceed the current limits. The strategies select the actual customers.

**CP-SAT decides which transfers can coexist.** For example, with 200 customers, a 5% choice considers ten customers. The solver selects a compatible subset of beneficial transfers, with at most one change per van in a repair. The validator checks coverage, capacity, time windows and depot return. The solver can improve a partial problem without proving global optimality.

**The backup protects the current plan.** Repeated weak improvements or a failed policy decision can switch the search to a rule that prioritizes expensive detours. The same deadline applies. The 120 ms search allowance excludes initial construction, final verification, HTTP and model loading.

## Technology

| Layer | Tools |
|---|---|
| Dashboard | HTML, CSS, JavaScript, SVG |
| Server | Python 3.13.11, aiohttp, one planning worker |
| Learning | Gymnasium, PyTorch CPU, Stable-Baselines3, SB3 Contrib MaskablePPO |
| Optimization | NumPy, OR-Tools CP-SAT, large neighbourhood search |
| Delivery | Docker, Compose, Render Blueprint, Hugging Face Spaces, GitHub Actions |

## Run with Docker

**Windows quick start** — Start Docker Desktop in Linux container mode and double-click **Run.cmd**. The first run builds the image and opens [RouteMind](http://127.0.0.1:8766/). You can move this entire folder to another location. No separate Python installation, training run, source dataset or parent project is required for this method.

| PowerShell command from this folder | Purpose |
|---|---|
| `.\Run.cmd` | Build, start and open the dashboard |
| `.\Run.cmd check` | Start and test public planning and admin monitoring with synthetic data |
| `.\Run.cmd copy-key` | Copy the monitoring key to the clipboard |
| `.\Run.cmd stop` | Stop this Docker Compose project |

The launcher stores a separate local key in `%LOCALAPPDATA%\RouteMind\standalone.key`. Keep it private. Clear the clipboard after pasting. The launcher and manual instructions below use the same port, so choose one method at a time.

### Manual alternative

From the repository root in PowerShell, start Docker Desktop in Linux container mode. Generate a separate secret for this instance. The following commands require Python on the host only to create the key.

```powershell
$env:ROUTEMIND_KEY = python -c "import secrets; print(secrets.token_hex(32))"
docker compose up --build -d
docker compose ps
```

Open [the local dashboard](http://127.0.0.1:8766/) or [check readiness](http://127.0.0.1:8766/health). The first build downloads CPU dependencies. The browser can run the built-in example immediately after startup.

To unlock monitoring, copy the key privately with `Set-Clipboard -Value $env:ROUTEMIND_KEY`. Paste it into the dashboard and clear the clipboard. Keep this shell open or store the key in a password manager. Run `docker compose down` in the same shell to stop the service. Compose binds only to the local computer.

## Deploy on Hugging Face

Use this repository for all platforms. Push its contents to the root of your GitHub repository on `main`. Keep the YAML header at the top of this README.

1. [Create a public Docker Space](https://huggingface.co/new-space) with the blank template and CPU Basic. Use a dedicated Space for RouteMind.
2. In Space settings add a **secret** called `ROUTEMIND_KEY`. Generate it privately with `python -c "import secrets; print(secrets.token_hex(32))"`. Save it in a password manager. Use a different value on Render.
3. [Create a fine-grained Hugging Face token](https://huggingface.co/settings/tokens) with write access only to that Space.
4. In GitHub open **Settings → Secrets and variables → Actions**. Under **Secrets**, add `HF_TOKEN` with the write token. Under **Variables**, add `HF_SPACE_ID` with the exact owner and Space name, for example `your-name/RouteMind`. The planner key belongs only on the host.
5. If the first push already happened, open **Actions → RouteMind checks → Run workflow** on `main`. Once the Space is running, test the public sample and a custom upload without a key. Copy its direct website link from Space settings.

### Automatic releases

Pushes and pull requests run privacy checks, deployment checks, a Docker build, the synthetic test suite and API smoke checks. A passing run on `main` syncs the approved runtime, README and screenshots to the Space. If `HF_SPACE_ID` is missing, the Space job is skipped. The workflow never sends your Git history, secrets, training runs or user data. A successful upload starts a separate Space build. Check the host logs for readiness.

Render follows the same branch after GitHub checks pass. To roll back, revert the change on GitHub and push the revert. Run `python tools/manifest.py` after reviewing edits to app source files, and commit the updated manifest with the code. No second project folder is required.

## Deploy on Render

1. Push this directory as the **root** of a GitHub repository. Confirm that `Dockerfile` and `render.yaml` appear next to this README.
2. Open [Render Blueprints](https://dashboard.render.com/blueprints), choose **New Blueprint Instance** and connect the repository. Review the service and plan before applying.
3. Generate a new independent 64-character lowercase hexadecimal secret using the PowerShell command above. Set **ROUTEMIND_KEY** in Render's secret prompt. Never commit its value.
4. Wait for the health check, open the assigned HTTPS address and run the demo. Verify that uploads work without a key and monitoring requires one. Replace the pending demo line at the top with both verified website links.

The service reads Render's assigned port and hostname. To use a custom domain, set `PUBLIC_ORIGIN` to the exact HTTPS origin without a trailing slash. Use one canonical hostname. The blueprint requests the free plan. Check cold-start time and memory in the Render dashboard before relying on it. See [Render Docker services](https://render.com/docs/docker) and [Blueprint settings](https://render.com/docs/blueprint-spec).

## Monitoring

Choose **Monitoring** in the dashboard header. On Windows, run `.\Run.cmd copy-key` from the repository folder and paste the administrator key. The summary stays visible below Run details until you lock the page. Planning requests include demo and custom requests. Failed requests count internal errors. The detailed view lists invalid and rate-limited requests separately. Average time covers up to 100 recent successful plans. Counts reset when the server restarts.

## API

| Method and path | Access | Purpose |
|---|---|---|
| GET /health | Public | Readiness and busy status |
| GET /example.json | Public | Saved synthetic input and result |
| POST /v1/demo | Public | Run the built-in example with an empty request body |
| POST /v1/optimize | Public | Plan a custom JSON request |
| GET /v1/metrics | Bearer key | Aggregate timings, counters and fallback use |

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8766/v1/demo
```

Use **Download sample JSON** for a complete input. Send only its input fields. The [saved example](app/dashboard/example.json) wraps the input and result together.

| Input | Requirements |
|---|---|
| fleet, capacity | Available van count and capacity per van |
| depot | x, y, ready, due |
| customers | 50–200 stops with consecutive IDs from 1 through N |
| Each stop | id, x, y, demand, ready, due, service |

All input numbers are integers. Use one unit for demand and capacity. The `due` time limits the start of service. Coordinates are planar and travel time equals straight-line distance truncated to tenths. Raw GPS coordinates, road traffic, multiple depots and mixed vehicle capacities require additional modeling. Input size is limited to 64 KiB. A failed starting heuristic does not establish infeasibility.

## Data and operating limits

- The server runs frozen checkpoint `adaptive_9802` on CPU. It never trains on requests. The app does not save uploaded plans or log request bodies. Hosting platforms can retain access metadata.
- The public demo accepts no user data. Anyone can submit a custom plan. Only monitoring needs an administrator key. Use synthetic or anonymized inputs. Lock clears the current page. Files already exported remain on disk.
- The service handles one plan at a time. Demo and custom planning each have an in-memory limit of 30 attempts per minute per process. A busy response uses HTTP 429. This is a single-instance portfolio deployment.
- The release check verifies pinned package versions, application file hashes and the frozen checkpoint. Load only trusted checkpoints.

## Tests and training

For a development environment with Python 3.13.11 and Node.js, run these commands from the repository root in PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-deps --index-url https://download.pytorch.org/whl/cpu torch==2.9.0+cpu
.\.venv\Scripts\python.exe -m pip install -r app/requirements.lock
$env:PYTHONPATH = "app;research"
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
node tests/test_privacy.js
```

The tests cover route feasibility, policy safety, repair operations, API permissions and locking. The optional `research/train_balanced.py` script trains experimental candidates on synthetic layouts. It does not recreate or replace the shipped policy. Keep evaluation layouts separate from training and tuning.

| Directory | Contents |
|---|---|
| [app](app/) | Server, dashboard, route engine and frozen policy |
| [research](research/) | Synthetic training example and ALNS baseline |
| [tests](tests/) | Python tests and JavaScript privacy checks |
| [tools](tools/) | Refresh reviewed source hashes with `python tools/manifest.py` after deliberate edits |
| [docs](docs/) | Synthetic dashboard screenshots |
