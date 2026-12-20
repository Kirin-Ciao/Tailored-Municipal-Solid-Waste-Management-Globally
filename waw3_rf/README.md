# From historical records to national projections

The scripts in this directory implement the random forest update described in SI Section 2.4. You can check the global totals with Supplementary Data 2 alone. Running the forests requires the socioeconomic predictors listed below.

## Setup

Use Python 3.11 in a separate environment. From the root of the `waw3-update` branch, run the following commands. All subsequent paths are relative to `waw3_rf/`.

```bash
cd waw3_rf
python -m pip install -r requirements.txt
python -m unittest test_models
```

The [model manifest](models.json) gives the ordered predictors, settings and SHA-256 digest for each [fitted forest](models/). The loader checks the file digests before loading the models. Only load pickle files from a trusted source.

## Check the 2050 totals

Place `Supplementary_Data_2.xlsx` in a local `inputs/` directory. The following example reads the national rows, excluding the global summaries to the right of the data.

```python
import pandas as pd

book = "inputs/Supplementary_Data_2.xlsx"
for ssp in ("SSP1", "SSP2", "SSP3", "SSP4", "SSP5"):
    df = pd.read_excel(book, sheet_name=ssp, usecols="A:O")
    df = df.loc[df["year"] == 2050].set_index("iso3c", verify_integrity=True)
    assert len(df) == 171
    print(ssp, round(df["total-sum"].sum() / 1e9, 2), "Gt/year")
```

The five global totals span **2.89–3.37 Gt/year** after rounding to two decimals (Supplementary Table 15). Calculate relative changes within each SSP before taking the range across SSPs.

## Predict with the fitted models

Use the preprocessed SSP driver tables from the original forecasting workflow. These tables are separate inputs and are not bundled with this branch. The SSP sheets in Supplementary Data 2 contain the resulting projections and cannot replace the predictors.

- Place `SSP1_USE.csv` through `SSP5_USE.csv` in `inputs/drivers/`.
- Keep the original six leading columns (`scenario`, `year`, `REGION`, `region_id`, `country_name`, `total_msw_ton`) and the 200 predictor columns. `REGION` holds the ISO3 code.
- Retain the historical rows labelled `2010-2020` and the projection years 2030, 2040 and 2050. Each run needs a new output directory.

```bash
python reproduce.py predict --drivers inputs/drivers --output predictions
```

Each row in `predictions/predictions.csv` is keyed by `iso3`, `ssp` and `year`. There are 2,565 rows. Match by these keys, as the workbook may use a different row order.

| CSV columns | Meaning | Supplementary Data 2 |
| --- | --- | --- |
| `total_mass` | Sum of the nine masses in tonnes/year | F, `total-sum` |
| `food_t` through `other_t` | Annual mass of each fraction in tonnes | G–O |
| `food` through `other` | Each mass divided by `total_mass`, on a 0–1 scale | Derived from G–O and F |
| `independent_total_t` | Separate total forest used for comparison | Excluded from the nine-fraction sum |

## Refit and evaluate

The refit also requires the following source files. Keep the original column names and row order.

| Local path | Contents |
| --- | --- |
| `inputs/Supplementary_Data_2.xlsx` | The `Historical sample data` sheet. For the baseline, the reader selects the 217 rows marked `WAW 2.0`. The original single-source sheet without a `Source` column is also supported. |
| `inputs/drivers/SSP2_<TARGET>.csv` | Original target-specific training tables. Replace `<TARGET>` with each of `TOTAL`, `FOOD`, `GLASS`, `METAL`, `PAPER`, `PLASTIC`, `RUBBER`, `WOOD`, `YARD` and `OTHER`. |
| `inputs/waw2/` | World Bank *What a Waste 2.0* files `country_level_data.csv` and `country_level_codebook.csv`. |
| `inputs/waw3/Country Level Data & Codebook.xlsx` | World Bank *What a Waste 3.0* workbook with `Country dataset` and `Codebook` sheets. |

```bash
python reproduce.py refit --drivers inputs/drivers --country "inputs/waw3/Country Level Data & Codebook.xlsx" --w2 inputs/waw2 --history inputs/Supplementary_Data_2.xlsx --version main --holdout --output refitted
```

[Data selection](snapshot.py) checks the source, reference year, coverage and fraction definitions for each record. An accepted share is multiplied by the latest compatible national total. The two reference years may differ. If no comparable share is available, the original eligible fraction mass is retained. Missing shares are not set to zero.

[The refit](reproduce.py) writes the selection record to `audit.csv`, saves the fitted forests and generates `predictions.csv`. The projection models use all eligible observations for each target.

For validation, `--holdout` fits a separate forest for each fraction using the original training countries. It preserves the original target-specific country split. The resulting `split_metrics.csv` separates training and test results and gives R², RMSE and the sample standard deviation of the observed masses. Both mass statistics are in Mt/year. Use the `test` rows to assess held-out performance.
