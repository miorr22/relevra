# How Relevra matches résumés to jobs

A candidate provides one résumé and a job description. A recruiter provides several résumés and a shared job description. Each résumé–job pair goes through the same matching pipeline.

```mermaid
flowchart TD
    A["Résumé and job description"] --> B["Prepare text"]
    B --> C["TF-IDF wording similarity"]
    B --> D["SBERT meaning similarity"]
    B --> E["Skill-context features"]
    C --> F["Hybrid SVM"]
    D --> F
    E --> F
    F --> G["Match score and prediction"]
    E --> H["Skill evidence and suggestions"]
```

| Feature | Contribution |
| --- | --- |
| TF-IDF | Measures overlap in important terms used in the résumé and job description. |
| SBERT | Measures similarity in meaning, including phrases that use different words. |
| Skill context | Examines statements around a skill, including examples of use, mentions, learning goals, limited experience and conflicting statements. |

The app displays the model-estimated match probability and contextual skill evidence. A high score can help prioritise a résumé for review. Reviewers can use the evidence to decide which experience to check or ask about.
