# How the tables are made

waterneed comes with five tables in `src/waterneed/data`:

| file | what is in it |
|---|---|
| `places.csv.xz` | all countries, regions and towns: name, code, litres, people, and the place around it |
| `squares.npz` | which of these places each square of 1 km belongs to |
| `on_map.npz` | how many people the population map shows in each place, for every map from 1975 to 2030 |
| `ranges.csv` | how far off an answer can be |
| `sources.csv` | every source with its address and its terms of use, written by hand |

The scripts here make the first four from the files of the offices. You only need them to renew the tables, or to
check them.

```
pip install -e ".[test]" matplotlib openpyxl pyarrow rasterio xlrd
```

Run them in this order. All of them write to `build`, about 0.8 GB in the end, and use what is there already.

| | makes | seconds |
|---|---|---|
| `python tools/fetch.py` | the files of the offices, 0.5 GB | |
| `python tools/tables.py` | one table per country with towns | 30 |
| `python tools/regions.py` | Spain, Sweden, Canada and Malaysia | 2 |
| `python tools/countries.py` | the countries with one number | 4 |
| `python tools/borders.py` | the borders of the towns, on the projection of the population map | 40 |
| `python tools/make_places.py` | `build/places.csv` | 6 |
| `python tools/make_squares.py` | `squares.npz` | 60 |
| `python tools/match_people.py 2025` | the people per place on one map. Repeat it for 1975, 1980 and so on up to 2030 | 120 |
| `python tools/match_people.py` | `on_map.npz` and `places.csv.xz` | 4 |
| `python tools/years.py` | the litres of earlier years, to learn how much they change | 16 |
| `python tools/make_ranges.py` | `ranges.csv` | 21 |

These are the seconds on a laptop when the files are there. The first time, the scripts also ask some offices for a table
of their own, and that takes longer.

Some numbers are read by hand from a page or a PDF, because there is no table: China, Japan, Singapore, South Korea and the
United Kingdom, at the top of `countries.py`.

Then check the result. [The page about the checks](../benchmarks) says what each of them does.

```
python tools/check_towns.py 1
python tools/check_totals.py
python tools/check_areas.py 2 25
python tools/check_moves.py
python tools/make_ranges.py check
```

`python tools/pictures.py garda` and `python tools/pictures.py europe` draw the pictures of the guide.

## Rules for the numbers

- Only official numbers, or numbers that follow from two official ones: a volume and the people who used it.
- Nothing is corrected. A number below 20 or above 1,000 litres stays in the table, but isn't used.
- A country is only added if its terms allow others to pass the numbers on, also commercially.
- `countries.py` says what a number of Eurostat or the United Nations has to pass before it is used.
