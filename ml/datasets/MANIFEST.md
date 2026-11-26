# Dataset manifest

Task M.2. One row per candidate dataset, filled in during the audit described in [DETECTION_PIPELINE.md](../../documentation/technical/DETECTION_PIPELINE.md) section 3.2 steps 1 to 3:

1. Record name, link, license, class list, image count and whether derived weights may be redistributed.
2. Reject datasets whose license forbids this use or whose terms are unclear. Prefer open licenses (for example CC BY).
3. Map each dataset's classes onto the MMSS class registry (`backend/src/models/registry.py`). Merge synonyms. Drop classes that are not needed.

**No dataset has been audited yet. The table has no real rows.**

| Name | Link | License | Classes covered (registry names) | Image count | Redistribution of derived weights allowed | Status |
| --- | --- | --- | --- | --- | --- | --- |

<!--
Rows below show the expected format only. They are EXAMPLE rows with placeholder
values, not real datasets. Do not copy them into the table.

| EXAMPLE-dataset-name | https://example.invalid/dataset | EXAMPLE license name and version | handgun, long_gun | EXAMPLE 0 | EXAMPLE yes/no/unclear | EXAMPLE candidate / use / partial use / rejected (reason) |
| EXAMPLE-other-dataset | https://example.invalid/other | EXAMPLE license name and version | flame, smoke | EXAMPLE 0 | EXAMPLE yes/no/unclear | EXAMPLE candidate / use / partial use / rejected (reason) |
-->

Column notes:

- **License**: exact name and version, copied from the source. Write `unclear` if it is not stated, and set the status to `rejected`.
- **Classes covered**: registry `class_name` values after mapping, not the source's names.
- **Redistribution**: the Docker build downloads derived weights, so this must be `yes` for the dataset to be used.
- **Status**: `candidate`, `use`, `partial use`, or `rejected (reason)`.
- Add a note about people visible in images (privacy) in the status column when relevant.