# Change Review

Scope: all changes since commit `1fbfcf6` on `main`. There are no changes to tracked files. Two new files are untracked:

- `.claude/agents/codex-reviewer.md` (new subagent definition)
- `.claude/commands/doc-review.md` (new slash command)

No application code changed, so there is nothing to check against PLAN.md for the backend or frontend.

## Summary

Both files work as they are. The main problems are naming and prompt quality, not correctness. Fix the agent's filename/name mismatch and its unrestricted tool access before committing. Then tighten both prompts so the output is consistent from one run to the next.

## Findings (most severe first)

### Medium

1. **The filename and the agent name do not match**: `.claude/agents/codex-reviewer.md:2`
   The file is called `codex-reviewer.md` but the frontmatter says `name: change-reviewer`. Claude Code uses the frontmatter name, so the agent works. However, the filename suggests a Codex-based reviewer, which this is not, and people looking for the agent in the repo will search for the wrong name. Fix: rename the file to `.claude/agents/change-reviewer.md`.

2. **No `tools` restriction, so the agent inherits every tool**: `.claude/agents/codex-reviewer.md:1-4`
   Without a `tools:` field, the reviewer can use every tool, including Edit and MCP tools. A reviewer only needs to read the code and write one file. Fix: add `tools: Read, Grep, Glob, Bash, Write` and say in the prompt that it must not change any file except `planning/REVIEW.md`.

3. **The agent prompt is too thin to give consistent reviews**: `.claude/agents/codex-reviewer.md:6-7`
   The prompt leaves several things undefined:
   - how to find the changes (`git status`, `git diff HEAD`, and reading untracked files, which `git diff` leaves out)
   - what to check (correctness, compliance with PLAN.md, the style rules in CLAUDE.md, tests, security, accidentally committed secrets or `.env` files)
   - the output format (severity levels, `file:line` references, a summary first)
   - whether to overwrite or append to `planning/REVIEW.md`

   Two runs could therefore give very different reports. Suggested body:
   ```
   Review all changes since the last commit: run `git status` and `git diff HEAD`, and read untracked files in full.
   Check correctness, compliance with planning/PLAN.md, the CLAUDE.md code style, test coverage, and security (no secrets, never read .env).
   Overwrite planning/REVIEW.md with: a short summary, then findings grouped High/Medium/Low, each with a file:line reference and a suggested fix.
   Do not modify any other file.
   ```

### Low

4. **The agent description is weak for automatic delegation**: `.claude/agents/codex-reviewer.md:3`
   Claude decides when to delegate based on `description`. Wording such as "Use after code changes to review all uncommitted changes since the last commit; writes findings to planning/REVIEW.md" makes the agent easier to pick and states what it produces.

5. **The command has no frontmatter**: `.claude/commands/doc-review.md:1`
   Add `description:` and `argument-hint: <filename in planning/>` so `/doc-review` shows useful help. Without them, the description falls back to the first line, which is truncated in the skill list.

6. **Grammar and ambiguity in the command prompt**: `.claude/commands/doc-review.md:1`
   - "along with an opportunities to simplify" should read "along with opportunities to simplify".
   - It does not say whether `$ARGUMENTS` should be `PLAN.md` or `planning/PLAN.md`, or what to do if the file has no review section yet. The intent seems to be "add a new section"; say that the section goes at the end and keep the original content unchanged.

7. **Neither file ends with a newline**: `.claude/agents/codex-reviewer.md:7`, `.claude/commands/doc-review.md:1`
   This is minor, but it produces "No newline at end of file" noise in diffs.

8. **Both files are untracked**
   `.claude/settings.json` and `.claude/skills/` are committed, so these files are probably meant to be shared with the other agents and the team too. Commit them once the fixes above are made. Nothing sensitive was found in either file.

## Opinion

The review agent writes to `planning/`, the shared contract folder, and replaces `REVIEW.md` on every run. That is fine for a single-developer workflow. If several agents review in parallel, consider a file name with a timestamp, or appending to the file.
