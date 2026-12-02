# Line orientation v1: training and inference code

Code behind `release/orient_v1`: a tiny network that tells whether a line of text is upright or turned by 180°.

- `train_orient.py`: the trainer (lines as they are or turned by 180° after augmentation; real lines, synthetic phone-page crops and generated lines).
- `gen.py`, `gen2.py`: the line generator (Hebrew, Latin-only, digits-only, mixed, codes, money, brackets, quotes). A label character is drawn only with a font that has it and draws ink for it; Latin words come only from the training bucket of the word list.
- `aug.py`, `aug2.py`: blur, small size, JPEG, shear, cropping, perspective, curl, shadow.
- `fonts_scan.py`: lists the open-licence fonts and the characters each really draws.
- `orient_eval.py`: ONNX export and the page-vote evaluation; `orient_vote.py`: the page vote for use (`vote(cuts, model_path) -> 1 | -1 | 0`).

The data (line images, labels, fonts) are not in this repository; `release/orient_v1/TRAINING_RECORD.json` lists every input by sha256, the seed and the arguments. Run `python -m py_compile` over the files to check them; they need PyTorch for training and numpy, Pillow and onnxruntime for `orient_vote.py`.
