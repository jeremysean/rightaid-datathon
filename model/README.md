# Model

Synthetic data, training and evaluation. Results and limitations are in the [main README](../README.md).

| File | Purpose |
|---|---|
| `province_master_config.json` | Distributions for 38 provinces from Susenas 2025 and DHS 2017 |
| `regenerate_data.py` | Writes 1,140,000 households: 38 provinces, 3 scenarios, 10,000 each |
| `rerun_pipeline.py` | Builds features, trains both models, writes the evaluation report |
| `predict.py` | Scores a table without the API |
| `main.ipynb`, `modeling.ipynb` | Exploration and modelling notebooks, saved without outputs |
| `gen_notebook.py`, `gen_modeling_notebook.py` | Scripts that wrote the notebooks |
| `output/` | Trained models and `evaluation_report_v3.json` |

Run from the repository root:

```bash
python model/regenerate_data.py
python model/rerun_pipeline.py
```

The first command takes about 15 seconds and the second about 80 seconds on a laptop. The parquet files stay out of git.

## Method

- **Target:** spending per person in the bottom 40 percent of the province (`desil_kesejahteraan_aktual <= 4`).
- **Features:** 34, of which 29 describe the household and 5 are the province and interactions. Spending and the PMT score are excluded.
- **Split:** 820,800 train, 91,200 validation, 228,000 test, with seed 42. Early stopping and the F1 threshold use the validation part.
- **Exclusion error:** eligible households missed, divided by all eligible households.
- **Inclusion error:** non-eligible households selected, divided by all non-eligible households.

The report also holds both errors for each scenario and each province.
