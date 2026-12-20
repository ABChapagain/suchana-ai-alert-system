# Suchana three-model measured comparison

Historical benchmark is development-informed for v2; fresh holdout is the primary external comparison.

All runs use identical images/labels within benchmark, imgsz640, NMS IoU0.70, matching IoU0.50, max_det300 and confidence floor0.001. AP uses all confidence-ranked predictions, not the operating threshold. Thresholds maximize F1 on common frozen697-image validation using grid0.10–0.50 in0.05 steps; ties retain the first/lower threshold. No test-based threshold selection.

## fresh

|Model|Operating|Conf|P|R|F1|AP50|AP50–95|TP|FP|FN|Negative FPR|Sequence recall|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|coco|fixed_0_35|0.35|0.6241|0.5887|0.6058|0.5624|0.4563|83|50|58|0.1201|0.6161616161616161|
|coco|validation_selected|0.35|0.6241|0.5887|0.6058|0.5624|0.4563|83|50|58|0.1201|0.6161616161616161|
|v1|fixed_0_35|0.35|0.3185|0.5603|0.4062|0.3619|0.2485|79|169|62|0.3993|0.6666666666666666|
|v1|validation_selected|0.5|0.3503|0.4894|0.4083|0.3619|0.2485|69|128|72|0.3428|0.5858585858585859|
|v2|fixed_0_35|0.35|0.7143|0.6028|0.6538|0.6693|0.4993|85|34|56|0.0671|0.7171717171717171|
|v2|validation_selected|0.35|0.7143|0.6028|0.6538|0.6693|0.4993|85|34|56|0.0671|0.7171717171717171|

|Model|Operating|Subgroup|Images|GT boxes|TP|Recall|Negative FP images / negatives|FPR|
|---|---|---|---:|---:|---:|---:|---|---:|
|coco|fixed_0_35|asian_elephant|8|8|2|0.25|0/0|None|
|coco|fixed_0_35|african_elephant|99|133|81|0.609|0/0|None|
|coco|fixed_0_35|cattle|58|0|0|0.0|18/58|0.3103|
|coco|fixed_0_35|buffalo|50|0|0|0.0|14/50|0.28|
|coco|fixed_0_35|empty|149|0|0|0.0|0/149|0.0|
|coco|validation_selected|asian_elephant|8|8|2|0.25|0/0|None|
|coco|validation_selected|african_elephant|99|133|81|0.609|0/0|None|
|coco|validation_selected|cattle|58|0|0|0.0|18/58|0.3103|
|coco|validation_selected|buffalo|50|0|0|0.0|14/50|0.28|
|coco|validation_selected|empty|149|0|0|0.0|0/149|0.0|
|v1|fixed_0_35|asian_elephant|8|8|2|0.25|0/0|None|
|v1|fixed_0_35|african_elephant|99|133|77|0.5789|0/0|None|
|v1|fixed_0_35|cattle|58|0|0|0.0|50/58|0.8621|
|v1|fixed_0_35|buffalo|50|0|0|0.0|34/50|0.68|
|v1|fixed_0_35|empty|149|0|0|0.0|15/149|0.1007|
|v1|validation_selected|asian_elephant|8|8|1|0.125|0/0|None|
|v1|validation_selected|african_elephant|99|133|68|0.5113|0/0|None|
|v1|validation_selected|cattle|58|0|0|0.0|48/58|0.8276|
|v1|validation_selected|buffalo|50|0|0|0.0|31/50|0.62|
|v1|validation_selected|empty|149|0|0|0.0|6/149|0.0403|
|v2|fixed_0_35|asian_elephant|8|8|4|0.5|0/0|None|
|v2|fixed_0_35|african_elephant|99|133|81|0.609|0/0|None|
|v2|fixed_0_35|cattle|58|0|0|0.0|8/58|0.1379|
|v2|fixed_0_35|buffalo|50|0|0|0.0|7/50|0.14|
|v2|fixed_0_35|empty|149|0|0|0.0|2/149|0.0134|
|v2|validation_selected|asian_elephant|8|8|4|0.5|0/0|None|
|v2|validation_selected|african_elephant|99|133|81|0.609|0/0|None|
|v2|validation_selected|cattle|58|0|0|0.0|8/58|0.1379|
|v2|validation_selected|buffalo|50|0|0|0.0|7/50|0.14|
|v2|validation_selected|empty|149|0|0|0.0|2/149|0.0134|
## historical

|Model|Operating|Conf|P|R|F1|AP50|AP50–95|TP|FP|FN|Negative FPR|Sequence recall|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|coco|fixed_0_35|0.35|0.7643|0.3261|0.4571|0.4258|0.3177|120|37|248|0.0692|0.3744075829383886|
|coco|validation_selected|0.35|0.7643|0.3261|0.4571|0.4258|0.3177|120|37|248|0.0692|0.3744075829383886|
|v1|fixed_0_35|0.35|0.4623|0.3832|0.419|0.3299|0.1946|141|164|227|0.3176|0.45023696682464454|
|v1|validation_selected|0.5|0.5066|0.3152|0.3886|0.3299|0.1946|116|113|252|0.2547|0.4075829383886256|
|v2|fixed_0_35|0.35|0.7759|0.4891|0.6|0.6033|0.4154|180|52|188|0.0472|0.6208530805687204|
|v2|validation_selected|0.35|0.7759|0.4891|0.6|0.6033|0.4154|180|52|188|0.0472|0.6208530805687204|

