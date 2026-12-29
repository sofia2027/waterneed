<div align="center">

<img src="https://raw.githubusercontent.com/sofia2027/waterneed/main/docs/media/logo.png" width="120" alt="A drop of water with three people in it. The one in the middle is yellow.">

# waterneed

**How much tap water do the people of a town, a river basin or a country need?**

[![PyPI](https://img.shields.io/pypi/v/waterneed?style=flat-square&label=PyPI&color=1E6FA8)](https://pypi.org/project/waterneed/)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-1E6FA8?style=flat-square)](https://www.python.org/)
[![Licence MIT](https://img.shields.io/badge/licence-MIT-1E6FA8?style=flat-square)](https://github.com/sofia2027/waterneed/blob/main/LICENSE)
[![Open in Colab](https://img.shields.io/badge/Open%20in-Colab-F9AB00?style=flat-square&logo=googlecolab&logoColor=white)](https://colab.research.google.com/github/sofia2027/waterneed/blob/main/notebooks/waterneed.ipynb)

</div>

![Three maps of the towns around Lake Garda in Italy. The first shows where the people live: most of them south of the lake. The second shows the litres per person per day of each town, from about 130 to more than 600. The third shows the result, the water that each town uses per day, as circles.](https://raw.githubusercontent.com/sofia2027/waterneed/main/docs/media/example.png)

The sum is simple: people × litres per person per day. But the litres differ from town to town. Assisi
and Jesolo in Italy each have about 27,000 people. Assisi uses 168 litres a day per resident. Jesolo, a
beach town, uses 577, with the water of its summer guests in it. The average of the country is 217. With
that one number, Assisi comes out about 30% too high, and Jesolo at little more than a third of its real use.

waterneed brings the two together:

- **People:** how many live there, for any place on Earth and any year from 1975 to 2030. They come from
  the population map of the [Global Human Settlement Layer](https://human-settlement.emergency.copernicus.eu/),
  matched to the official counts.
- **Litres:** the official number of the town itself, for 52,524 towns and districts in eight countries.
  Where a town has none, it takes the number of the region or the country, and says so.

Every number keeps its year, its source and what it counts. Every answer comes with a range.

It is made for

- **engineers** who need a first size for a well, a pipe or a treatment plant. Leaks and peak days come on top
- **decision makers** who want to know how many people depend on the water, and how their town compares
- **researchers** who need the official numbers of many towns in one table

**Use isn't always need.** The litres say what people use today. Where water is short or too
expensive, they use less than they need. Canicattì in Sicily has only 52 litres per person per day, and the taps
there [often stay dry](https://www.lindipendente.online/2026/07/09/lagrigentino-nella-morsa-della-crisi-idrica-monta-la-protesta-dei-cittadini/).
So a low number can be a warning, and not a success.

**Never used Python? [Open the notebook in Google Colab](https://colab.research.google.com/github/sofia2027/waterneed/blob/main/notebooks/waterneed.ipynb)** and click ▶ on
each box, from top to bottom. It shows a town, a lake and a river basin, and then does the same for a
place that you choose. A Google account is all you need.

## Try it

```
pip install waterneed
```

```python
import waterneed as wn

need = wn.need("Zakopane", country="Poland")
print(need)
```

```
Zakopane, Poland
24,921 people in 2025: the official count
148.5 litres per person per day: its own number of 2025, homes only
3,701 m³ a day, likely between 3,200 and 4,300
With the average of Poland, 104.8 litres, it would be 2,612 m³.
```

Any area works as well. This box lies around Lake Garda, and is the one in the picture:

```python
need = wn.need(box=(10.50, 45.42, 10.90, 45.92))   # west, south, east, north
print(need)
```

```
Your box (10.5, 45.42, 10.9, 45.92)
302,104 people in 2025, in 65 towns: official counts of 2026, moved to 2025 with the population map
353.3 litres per person per day on average, all tap water, of 2018
64 of 65 towns have their own number (99% of the people). For the other one it's the number of its province.
106,728 m³ a day = 1.24 m³/s, likely between 93,000 and 122,000
With the average of Italy, 216.9 litres, it would be 65,526 m³.
Note: 1 official number is doubtful (below 20 or above 1,000 litres). The number of the province is used instead.
Note: 29 of the towns lie only partly in the area. Only the people inside are counted.
```

And so does a river basin. This is the Arno, loaded with
[pyhydrosheds](https://github.com/sofia2027/pyhydrosheds):

```python
import pyhydrosheds as hs

basin = hs.basins("europe", level=6, bbox=(11.24, 43.76, 11.27, 43.78))   # the basin around Florence
print(wn.need(basin))
```

In this basin, 2.4 million people in 156 towns use 387,161 m³ a day. That is 4.48 m³/s, so you can lay it next to
the flow of the river.

## What you can ask

| you want | you type |
|---|---|
| a town | `wn.need("Zakopane", country="Poland")` |
| a region | `wn.need("Bayern", country="Germany")` |
| a whole country | `wn.need(country="Poland")` |
| any area: west, south, east, north | `wn.need(box=(10.50, 45.42, 10.90, 45.92))` |
| a river basin, or a shape of your own | `wn.need(basin)` |
| another year, from 1975 to 2030 | `wn.need("Zakopane", country="Poland", year=2030)` |
| your own litres | `wn.need("Zakopane", country="Poland", litres=120)` |
| only the people | `wn.people("Zakopane", country="Poland")` |
| the litres of every town | `wn.per_person("Poland")` |
| to look for a place | `wn.find("Orange", country="USA")` |
| to know where the numbers come from | `wn.sources()` |
| to know what to cite | `wn.citation(need)` |

You can ask for single towns in Brazil, France, Italy, Norway, Poland, Portugal and Catalonia. In the United States
it's counties, in Germany districts and large cities, and in some countries regions: [this table](https://github.com/sofia2027/waterneed#countries) tells. All
others have one number for the whole country. There, and anywhere else, a box or a shape gives you the people of any place.

`wn.need("Zakopane, Poland")` in one piece works too, and many names also work in English, such as Munich or Milan. If two
places have the same name, waterneed shows both and asks which one you mean. `region=` or `code=` makes the choice.
If you know only a part of a name, use `find`: for "Garda", it also shows Riva del Garda and Desenzano del Garda.

A shape can be GeoJSON, a shapely shape or a GeoDataFrame in any coordinate system.

## What you get

`print` shows the answer in words. The rest is in here:

| | |
|---|---|
| `need.m3_per_day` | the water, in m³ a day |
| `need.m3_per_second` | the same in m³/s, so that you can lay it next to the flow of a river |
| `need.low`, `need.high` | the range in m³ a day: in about nine of ten cases, the real number lies in it |
| `need.people` | the people |
| `need.litres` | the litres per person per day, on average |
| `need.towns` | the table behind it, one row per town |
| `need.notes` | what you should know, for example that the litres are old |
| `need.to_csv("need.csv")` | saves the table as a file that Excel opens |

`need.towns` is a normal pandas table with these columns:

| column | meaning |
|---|---|
| `code`, `name`, `kind`, `region`, `country` | the town, with its official code |
| `people` | the people of the town who live in your area |
| `count_year` | the year of the official count. Empty if the people come from the map alone |
| `litres` | the litres per person per day |
| `litres_from` | whose number it is: `own`, `region`, `country`, `yours` or `none` |
| `litres_year` | its year |
| `counts` | what it counts: `homes only`, `homes and small businesses` or `all tap water` |
| `m3_per_day` | people × litres |
| `source` | the office that publishes the litres |

```python
need = wn.need(box=(10.50, 45.42, 10.90, 45.92))
need.towns[["name", "people", "litres", "litres_from", "litres_year", "m3_per_day"]].head()
```

```
                  name  people  litres litres_from  litres_year  m3_per_day
0  Desenzano del Garda   28862   330.7         own         2018   9544.6634
1           Bussolengo   20924   251.3         own         2018   5258.2012
2       Riva del Garda   17788   345.0         own         2018   6136.8600
3                 Sona   17061   227.0         own         2018   3872.8470
4           Pescantina   15536   247.7         own         2018   3848.2672
```

## When there is no number

I found an official number for 63 countries, where 38% of all people live. The largest countries without one
are India, Indonesia, Pakistan, Nigeria, Bangladesh and Russia. There waterneed doesn't guess. It gives the
people, and next to them two levels from the
[World Health Organization](https://www.who.int/publications/i/item/9789240015241):

```python
print(wn.need(country="Nigeria"))
```

```
Nigeria
234,273,547 people in 2025: from the population map
waterneed has no official number of litres for Nigeria, so it gives no m³.
The World Health Organization names two levels:
  about 50 litres with one tap at home: 11,713,677 m³ a day
  100 litres or more with several taps: from 23,427,355 m³ a day
With a number of your own: need(country="Nigeria", litres=80)
```

## How good is it?

**One number per country is far off.** Here the number of each town is compared with the average of its country:

| | towns with their own number | half of them are off by more than | one in ten is off by more than |
|---|---|---|---|
| Italy | 7,815 | 27% | 72% |
| Norway | 318 | 26% | 59% |
| Portugal | 307 | 24% | 72% |
| Brazil | 5,092 | 21% | 67% |
| Poland | 2,467 | 19% | 49% |
| France | 32,940 | 17% | 47% |
| United States, by county | 3,185 | 17% | 58% |
| Germany, by district | 400 | 8% | 26% |

**The litres are the official ones.** I compared 320 random towns in eight countries with the original tables.
The largest difference was 1.9 litres, and it comes from rounding. For ten countries I also found an official
average. The one of waterneed is within 2% of it, each time.

**The people in an area are close to the official count.** I drew 194 areas in the same eight countries, each made of 3 to 50
neighbouring towns. Half of the answers were off by 0.2% or less, and nine in ten by 1.1% or less. With the population
map alone, it would have been 4.7% and 14.4%. The largest errors are in small areas right beside a larger town.

**The range holds on average, but not everywhere.** It was learned from real towns: how far a number of the region is
from the one of the town, how much the litres change over the years, how far the map is from the counts. Then each
country was tested with a range learned from the others. When the litres were the unsure part, the real number was
inside in 88 to 91% of the cases. When the people came from the map alone, it was 85% on average, but only 60% in
Portugal and 68% in France. So for a small place in a country without official counts, the range can be too narrow.

[How this was measured, and how to repeat it](https://github.com/sofia2027/waterneed/tree/main/benchmarks)

## How it works

1. **People.** The population map divides the Earth into squares of 100 metres, and says how many people live in
   each. waterneed loads only the pieces that it needs. For areas above 50,000 km² it takes a map with squares of 1 km.
2. **Match.** Where an office counts the people of each town, the squares of the town are raised or lowered until
   their sum is the official count. To move a count to another year, waterneed looks at how the region changes on
   the map, and adds a third of what the town does differently. In tests with old counts from Italy, France and the
   United States, this was closer than the change of the town alone.
3. **Litres.** A table with the official numbers comes with the library, and so does a grid that says which town each
   square kilometre belongs to. A town gets its own number. If it has none, or a doubtful one below 20 or above
   1,000 litres, it gets the average of its region, and then of its country.
4. **Sum.** People × litres for each town, and a range around the total.

## Countries

![Map of the litres of tap water per person per day in Europe. France, Germany, Italy, Norway, Poland and Portugal are mosaics of towns or districts with very different numbers. Spain and Sweden have one number per region, and the other countries one number or none.](https://raw.githubusercontent.com/sofia2027/waterneed/main/docs/media/towns.png)

| | places with a number of their own | year | what it counts | from |
|---|---|---|---|---|
| France | 32,940 of 34,918 municipalities | 2024 | homes and small businesses, per person served | [SISPEA](https://www.services.eaufrance.fr/) |
| Italy | 7,815 of 7,960 municipalities | 2018 | all tap water, per resident | [Istat](https://esploradati.istat.it/databrowser/) |
| Brazil | 5,092 of 5,571 municipalities | 2025 | homes, per connected person | [SINISA](https://www.gov.br/cidades/pt-br/acesso-a-informacao/acoes-e-programas/saneamento/sinisa/resultados-sinisa) |
| United States | 3,185 of 3,223 counties | 2015 | homes, per person served | [U.S. Geological Survey](https://doi.org/10.5066/F7TB15V5) |
| Poland | 2,467 of 2,479 municipalities | 2025 | homes, per connected person | [Statistics Poland](https://bdl.stat.gov.pl/bdl/start) |
| Germany | all 400 districts | 2022 | homes and small businesses, per resident | [BBSR, INKAR](https://www.inkar.de/) |
| Norway | 318 of 357 municipalities | 2025 | homes, per connected person | [Statistics Norway](https://www.ssb.no/en/statbank/table/11787) |
| Portugal | 307 of 308 municipalities | 2023 | all tap water, per resident | [Statistics Portugal](https://www.ine.pt/xurl/ind/0013560) |
| Spain | 18 regions, and 43 counties (comarques) of Catalonia | 2024, 2025 | homes, per resident | [INE](https://www.ine.es/dyngs/Prensa/ESSA2024.htm), [Catalan water agency](https://analisi.transparenciacatalunya.cat/d/2gws-ubmt) |
| Sweden | 21 counties | 2020 | homes, with their own wells and holiday homes, per resident | [Statistics Sweden](https://www.statistikdatabasen.scb.se/pxweb/en/ssd/START__MI__MI0902/) |
| Malaysia | 14 states | 2024 | homes, per resident | [SPAN](https://data.gov.my/data-catalogue/water_consumption) |
| Canada | 13 provinces and territories | 2024 | homes, per person served | [Statistics Canada](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3810027101) |

51 more have one number for the whole country, most of them from
[Eurostat](https://ec.europa.eu/eurostat/databrowser/view/env_wat_cat/default/table?lang=en) and the
[United Nations](https://unstats.un.org/unsd/envstats/qindicators): Albania, Armenia, Australia, Austria,
Azerbaijan, Belarus, Belgium, Bosnia and Herzegovina, Botswana, Bulgaria, Cayman Islands, Chile, China, Costa Rica,
Croatia, Cuba, Czechia, Denmark, Georgia, Greece, Hong Kong, Hungary, Japan, Jordan, Kazakhstan, Kosovo,
Kyrgyzstan, Lithuania, Macau, Malta, Mauritius, Moldova, Monaco, Montenegro, the Netherlands, North Macedonia,
Panama, Romania, Samoa, Serbia, Singapore, Slovenia, South Korea, Suriname, Switzerland, Thailand, Tunisia, Turkey,
the United Arab Emirates, the United Kingdom and Uzbekistan. They count homes only. Japan and South Korea count
all tap water, Japan without its factories.

Does your office publish litres for each town, under open terms? Please
[tell me](https://github.com/sofia2027/waterneed/issues).

## Where it goes wrong

- **Only tap water for people.** Fields, large factories and power stations take their own water, and it isn't in the sum.
- **Leaks.** Water that is lost in the pipes isn't counted. A well or a pump has to bring that as well.
- **Peak days.** The answer is an average day. On a hot summer day people use more.
- **Guests.** The water of tourists is divided by the residents. That's why beach and ski towns have such high numbers.
- **What is counted.** Italy counts all tap water, Poland only homes. So don't compare the litres of two countries.
  The answer says what its numbers count, and warns you when they differ.
- **Own wells.** Where many homes have a well, a number per resident looks too low.
- **Old numbers.** The litres of the United States are of 2015, and Italy's are of 2018. I found nothing newer for each
  town or county. When you ask for another year, the people change, but the litres stay the same.
- **Parts of a town.** The litres are the average of the whole town. Two quarters of the same city can differ a lot.
- **Edges.** For a small area right beside a larger town, the number of people can be 10 to 20% off. And in an area above
  50,000 km² that ends at a coast, about 1% of the people can be missing.
- **The United Kingdom** gets the number of England.
- **Tomorrow.** From 2025 on, the map is a projection. It ends in 2030.

## What it loads

The tables come with the library, 3.6 MB in all, so towns, regions and countries work without internet. A box or a
shape loads its pieces of the population map from the public store of the European Commission. That is usually 1 to 5
MB, and takes a few seconds. A whole continent takes about half a minute. The pieces stay in memory until you close
Python, and nothing is written to your disk.
You need no account and no key.

## Credits

- **People:** the population map GHS-POP R2023A by Marcello Schiavina, Sergio Freire and Kytt MacManus, from the
  Joint Research Centre of the European Commission,
  [doi:10.2905/2FF68A52-5B5B-4A22-8F40-C41DA8332CFE](https://doi.org/10.2905/2FF68A52-5B5B-4A22-8F40-C41DA8332CFE),
  CC BY 4.0.
- **Litres, counts and borders:** the offices of each country. `wn.sources()` lists all of them with the year, the
  address and the terms of use, and `wn.citation(need)` prints the ones behind your answer. The numbers belong to these
  offices, and most of them ask you to name them.
- **Germany:** the litres are from BBSR Bonn 2025, INKAR, and the borders are
  © [BKG](https://gdz.bkg.bund.de/index.php/default/verwaltungsgebiete-1-1-000-000-stand-31-12-vg1000-31-12.html) (2026)
  dl-de/by-2-0, turned into a grid. Both are under the
  [Datenlizenz Deutschland, Namensnennung 2.0](https://www.govdata.de/dl-de/by-2-0).
- **Related work:** [ghsl4u](https://pypi.org/project/ghsl4u/) downloads the population map, and
  [WorldPopPy](https://pypi.org/project/WorldPopPy/) another one.
  [tethys](https://pypi.org/project/tethys-downscaling/) spreads the water use of a country over a coarse grid, for world models.
  [pysimdeum](https://pypi.org/project/pysimdeum/) simulates the taps of a single house.

The code is MIT licensed. This is an unofficial package, not affiliated with the European Commission, the World
Health Organization or any of the offices.

## Development

```
pip install -e ".[test]"
pytest -m "not network"    # offline
pytest -m network          # loads pieces of the real map
```

[How the tables are made](https://github.com/sofia2027/waterneed/tree/main/tools)
