# Alpha 0.1.0 release QA

## Recommendation

The local candidate is technically ready for a limited alpha. Public distribution remains **NO-GO** until the owner approves a license. MIT is recommended. No release, remote tag or push has been made.

## Verified

| Check | Result |
| --- | --- |
| Backend regression suite | 36 passed on Windows, with one upstream Starlette/httpx deprecation warning |
| Frontend tests | 5 passed |
| TypeScript and Vite production build | Passed |
| Clean install | Fresh Python 3.13 virtual environment and npm ci succeeded in an isolated copy; tests and build passed |
| Native offline startup | Windows launcher with `--skip-install` started both local services |
| Browser | Development and production preview connected; play, pause, selection, brain, Cortex, Scientist and cinema checked |
| Research persistence | Two separate backend processes retained 103 of 103 prior lineage records, 7 discoveries, 1 experiment and 1 report in a temporary database |
| Real Ollama | Installed `tinydolphin:latest` returned a validated proposal in 7,988.7 ms end to end; an unavailable loopback endpoint triggered native fallback |
| Stability | 10,000 ticks, seed 42, 50 initial organisms, 6.904 s, final population 0, observer capped at 600 samples |
| Security | Release candidate text scan found no matching secrets, personal paths or email addresses; local database and dependency artifacts are ignored |

The Ollama smoke script advanced an isolated world while awaiting inference. The accepted proposal was recorded and applied before the fallback check. A previous larger-model request timed out. Responses and latency depend on the installed model and hardware.

The stability run continued after extinction. Its average throughput therefore does not represent a populated world.

Cloud adapter tests use mocked HTTP responses. No real cloud account or provider was tested. Credential redaction, consent validation and origin checks are covered by backend tests. The scanner is heuristic and does not replace human review.

## Graphics benchmark

The local in-app browser rendered the same frozen seed-42 snapshot for all presets. The snapshot contained 100 organisms and 180 resources. The WebGL canvas was 880 × 440 CSS pixels at device pixel ratio 1.5. Overlays were off. Each preset had a 0.5-second warmup and approximately five seconds of measurement. The browser animation callback rate was about 60 Hz.

| Preset | Target FPS | Measured draw FPS | p95 draw interval |
| --- | ---: | ---: | ---: |
| Low | 30 | 29.9 | 33.7 ms |
| Balanced | 45 | 44.9 | 33.6 ms |
| High | 60 | 59.6 | 17.0 ms |

An earlier scheduler measured 30 FPS for Balanced. The corrected deadline-based scheduler alternates refresh intervals to achieve approximately 45 FPS on a 60 Hz display. These are renderer-only samples from one browser and machine, not sustained performance guarantees. GPU identification was unavailable.

## Reproduction

Run the backend and open `http://127.0.0.1:5173/benchmark.html` in a visible tab. Press **Run benchmark**. Pause the simulation first to make the conditions easy to reproduce.

With the local backend stopped, run `python scripts/smoke_storage.py` using the project virtual environment. Run `python scripts/stability.py --ticks 2000 --population 50` for the native stability check. Run `python scripts/smoke_ollama.py --model MODEL` with an already installed local model for real inference.

## Limitations and release gates

- Linux launcher and CI jobs have been prepared but were not executed on Linux in this verification.
- The GitHub connector reported an empty public repository with default branch `main` and no branches or commits. Local Git initially had no remote or commits.
- Historical research is available through JSON export after restart. The active world is not restored.
- Observations and small paired experiments do not establish general causation or learning.
- The owner must approve licensing before public distribution. Review the initial commit and remote state again before pushing.
