# Contributing

Thanks for helping improve NEURAL GENESIS. Contributions are subject to the [MIT License](LICENSE).

## Development

Install Python 3.11+ and Node.js 20.19+ or 22.12+ with npm. Start the local app using the scripts in the README. Native mode requires no credentials.

Install test dependencies with `python -m pip install -e ".[test]"` inside the virtual environment. Run `python -m pytest -q` from the root, then `npm ci`, `npm test` and `npm run build` from `frontend`.

## Changes

- Keep the simulation deterministic for a fixed seed and numerical environment.
- Preserve bounded resources, populations, worker execution and research retention.
- Keep observations tied to actual measurements and label mock data.
- Add regression tests for behavior changes and describe verification in the pull request.
- Never commit credentials, databases, personal environment files or generated dependency directories.

Use the issue templates for reproducible bugs and focused proposals. Report security issues privately as described in SECURITY.md.
