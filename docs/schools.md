# Schools

How fetch_schools.py scores each listing on its zoned public schools.

## Schools

`fetch_schools.py` scores each listing on the public schools it is zoned for. No school data is shipped with this repo; it is fetched for the configured area when you run the script and written to the git-ignored data folder.

- Zones: each listing's coordinates (from `listing_coords.csv`, never its address) are sent as a point query to the ArcGIS zone layers in `SCHOOL_ZONES`, one per level, and the school name is read from `SCHOOL_ZONE_FIELD`. Answers are cached in `data/raw/school_zones_cache.json`. The Williamson County, TN example uses the City of Franklin planning layers, where the Franklin Special School District appears as one zone per level. For another area, find the district or county GIS service that publishes attendance zones and set the three query URLs.
- Ratings: a state school ratings file at `data/raw/school_ratings.xlsx` or `.csv`, `SCHOOL_RATINGS_FILE`, or downloaded once from `SCHOOL_RATINGS_URL`. Columns are found by header words (school name, district name, letter grade, score), or set with `SCHOOL_COLS`, e.g. `{"school": "School Name", "grade": "Letter Grade"}`. Only rows whose district contains a `SCHOOL_DISTRICTS` entry are used, so a same-named school elsewhere in the state never matches.
- A zone that names a whole district (`SCHOOL_DISTRICT_ZONES`, zone-name text to district-name text) is scored as the mean of that district's rated schools at the level.
- A listing outside the zone layers (another county or city) can take its zoned schools from the listing itself: `data/school_zone_overrides.csv`, columns `mls,district,elementary,middle,high`, with the school names as the ratings file spells them. That listing is rated only against its own district's rows, and, with `SCHOOL_DISTRICTS` set, no other listing sees that district. When the listing gives no schools, use the ones its neighbors on the same street are zoned for and say so in the report.

It writes `data/school_scores.csv`: the zoned school at each level, each one's score from 0 to 1, their mean (`school_score`) and a note on anything missing. Then `SCHOOLS=1` adds school points to the ranking, and `run_scenarios.py` runs the grid with schools both off and on. The formula is in METHOD.md.
