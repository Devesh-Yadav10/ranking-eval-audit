# Audit saved Vespa query results

Two rank profiles can return the same documents while changing their order at
an exact relevance-score tie. This example converts saved [default Vespa JSON
results](https://docs.vespa.ai/en/reference/querying/default-result-format.html)
into the audit's existing CSV format. The bundled files are synthetic Vespa-shaped
responses, not results from a running Vespa cluster. No packages, account, search
cluster, real queries or documents are needed.

Use the same fixed cohort (`queries.csv`) and independent binary judgments
(`judgments.csv`) for both profiles. The example represents requests at offset 0
with the same requested retrieval depth of three hits. Both profiles return
three hits for q1 and no hits for q2. q2 has only an explicit negative judgment;
it remains in the input cohort, but cannot contribute a positive-relevance metric.

## Convert and compare

From the repository root, create a fresh output directory and run:

```sh
mkdir vespa-audit-output
python3 examples/vespa-export/export.py examples/vespa-export/queries.csv \
  examples/vespa-export/baseline vespa-audit-output/baseline.csv
python3 examples/vespa-export/export.py examples/vespa-export/queries.csv \
  examples/vespa-export/challenger vespa-audit-output/challenger.csv
python3 ranking_eval_audit.py examples/vespa-export/queries.csv \
  vespa-audit-output/challenger.csv --judgments examples/vespa-export/judgments.csv \
  --baseline vespa-audit-output/baseline.csv --k 2 3 \
  --per-query-csv vespa-audit-output/pairs.csv
```

The converter uses `root.children[*].id` and numeric `relevance`, recording the
one-based returned position as `serving_rank`. All three q1 scores are 1.0, so
serving position resolves the tie. The known positive (`id:demo:product::z`)
moves from rank 3 to rank 2. q2's successful empty responses produce no rows;
the cohort remains unmodified. Expected JSON/CSV values (rounded):

| Metric | Baseline | Challenger |
| --- | ---: | ---: |
| Input queries / metric queries | 2 / 1 | 2 / 1 |
| Mean candidate recall | 1.000000 | 1.000000 |
| Recall@2 | 0.000000 | 1.000000 |
| nDCG@2 | 0.000000 | 0.630930 |
| nDCG@3 | 0.500000 | 0.630930 |
| Judged fraction@2 | 1.000000 | 1.000000 |
| Judged fraction@3 | 1.000000 | 1.000000 |

`pairs.csv` shows q1's two cutoffs and nDCG@2 delta +0.630930. With a single
positive-relevance metric query, these values illustrate the mechanism—not a
model-quality inference. The paired confidence interval is null. Without
`serving_rank` the audit would break the tie by item ID and hide the change.

If independent labels instead established q2's missing item as relevant before
evaluation, it would participate in both metric means as zero: mean candidate
recall would be 0.5 in both runs, and aggregate Recall@2 would change from 0 to
0.5. No query needs to be removed or recollected merely because it returned zero
hits; the difference is whether the query has a known positive judgment.

## Refuse incomplete results

A saved response from an HTTP 200 can still contain `root.errors` or incomplete
coverage. The example includes a synthetic timeout for q2. Run this command
against the same cohort after the successful comparison:

```sh
python3 examples/vespa-export/export.py examples/vespa-export/queries.csv \
  examples/vespa-export/incomplete vespa-audit-output/rejected.csv
```

Expected: nonzero exit, a message identifying `q2.json` as incomplete, and no
`rejected.csv`. Validation runs for every query before writing a fresh output;
existing files are not overwritten. Recollect incomplete requests with the same
rank profile and query parameters before comparing either run. Do not turn
missing or degraded responses into zero-hit successes.

## Use your own saved exports

This is intentionally a small example for flat, score-descending document hits,
not a general Vespa JSON parser. Save one successful response body per query
and rank profile, named `<query_id>.json`, with filename-safe query IDs. Verify
HTTP status when saving; it is not present in the bare body. This converter
requires explicit full coverage (`coverage=100`, `full=true`, equal positive
`results` and `resultsFull`), no error or degradation flags, and finite numeric
nonincreasing relevance. If coverage is absent or ambiguous, recollect a result
whose completeness can be established; the example refuses to guess. It accepts
an empty/missing `children` list only with explicit `fields.totalCount=0` in a
complete response. `totalCount` can be approximate for some query operators,
so it is not used to infer the number of expected nonempty hits (a contradictory zero
with nonempty children is refused), retrieval depth,
or the quality of recall. Use matching requested hits and offset in both profiles;
these cannot be verified from the response body alone.

Keep hit IDs in the same stable document namespace as the judgments. Vespa may
return internal `index:` IDs instead of full document IDs depending on the
summary configuration. For real exports, request a summary that includes the
stable document ID or explicitly map it to the judgment namespace before
conversion. The converter never guesses that mapping, drops nested/grouped hits,
or invents scores. Recollect or deliberately adapt field-sorted, grouped,
missing-score, nonfinite, duplicate-ID, or otherwise unsupported responses before
comparison. Keep real saved queries, labels and report IDs private.
