# Data sources

### What this repository contains

Only synthetic data. `scripts/build_demo_data.py` draws every company, fund, weight, date and
portfolio in the demo at random from a fixed seed. Its only other inputs are the word lists, industry
labels and rules written in the script. It reads no files and makes no requests, so no real holdings
go into it. Run it again and you get the same files; a test checks this.

The rules exist so that the demo can show the method. For example, two funds must share a company,
and one fund must publish only its ten largest holdings. The two import templates in `data/` are
written by hand with placeholder names and round numbers.

- Names start with "Sample".
- Codes look like `SAMPLE-C01` for companies and `SAMPLE-F01` for funds. They have the wrong length
  and format for an ISIN, so they cannot be mistaken for one.
- Industry labels are plain descriptions, not an official classification.
- Market labels are codes such as `SAMPLE-DXB`, shown as "Dubai market (sample)".
- Test files use made-up identifiers that start with `ZZTEST`. `ZZ` is not assigned to any country.

The website is built from the same files and shows nothing else.

### Where real holdings would come from

GulfXray does not scrape websites or download anything. A study of real funds would need files
obtained from official sources:

- the fund provider's holdings disclosure or factsheet
- filings and announcements on the exchange where the fund or company is listed
- company investor relations pages, to confirm listings and identifiers

### Preparing a file

1. Download the holdings from the official source and note the "as of" date.
2. Copy the columns into the template from Portfolio Builder. Weights are percentages: enter `12.5`
   for 12.5%.
3. If the source gives no ISIN, leave `security_isin` empty and fill in `security_ticker` and
   `exchange`. Do not look up or guess a value you cannot confirm.
4. Keep cash and derivative lines, and label them in `asset_class`.
5. Classify the file truthfully. A factsheet that lists the ten largest positions is a "Top-ten
   factsheet", even if the fund is small.

### Permission to redistribute

Publicly available does not mean free to redistribute. Fund providers, index providers and exchanges
normally restrict copying and publishing their data. Keep downloaded files private: `.gitignore`
excludes everything in `data/` except the synthetic files, every `*.local.csv` file, and
`tests/local/`. Check the provider's
terms before sharing any real holdings, including screenshots that show them.

### Private files the app can use

These are optional, stay on your machine and are ignored by Git:

- `data/instrument_reference.local.csv`: real instruments to offer in Portfolio Builder. Columns:
  `type` (`ETF` or `Equity`), `name`, `ticker`, `isin`, `listing_exchange`, `domicile`,
  `investment_geography`, `sector`, `currency`.
- `data/sector_aliases.local.csv`: columns `label,use`, to merge different spellings of a sector.
- `tests/local/`: tests that use real files.
