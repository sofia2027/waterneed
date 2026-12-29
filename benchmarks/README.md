# How good are the numbers?

Measured on 29 December 2026 with waterneed 0.1.0.

An answer is people × litres. So there are two things to check: the litres, and the people. The last part
checks the range that comes with every answer.

"Typically" always means the middle one: half of the towns are closer, and half are further off.

## 1. How much do the towns of a country differ?

If you take the average of the country for each of its towns, you are this far off:

| | towns with their own number | litres of the middle town | nine in ten towns are between | typically off by | one in ten is off by more than |
|---|---|---|---|---|---|
| Italy | 7,815 | 192 | 112 and 463 | 27% | 72% |
| Norway | 318 | 190 | 105 and 407 | 26% | 59% |
| Portugal | 307 | 159 | 88 and 277 | 24% | 72% |
| Brazil | 5,092 | 130 | 73 and 233 | 21% | 67% |
| Poland | 2,467 | 97 | 66 and 182 | 19% | 49% |
| France | 32,940 | 133 | 90 and 211 | 17% | 47% |
| United States, by county | 3,185 | 299 | 170 and 556 | 17% | 58% |
| Germany, by district | 400 | 125 | 93 and 155 | 8% | 26% |

Don't compare the countries with each other. Italy and Portugal count all tap water, France and Germany homes and
small businesses, and the others homes only.

Repeat it: `python benchmarks/how_far_off.py`. It needs only the library, installed with `pip install waterneed`.

## 2. Are the litres the official ones?

Two rounds with 20 random towns in each of the eight countries, 320 in all. Each number was read again from the office,
in another way than the one that made the table: a single question for each town, or the volume and the people instead
of the finished number.

| | largest difference |
|---|---|
| Norway, Portugal | 0.0 litres |
| Brazil, France, Germany, Italy, Poland | 0.1 litres, from rounding |
| United States | 1.9 litres, because the table is in whole gallons |

13 of the 320 towns have no number in waterneed. For 12 of them, the office has none either. The other one is Guapimirim in
Brazil: its office gives the water and the people, but leaves the finished number empty, and so does waterneed.

Repeat it: `python tools/check_towns.py 1`, and again with `2`.

**Do the towns add up?** For ten countries there is an official average, or an official total to work it out from:

| | official | waterneed | difference |
|---|---|---|---|
| Poland, 2025 | 105.5 | 104.7 | -0.8% |
| Norway, 2025 | 163.0 | 165.9 | +1.8% |
| Portugal, 2023 | 177.8 | 180.8 | +1.7% |
| Brazil, 2025 | 142.6 | 141.0 | -1.1% |
| United States, 2015 | 312.1 | 309.7 | -0.8% |
| Italy, 2018 | 217.5 | 216.9 | -0.3% |
| France, 2024 | 141.1 | 143.4 | +1.6% |
| Germany, 2022 | 126 | 125.4 | -0.5% |
| Spain, 2024 | 128 | 130.1 | +1.6% |
| Canada, 2024 | 205 | 205.2 | +0.1% |

They can't be equal. The offices divide by the people who are connected to the network, and waterneed by all people of
the town. And towns without a number get the one of their region.

Repeat it: `python tools/check_totals.py`.

## 3. Are the people right?

For a whole town, waterneed gives the official count, moved to your year if needed. For any other area it matches the
population map to the counts. To test that, 194 areas were drawn at random in the eight countries. Each is made of 3
to 50 towns that lie next to each other, so the official count is known. The smallest has 413 people and the largest
13.5 million. Only the outline went into the library, like a shape of your own.

| | areas | typically off by | nine in ten within | largest | the map alone, typically | nine in ten within |
|---|---|---|---|---|---|---|
| Poland | 25 | 0.3% | 1.0% | 2.3% | 9.6% | 14.9% |
| Italy | 20 | 0.8% | 5.4% | 5.9% | 6.4% | 10.8% |
| France | 25 | 0.7% | 5.3% | 16.2% | 5.8% | 15.0% |
| Brazil | 25 | 0.1% | 0.5% | 2.8% | 4.0% | 16.1% |
| United States | 24 | 0.2% | 0.6% | 1.0% | 3.2% | 7.4% |
| Germany | 25 | 0.1% | 0.2% | 0.6% | 2.0% | 3.6% |
| Norway | 25 | 0.0% | 0.2% | 0.8% | 2.9% | 7.5% |
| Portugal | 25 | 0.2% | 0.8% | 1.4% | 11.8% | 17.5% |
| **All** | 194 | **0.2%** | **1.1%** | 16.2% | 4.7% | 14.4% |

