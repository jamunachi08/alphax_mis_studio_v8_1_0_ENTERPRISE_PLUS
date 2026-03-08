# AlphaX MIS Studio v8.1.0 Enterprise Enhanced

AlphaX MIS Studio is an ERPNext / Frappe v15 reporting app for building structured management reports from GL data with reusable templates, row mappings, Excel-driven map imports, preview, export, and board-style presentation utilities.

## Why this rebuild matters

The uploaded package had a valid core idea but suffered from a mixed architecture:

- duplicate controller trees for the same DocType
- partial mismatch between row/column mapping schema and runtime logic
- asset declarations that loaded CSS files as JavaScript
- weak diagnostics and limited setup assistance

This enhanced rebuild focuses on **stability first**, then **practical reporting usability**.

## What is fixed

### 1. Controller compatibility
- Preserved compatibility for legacy imports.
- Standardized `MIS Report Template` runtime to use one canonical controller.
- Removed the `import_map_sheet` resolution issue that caused the AttributeError.

### 2. Hooks and assets
- Cleaned `hooks.py` so CSS and JS are loaded in the correct places.
- Kept Frappe Cloud-friendly packaging.

### 3. Runtime consistency
- Updated the report runner to support the table structure used by `MIS Row Mapping` and `MIS Column Mapping`.
- Added support for:
  - Account rows
  - Account Group rows
  - Formula rows
  - Total rows
  - Sign control
  - Percent / Variance column output

### 4. Better form actions
- Quick Setup
- Import From Excel
- Import MAP Sheet with overwrite option
- Build Default Columns with presets
- Diagnose
- Mapping Summary
- Preview

## Enterprise-oriented enhancements

### Quick Setup
A one-click guided setup that can:
- import workbook layout
- generate management columns
- import MAP sheet
- optionally auto-match accounts by company

### Mapping Summary
Immediately shows:
- total rows
- row types
- unmapped reporting rows
- whether layout exists

### Template Diagnosis
Checks:
- template attachment
- workbook sheet availability
- MAP sheet existence
- row / column mapping presence
- duplicate row keys

### Column presets
Included presets:
- `management`
- `standard`
- `extended`
- `variance`

## Best-fit use cases

This app is most valuable for:
- P&L packs
- cost center MIS
- branch / division reporting
- monthly management accounts
- budget vs actual views
- board summary packs

## Recommended workflow

1. Create **MIS Report Template**
2. Attach the Excel template
3. Run **Quick Setup**
4. Review the generated row mappings
5. Adjust formulas / totals if required
6. Preview the report with company and date range
7. Export the output workbook if needed

## What is still important to know

This rebuild makes the app substantially more useful, but it is still not a complete drag-drop BI platform. It is strongest when used as a **controlled MIS reporting engine** on top of ERPNext accounting data.

For a future v8.1 / v9 roadmap, the highest-value next steps would be:
- drag-drop report designer
- dimension-aware templates per branch / cost center / project
- dashboard tiles directly generated from templates
- AI narrative insights on report variance
- stronger budget integration
- role-based executive report presets

## Installation / upgrade

### Frappe Cloud or bench
```bash
bench --site yoursite migrate
bench --site yoursite clear-cache
bench --site yoursite clear-website-cache
bench build --app alphax_mis_designer
bench restart
```

If old controller behavior persists:
```bash
find apps/alphax_mis_designer -name "__pycache__" -type d -exec rm -rf {} +
bench --site yoursite migrate
bench restart
```

## Version

**8.1.0**

This package is the enterprise-enhanced rebuild prepared from your uploaded source archive.


## New in v8.1.0

- **Seed Financial Rows**: create a starter P&L, Balance Sheet, or Cash Flow row structure.
- **Executive Summary**: evaluate template readiness with a 100-point score and action recommendations.
- **Board Pack Presets**: quicker setup for management columns.
- **Budget Variance Preset**: starter layout for Actual vs Budget style reporting.

## Recommended enterprise use cases

1. Monthly CFO pack
2. Cost center reporting
3. Branch performance review
4. Budget vs actual analysis
5. Excel-based management statement replication
