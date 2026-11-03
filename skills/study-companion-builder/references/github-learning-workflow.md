# Private GitHub learning and evidence workflow

## Purpose and scope

Use this workflow in every subject companion, Portfolio Lab and Research Studio. Keep the class portion and current exam phase intact. GitHub records the learner's own understanding, attempts, code and results. It does not replace the handout, class slides or permitted exam materials. A commit is a record of a change, not proof of understanding or novelty.

Default repository visibility is PRIVATE. Each learner owns their context and progress. Shared work can use a separate private team repository with named contributions. Do not copy Mimi's private profile, ratings or history into another learner's repository. Ask before adding collaborators or changing visibility. Typing a name does not establish access control.

## When to introduce the record

After a meaningful topic, give the existing short optional invitation to implementation, deeper debugging, industry use or research. When the learner chooses implementation or research, include a small GitHub action in that path. The choice is consent to teach and prepare the relevant files, not permission to publish arbitrary local content. Keep ordinary course implementation available without GitHub; if setup would interrupt learning, prepare local Markdown and code for later commit. Do not make every message a Git tutorial or demand a commit for every explanation.

At the first relevant use, ask only what is not known: Is there already a learning repository? Which learner or team owns this work? Prefer an existing suitable repository. Ask about Git experience and browser/GitHub Desktop/terminal preference when it affects the next action. Never request a password or token in chat. Give beginner steps and explain repository, commit, branch and pull request in plain language as they become useful. Keep private visibility explicit in setup steps.

## Repository plan: reuse before creating

1. Start one private repository named `ai-learning-journey` for each learner. The name is a suggestion; use their existing name if suitable. Keep all four subject journals and small labs here.
2. For a coherent end-to-end system, reuse that repository initially. Create a separate private `project-<use-case>` repository only when independent setup, dependencies, releases or collaboration make the split useful. Link the two repositories. Do not create seven build repositories for seven study rooms.
3. Use `dissertation-<working-topic>` when a research candidate has a real baseline or experiment that needs its own reproducible record. Before then, keep candidate notes in the learning journal. Use a working title; do not imply novelty is established.
4. Store the reusable builder skills separately in private `ai-study-companion-skills`. Do not upload the whole semester folder, personal archive or generated source bundles. Local skills are not automatically installed into ChatGPT Projects.

Suggested learning repository:

```text
ai-learning-journey/
  README.md
  learning-log.md
  source-register.csv
  progress.csv
  subjects/
    conversational-ai/
      notes/              # original explanations and small labelled diagrams
      labs/               # tiny runnable builds, not a placeholder per lecture
    nlp-applications/
      notes/
      labs/
    ml-system-optimization/
      notes/
      labs/
    llms-for-generative-ai/
      notes/
      labs/
  research/
    question-log.md
    reading-matrix.csv
  templates/
    topic-note.md
    experiment-record.md
    session-handoff.md
  .gitignore
```

Create only the paths needed for the current task. Do not ask a beginner to fill every template before writing their first function. A standalone system or dissertation repository can grow to `src/`, `tests/`, `configs/`, `notebooks/`, `docs/`, `experiments/` and a dependency file as actual work requires. Its README must explain setup, inputs, baseline, test command, run command, measured results, limitations and data access. Specify the current task's exact filenames and folder tree, not merely "document this on GitHub."

## Topic-specific next action

For a selected build or research step, provide a compact **GitHub next step**:

- Repository: exact existing name or suggested private name; reuse or create, and why.
- Files: exact relative paths for this topic and the minimum contents to add or change.
- Evidence: the prediction, tiny hand trace, code change, normal/failing test or measured result to retain.
- Check: a concrete command or manual check, with expected behaviour clearly separated from actual results.
- Commit: one descriptive suggested message. Do not state that a commit or push occurred without tool evidence or the learner's confirmation.
- Next step: one small runnable task and the evidence to bring back.

Example after a lexical retrieval lesson: use `ai-learning-journey`; add `subjects/conversational-ai/notes/lexical-retrieval.md`, `subjects/conversational-ai/labs/lexical-retrieval/search.py` and `test_search.py`. Explain the score with a tiny hand calculation, implement a baseline, test an empty query and a known match, record one ranking failure, then suggest `Add lexical retrieval baseline and edge-case tests`. Choose code paths and checks that actually match the learner's environment. For systems topics record timings, workload, warm-up, synchronisation, hardware and repetitions; never claim a speedup from an unrun example.

