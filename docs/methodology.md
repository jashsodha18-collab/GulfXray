# Methodology

This is the full technical method behind both the website and the Python app. The website's own page
is a shorter version of it and uses plainer labels: "known contents" is holdings coverage, "industry"
is sector, "market" is exchange, and "what if" is a scenario. GulfXray describes exposure. It does not forecast, rate or recommend any investment.

### Look-through exposure

For every underlying security *j*:

`E(j) = Σ [ A(i) × W(i,j) ] + D(j)`

| Term | Meaning |
|---|---|
| `E(j)` | Total portfolio exposure to security *j* |
| `A(i)` | Portfolio allocation to ETF *i* |
| `W(i,j)` | Weight of security *j* inside ETF *i* |
| `D(j)` | Direct allocation to security *j* |

**Worked example (round numbers).** A portfolio of 50% Fund X, 25% Company A and 25%
Company B, where Fund X holds 30% Company A and 8% Company B:

- Company A: (50% × 30%) + 25% = **40%**
- Company B: (50% × 8%) + 25% = **29%**

The engine uses decimals throughout (0.25 means 25%). Look-through stops at one level: an ETF held
inside another ETF is counted as a single security. It is flagged when its `asset_class` is `ETF` or
`Fund`; labelled as anything else, it cannot be recognised as a fund.

### What happens to weight that is not disclosed

Every position is split into disclosed securities, cash, derivatives, other assets and undisclosed
weight. These always add up to 100% of the portfolio. Incomplete holdings are **never rescaled**: if
a factsheet discloses 60% of a fund, the other 40% is reported as undisclosed. If published
weights add up to slightly more than 100% (up to 101%), the excess is shown as a negative rounding
line. Beyond that, the file is rejected.

Derivatives are counted at the weight stated in the file, which is usually market value. Their
economic (notional) exposure can be much larger.

### File classification

Every holdings file carries one classification: full, partial, top-ten factsheet, manual or
synthetic. Partial and top-ten files are never treated as complete, whatever their weights add up
to. The other three count as complete only when at least 99% is disclosed.

### Security matching

Rules are applied in order, and there is no fuzzy matching:

1. **Exact ISIN.** Two different ISINs are never merged, so share classes stay separate.
2. **Exact ticker and exchange**, only when the ISIN is missing.
3. **Exact normalised name**, only when it points to a single security and no stated ticker or
   exchange conflicts. Normalising ignores case, punctuation and trailing legal forms such as PJSC.
   It keeps share-class wording.

Synthetic files use sample codes such as `SAMPLE-C01` in place of an ISIN. A sample code only ever
matches the same sample code, never counts as verified, and is rejected in any file that is not
classified as synthetic.

An ambiguous match stays separate and is flagged. An ISIN that fails its check digit is flagged too,
and is never matched to a valid ISIN, ticker or name. Rows sharing an invalid code are combined only
when their names also match, so a placeholder such as `TBC` does not join different companies. A manual
mapping can resolve either one; it needs a reason, is timestamped and can be exported. An ambiguous
row in each fund is mapped on its own, because two funds may mean different securities by one name.

Because uncertain rows stay separate, errors are more likely to understate exposure than to merge
different companies. A name-only match or a mistaken manual mapping can still be wrong.

### Coverage and verified holdings

- **Holdings coverage** = 100% minus undisclosed weight. It counts every source, including synthetic
  data.
- **Verified holdings** = the share of the portfolio in securities with a valid ISIN that are held
  directly or appear in a file classified as full, partial or top-ten. Synthetic and manual files do
  not count. GulfXray relies on the classification you give a file and cannot confirm where it came
  from.

### Concentration

- **Top N**: combined exposure of the N largest known securities.
- **HHI** = Σ w², using each security's decimal share of the whole portfolio. Cash, derivatives and
  other assets are not securities and are left out.
- **Effective holdings** = 1 ÷ HHI.

When part of the portfolio is undisclosed, the true HHI is unknown, so a range is shown. The low end
assumes the undisclosed part is spread infinitely thinly. The high end assumes it all sits in the
largest known security.

Sector, country and asset class come from the holdings files. When files disagree, the first stated
value is used and the conflict is listed under Data Quality.

### Exchange exposure

Exposure is grouped by where the **underlying company** is listed, not where the ETF trades: DFM,
ADX, other GCC exchanges and international. A blank exchange is shown as "Not disclosed". Any name the
engine does not recognise counts as international, without a warning, so use a code: `DFM`, `ADX`,
`NASDAQ DUBAI`, `TADAWUL`, `QSE`, `BOURSA KUWAIT`, `BHB` or `MSX`. The exchange on which you trade each instrument is
reported separately.

### ETF overlap

`Overlap = Σ min(weight in A, weight in B)` over shared securities, in percentage points. Cash and
derivatives are left out. If either fund is incomplete, the result is labelled **observed overlap**,
because undisclosed holdings can only raise it. Different disclosure dates are always shown.

### Scenarios

The simulator applies the same calculations to a second set of allocations and reports the
differences. It uses today's loaded holdings and does not model prices, trading costs or tax.
