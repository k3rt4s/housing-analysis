# Step-by-step guide

What you need, the step-by-step walk-through for running housing-analysis on a listings export, and what to do when something goes wrong.

Section names quoted in this guide, such as What you supply, Run order, Seller pricing and Settings at a glance, are in the sibling files listed in the README's Documentation section.

### What you need

1. A computer running Windows, macOS or Linux.
2. Python, a free program that runs the tool. Version 3.9 or newer. Nothing else needs installing.
3. Your list of homes as a spreadsheet saved in CSV format (most MLS systems, including Realtracs, export one). The column names it expects are in "What you supply" below; you can rename columns in Excel to match.
4. A Google Maps Platform key, for the rush-hour drive times. This is a paid Google service: it needs a Google Cloud account with billing turned on, and Google charges per request, so check Google's current pricing before your first run. The drive times are the only paid part of the tool. The tool asks for each drive time once and remembers it, so a list of 100 homes is about 200 requests the first time (Google bills each home-to-destination pair inside a request, about 1,200 for 100 homes) and none after that.
5. Your own numbers for the rental math: loan rate, insurance, expected rent in the neighborhoods you are looking at. The example file has placeholders to replace.
6. Optional: which listings are one-level flats and which are townhouses. Only the MLS listing says this (the property subtype, such as Garden Condo, Flat Condo or Townhouse), so you or your agent note it in a small file.

### Step by step

The commands below are typed into a terminal window, a text window where you type a command and press Enter. On Windows, the command to run Python is `py`; on a Mac it is `python3`. The examples use `py`.

1. Install Python from [python.org/downloads](https://www.python.org/downloads/). On Windows, tick "Add python.exe to PATH" on the first screen of the installer.
2. Download this tool: on this page click the green Code button, then Download ZIP. Unzip it somewhere easy, such as your Documents folder.
3. Open a terminal in that folder. On Windows, open the unzipped `housing-analysis` folder in File Explorer, right-click an empty spot and choose Open in Terminal. On a Mac, right-click the folder in Finder and choose New Terminal at Folder.
4. Try it on the sample data first. Make a folder called `data` inside `housing-analysis`, copy `examples/listings.example.csv` into it and rename the copy `listings.csv`, and copy `examples/research_inputs.example.json` into it and rename that copy `research_inputs.json`. Then run:

   ```text
   py src/score_listings.py --phase baseline
   py src/score_listings.py --phase full
   ```

   You should see the ten fictional sample homes listed by deal score and then by cap rate. If you see that, everything is installed correctly.

5. Swap in your own list. Replace `data/listings.csv` with your own export (same name), and edit `data/research_inputs.json` in Notepad or TextEdit with your own loan rates, insurance quotes and rents. Each value has a note saying what it is.
6. Add your Google Maps key. Make a copy of `.env.example` named `.env` and paste your key after `GOOGLE_MAPS_API_KEY=`. Keep this file private; it is never uploaded or printed.
7. Run the full ranking, one line at a time, waiting for each to finish:

   ```text
   py src/score_listings.py --phase baseline
   py src/score_listings.py --phase full
   py src/geocode_listings.py
   py src/fetch_pois.py
   py src/fetch_onramps.py
   py src/rerank_preferences.py
   ```

   The rankings are written to `data/preference_rank_A.csv` and `data/preference_rank_B.csv`. Open them in Excel; the top row is the best match. Run this way, each setting is at its plain default (no garage, yard or flat points); the scenario report in step 10 uses the full set.

8. Optional, for flats: make a file `data/unit_type.csv` with the header `mls,unit_type,source` and one line per listing you know, for example `1234567,flat,listing says Garden Condo`. The type is `flat`, `townhouse` or `detached`. Any listing you leave out takes no flat deduction, so type every listing near the top of the list.
9. Optional, for schools: download your state's school ratings file (in Tennessee, the Department of Education's school letter grades, the school-level spreadsheet), save it as `data/raw/school_ratings.xlsx` (or `.csv`), then run `py src/fetch_schools.py`. It looks up which elementary, middle and high school each home is zoned for and scores them. Nothing about schools comes with the tool; it is fetched for your area when you run this step and stays in your `data` folder.
10. Optional, for sold comps and one home you care about: follow "Run order" and "Scenario matrix" below. The sold-comps step is slow on purpose (it pauses 15 seconds between requests to be polite to the public records site), so leave it running. The report lands in `data/scenario_report.md`, which any text editor opens. If you ran the schools step, the report shows every case with schools counted and without.
11. Optional, to price a home you are selling: put your home in `data/subject.json` (copy `examples/subject.example.json`), do step 10's subject steps so it is ranked with the others, then run `py src/price_my_home.py` with the same settings (see "Seller pricing" below). The report lands in `data/seller_price_report.md`.

The location sources that come set up (parcel maps, the public property-transfer feed, the school zone maps, the I-65 reference and the downtown Franklin and CoolSprings Galleria landmarks) are for Williamson County, Tennessee. For another area, someone comfortable editing settings changes them in `src/config.py`; "Using another area" below lists each one.

### If you use an AI assistant

If you have an AI coding assistant such as Claude Code, open this folder in it and ask it to follow `skills/house-search/SKILL.md`. That file walks the assistant through the setup, the run order and how to explain the results, tells it to ask you for your own numbers rather than guess them, and tells it never to email your agent or anyone else without your yes on that exact message.

### When something goes wrong

- A message starting with `STOP:` names what is missing, for example the Google key or a value in `research_inputs.json`. Fix that one thing and run the same command again.
- `py` is not recognized: Python was installed without "Add python.exe to PATH". Run the installer again and tick it, or use `python` instead of `py`.
- A column error: your export names a column differently. Rename the column header in Excel to the name in the table under "What you supply".
- Drive times look wrong: delete `data/routes_cache.json` and run `rerank_preferences.py` again to ask for them fresh.
- A home scores far from shopping when you know a store is close: the store may be missing from the free map data. Big-box stores count as shopping in the scenario runs (`SHOP_BIGBOX=1`); for a plain `rerank_preferences.py` run, set that switch yourself.
- A flat scores garage points it should not have: the export's garage count is used as is. If it counts a surface space or a shared lot, set `FLAT_NO_GARAGE=1` (see "Settings at a glance").
