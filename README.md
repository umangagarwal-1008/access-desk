# Access desk

A small multi-agent desk for Orrinthal Software that answers employee access requests with one of four labels:
`grant`, `deny`, `escalate` or `need_info`. Code first computes the facts (role limit, ticket status, contractor, team change). A router decides once, before any specialist runs, which specialists to call (policy search, or the risk
and context lookups), in what order, or whether to return the request; a decision step proposes the label, and rules in code make the final call. Every result carries a
run stamp: the app version, each prompt's version and hash, the policy version, the model and the config hash.

## What is in the folder
```
app.py                      the Streamlit page (one file)
Dockerfile  .dockerignore   the container
requirements.txt            the desk and the page
requirements-eval.txt       adds DeepEval, for scoring
.env.example  .gitignore    names of the two variables; what stays out of Git
.streamlit/config.toml      headless, no usage stats, no error details on the page
config/settings.yaml        model, limits, thresholds and the prompt versions this release expects
prompts/                    four YAML prompt files, each with an id and a version
data/                       the dataset (employees, matrix, tickets, access history, policy)
desk/                       settings, prompts, one model factory, router, graph, specialists, tools, stamp, run_case
evals/                      the sample case, the scoring code, the four business measures, `run_one_case`
runs/<run_id>/              written per run: input, output, trace and, when scored, scores (ignored by Git, except `runs/examples/`)
```
A later session adds `tests/` and `.github/workflows/`; neither exists yet.

## The two environment variables
`OPENAI_API_KEY` and `OPENAI_BASE_URL`. Nothing else is secret. If one is missing, the desk stops with a one-line
message that names it. `APP_VERSION` and `APP_ENV` are labels for the run stamp and default to `dev`.

## Run it
**Colab.** The notebook writes these files, installs the same pinned packages without Streamlit, and sets the two variables from Colab
Secrets or the course `config.json`. Colab does not serve the page, so there you run the desk from cells and with
`python -m evals.run_one_case`.

**Codespace.** Add the two names as Codespaces secrets before creating the Codespace, then:
```
pip install -r requirements-eval.txt
streamlit run app.py
```
Keep the forwarded port private.

**Docker.**
```
docker build --build-arg APP_VERSION=$(git describe --tags --always) -t access-desk .
docker run --rm -p 8501:8501 -e OPENAI_API_KEY -e OPENAI_BASE_URL access-desk
```
`-e NAME` with no value passes the variable from your shell, so the value is never typed or written to a file.
Open http://localhost:8501. The image holds no key, no `.env` and no `config.json`.

## Score the sample case from the terminal
With the container running (`docker run --name desk -d ...`):
```
docker exec desk python -m evals.run_one_case
```
It prints each step, the decision and the score row, including the run stamp; outside a container the stamp's app
version reads `dev`. Add `--no-judge` to skip the two judged scores and run only the code checks.
