# Full-paper extraction protocol

## Inventory first

Read methods, results, captions, footnotes, appendices, errata and every relevant supplement. Build paper.dataset.sources before transcribing. Give each table, figure panel, file/sheet and text-only result group a stable ID and locator. Include re-plots, excluded ranges and out-of-scope sections. Record the property, populations, temperatures, compositions and row or series ranges in scope. Verify source counts from the original axes, rows, columns, legends and sheets independently of the output.

Count one candidate per reported numeric property value, bound or threshold. A row with viscosity and heat capacity is two points. Units, error bars, temperatures, repeated display of the same value in a second unit and condition columns are not additional observations. An explicitly published replicate is a separate point. For a duplicate figure of a table, inventory the figure and exclude its repeated points with a cross-reference. Never count a fitted curve as an infinite series. Use zero candidates for purely contextual material and record why.

## Extract all eligible results

Prefer corrected machine-readable author data, then tables, plotted markers and text. Retain the most authoritative representation once. Check for conflicting values across formats. Do not silently resolve conflicts. Keep all supported values across temperatures, pressures, fluids, phases, compositions and repeats, including warm reference points in an otherwise cold study. Preserve original values, signs of inequalities, significant figures and uncertainty. Keep model fits, estimates and author recommendations distinct from measurements. Do not sample fitted curves. Use one condition group per distinct setup or composition. Do not average replicates or fill missing cells by interpolation.

Follow METADATA.md and DIGITIZATION.md. Use observations for fixed-composition rates. Use series only for physical concentration thresholds. Use separate groups for changes in solute ratios, solvent, additives, geometry, detection method, endpoint, thermal history or cooling versus warming assessment. Report only the supported 1 and 10 °C/min magnitudes. Log other rates as unsupported. A single successful dose is not a minimum. A reported single-rate threshold is valid. Never invent a partner or infer a threshold from a critical rate. A matched pair contributes two points and one derived comparison.

## Reconcile before sending

For every source verify **expected = stored observations + stored threshold points + excluded** using only rows linked to that source. Give counts and exact ranges per exclusion reason, including duplicate representations and out-of-scope points. Do not use exclusions to hide inaccessible data, unreadable relevant points, truncation or a time limit. These blockers require a local draft. Confirm total stored points against the inventory, check unit conversions, first and last rows, extrema and every unusual value. Repeat the count independently. A single point qualifies only when the source actually contains just one eligible point.

Report the DOI, source-by-source expected, stored and excluded counts, unresolved questions and data rights. Never label your own extraction independently checked.
