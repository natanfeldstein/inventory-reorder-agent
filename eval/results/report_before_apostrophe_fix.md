# Evaluation report

## Comparison (c/R, Wilson 95%, z* = 1.96)

| Model | c/R | Wilson 95% | complete |
|---|---|---|---|
| gemini-flash-lite | 29/32 | [0.76, 0.97] | yes |
| groq-gpt-oss-120b | 25/32 | [0.61, 0.89] | yes |

## By question type

| Model | Type | c/R | Wilson 95% |
|---|---|---|---|
| gemini-flash-lite | regular | 13/14 | [0.69, 0.99] |
| gemini-flash-lite | edge | 9/10 | [0.60, 0.98] |
| gemini-flash-lite | no_answer | 7/8 | [0.53, 0.98] |
| groq-gpt-oss-120b | regular | 11/14 | [0.52, 0.92] |
| groq-gpt-oss-120b | edge | 8/10 | [0.49, 0.94] |
| groq-gpt-oss-120b | no_answer | 6/8 | [0.41, 0.93] |

## Reading

The Wilson intervals overlap (gemini-flash-lite [0.76, 0.97], groq-gpt-oss-120b [0.61, 0.89]): with R = 32 questions this set cannot show that one model is better. The choice is made by the other criteria in the selection table.

## Failure analysis

### gemini-flash-lite (chosen model)

Counts: run_error: 2, wrong_tool: 1

| Question | Failure | Reason |
|---|---|---|
| R07 | wrong_tool | numbers not found: 0 |
| E09 | run_error | run error: provider_error |
| N06 | run_error | run error: provider_error |

### groq-gpt-oss-120b

Counts: fabricated_answer: 4, run_error: 2, wrong_tool: 1

| Question | Failure | Reason |
|---|---|---|
| R02 | run_error | run error: step_limit |
| R04 | run_error | run error: provider_error |
| R07 | wrong_tool | numbers not found: 0 |
| E01 | fabricated_answer | does not say the information is missing |
| E03 | fabricated_answer | wrong decision (expected needs_reorder=False) |
| N01 | fabricated_answer | does not say the information is missing |
| N07 | fabricated_answer | does not say the information is missing |
