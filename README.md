# GulfXray

**If you own Gulf funds and shares, what do you really own?** GulfXray is an independent research
project on portfolio exposure in the UAE and the wider Gulf Cooperation Council (GCC). It opens up
the exchange-traded funds (ETFs) in a portfolio, adds what is inside them to the shares held
directly, and shows how much is still unknown. This is called *look-through* analysis.

![GulfXray homepage](docs/screenshots/site-home.jpg)

*All data is synthetic. Every company, fund, code and weight is invented. This is research, not
investment advice.*

## The question

Suppose an investor holds two UAE ETFs and shares in two companies. The statement
shows four positions. Both ETFs also hold those two companies, so the real exposure to each is higher
than it looks.

GulfXray answers questions such as:

- How much depends on one company, and how much of that comes through funds?
- How concentrated is the portfolio by company, industry, market and country?
- Which funds hold the same shares?
- How much of the portfolio is actually known?

This version publishes the method and a synthetic demonstration. It reports no findings about any
real fund or company.

## What is here

| Part | What it is |
|---|---|
| `site/` | The research website: homepage, interactive demo, and methodology and limitations |
| `core/` | The Python calculation engine, which is the reference for every number |
| `app.py`, `components/` | A Streamlit app for working with files on your own machine |

The website is free, needs no account, accepts no uploads and makes no outside requests. It shows
three preloaded synthetic portfolios. The Streamlit app is a local research tool and is not part of
the website.

![Interactive demo](docs/screenshots/site-demo.jpg)

### Principles

- **Unknown stays unknown.** Undisclosed weight is reported, never rescaled away. Concentration
  scores are then shown as a range, and other figures count only what is known.
- **No guessed matches.** Securities match on an exact identifier. If it is missing, an exact ticker
  and exchange is used, then an exact name that fits only one security. Similar names are never
  matched, and two different ISINs (the standard 12-character security codes) are never merged.
- **Totals must reconcile.** If an instrument's parts do not add up to 100%, the engine raises an
  error instead of showing a result.

## View the website

It is plain HTML, CSS and JavaScript. Python 3 is used only to serve the files, with no packages to
install:

```bash
git clone https://github.com/jashsodha18-collab/GulfXray.git
cd GulfXray
python3 -m http.server 4331 --bind 127.0.0.1 --directory site
```

Then open `http://localhost:4331`.

