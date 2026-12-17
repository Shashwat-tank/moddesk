# ModDesk

A content moderation platform for online communities. A machine learning model screens every new post; confident cases are published or removed automatically, and uncertain ones go to a review queue where human moderators make the call. Their decisions become training data, and new models only go live if they beat the current one on a fixed test set.

![Review queue](docs/screenshots/queue.png)

**Live demo:** https://moddesk.onrender.com. Click "Use admin login" on the sign-in page. It runs on a free server, so the first visit after a quiet spell takes about a minute to wake up.

**Stack:** Python, FastAPI, SQLAlchemy, PostgreSQL / SQLite, scikit-learn, React, TypeScript, Vite, Recharts, Docker, GitHub Actions

## What it does

- **Automatic screening.** Each post gets a harm score from a text classifier. Two thresholds split traffic into *publish*, *send to review* and *auto-remove*.
- **Review queue for moderators.** The riskiest posts come first. Several moderators can work at once without ever getting the same post. Keyboard shortcuts (A, O, R, H, S) keep reviews fast.
- **Explanations.** Every post shows which words pushed its score up, underlined in the text, so moderators can see why it was flagged.
- **Appeals.** Any decision, including an automatic removal, can be reversed from the post's page. Every action is written to an append-only audit log.
- **Retraining with a safety gate.** Admins can retrain on moderator decisions in one click. The new model is evaluated on the same held-out test set and is only promoted if macro-F1 and harmful-content recall don't get worse. Older versions can be rolled back instantly.
- **Dashboard.** Volume by outcome over time, queue backlog and wait times, how often moderators agree with the model, and a model-versus-moderator confusion matrix.
- **Playground.** Type any text and watch the live model score it.

| Dashboard | Models |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Models](docs/screenshots/models.png) |

## The model

**Data:** the public dataset from Davidson et al. (2017), *Automated Hate Speech Detection and the Problem of Offensive Language*: 24,783 tweets labelled *hate speech*, *offensive* or *neither* by crowd workers (MIT licence). It is split by class into train (60%), validation (15%), test (15%) and a 10% "traffic" set that the demo posts as live content and that is never used for training or evaluation.

**Features and classifier:** TF-IDF on word 1 to 2-grams plus character 2 to 5-grams (which catch obfuscated spellings such as "idiooot"), then multinomial logistic regression with balanced class weights. The regularisation strength C is picked from {1, 4, 10} by validation macro-F1. Training takes under a minute, and scoring one post takes about 1.5 ms on a single CPU core.

**Why a linear model:** it is fast, cheap to retrain often, and explainable. A word's contribution to a decision is its TF-IDF value times its learned weight, which is what the "why it was flagged" panel shows.

**Results on the held-out test set (3,716 posts):**

| Metric | Value |
|---|---|
| Accuracy | 88.6% |
| Macro-F1 (3 classes) | 0.736 |
| ROC AUC, harmful vs clean | 0.981 |
| Auto-removals that are correct | 98.2% |
| Harmful posts caught (auto-removed or sent to review) | 94.2% |
| Traffic needing a human | 10.9% |

The hate-speech class is the weak spot (F1 about 0.43). It is rare (6% of the data) and often confused with general offensive language, which matches what the dataset's authors reported. The policy is built around this: the model only auto-removes when it is very confident, and uncertain posts go to people.

**Thresholds tuned for real traffic.** The dataset is about 83% harmful, while real platforms see mostly clean posts. Precision depends on that base rate, so thresholds are chosen on validation data re-weighted to an assumed 20% harmful rate:

- *auto-remove* is the lowest score where precision is at least 98%
- *review* is the highest score that still keeps recall at or above 95%

## Engineering notes

