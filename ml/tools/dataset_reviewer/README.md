# Suchana local dataset reviewer

A separate, standard-library Python server. Requires Python 3.11+ (the existing backend Python 3.12 works). No MongoDB, paid account, external image requests or runtime packages. Server binds only to 127.0.0.1. Use one server and one browser tab at a time; concurrent editors are not supported.

## Install on this Mac

Copy this into Terminal:

```sh
cd /Users/abchapagain/Documents/PROJECTS/suchana-ai-alert-system
backend/.venv/bin/python -m venv ml/tools/dataset_reviewer/.venv
```

No pip installation is needed. The Mac's system Python 3.9 is too old; use the command above.

## Start

```sh
cd /Users/abchapagain/Documents/PROJECTS/suchana-ai-alert-system
ml/tools/dataset_reviewer/.venv/bin/python ml/tools/dataset_reviewer/app.py
```

Open **http://127.0.0.1:8765** in a modern Safari, Chrome or Firefox. If the port is busy, stop the previous reviewer with Control+C; do not run a second instance. Stop the server with Control+C in its Terminal.

## First session: duplicate pairs

The initial Pending only view contains 20 pairs (17 original, 3 additional). The 10 inherited unrelated findings remain visible when you uncheck Pending only. The dashboard distinguishes inherited findings from human saves.

1. Inspect both images and metadata. Zoom with the slider; scroll the image area. Full-resolution links open each local image in another tab.
2. Choose **Same photograph or duplicate** for identical photos or crops; **Related frames or derivatives** for shared sequences/derived images; **Different unrelated images** for distinct captures; **Unsure** if evidence is insufficient. Dark frames can remain unsure.
3. Add a concrete reason and click **Save and next**. Viewing or navigating never records a decision.
4. Uncheck Pending only to revisit and correct saved decisions. Unsure entries remain pending. Previous/Next discard unsaved edits; save first.

## Asian elephant annotation

Choose module 2. Each image retains its original dimensions and filename. Existing pending labels are loaded, but their presence does not count as human verification.

- Choose Draw box, then drag from one corner to the opposite corner around each visible elephant. Use a tight visible-extent box for partially visible animals; do not invent hidden anatomy. Add multiple rectangles for multiple elephants.
- Select/move mode: click inside a rectangle and drag. Resize mode: first select the rectangle in Select/move mode, then drag its bottom-right corner. Delete selected box removes it; Undo restores the last box operation.
- Keep Show boxes enabled while editing. Zoom changes display scale only. Zero-area boxes are discarded; invalid/out-of-image coordinates are rejected at save.
- Choose Annotated only when every visible elephant has a valid box. If too dark, unclear or unsuitable, select the corresponding flag and explain it. No-box images cannot be saved as Annotated.
- Click Save or Save and next. Class is always **0 elephant**. Labels are normalized YOLO files in `ml/data/review/v2_asian_elephants/labels_pending/`. A `.txt.original` backup preserves each pre-existing label before its first replacement. Save is explicit, not automatic.
- Flagged drafts may contain boxes; they are not approved ground truth. No images are added to the official holdout.

## WCS review

Choose module 3, then filter by fresh holdout, elephant positives, cattle, buffalo, empty scenes or other wildlife. Review is individual; this version does not have an interactive contact-sheet grid. Existing sheets remain available outside the tool.

For positives, toggle Show boxes and check whether all visible elephants are correctly enclosed. For negatives, check whether any elephant is present. Choose the precise problem, Correct, or Unsure; add notes and Save and next. No original WCS labels are edited. Prioritize holdout, positive annotations, cattle/buffalo, empty scenes, then other wildlife.

## Persistence, dashboard and export

Human decisions, notes, boxes and UTC save timestamps are stored in:

`ml/data/review/human_review/decisions.json`

The server loads this file on restart. Explicit human corrections override inherited pair decisions in the UI without rewriting the original CSV. Back up this directory and `labels_pending` together. Avoid editing JSON while the server runs.

The dashboard shows resolved/pending counts, problem/unsure flags and training/holdout-related pending/problem counts. These counts are review workload indicators, **not certification** that training or evaluation is ready. Pending human review is distinct from previous automated checksum/format validation.

Click **Export complete review summary** to download JSON containing all records, inherited context and human decisions. Give this export to Codex for validation and any versioned dataset changes. Do not treat a saved review as automatic approval to train.

## Integrity and limitations

The server reads only catalogued local image paths. It has no external-service integration; browser policy blocks remote resources. Writes are limited to the separate human decision file and Asian pending labels/backups. Official manifests, images, v1 artifacts, historical/fresh tests and training ZIP are never modified. POST saves require a per-session token and localhost Host header.

Box interactions are a lightweight custom canvas, not a third-party annotation suite. Automated tests cover persistence and geometry; manual browser drag/resize usability still needs a first-session check. There is no login, multi-user collaboration, automatic quarantine, automatic final label import or training action. Export is JSON rather than CSV. Original source URLs in metadata are informational text and are not fetched.