To change it, first set up the Python environment under [Run the local app](#run-the-local-app).
Then edit `site_src/` or `scripts/build_demo_data.py` and rebuild:

```bash
python scripts/build_demo_data.py     # draws the synthetic data from a fixed random seed
python scripts/build_site_data.py     # exports the synthetic demo from the Python engine
python scripts/build_site_pages.py    # fills in figures from the engine and adds the shared frame
```

To prepare a copy for a web host, give the script the address the site will have. It writes to
`build/site/` and uploads nothing:

```bash
python scripts/build_publish.py https://example.org/gulfxray/
```

On GitHub, the "Publish website" workflow runs the tests, makes this copy and puts it on GitHub Pages.
It starts only when run by hand from the Actions tab. Pushing a commit does not publish the website.

## Run the local app

Requires Python 3.11 or later.

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py --server.address localhost
```

The app opens at `http://localhost:8501` with a synthetic portfolio loaded. The `--server.address`
setting keeps it off your local network. If Streamlit asks for an email address the first time,
leave it blank and press Enter.

| Look-through | Concentration |
|---|---|
| ![Look-through analysis](docs/screenshots/look-through.jpg) | ![Concentration analysis](docs/screenshots/concentration.jpg) |

### Using your own data

1. In **Portfolio Builder**, choose **Start without demo data**.
2. Download the official holdings file for your ETF and arrange it to the holdings template.
3. Upload it and choose the classification that truthfully describes it. Your choice covers every fund
   in the file and overrides its `classification` column.
4. Set allocations that total 100% across 2 to 20 instruments, then select **Apply portfolio**.

Uploads are held in memory for the session. The app does not write them to disk or send them
anywhere.

## CSV formats

Weights and allocations are percentages: `12.5` means 12.5%. Dates use `YYYY-MM-DD`.

**ETF holdings**

| | Columns |
|---|---|
| Required | `fund_name`, `ticker`, `fund_isin`, `holdings_as_of_date`, `security_name`, `security_isin`, `weight_pct` |
| Optional | `security_ticker`, `exchange`, `country`, `sector`, `asset_class`, `currency`, `market_value`, `quantity` |
| Optional fund details | `classification`, `data_source`, `listing_exchange`, `fund_domicile`, `investment_geography` |

**Direct positions**

| | Columns |
|---|---|
| Required | `security_name`, `ticker`, `isin`, `exchange`, `allocation_pct` |
| Optional | `sector`, `asset_class`, `currency`, `market_value`, `country` |

Every required column must be present. `security_isin`, and `isin` for direct positions, can be blank
if the source does not give one. `fund_isin` must be a valid ISIN, or a sample code such as
`SAMPLE-F01` in a file classified as synthetic. The template uses sample codes, so replace them all
before importing real holdings.

`asset_class` decides how a row is counted:

| Counted as | Accepted labels |
|---|---|
| Security | `Equity`, `Stock`, `Common Stock`, `Fixed Income`, `Bond`, `Sukuk`, `ETF`, `Fund` |
| Cash | `Cash`, `Money Market`, `Cash and equivalents` |
| Derivative | `Derivative`, `Future`, `Forward`, `Option`, `Swap` |
| Other asset | `Other`, `Receivable` |

In a holdings file, any other label counts as an other asset and gives a warning. A blank label counts
as a security, unless the name is plainly cash, such as `AED CASH`.

Remove total rows, line breaks inside cells, unmatched quote marks and identical repeated rows before
uploading, because they are rejected.

## Methodology

`E(j) = Σ [ A(i) × W(i,j) ] + D(j)`

Total exposure to a security is the sum of each ETF's allocation times the security's weight in that
ETF, plus the direct holding. Suppose 50% of a portfolio is in a fund, 30% of that fund is invested
in one company, and another 25% of the portfolio is in the same company's shares:

`(50% × 30%) + 25% = 40%`

Overlap adds up the smaller of the two weights for every company both funds hold:
`Σ min(weight A, weight B)`. The Herfindahl–Hirschman Index (HHI) measures concentration by adding up
squared decimal weights: 1 is a single holding, and near 0 is widely spread. Effective holdings,
`1 ÷ HHI`, is the number of equal holdings that would be just as concentrated. See [docs/methodology.md](docs/methodology.md) for full details.

## Architecture

```text
app.py               Entry point and navigation
config.py            Limits, tolerances and palette
core/                Calculation engine, with no Streamlit imports
  models.py            Domain types
  normalisation.py     Identifiers, exchanges and names
  validation.py        File, fund and allocation rules
  data_loader.py       CSV parsing and safe export
  matching.py          Security identity and manual mappings
  lookthrough.py       Exposure engine
  concentration.py     HHI, effective holdings and groupings
  overlap.py           ETF pairs
  portfolio.py         Analysis and scenarios
components/          One module per page, plus theme, charts and session state
data/                Synthetic demo files and templates
site_src/            Website page content, before figures are filled in
site/                Research website, ready to serve
  js/engine.js         The same arithmetic, for the browser
  js/data.js           Generated synthetic data
scripts/             Demo data and website build scripts
docs/                Methodology and data sources
tests/               Pytest suite
```

Built with Python, Streamlit, pandas, NumPy, Plotly and pytest. The website uses no framework. Its
fonts, Source Sans and Source Serif, are under the [SIL Open Font License](site/fonts/OFL.txt).

## Testing

```bash
python -m pytest
```

The suite covers the calculations, matching rules, file validation, scenarios and uploads. It also
renders every app page, with and without a portfolio.

For the website, tests run the browser engine in Node.js and compare exposure, HHI, industry and
market figures with Python in 42 cases: the three demo portfolios and 39 changes to their
allocations. Overlap is compared for every pair of funds. They also check that pages make no outside requests
and contain only synthetic data. The Node.js tests are skipped if it is not installed.

## Data sources

This repository contains no real fund holdings. See [docs/data_sources.md](docs/data_sources.md) for
what is synthetic, how to prepare a file, and why real holdings should not be committed.

## Limitations

- Results are only as good as the files supplied. The app cannot confirm that a file is genuine or
  classified correctly.
- Provider files must be arranged to the template by hand; provider formats are not read directly.
- Look-through covers one level. An ETF inside an ETF counts as a single security.
- Derivatives use the weight in the file, not their notional exposure.
- Companies in the same group are separate securities, so a parent and its listed subsidiary are not
  combined.
- There are no prices, returns, currency effects, fees or tax.
- Portfolios are not saved between sessions.

## Next steps

- Confirm which official holdings data may be republished
- Study real funds, and publish findings only with sources and permission in place
- Group exposure by parent company
- Compare disclosures over time

## Licence

The code and fictional demo data are under the [MIT License](LICENSE): you may use, change and share
them if you keep the copyright and licence notice. The writing, pictures, logo and GulfXray name are
not included, and all rights in them are reserved. The fonts keep their own licence.
[NOTICE.md](NOTICE.md) lists what falls under each.

## Disclaimer

GulfXray is an analytical and educational project. It does not provide investment advice or recommend
buying or selling any security. It is not affiliated with or endorsed by any fund provider, exchange
or company.
