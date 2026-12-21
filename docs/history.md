# Shelf Inspector 0.1 archive

The first version used drawn shelves with three positions. It straightened a marked region, showed the original
and straightened views, compared two captures and saved numbered review decisions in SQLite. The brightness
scorer confused glare with empty space. A fitted appearance scorer improved recall on the drawn fixtures and
still missed an occluded gap.

The current app keeps those reproducible fixtures. See the [synthetic results](evaluation.md#synthetic-fixtures)
and [check record](evidence/checks.md) for the preserved figures. The [architecture](architecture.md) covers the
current service, storage and review controls.
