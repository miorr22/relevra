# V2 80:20 evaluation

These figures come from the aggregate evaluation files shipped with the deployment build. Each row reports the F1 score for the positive match class. The baseline used a 0.15 threshold and the hybrid classifiers used 0.50.

| Method | Test accuracy (2,199 pairs) | Test F1 (2,199 pairs) | Reviewed subset F1 (334 pairs) |
| --- | ---: | ---: | ---: |
| Keyword skill-overlap | 63.89% | 43.61% | 47.72% |
| Hybrid SVM | 85.95% | 62.55% | 66.18% |
| Hybrid Random Forest | 84.04% | 57.76% | 53.45% |
| Hybrid Decision Tree | 79.85% | 53.42% | 55.71% |

For the 2,199-pair test set, the Hybrid SVM identified 258 true matches and 1,632 true non-matches. It produced 101 false positives and missed 208 matches. Its precision was 71.87% and recall was 55.36%, so users should expect some suitable résumés to receive low scores.

The results describe the labelled evaluation data included with this build. A further study using independently reviewed examples from different roles would help establish how the system performs in practical recruitment.

[Full test results](../Relevra_V2_80_20_App/evaluation/test_comparison.csv) · [Reviewed subset results](../Relevra_V2_80_20_App/evaluation/reviewed_comparison.csv)
