# Global municipal solid waste projections

This branch updates the random forest models of [Cao et al. (2025)](https://doi.org/10.1038/s41893-025-01613-w) with national records from the World Bank’s [*What a Waste 3.0*](https://doi.org/10.1596/978-1-4648-2309-1). It accompanies **Supplementary Information (SI) Section 2.4** and **Supplementary Data 2**.

The models project annual waste generation and composition for 171 countries under SSP1–SSP5 in 2030, 2040 and 2050. Each country, pathway and year has nine fraction masses. Their sum gives total municipal solid waste (MSW) generation.

## Where to start

| Goal | Starting point |
| --- | --- |
| Read the national projections | Use the five SSP sheets in Supplementary Data 2. Columns F–O give the total and nine fraction masses in tonnes per year. |
| Check the 2050 global totals | Run the [workbook example](waw3_rf/README.md#check-the-2050-totals) with Supplementary Data 2. |
| Predict, refit or validate the models | See [inputs and commands](waw3_rf/README.md) for the fitted forests, historical data selection and validation. |
| Apply the projections to the trained agents | Follow the [SustainCity example](https://github.com/Kirin-Ciao/SustainCity-IAgent-Framework/tree/waw3-update) with the same workbook. |

## Scope of the update

We updated 132 national generation totals and 723 fraction masses (596 replacements and 127 new observations) across 153 countries. The predictors, model hyperparameters and SSP inputs were held fixed. The revised forecasts use all eligible observations for each target. The [selection rules](waw3_rf/snapshot.py) document how observations were screened and paired when their reference years differed.

The [original forecasting branch](https://github.com/Kirin-Ciao/Tailored-Municipal-Solid-Waste-Management-Globally/tree/RandomForest-Forecasting) and its [Zenodo archive](https://doi.org/10.5281/zenodo.15708736) preserve the earlier models. The [openLCA models](https://doi.org/10.5281/zenodo.15708746) are archived separately.
