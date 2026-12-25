# Working in this fork

Read [AGENTS.md](AGENTS.md) for the code. Its delivery workflow describes upstream (`beamivalice/sushi`); in `dryob/sushi`
these branches apply instead:

| Branch | What it is |
|---|---|
| `main` | The version our server runs. It moves when a tested version is chosen for deployment. Documentation commits may sit on top. |
| `next` | Reviewed changes waiting for a deployment. Branch from it and open PRs against it. |
| `mistral5-weight-variants` | The two-variant feature rewritten for an upstream PR (`<id>-overlay`). It is not deployed and is not a newer `main`, which serves `<id>-base`. Only PRs about that work go here. |

- Deployed engine commit: `git log -1 --format=%h main -- src build.zig lib`. On the server, `<running binary> --version`
  prints the same commit on its `git` line.
- Check a finding against `main` before calling it a bug in the running server, and say which branch it is about.
- `w357-dual-112-a6` is the deployed commit and `w357-dual-111` the one to roll back to. Keep both.
