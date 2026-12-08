# ARK task space

This repository is one ARK project's **task space**: one folder per ARK task, on every device that works on the project. Each device clones this repo at the task-space path registered for it in ARK (Settings › Setup). Git keeps what people and agents write; everything rebuildable stays out.

## Layout

```text
<task space>/
  20261208_T-0464-short-name/   one ARK task (YYYYMMDD_<task ID>-<name>)
    README.md                   goal, protocol, state, results (copy _template/README.md)
    scripts/ notes/ results/    tracked
    artifacts/                  rebuildable outputs: ignored (artifacts/keep/ is tracked)
    downloads/ renders/ logs/   ignored
  archived/                     finished tasks, moved here when closed
  LARGE_FILES.tsv               manifest of large files that git does not hold
  tools/                        hooks and helper
```

Folder names are unique across devices, because the task ID is unique in the project, so two devices never write the same folder. Never rename a task folder; ARK links point at it.

## What git keeps

| Kept | Left out (`.gitignore`) |
| --- | --- |
| scripts, configs, prompts, notes, reports, chosen figures, small results | `downloads/`, `artifacts/`, `renders/`, `logs/`; test runtimes, agent homes, browser profiles, builds, databases |
| `LARGE_FILES.tsv` | environments and caches (`.venv`, `node_modules`, `__pycache__`, ...) |
| | weights (`*.safetensors`, `*.ckpt`, `*.pt`, ...), data arrays (`*.npy`, `*.zarr`, ...) |
| | video/audio, archives, binaries, logs, secrets |

Under `artifacts/`, hand-written text and code is still kept: `.md`, `.py`, `.sh`, `.ps1`, `.ipynb`, `.tex` and `.bib` files are tracked, while environments, vendored checkouts, caches and test homes under `artifacts/` stay ignored (decision D-0260). Generated outputs stay out.

The pre-commit hook refuses any staged file over **5 MB** (`max_mb` in `.taskspace`, or `ARK_TS_MAX_MB`; adjustable, not a hard rule) and anything that looks like a token or private key.

## What belongs in the repo: the agent check

The ignore rules are the default, not the decision. Before committing a task folder, answer these for each file or group:

1. **Reproducible?** Can the task or result be rebuilt from this repo plus the code-base repo (and the data named in `LARGE_FILES.tsv`)? If yes, leave the generated output out.
2. **Delivery saved?** Is the final delivery — report, figure, video, talk deck or checkpoint — in git or in `LARGE_FILES.tsv`? If neither, put it there first.
3. **Unique?** Is this hand-written knowledge (protocol, note, decision record, analysis) that exists nowhere else? Keep it in git.
4. **Referenced?** Does a task `README.md`, an ARK task body or a report link to it? Keep the file or its manifest row.
5. **Secret?** Does it hold a token, key or personal data? Never commit it.
6. **Large?** Over `max_mb`? Make it a manifest row, not a blob.

Apply this by judgement, not by extension. "Reproducible yes, delivery saved, not unique" means leave it out; "unique and not saved" means put it in git or the manifest. Record a deliberate exception in the task `README.md`.

## Large files

Most large files are rebuildable (downloads, intermediate checkpoints, renders) and are **not** backed up. Only the ones that matter are copied.

Final productions follow the same rule: a delivered video, a talk deck (`.pptx`), a Visio diagram, or a large figure is **not committed**. Add it to `LARGE_FILES.tsv` so the record and the copy live on, and keep the source (slides, LaTeX, the render script) in git:

```bash
python tools/taskspace.py large add 20261208_T-0042-x/artifacts/final.ckpt --why "accepted model for the paper" --origin "train.py run 3"
python tools/taskspace.py large push        # copies important rows to the store, checks sha256
git add LARGE_FILES.tsv && git commit -m "T-0042: record final checkpoint"
```

- `--not-important` records where a file came from without copying it.
- The store is `--store`, `ARK_TS_LARGE_STORE`, or `store = ...` in `.taskspace`: a folder such as `/mnt/nas/<you>/taskspace-large/<project>`, or `user@host:/path` over scp for devices that cannot mount it.
- `large verify` checks the copies; `large fetch` restores them on another device.

## Set up on a device

```bash
git clone <remote> <task space path>          # or: git init + git remote add + git pull, in an existing folder
sh tools/install-hooks.sh                      # Windows: powershell -File tools/install-hooks.ps1
python tools/taskspace.py check                # tracked size, large files not in the manifest
```

## Daily use (people and agents)

- Pull before starting work on the project.
- Commit the task folder with each progress step; push before handing work over for review.
- Commit only your own task folders. Folders of a task owned by another session belong to that session.

## Moving a task to another device

1. On the old device: commit and push.
2. On the new device: `git pull`, then `python tools/taskspace.py large fetch <paths>` for the stored large files it needs.
3. ARK links written as `task:<folder>/...` resolve on every device. Absolute paths stay as written, with their device.
