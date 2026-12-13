# Relevra

Relevra is a final-year project that compares résumés with job descriptions. Candidates can check a résumé for a specific role and see what they could improve. Recruiters can compare several résumés for one role and review the evidence behind each result.

**Live demo:** The Render link will be added after the deployment is verified.

[How matching works](docs/methodology.md) · [Evaluation results](docs/evaluation.md) · [Project updates](updates-log/UPDATES.md) · [Deploy on Render](Relevra_V2_80_20_App/README_RENDER.md)

## Problem and objectives

Applying with the same résumé for different roles can leave relevant experience hard to find. A screening tool should recognise similar wording, identify evidence of skill use, and give feedback that someone can act on.

1. Identify résumé and job-description features relevant to candidate–job matching.
2. Develop a machine learning model that uses those features to predict matches.
3. Build an application that presents job-specific screening results and résumé improvement suggestions.

## What you can do

| View | What to provide | What you get |
| --- | --- | --- |
| Candidate screening | One résumé and one job description | A model-estimated match score, skill evidence, and job-specific suggestions |
| Recruiter ranking | Multiple résumés and one job description | A ranking by estimated match score and evidence to review for each candidate |

The hybrid model combines TF-IDF for shared wording, SBERT for similarity in meaning, and skill-context features for how a skill appears in the résumé. The model's match score estimates the probability of a match under the training labels. Use the evidence alongside the score when reviewing an application.

## Evaluation at a glance

The deployment build includes the V2 80:20 evaluation. On its 2,199-pair test set, the Hybrid SVM achieved **85.95% accuracy** and **62.55% F1**, compared with **43.61% F1** for the keyword skill-overlap baseline. The [evaluation page](docs/evaluation.md) lists the other models, the separately reported reviewed subset, and the limits of the results.

## Repository guide

| Path | Contents |
| --- | --- |
| [updates-log/UPDATES.md](updates-log/UPDATES.md) | Dated changes and verification status |
| [docs/](docs/) | Methodology and evaluation notes |
| [Relevra_V2_80_20_App/](Relevra_V2_80_20_App/) | FastAPI backend, compiled React interface, fitted model and aggregate evaluation results |
| [render.yaml](render.yaml) | Free Render Blueprint for the Docker web service and an external PostgreSQL database |

## Run locally

With Docker running, open a terminal in the repository root and run:

```sh
docker build -t relevra ./Relevra_V2_80_20_App
docker run --rm -p 10000:10000 -v relevra-data:/var/data relevra
```

Open [http://localhost:10000](http://localhost:10000). The named Docker volume keeps local accounts between container runs. The first image build downloads the model dependencies and encoder weights.
