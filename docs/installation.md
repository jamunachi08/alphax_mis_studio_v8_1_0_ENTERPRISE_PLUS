# Installation Notes

## Upgrade sequence

1. Replace the old app with this build.
2. Run:

```bash
bench --site yoursite migrate
bench --site yoursite clear-cache
bench build --app alphax_mis_designer
bench restart
```

## Validation

Open any **MIS Report Template** and verify the following buttons exist:
- Import From Excel
- Import MAP Sheet
- Build Default Columns
- Diagnose
- Preview
