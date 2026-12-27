# AI log

An AI coding assistant wrote most of the code, tests and first drafts of the documents.

| What AI was used for | What it got wrong | What we changed or rejected |
|---|---|---|
| First set of rules | The stop was too tight, so 71 of 83 trades were stopped out and the account hit its loss limit | Tested wider stops and smaller size in drawdown |
| Choosing five factors | Trend and momentum were nearly the same idea | Rejected momentum and added pullback |
| Test for the account loss limit | The example could never reach the limit, because the stop sold first | Rewrote the example |