## Notes and reading provenance

Keep original notes, not copied textbook chapters or complete slide decks. Record content read through references: exact source title/filename, edition or version when visible, PDF page and printed page if different, section/figure, URL/DOI when available, access date and status. Use PLANNED / OPENED / READ / EXPLAINED / APPLIED separately. A reference list does not mean the material was read. Do not invent dates, page numbers or understanding.

A useful topic note contains: why this matters; the course source/page; the learner's own explanation; a small diagram; symbols and assumptions; a hand-worked example; what changed after coding; an error and its fix; an unanswered question; the next check. Prefer Mermaid or an original labelled sketch for architecture and data flow. Explain arrows, shapes, tensor dimensions or axes. Retain source citations and mark reconstructed teaching diagrams. Do not copy copyrighted figures into a repository merely because it is private.

Record useful explanations from AI as AI-assisted drafts. The learner edits, checks, explains and tests them. Distinguish learner-written, AI-assisted and copied/adapted material, with attribution. Do not present generated text, expected output or an assistant's confidence as demonstrated skill.

## Experiments and research

For each real run, retain an experiment ID, dated configuration, code commit when available, data source/version/split, environment/dependencies, seed when relevant, baseline, hypothesis, metric definition, actual output/result path, runtime/resource cost, errors, interpretation, limitations and the next controlled change. If the run did not occur, label the entry PROPOSED, not completed. Retain negative results. Use development data for iteration and hold out evaluation data. Small sample sizes and leakage risks belong in the interpretation.

For research opt-in, add a dated primary-paper matrix: verified citation/link, problem, method, data, baseline, metric, contribution, limitations, closest relation to the learner's observed failure, and a feasible replication or ablation. Separate paper claims from reproduced results and new hypotheses. Ask before an extended survey beyond the chosen path. Follow the existing January shortlist/April validation route in Research Studio; do not impose it on ordinary subject lessons or guarantee papers.

For a team, record who wrote, ran, reviewed and can independently explain each part. A shared passing test does not prove every member's mastery. A credible portfolio needs a fresh-run README, actual tests, baseline comparison, failure analysis, small demo and honest contributions. Keep public showcase preparation separate from publishing: visibility stays private unless the owner explicitly changes it.

## Closing a session and resuming

At a meaningful stopping point, provide a short copyable record: learner, subject/project/unit, source version/pages, milestones k/N and coverage percentage, skill evidence/help used, repository and branch/commit if known, files changed, actual run/test results, unresolved error, next action and estimated next-step effort. Do not infer the denominator from message count. Coverage is not mastery. Preserve separate explain/predict, solve/trace, implement/debug and transfer evidence.

Suggest where to paste it in `learning-log.md` and link to the detailed topic note or experiment. Do not duplicate a whole transcript. On resume, ask for the latest relevant files, diff or handoff if not accessible. ChatGPT does not automatically see private GitHub repositories, local files or another project. A URL alone is not proof of access. Do not claim that GitHub, local progress files and ChatGPT have synchronised unless an actual authorised integration did that work.

All companions start new chats with a short topic/route and adjustable time table. For build/research sessions, show the next implementation/evidence milestone too. Give specific encouragement after a demonstrated step. The optional extension invitation should remain short and relevant; it need not repeat options already selected.

## Safe, deliberate repository use

Keep raw course PDFs, books, question papers, secrets, tokens, personal profiles, employer/customer data and large datasets/checkpoints out of the template. Private visibility does not grant redistribution rights or permission to expose other people's data. Store authorised datasets/checkpoints outside Git when needed and record a reproducible access method and checksum. Use synthetic or approved public data for shared examples.

Before a real commit/push, inspect the selected diff and paths. Stage specific intended files, not the entire semester folder with `git add .`. Explain a command before asking a beginner to run it. Do not overwrite remote work, force-push or publish without clear task authorisation. Use the browser or GitHub Desktop if easier. Do not print credentials or assume a connected GitHub account. Documentation-only work needs no paid service or automation.

For the skills repository, include only reviewed skill entrypoints, references, scripts and UI metadata; omit caches, personal profiles, plans containing private source paths, generated upload folders and course materials. Keep a version/change record. Do not choose an open-source licence for the owner. Package first; publish to the confirmed account and private destination only when access is available.

Official repository creation steps: https://docs.github.com/en/repositories/creating-and-managing-repositories/creating-a-new-repository
