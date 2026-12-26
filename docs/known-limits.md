# Known limits

Where housing-analysis rankings and public sold-comp data fall short.

## Known limits

- Rankings are relative: a percentile says how a listing compares with the others in the same export. Adding or dropping listings moves every score a little.
- Map data: restaurants, groceries, stores and shopping centers come from OpenStreetMap, which misses some places and maps a strip center as its anchor store as often as the center itself. Counting big-box stores fixes the common case; `NOT_SHOPPING` drops a mapped "center" that is not one.
- Flats and townhouses: only the MLS property subtype tells them apart. A listing missing from `unit_type.csv` takes no flat deduction, so an untyped flat ranks as if it were a townhouse.
- Garage counts come from the export as is. A shared parking garage counts as a garage; check what the field means for flats in your area.
- Estimates: rent, upkeep, insurance and tax inputs are yours, and the 200 a month detached upkeep is a placeholder for a local figure.

### Public sold-comp data

- The public transfer records carry price, subdivision, address, city and zip only. There is no sold square footage, bedroom count or year built, so a comp cannot be matched on size. The size adjustment uses the listing's size against the median size of active listings in the same community and type, which is a proxy, and a small house in a neighborhood of large houses looks cheap.
- Attached units (condos and townhomes) are compared with each other when there are too few of one type, and the comp pool can include smaller units than the listing, which makes it look expensive.
- Property type for a sale comes from a parcel layer by address; outside the layer's area the type is unknown and matches any listing type.
- Completeness of the weekly transfer lists is unverified, and non-arm's-length transfers are only filtered by a minimum price.
- A closed-sales export from an MLS (with size, year, lot and days on market) would replace this and is better wherever you can get one.

The full comps method is in METHOD.md.
