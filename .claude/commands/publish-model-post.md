# /publish-model-post

Turn a model we've been running into a draft post on `carteakey.dev`. It leads with the story or the technical finding, whichever mattered more to the author. It's a how-to only when asked.

## Usage

```
/publish-model-post <model-key> [--how-to] [--date <YYYY-MM-DD>]
```

- `<model-key>`: slug used in file names (e.g. `qwen3-6-35b-a3b`)
- `--how-to`: write a setup guide instead, from `docs/model-post-template.md`
- `--date`: publication date (defaults to today)

**First read `~/repos/carteakey.dev/.agents/skills/human-writer/SKILL.md`.** It owns how posts are written, and it wins if this file disagrees.

If a post for this model already exists, update that one. New results replace the old ones in the text; don't add another section on top.

## Step 1: Ask before opening the logs

Ask the author these together, and use what they've already said in this conversation:

- Why did you bother with this model?
- What was annoying, and what was the best moment?
- What surprised you?
- Do you use it now, and for what?
- What would you tell a friend with the same card?

Keep their wording. If they aren't around, write the brief, mark the gaps, and stop there. Don't draft without their input. Never make up a reaction or an opinion.

## Step 2: Write a one-page brief

Now read `docs/<model-key>-local-post.md` if it exists, the model's `llama-swap.yaml` entry, and its results under `logs/results/`. The brief has:

- the point of the post in one sentence
- what happened, in plain words
- the author's answers
- only the few numbers that carry the story, each with where it came from
- any caveat that changes the conclusion
- links for everything left out

Show the author the brief before drafting. It's much easier to fix than a post.

## Step 3: Draft from the brief

Use a fresh session, or a subagent if the author agrees, that sees the brief, `human-writer` and a post or two the author wrote. It shouldn't see the logs or configs.

Create `~/repos/carteakey.dev/src/posts/local-inference/<YYYY-MM-DD>-<slug>.md` with `authored_by: ai-assisted` and `hidden: true` (`draft: true` is publicly visible). See `docs/POST_FRONTMATTER.md` there for the other fields.

There's no fixed outline for a story post. Leave out build steps, commit hashes, flag names and test methods unless the reader would understand or do something differently because of them. If people will want to run the model, end with one block of settings that work and a link to [l3ms](https://github.com/carteakey/l3ms).

**With `--how-to`:** follow `docs/model-post-template.md`. Setup detail belongs here, but still open with why you'd want this model, and drop any section that has nothing to say.

## Step 4: Cold read and fact check

1. Have someone, or a fresh session, that hasn't seen the work say what the post is about and where they got lost. If they can't retell it, fix the brief first.
2. Check every number, setting and hardware mention against the logs, `llama-swap.yaml` and `src/devices/yeti.md`.
3. In `carteakey.dev`, run `npm run check:content && npm run check:design`.

## Step 5: Hand it over

Give the author the draft, the lines you had to word for them, and what you left out. The opening, the ending and the jokes are theirs to change. Publish only when they say so, using the `publish-post` skill.

Leave `docs/*-post.md` alone. Those drafts are gitignored, so a deleted one can't be recovered.
