# Example: how PyCon Taiwan runs postloop

PyCon Taiwan's PR team runs postloop every morning with GitHub Actions. The live
setup is kept in [PyCon Taiwan's GitHub organization](https://github.com/pycontw);
these two files are copies to learn from.

- **`postloop.toml`**: a calendar in Chinese, the columns postloop should fill
  in, and `[synonyms]` that teach postloop the team's own words ("shorts" in the
  calendar, "專訪" in the post).
- **`daily-check.yml`**: a workflow that runs every morning, fills in the live
  Google Sheet and sends the summary to Discord.

## Using your own data source

Platform exports have to be downloaded by hand, so they don't suit a daily run.
PyCon Taiwan's data team already collects every post into a database, so the
workflow's first step is a small script that reads the posts from there and
saves them as postloop's generic CSV:

```
platform,post_id,created_at,message,reactions,comments,shares,url
facebook,123,2026-08-10T08:17:47+00:00,Keynote #2 …,184,0,8,https://…
```

If your community keeps its posts somewhere (a database, a spreadsheet, an
API), write the same kind of script: anything that outputs these columns can be
passed to postloop with `--posts`.
