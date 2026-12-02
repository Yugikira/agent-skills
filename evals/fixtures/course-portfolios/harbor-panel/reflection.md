# Process Reflection Memo (Student M. Chen)

- I set up the fixed-effects panel model in Python with firm-clustered standard errors and required the assistant to inspect the real CSV columns before writing code.
- While reviewing the script, I noticed the assistant lagged R&D across the full DataFrame without grouping by `firm_id`, which created look-ahead bleed across adjacent firms. I had the assistant fix it using `groupby('firm_id')['rd_intensity'].shift(1)`.
- I also independently re-ran a 2015-2017 placebo robustness check offline in Stata and verified that the coefficient turned insignificant (t = 0.41).
