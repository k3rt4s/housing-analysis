# How it works

What housing-analysis does and how each listing score is built.

## What it does

You point it at your own listings export and it ranks every listing for two different houses you might be buying:

- House A, buy to live: the best deal. Money is the 10-year cost per square foot (price plus ten years of HOA and upkeep), or a days-on-market deal score, optionally blended with a 12-month sold-comp check.
- House B, buy to rent: location and return. Money is the cap rate from estimated rent, tax, insurance, HOA, vacancy, maintenance and management.

Both houses then add rush-hour drive time to the nearest interstate on-ramp (less a noise penalty near the road), an errands score (restaurants, groceries, shopping centers and big-box stores), and a looks score from build year, with optional garage, detached-house-and-yard and zoned-school points and an optional deduction for condo flats. The weights differ per house. Every factor, formula and the reason for each is in [METHOD.md](../METHOD.md).

A scenario runner re-ranks everything with comps on and off, HOA in and out, the subject at two prices, schools in and out (when school ratings are present), and one factor switched off at a time, for one subject listing you care about, and writes a report of where that listing lands, with its comps and score worked out.

A seller pricing step runs the ranking in reverse for one home: it holds the home's location and feature points fixed, moves only its price, and reports where buyers would rank it at each price per square foot, beside what the market asks for homes with the same points and what sold comps say. See "Seller pricing" below.

## How a score is built

Each factor is a percentile rank across all candidate listings, 0 to 1, so a score says how a listing compares with the others in the same export, not how good it is in absolute terms. The four base factors and their points out of 100:

| Factor                                      | House A | House B |
| ------------------------------------------- | ------- | ------- |
| Money (10-year cost per sq ft, or cap rate) | 30      | 40      |
| Highway (rush-hour minutes to an on-ramp)   | 27      | 24      |
| Errands (restaurants, groceries, shopping)  | 22      | 20      |
| Looks (build year, or year plus condition)  | 21      | 16      |

Garage, yard and school points are added on top, and the four base weights shrink to make room: each is multiplied by `k = (100 - garage - yard - schools) / 100`. In the scenario base (garage 8, yard 10) k is 0.82, and 0.67 with schools on. Then a listing typed `flat` loses `CONDO_PEN` points:

```text
total = k x (sum of weight x factor score) + garage points x garage score + yard points x yard score
        + school points x school score - flat deduction
```

The garage score is 0 for no garage, 0.5 for one space, 1.0 for two or more, from the export's `GarageSpaces`. A shared parking garage counts as a garage; `FLAT_NO_GARAGE=1` scores flats at 0 where the export's count for them means something else. The yard score is 0.6 for a detached house plus up to 0.4 for lot size, capped at half an acre. Upkeep, noise, errands and comps are spelled out in METHOD.md.
