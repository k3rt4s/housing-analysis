Public research behind the base weights for the money, highway, errands and looks factors, with what each source supports and what it does not.

# Preference weights research

"Read" means the source's text was opened and the figure taken from it. "Snippet only" means the number came from a search-result summary and is unverified.

## Read directly

- Cohen and Schaffner 2021, UConn working paper (German A38 Autobahn, 24,845 listings):
  - Each 1,000 seconds more drive to an exit lowers price 11.6% to 13.4%, about 0.7% to 0.8% per minute (a conversion, not the paper's own figure).
  - Inside a 15-minute drive of an exit, price is +14%.
  - Inside 2,000 m of the highway, the effect is negative.
  - The setting is rural.
- Ahlfeldt and Holman 2018, Economic Journal: a 1 SD gain in distinctive design goes with +6.6%. Sample: English conservation areas.
- Coulson, Morris, Neill 2015, Brookings, "Are New Homes Special?" (Las Vegas, 800,000 sales): depreciation is about 1% a year, and the new-home premium is 17% to 25% when new supply is low.
- Glaeser, Kincaid, Naik 2018, NBER w25174 (Boston): a 1 SD gain in visual appearance goes with +0.16 log points. The abstract reports no extra appearance depreciation in rentals.
- Goldszmidt et al. 2020, NBER w28208: value of time is about $19 an hour, 75% of the mean after-tax wage. Measured as wait time.
- Gupta, Van Nieuwerburgh, Kontokosta 2020, NBER w26789: the Second Avenue Subway raised nearby prices 8%, through shorter commutes.
- Couture and Handbury 2017, NBER w24084: restaurants and nightlife explain more than 40% of young graduates' move toward city centers.
- Redfin 2016: one Walk Score point is worth about 0.9% of price (1.7% in Atlanta). The effect is convex.
- Stutzer and Frey, IZA DP 1278 (2004), German panel:
  - One SD (19 minutes) more one-way commute lowers life satisfaction 0.12 points on a 0 to 10 scale, about a fifth of the effect of becoming unemployed.
  - The fixed-effects estimate is 0.064.
  - Commuters are not fully compensated by pay or housing.
  - The burden is quadratic, reaching zero at about 117 minutes.
  - The paper gives no dollar figure.
- Kahneman et al. 2004, Science: commuting is among the least enjoyable activities, scoring 2.86 on the enjoyment scale against 3.90 for relaxing with friends. Sample: 909 employed women.
- Harvard JCHS, America's Rental Housing 2024:
  - Movers' top reasons were a new job or a better home, 14% each.
  - Renters trade longer commutes or fewer amenities for lower cost.
- Glaeser, Kolko, Saiz (Consumer City): amenity demand, directional only.
- Gyourko and McCulloch, NBER w33078: 100 more houses within 500 m lowers value 1% to 2%.

## Snippet only, unverified

- Noise review: about 0.4% of value per dB.
- Amsterdam study: the highway access value peaks at about 4 to 5 km.
- Allen et al. 2015 (Orlando, as cited within Cohen and Schaffner): homes adjacent to the highway sell for 4% less.

## Weights (judgment anchored to the findings above)

| Factor                    | House B, rental | House A, owner-occupied | First pass |
| ------------------------- | --------------- | ----------------------- | ---------- |
| Return or deal            | 40              | 30                      | 40 / 30    |
| Highway access in traffic | 24              | 27                      | 22 / 25    |
| Shopping and dining       | 20              | 22                      | 20 / 22    |
| Looks                     | 16              | 21                      | 18 / 23    |

Why the weights changed from the first pass:

- Highway access rose 2 points for each house. Cohen and Schaffner's drive-time effect is the largest single factor read.
- Looks fell 2 points for each house. The design premiums are confounded with build year and quality.

## Functional forms

- Highway: a linear penalty per peak drive minute to the nearest ramp, about 0.75% of value per minute as a scale anchor. Add a noise penalty inside 0.25 mi of the highway that fades out by 0.5 mi.
- Dining and shops: distance decay over 0 to 2 mi, steepest inside 0.5 mi, with the count capped.
- Looks: a 1 to 5 score. Until photo ratings exist, use build-year bins: new or 1 to 2 years carries a large premium, then about 1% a year.

The code turns these into percentile ranks rather than the dollar-per-minute forms above; see [METHOD.md](METHOD.md).
