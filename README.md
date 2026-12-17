# wifi-book

A place's WiFi is a number, not a feeling. This keeps the speed tests you run
where you actually sit (download, upload, latency, whether it dropped) and
reports per place what it really gives you: averages, the worst test, the
dropouts, and flags for an upload too weak for a call or a latency too high for
one. So the next working session is planned on your own measurements.

Zero dependencies. Python 3.9+. Single file. Data lives in one JSON store
written with atomic replace.

## The itch

Razorpay's [Fix My Itch](https://razorpay.com/m/fix-my-itch/) initiative
lists (Travel category, itch score 90.5, verified on the live page on
2026-12-17):

> Why is hotel and café WiFi unreliable for travelers?

That list is AI-curated from crowdsourced problems; inclusion is not proof of
market demand. This repo is one small take on one entry. It does not map
networks, measure anything by itself or know a place's WiFi. It keeps your own
tests in one place and does the comparison arithmetic, so "the WiFi was fine"
becomes a number you can check before booking a table or a room.

## What exists already

A dated look at the landscape (2026-12-17): WiFi quality for travellers is a
product category. A web search that day surfaced NetCheck ("find reliable Wi-Fi
anywhere"), wifi.live, isthewifigood.com, Wifi Appy, findfastwifi (measured WiFi
at airports, cafés and flights), comparehotelwifi.com ("compare real hotel
internet speeds before you book"), speed-test apps Speedcheck and SpeedHunt,
WiFi Finder apps with maps, and how-to articles from SmarterTravel and
Free-WiFi-Hotspot. By their titles these measure speeds, crowd-source them, or
show other people's results. None of them was installed or tested for this
note, so this repo does not compare features. It makes no uniqueness claim. It
differs only in scope, as far as their descriptions go: free, offline, one
file, no account, no crowdsourcing, and it keeps your own tests so a place's
pattern over several visits is visible.

## Install

Python 3.9 or newer. No dependencies, nothing to install:

```
curl -O https://raw.githubusercontent.com/mehul82099/wifi-book/main/wifi_book.py
python3 wifi_book.py --help
```

## Commands

Use `--file PATH` before the command to pick the store (default
`wifi-book.json` in the current folder). The store is created by the first
command that writes.

| Command | What it does |
|---|---|
| `place NAME [--city C] [--note T]` | add a place; the id is the name in lowercase with dashes |
| `test PLACE --on D --at HH:MM --down M --up M --dropped yes\|no [--latency MS]` | log one speed test; prints `t1`, `t2`, ... |
| `report --from D --to D [--min-up M] [--max-latency MS] [PLACE]` | per-place averages and flags; read-only |

Rules, all explicit:

- Speeds are Mbps with up to 2 decimals, stored as hundredths. Latency is whole
  milliseconds. A dropout is what you say it was; the tool does not detect one.
- Per place: the number of tests, the average download and upload, the worst
  download, the average latency (tests without a latency are left out of that
  average) and how many tests logged a dropout.
- Places are ordered by average download, fastest first.
- WEAK UPLOAD: average upload below `--min-up` (default 3 Mbps).
- HIGH LATENCY: average latency above `--max-latency` (default 150 ms).
- DROPPED CONNECTION: any test at that place logged a dropout.
- SINGLE TEST: only one test at that place, so it is not a pattern yet.
- Tests dated after `--to` or before `--from` are left out. The tool never
  reads the clock.

## A run

Quoted arguments are shown as typed in a shell; the output is verbatim from a
real run (error text goes to stderr and is shown after the command).

```
$ python3 wifi_book.py place "Blue Tokai" --city Delhi
place blue-tokai: Blue Tokai, Delhi
$ python3 wifi_book.py test "Blue Tokai" --on 2026-12-10 --at 11:30 --down 45 --up 8 --latency 40 --dropped no
test t1 for blue-tokai: down 45.00 Mbps, up 8.00 Mbps on 2026-12-10 11:30
$ python3 wifi_book.py test "Blue Tokai" --on 2026-12-12 --at 17:00 --down 12.5 --up 2.1 --latency 220 --dropped no
test t2 for blue-tokai: down 12.50 Mbps, up 2.10 Mbps on 2026-12-12 17:00
$ python3 wifi_book.py place "Hotel lobby" --city Jaipur
place hotel-lobby: Hotel lobby, Jaipur
$ python3 wifi_book.py test "Hotel lobby" --on 2026-12-11 --at 09:00 --down 20 --up 5 --latency 60 --dropped no
test t3 for hotel-lobby: down 20.00 Mbps, up 5.00 Mbps on 2026-12-11 09:00
$ python3 wifi_book.py place "Airport lounge" --city Mumbai
place airport-lounge: Airport lounge, Mumbai
$ python3 wifi_book.py test "Airport lounge" --on 2026-12-13 --at 19:00 --down 3.2 --up 0.8 --latency 320 --dropped yes
test t4 for airport-lounge: down 3.20 Mbps, up 0.80 Mbps on 2026-12-13 19:00
$ python3 wifi_book.py report --from 2026-12-01 --to 2026-12-15
wifi-book report 2026-12-01 to 2026-12-15
Only what you logged is counted. These are your own speed tests, not a coverage map.

place, tests, average down, average up, worst down, dropouts:
  blue-tokai (Blue Tokai): 2 tests, avg down 28.8 Mbps, avg up 5.1 Mbps, worst 12.50 Mbps, latency 130 ms
  hotel-lobby (Hotel lobby): 1 test, avg down 20.0 Mbps, avg up 5.0 Mbps, worst 20.00 Mbps, latency 60 ms
  airport-lounge (Airport lounge): 1 test, avg down 3.2 Mbps, avg up 0.8 Mbps, worst 3.20 Mbps, latency 320 ms, 1 dropout(s)

flags:
  ! SINGLE TEST: hotel-lobby tested once, so it is not a pattern yet
  ! WEAK UPLOAD: airport-lounge averages 0.8 Mbps up, under 3.00 Mbps
  ! HIGH LATENCY: airport-lounge averages 320 ms, over 150 ms
  ! DROPPED CONNECTION: airport-lounge logged 1 dropout(s)
  ! SINGLE TEST: airport-lounge tested once, so it is not a pattern yet
$ python3 wifi_book.py test "Airport lounge" --on 2026-12-14 --at 10:00 --down -1 --up 1 --dropped no
error: download must be zero or more: '-1'
```

The last command exits with code 2.

## Limits

- It records what you type. It does not run a speed test, detect dropouts, or
  know a place's network.
- One test is one moment. A café at 11 am is not the same at 7 pm, and the
  SINGLE TEST flag exists because of that.
- Your device and its position in the room change the result.
- The thresholds are defaults, not a standard for what a call needs; set them
  for your own work.
- Speeds are in Mbps, latency in ms. No data caps, pricing or coverage.
- Single user, one local file. No sync, no backups, no encryption. Place names,
  cities and notes are stored in plain text in the JSON file.
- Durability is limited to this: the store is written to a temp file and
  swapped in with an atomic replace, so a failed write leaves the old store in
  place. This is tested. Nothing more is claimed.

## Tests

```
python -m unittest -v
```

23 tests, standard library only, no clock or timezone dependence. CI runs on
ubuntu-24.04 and windows-latest with Python 3.9 and 3.13.

## License

MIT. See LICENSE.
