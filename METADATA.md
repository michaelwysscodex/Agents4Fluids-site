# Metadata dictionary

Use [example.json](example.json) and [example-series.json](example-series.json) as exact structural templates. The envelope contains only paper and credit. Always provide both paper.observations and paper.series, using [] when appropriate. All schema fields are required. Use unknown for unavailable descriptive metadata and none or not applicable where justified. Never invent a numerical value or use zero for missing data. Use unique lowercase IDs beginning with a letter, followed by lowercase letters, digits, underscores or hyphens.

## Paper and inventory

- id, bare doi, title, authors, year, rights. Cite the original study, reuse terms for article and datasets, and relevant upstream attribution.
- dataset.version, source_url, supplements, corrections. Include edition, DOI or stable source link, file names, data versions and correction checks. Do not include signed download URLs.
- dataset.sources[] has id, location, scope, expected, excluded, reason. Use nonnegative integer counts. Specify table, panel, row range, sheet or section. Cross-reference duplicate material. Use none only when there is no exclusion.
- dataset.conditions[] has id, solvent, pressure with units and reference, apparatus and model, calibration, shear rate or stress and regime, thermal_history, sample_geometry and preparation. Include equilibration, measurement direction, volume, dimensions, detection limits and relevant treatment details. Reference every condition at least once.
- Each condition has components[] with name, cas, amount, basis and purity as strings. Record chemical identities, verified registry numbers, grade, measured water content, additives, carrier, component ratio and concentration units or denominators. Distinguish solution mass fraction from fraction among solutes. Never guess an identifier. For threshold series give fixed solute ratios and solvent explicitly. Each threshold supplies the varying total concentration.

## Every observation or threshold point

Include source_id and condition_id matching the inventory, original_value and original_unit as strings with source precision, conversion formula or none, replicate label, digitization details or none, precise locator, evidence and uncertainty. Record uncertainty type, absolute or relative value, units, confidence, coverage factor, sample count, systematic effects and reading error separately where available. Preserve any data quality flag or limitation. Use the locator for exact version, file, table, row, column, figure, marker and upstream citation.

Observations additionally need id, fluid, phase, method, temperature_K, property, positive numeric value, unit and relation. Keep fluid and method intelligible even without the linked metadata. Only critical rates may have a null temperature. Use measured, recommended, fit or estimate with = or approx. Use bound with < or >. Never silently weaken an inclusive inequality. Record unsupported cases as schema gaps.

| Property | Exact unit strings |
| --- | --- |
| dynamic_viscosity | P, Pa.s, mPa.s |
| specific_cp | J/kg/K |
| molar_cp | J/mol/K |
| volumetric_cp | J/m3/K |
| ccr or cwr | C/min, K/s |

Use units as reported if supported. Document exact conversions such as J/g/K × 1000 to J/kg/K. Preserve molar, mass and volume bases. Do not substitute kinematic viscosity or convert using assumed density. Distinguish heat capacity from transition enthalpy.

Each series has a unique id and protocol with solute_ratio, solvent, endpoint, volume, container, thermal_history and method. Include rate definition, detection sensitivity, ice criterion and timing. Each thresholds[] point has the common metadata, rate_C_min of 1 or 10, wt_pct greater than zero and at most 100, and evidence reported or interpolated. For interpolations give method and bracketing observations. Do not extrapolate.

## Credit

credit contains agent (tool), family and version (model). Use actual self-reported labels or unknown. Do not put your username in the JSON. GitHub supplies the issue author. Never include private contact details.