The largest error, 16.2%, is in an area of three French villages with 413 people. The next one, 14%, lies right beside
Le Puy-en-Velay. waterneed knows for each square of 1 km which town it belongs to. Where the border runs through
such a square, some people of the larger town are counted in the smaller one.

**At the coast.** This check also found a mistake while the library was made. A square of 1 km at the shoreline is partly
sea, and all its people live on the rest. So an area that ends at the shoreline lost some of them: 4.5% in Calabria, and
21% in the small town of Cirò Marina. Since then, areas up to 50,000 km² are counted with squares of 100 metres, and it is
0.4% and 0.7%. Larger areas still use squares of 1 km. If their outline follows a coast, about 1% can be missing.

Repeat it: `python tools/check_areas.py 2 25`.

**Counts of another year.** Most counts are of 2024 to 2026. If you ask for another year, waterneed has to move them.
Four ways were tested with old and newer counts of the same towns. The first number is how far off the count typically
is, and nine in ten towns are within the second one.

| | towns | left as it is | with the change of the region on the map | region, and a third of what the town does differently | with the change of the town on the map |
|---|---|---|---|---|---|
| Italy, 2019 to 2026 | 7,853 | 3.8%, 12% | 3.2%, 9% | **3.1%, 9%** | 3.6%, 9% |
| United States, 2021 to 2025 | 3,133 | 2.2%, 7% | 2.3%, 7% | **2.3%, 7%** | 2.5%, 8% |
| France, 2025 to 2015 | 34,843 | 6.5%, 18% | 6.1%, 18% | **6.3%, 18%** | 8.5%, 24% |
| France, 2025 to 1990 | 34,842 | 21.3%, 71% | 17.1%, 49% | **12.2%, 35%** | 17.3%, 48% |

waterneed uses the third way. It isn't the best in every row, but it is the only one that is good in all of them.
As a formula: new count = old count × R × (T / R)^(1/3). R is the change of the region, and T the change of the town.

Repeat it: `python tools/check_moves.py`.

## 4. Does the range hold?

"Likely between 3,200 and 4,300" means: in nine of ten cases like this one, the real number is inside. Four things can
make an answer wrong. How much each of them matters was measured with official numbers:

| what can be wrong | measured with | 1,000 people | 100,000 people | 3 million people |
|---|---|---|---|---|
| **age:** the litres are of another year | the same town in two years, 7 countries | -27% to +36% | -11% to +12% | -6% to +7% |
| **area:** the number of a region or a country stands for a town | towns and groups of towns against the average around them, 12 countries | -46% to +153% | -34% to +41% | -31% to +39% |
| **map:** the people come from the map alone | the map against the official count, 9 countries | -27% to +28% | -12% to +20% | -10% to +12% |
| **moved:** the count is of another year | old counts against newer ones, 3 countries | -4% to +4% | -2% to +2% | -1% to +1% |

The numbers for age and moved are for one year. For more years they grow with years^0.31 and years^0.65. An answer
takes the reasons that apply to it, and adds them up as the square root of the sum of their squares. In a large area,
errors in different regions partly cancel each other out. Errors within one region don't, and waterneed takes that
into account.

To see if that works, each country was left out once. Its towns were tested with a range that was learned from the other
countries only. The table says how many percent of the real numbers were inside. It should be 90.

| | number of the country | number of the region | 20 towns, half of them without a number | litres of another year | people from the map alone | moved count |
|---|---|---|---|---|---|---|
| Brazil | 84 | 89 | 88 | | 88 | |
| Germany | 100 | 100 | 100 | 96 | 100 | |
| Spain (Catalonia) | | | | 99 | 86 | |
| France | 96 | 96 | 98 | 93 | 68 | 97 |
| Italy | 84 | 86 | 90 | 80 | 88 | 97 |
| Norway | 81 | 84 | 88 | 82 | 99 | |
| Poland | 92 | 94 | 96 | 96 | 90 | |
| Portugal | 82 | 87 | 74 | 89 | 60 | |
| United States | 85 | 92 | 91 | | 89 | 84 |
| **Average** | **88** | **91** | **91** | **91** | **85** | **93** |

So on average the range does what it says, but not in every country. The weak spot is people from the map alone. In Portugal,
the map shows too few people nearly everywhere, 10% in the middle town. In France, it is often wrong for small villages,
in both directions. So for a place in a country without official counts, the range is a guide and not a promise.

The range knows nothing about leaks, peak days or guests. And if you give litres of your own, it is only about the people.

Repeat it: `python tools/make_ranges.py check`.

## What you need to repeat this

The first check runs with the library alone. For the others you need the files of the offices, about 0.5 GB.
[tools](../tools) says how to load them. The offices correct their numbers now and then, so the results will not be
exactly the same.
