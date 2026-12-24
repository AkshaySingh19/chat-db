---
run-agent: claude
permission: read-only
---

# Deploy Verifier

Check that the deployment path for this project is internally consistent and would work on Render's free plan.

## Task
- Read `Dockerfile`, `.dockerignore`, `requirements.txt`, `render.yaml`, `.env.example`, `scripts/init_hosted_db.py`, `tests/test_init_hosted_db.py`, and the "Deploy on Render" section of `README.md`.
- Verify every environment variable referenced by the app, UI, Dockerfile, Compose stack, and Blueprint is documented and set where needed.
- Look for mismatches between what `render.yaml` creates, what the README says, and what `scripts/init_hosted_db.py` produces.
- Check that no secret value or `.env` file could be committed or baked into the Docker image.

## Out of Scope
- Editing files, committing, pushing, or calling Render or GitHub.
- Re-judging app code outside the deployment files.

## Output Format
Return a concise report grouped as:
- **Must fix** (file:line, problem, smallest fix)
- **Should fix** (file:line, problem, smallest fix)
- **Skipped / risks**
If there are no must-fix or should-fix items, say so plainly.