- **Concurrent queue claiming without locks.** `POST /api/queue/next` picks the top candidate, then claims it with a conditional `UPDATE ... WHERE id = ? AND (state = 'pending' OR claim expired)`. If another moderator got there first, the update changes 0 rows and the next candidate is tried. Claims expire after 5 minutes, so abandoned items return to the queue. The same code works on SQLite and PostgreSQL.
- **No training/test leakage.** Moderator labels are added to training data only if their text doesn't appear in the validation or test sets, and the demo traffic comes from a split that is never evaluated on.
- **Promotion gate.** A retrained model must keep macro-F1 within 0.005 and harmful recall within 0.01 of the active model. Every outcome is recorded in the model registry and the audit log.
- **Hot model swap.** Retraining runs in a background thread; promotion swaps the in-memory model behind a lock, so the API keeps serving during training.
- **Tests:** 19 pytest tests cover data splitting, threshold selection, the promotion gate, auth and roles, the ingestion policy, two moderators claiming at once, expired claims, the decision and audit flow, appeals, metrics and retraining with rollback. CI runs them on Ubuntu 22.04 and 24.04 with Python 3.10 to 3.13, and against PostgreSQL 14 and 16 (the versions each Ubuntu LTS ships), and type-checks and builds the frontend.

## Architecture

```
React + TypeScript (Vite)                FastAPI
  queue, posts, dashboard,   ── /api ──►   auth (PBKDF2 passwords, bearer tokens)
  models, playground, audit                posts      ingest → model → policy → status
                                           queue      claim / decide / skip
                                           metrics    dashboard aggregates
                                           models     registry, retrain, rollback
                                           audit      append-only log
                                                │
                              SQLAlchemy ───────┼─────── scikit-learn model (joblib)
                                                │         loaded from models/<version>
                                     PostgreSQL / SQLite
        users · posts · review_items · decisions · model_versions · audit_log
```

## Running it

**Requirements:** Python 3.11+, Node 20+

```bash
# 1. Backend
python -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements-dev.txt
./backend/scripts/download_data.sh          # dataset to data/
cd backend
python -m scripts.train_initial             # trains models/v1 and prints the evaluation
python -m scripts.seed_demo                 # optional: a week of demo activity
uvicorn app.main:app --reload               # http://localhost:8000/docs

# 2. Frontend (new terminal)
cd frontend && npm install && npm run dev   # http://localhost:5173
```

Demo accounts: `admin` / `admin-demo-pass` (can retrain and roll back models), `maya` and `leo` / `moderator-demo-pass`. Set `MODDESK_ADMIN_PASSWORD` and `MODDESK_MOD_PASSWORD` to change them.

To send live traffic or act as moderators while the app is running:

```bash
python -m scripts.simulate_traffic --n 200 --rate 2
python -m scripts.simulate_moderators --n 20
```

**With Docker** (PostgreSQL, API and frontend): run `./backend/scripts/download_data.sh`, then `docker compose up --build` and open http://localhost:8080.

**Public demo deployment:** the root `Dockerfile` builds one container that trains the model, serves the React app from FastAPI, and runs in demo mode (`MODDESK_DEMO=1`): it seeds sample data on an empty database, posts a simulated item every 45 seconds, and shows the demo logins on the sign-in page. It uses about 175 MB of memory, peaking near 330 MB while retraining, so it fits a free 512 MB instance. On Render, choose New > Blueprint and select this repository; `render.yaml` does the rest.

**Tests:** `cd backend && python -m pytest`. Set `MODDESK_TEST_DATABASE_URL` to run them against PostgreSQL.

## Project layout

```
backend/
  app/
    ml/          dataset loading and splits, model, training and threshold selection
    routers/     auth, posts, queue, metrics, models, audit
    registry.py  active model, moderation policy, retraining and promotion
    models.py    database schema
  scripts/       train, seed demo data, simulate traffic and moderators
  tests/
frontend/src/
  pages/         Queue, Posts, PostView, Dashboard, Models, Playground, Audit, Login
  components/    severity meter, highlighted text, confusion matrix
```

## Limitations and next steps

- The training data is tweets from 2017; slang and targets change, so a production system would need fresh labelled data and drift monitoring.
- Hate-speech recall is limited by the model and data. A fine-tuned transformer would likely do better, at a higher cost to serve and explain.
- Dashboard aggregates are computed in Python over the selected window, which is fine at demo scale but would move to SQL or a warehouse at higher volume.
- The ingestion endpoint has no service-to-service authentication yet.

## Credits

Dataset: Davidson, Warmsley, Macy and Weber (2017), [hate-speech-and-offensive-language](https://github.com/t-davidson/hate-speech-and-offensive-language), MIT licence. The dataset contains offensive language and slurs, which appear in the app because detecting them is the point.
