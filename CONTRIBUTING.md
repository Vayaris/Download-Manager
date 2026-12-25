# Contributing

Start from an up-to-date main branch and create a topic branch. Describe the user-visible problem and the expected outcome. Keep unrelated refactoring separate.

## Local checks

Use a disposable Linux environment with Python 3.12 and Node 22. Never point tests at a running installation.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
state=$(mktemp -d)
export DM_CONFIG="$state/config.yml" DM_DB="$state/downloads.db"
python -m unittest discover -s tests -v
npm ci
node --test tests/frontend*.test.js
npx playwright install --with-deps chromium
npx playwright test
```

For documentation, install `docs-requirements.txt` in a separate virtual environment and run `python -m mkdocs build --strict`. Keep the architecture and contributing guides in sync with their copies in docs.

## Review checklist

- Include a focused regression test. Describe any manual checks and limitations.
- Keep English and French UI strings aligned. Check mobile layout, keyboard focus and both color modes.
- Use artificial data for screenshots. Exclude credentials, databases, signed URLs and browser profiles.
- Describe changes to persistence, service permissions or installation and how to roll them back.

Submit a pull request in English and follow the code of conduct. Use private reporting for security concerns.
