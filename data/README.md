# Data

Raw data never goes into git. This folder only holds this file.

## Source

"Raw ADC Data of 77GHz MMWave radar for Automotive Object Detection", University of Washington, IEEE DataPort 2022, doi [10.21227/xm40-jx59](https://doi.org/10.21227/xm40-jx59), licence CC BY 4.0. Facts, citations and known label issues: [docs/DATA_CARD.md](../docs/DATA_CARD.md).

## Download

1. Open the dataset repository: https://github.com/Xiangyu-Gao/Raw_ADC_radar_dataset_for_automotive_object_detection
2. Download `Automotive.zip` from the link in its README (Google Drive, no sign-in needed), or from the IEEE DataPort record above (needs a DataPort subscription). The archive is 15,798,165,115 bytes (about 15.8 GB) and unpacks to about 26 GB.
3. You do not need all of it. Each of the 22 sequences unpacks to about 1.1 to 1.3 GB, one test-day sequence (for example 2019_05_09_mlms003) is enough to try the chain and score it, and the full results use all 22. With a zip tool that can extract single folders, extract only the sequences you want.
4. Point the code at the folder that holds the recording folders: put them in `data/raw/` (the default), or set `data_root` in a file `configs/paths.local.yaml` (git ignores it), or set the environment variable `FMCW_DATA_ROOT` (see `.env.example`).

## Expected layout

```
<data_root>/
  2019_04_30_mlms000/
    radar_raw_frame/000002.mat ...   one MAT file per frame, variable adcData, shape 128 x 255 x 4 x 2 (complex)
    text_labels/0000000003.csv ...   one CSV per frame: uid, class, px, py, wid, len
    images_0/0000000000.jpg ...      camera images
  2019_04_30_mlms001/
  ...
```

To check an extraction, count the CSV files in each `text_labels/` folder and compare with the `label_files` column of `reports/data/label_issues.csv`, which lists all 22 recordings. For the test-day recordings, the number of files in `radar_raw_frame/` should also equal the `frames` column of `reports/real/test/final/per_sequence.csv`.

## For MATLAB Online

MATLAB Online cannot read files on your laptop. Upload a few frame files (each about 1 MB) or one sequence (about 1.2 GB) to MATLAB Drive and point the MATLAB scripts at that folder.
