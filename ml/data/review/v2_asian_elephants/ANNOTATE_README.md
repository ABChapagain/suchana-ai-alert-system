# Annotate the 15 pending Asian-elephant images

These are 15 downloaded images across 6 recorded locations and 6 sequences. They are separate from the frozen 383-image holdout. Empty files in `labels_pending` are placeholders, not verified negative annotations.

Use a free browser annotation tool with YOLO export, such as Make Sense (https://www.makesense.ai/). No paid account is needed. This workflow requires internet to open the tool; retain original images and metadata locally.

1. Open the site and choose **Get Started**. Select all 15 JPGs from `ml/data/review/v2_asian_elephants/images/`, then choose object detection.
2. Create exactly one class named `elephant`. It must export as class 0.
3. Draw a tight rectangle around every visible elephant. For a partly occluded elephant, box the visible extent; do not invent hidden body boundaries. Clip boxes to the image edge for truncated animals.
4. Inspect dark areas and small animals at full resolution. If you cannot confidently identify or bound an animal, mark the image pending/ambiguous in `annotation_review.csv`; do not guess a box or call it a negative.
5. Use Actions → Export annotations → YOLO. Extract the text files into `ml/data/review/v2_asian_elephants/labels_pending/`, matching each image basename exactly. Preserve the downloaded export separately.
6. Update the review CSV: annotation_status=reviewed, elephant_visible=yes/no/uncertain, all_elephants_boxed=yes/no/uncertain, suitable_for_holdout=yes/exclude/pending; explain exclusions and ambiguity in notes. Do not use an empty file as the sole exclusion explanation.
7. Return the labels and completed CSV for validation. Before any import, Codex must check filename coverage, class 0, five finite values per box, normalized bounds, positive box sizes, and visual overlays; recheck dataset overlap and preserve the original holdout through a versioned addition. Import validation has not yet been implemented or executed in this batch.

Prioritize leakage review before annotation. These images must never enter training or threshold selection.
