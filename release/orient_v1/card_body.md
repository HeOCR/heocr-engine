# HeOCR line orientation v1: is this line of text upright or turned 180°?

**Publication status.** Part of the `heocr` package from the release that first includes it; it is not published as a separate model. Weights are not stored in this repository (see `TRAINING_RECORD.json` for the hash and `NOTICE` for the licence).

A very small neural network (about 63 thousand parameters, a 255 KB ONNX file) that looks at **one straightened line of printed text** and says whether it stands the right way up or is turned by 180° (on its head). A page is judged by a vote over a handful of its longest lines, so it works on curled pages and on tables as well as on plain paragraphs. It is meant to run before a reader, to decide whether a page photographed upside down must be turned.

## What it does

- Input: a grayscale image of one text line, straightened, reading direction horizontal. Resize it to 32 px high (width = aspect ratio × 32, at most 512, at least 8) and feed `1 − gray/255` as a float32 tensor `[batch, 1, 32, width]`.
- Output: two logits `[batch, 2]`. Class 1 means "turned by 180°". The score of a line is `z = logit_turned − logit_upright`.
- Page vote (`orient_vote.py`): take the 6 widest lines of the page, clip each `z` to ±6 and add them (`S`). Call the page **turned** only if `S > 8` **and at least 80% of those lines have `z > 1`**; call it **standing** only if `S < −8` and at least 80% have `z < −1`; otherwise **abstain** (0) and let another check decide. The rule is deliberately cautious: wrongly turning an upright page is the mistake to avoid.

## What it was trained on

Lines were used as they are and turned by 180° after augmentation (blur, small size, low resolution, JPEG, shear, cropping, padding), so the labels cost nothing. The lines are:

- real Hebrew line images, in these groups (every line passed HeOCR's training-list check: no line of a registered held-out test page, rights holds applied):
  - official gazette print (Israeli government publications) and other public-domain print;
  - openly licensed documents, printed and photographed or scanned by HeOCR;
  - Knesset documents (plenary protocols), which HeOCR uses for training only;
  - published Hebrew OCR training pairs (line images with their text) from the dataset [Rivok/tesseract-heb-rivok-v2-lines](https://huggingface.co/datasets/Rivok/tesseract-heb-rivok-v2-lines) by Rivok Labs, licensed CC BY-SA 4.0 (scans from Wikimedia Commons, public domain, with Hebrew Wikisource transcriptions), used for training only; credit: Rivok Labs, Hebrew Wikisource contributors, Wikimedia Commons;
  - HeOCR's own photographed and scanned pages;
- crops of synthetic phone-photographed pages (open fonts; invented text and some lines from the sources above);
- lines rendered with 69 open-licence fonts: Hebrew, Latin-only, digits-only and mixed lines, codes, money amounts, dates, brackets and quotes.

No held-out test page and no partner document was used. `TRAINING_RECORD.json` lists the data files by sha256, the seed and the training arguments.

## Limits

- **Up or down only.** It does not detect a page turned by 90° or 270°; use the shape of the detected text boxes for that.
- **Lines of only digits, dashes or symbols** look alike when turned (0, 8, 6/9), so such lines are weak voters; pages made mostly of them abstain or, rarely, can be called wrongly.
- **Fonts and scripts it has not seen** (for example an unusual serif face used for digit-heavy tables) lower its confidence and make it abstain more; a wrong call is rare but possible. Keep a second check (for example reading a few lines both ways up) as a veto before turning a page that already reads well.
- It judges lines of Hebrew, Latin and mixed text; handwriting, vertical text and non-Latin, non-Hebrew scripts are outside its training.
- It is not an OCR model and returns no text.

## Licence

Apache License 2.0 for the weights, the training and inference code, and this card. The training lines carry the licences of their sources, listed in the data records kept by HeOCR; the model contains no copy of any line.
