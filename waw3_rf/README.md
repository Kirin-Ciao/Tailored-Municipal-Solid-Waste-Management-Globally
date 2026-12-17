# Historical snapshot update for national waste projections

This directory is self-contained apart from the user-supplied inputs. It leaves the previous forests intact. Use a trusted checkout with Python 3.11 and the pinned dependencies in requirements.txt. Only load trusted pickle files. The loader verifies each graph against models.json before deserializing it.

## Run inside this directory

    python -m unittest test_models
    python reproduce.py predict --drivers INPUT --output NEW_PREDICTIONS
    python reproduce.py refit --drivers INPUT --country COUNTRY.xlsx --w2 OLD_TABLES --history HISTORY.xlsx --version main --validate --output NEW_FIT

Use a fresh output directory. INPUT must contain SSP1_USE.csv through SSP5_USE.csv with REGION, scenario, year and the original ordered covariates. For refitting, add SSP2_TOTAL.csv and SSP2_TARGET.csv for each of FOOD, GLASS, METAL, PAPER, PLASTIC, RUBBER, WOOD, YARD, OTHER. Supply the original historical spreadsheet (sheet Historical sample data, ISO3 in A, generation in F and nine percentages in G:O), the World Bank What a Waste 3.0 country workbook with Country dataset and Codebook, and the 2.0 country_level_data.csv and country_level_codebook.csv. Obtain these inputs from their respective providers. The frozen schema is checked and the program stops if a source is incompatible.

## Methods

Each ISO3 has one predictor vector. Rows marked 2010-2020 are a 2020 cross-sectional proxy. The method selects one target per country and keeps source years separate. It uses reported historical national generation and compatible individual fractions. It does not close incomplete profiles or assign new categories to Other. The explicit comparability decisions and date exceptions are in snapshot.py. When a share cannot be updated, the prior eligible tonnage is retained. A new share times a previous or differently dated national total is derived. No new predictor year is inferred.

The old, main, strict and no2020_21 refit modes use all eligible observations for the relevant target. Strict applies a same-year rule to changed component labels. Historical fallbacks may have different dates. The pandemic sensitivity excludes dated observations touching 2020 or 2021 without backfilling. The main and sensitivity modes use the same forest settings and country-level folds. The optional validation compares held-out countries to the common, traceably dated updated observations. These are internal country folds under fixed hyperparameters, not an external validation dataset.

For repeatable binary exports, the writer clears the unused padding in the pinned tree-node layout and the unused missing-value routing byte of leaves. It verifies the schema and preserves every internal split and all fitted values. Only use the serializer with your own fitted estimator. The feature order, parameters and file hashes are listed in models.json.

The two total estimates have different roles. total_mass is the sum of nine component predictions in tonnes per year. Dividing each mass by that sum gives a fraction in [0,1]. The separate TOTAL forest supplies a diagnostic only. Predictions have unique iso3, ssp and year keys for the five SSPs and three projection years.