|Model|Operating|Subgroup|Images|GT boxes|TP|Recall|Negative FP images / negatives|FPR|
|---|---|---|---:|---:|---:|---:|---|---:|
|coco|fixed_0_35|asian_elephant|193|226|54|0.2389|0/0|None|
|coco|fixed_0_35|african_elephant|100|142|66|0.4648|0/0|None|
|coco|fixed_0_35|cattle|70|0|0|0.0|7/70|0.1|
|coco|fixed_0_35|buffalo|50|0|0|0.0|15/50|0.3|
|coco|fixed_0_35|empty|198|0|0|0.0|0/198|0.0|
|coco|validation_selected|asian_elephant|193|226|54|0.2389|0/0|None|
|coco|validation_selected|african_elephant|100|142|66|0.4648|0/0|None|
|coco|validation_selected|cattle|70|0|0|0.0|7/70|0.1|
|coco|validation_selected|buffalo|50|0|0|0.0|15/50|0.3|
|coco|validation_selected|empty|198|0|0|0.0|0/198|0.0|
|v1|fixed_0_35|asian_elephant|193|226|80|0.354|0/0|None|
|v1|fixed_0_35|african_elephant|100|142|61|0.4296|0/0|None|
|v1|fixed_0_35|cattle|70|0|0|0.0|46/70|0.6571|
|v1|fixed_0_35|buffalo|50|0|0|0.0|34/50|0.68|
|v1|fixed_0_35|empty|198|0|0|0.0|21/198|0.1061|
|v1|validation_selected|asian_elephant|193|226|62|0.2743|0/0|None|
|v1|validation_selected|african_elephant|100|142|54|0.3803|0/0|None|
|v1|validation_selected|cattle|70|0|0|0.0|40/70|0.5714|
|v1|validation_selected|buffalo|50|0|0|0.0|29/50|0.58|
|v1|validation_selected|empty|198|0|0|0.0|12/198|0.0606|
|v2|fixed_0_35|asian_elephant|193|226|118|0.5221|0/0|None|
|v2|fixed_0_35|african_elephant|100|142|62|0.4366|0/0|None|
|v2|fixed_0_35|cattle|70|0|0|0.0|7/70|0.1|
|v2|fixed_0_35|buffalo|50|0|0|0.0|6/50|0.12|
|v2|fixed_0_35|empty|198|0|0|0.0|2/198|0.0101|
|v2|validation_selected|asian_elephant|193|226|118|0.5221|0/0|None|
|v2|validation_selected|african_elephant|100|142|62|0.4366|0/0|None|
|v2|validation_selected|cattle|70|0|0|0.0|7/70|0.1|
|v2|validation_selected|buffalo|50|0|0|0.0|6/50|0.12|
|v2|validation_selected|empty|198|0|0|0.0|2/198|0.0101|

## Interpretation limits

Only8 Asian images/8 boxes across5 locations/sequences in fresh holdout; very limited evidence of Asian/Nepal generalization. WCS human visual review was44/1254, all original holdout positives, not representative. Four uncertain holdout examples retained; unreviewed labels rely on WCS. Common validation is development data. No Nepal camera-trap data, unknown Roboflow provenance/capture/IR conditions, no continuous-monitoring evaluation. Sequence recall describes sampled WCS bursts only. These still-image results do not establish false alarms/day, continuous event recall or end-to-end latency. Multiple data changes prevent attribution solely to hard negatives.

Failure examples use the two largest FP and FN counts per model/benchmark at validation-selected thresholds, ties by image ID. They are illustrative error cases, not a representative sample. Green=ground truth, red=prediction. See failure_examples.csv for exact IDs and counts.

## Recommendation

Recommend elephant_v2 at confidence 0.35 for the next academic prototype experiment, without integrating it yet. This threshold was selected on the common validation set, not either test set. Fresh holdout compared with COCO: F1 0.6538 vs 0.6058; AP50 0.6693 vs 0.5624; negative FPR 19/283 (6.71%) vs 34/283 (12.01%). V2 improves precision and slightly improves overall recall. It still misses 56/141 ground-truth boxes and produces false positives on 19 negative images. Empty-scene FPR worsens from 0/149 to 2/149. Thus this is a research recommendation, not safety certification.
Fresh Asian recall is 4/8 vs COCO 2/8; African recall is identical at 81/133. Historical African recall is lower for v2 (62/142) than COCO (66/142), despite higher historical overall and Asian recall. V1 remains disadvantaged by large cattle/buffalo false-positive rates. Threshold0.50 for v1 is the predefined grid endpoint, not a claim of globally optimal threshold.
Selecting a model after seeing this fresh comparison makes it model-selection evidence for future work; do not reuse it as an untouched independent test for later iterations.

## Training evidence and reproducibility

Returned archive:88 epochs, best epoch68. Best-epoch CSV precision0.81243 /recall0.74189 /AP50 0.808 /AP50–95 0.44988. Separate archived post-training validation precision0.8056811661 /recall0.7473950343 /AP50 0.8076559863 /AP50–95 0.4506475666. CSV elapsed time5246.39s; user-reported total5287.07s; validation JSON duration is null. These are distinct records and should not be conflated.
Evaluation reran all models with identical single-image batches to bound memory; two initial full-list attempts were interrupted before reporting results. Historical rerun values differ slightly from older published runs; old outputs are preserved and this comparison uses only the new matched runs. Batch/preprocessing/runtime differences can affect inference; no claim of bitwise reproduction of old experiments. Test ground truth and initial/trained weight hashes were preserved. Common validation prediction streams and threshold sweeps match exactly between both benchmark runs.
Torch and Ultralytics versions and weight/manifest checksums are recorded in each comparison.json. See preservation_verification.json, benchmark_composition.json, overall_metrics.csv, subgroup_metrics.csv and full low-confidence predictions. No retraining or test-threshold search was performed.
