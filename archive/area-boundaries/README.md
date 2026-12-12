# Area Boundaries (archived)

Archived 2026-12-11 at v1.2.1, at Aaron's request: removed from the ribbon, code kept so it can come back.

pyRevit doesn't load anything under `archive/` (it only loads `FlyLowBeTools.tab/`, `lib/` and `startup.py`), and the root `conftest.py` keeps pytest out of it.

The folders here mirror where each file lived:

| Here | Was |
| --- | --- |
| `FlyLowBeTools.tab/Areas.panel/Area Boundaries.pulldown/` | same path at the repo root |
| `lib/flylow_areas/` | `lib/flylow_areas/` |
| `tests/area_boundaries/` | `tests/area_boundaries/` |
| `docs/area-boundaries.md` | `docs/area-boundaries.md` |
| `dev/make_area_boundaries_icons.py` | `dev/make_area_boundaries_icons.py` |

History that stays in place: `docs/capabilities/revit-areas.md` and the 2026.12.03 Area Boundaries handoffs in `docs/handoffs/`.

## Bring it back

1. `git mv` each folder above back to its old path.
2. Add `- Area Boundaries` back to `FlyLowBeTools.tab/Areas.panel/bundle.yaml` (it was first, before ColorSchemeCopy).
3. Put its row back in the README tool table and its lines in the README layout.
4. Bring it in line with docs/ui-standards.md and docs/ux-standards.md, which moved on after it was archived.
5. Run `python3 -m pytest` and click **FlyLow → Update & Reload**.
