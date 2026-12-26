"""Rebuild the weekly routes table from ANAC's VRA files.

Downloads one CSV per month from ANAC's open data server, applies the same
cleaning rules as the original preprocessing scripts, and writes a single
routes CSV ready to load into BigQuery (see doc/data.md).

    uv run --with pandas scripts/build_routes.py
"""

import json
import re
import subprocess
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'
CACHE = DATA / 'raw' / 'siros'
PARTS = DATA / 'raw' / 'parts'
BASE = 'https://siros.anac.gov.br'
MONTHS = [(y, m) for y in range(2000, 2022) for m in range(1, 13) if (y, m) <= (2021, 8)]

TYPES = {'N': 1, 'C': 2, 'I': 3, 'G': 4, 'X': 5, 'H': 6, 'L': 7, 'R': 8, 'E': 9}
BAD_AIRPORTS = {'0', 'X', 'MUMC', '0GMM', 'XBGR', 'KMIS', 'SBXX', 'SBGE', 'SBSU', 'ABEG',
                'SBEB', 'SBJK', 'SMPJ', 'SBGF', 'KJSU', 'SBGY', 'SARZ', 'ABKP', 'SBVA'}
# Column names changed over the years, so they are matched on their letters only.
COLUMNS = {
    'airline': r'icaoempresa|^sgempresa',
    'type': r'tipo.*linha|cdtipolinha',
    'origin': r'icao.*origem|sgicaoorigem',
    'destination': r'icao.*destino|sgicaodestino',
    'sched_dep': r'partidaprevista',
    'real_dep': r'partidareal',
    'sched_arr': r'chegadaprevista',
    'real_arr': r'chegadareal',
    'status': r'^situa.{0,4}voo$|^situacao$',
}
# ANAC's server publishes June and July 2014 as empty files; the originals survive in the Internet Archive.
ARCHIVE = ('https://web.archive.org/web/{}id_/http://www.anac.gov.br:80/assuntos/dados-e-estatisticas/'
           'percentuais-de-atrasos-e-cancelamentos-2/2014/base_{}2014.csv')
# Its March 2018 file also stops on the 24th, unlike the copy on ANAC's older open data portal.
PORTAL_2018_03 = ('https://sistemas.anac.gov.br/dadosabertos/Voos%20e%20opera%C3%A7%C3%B5es%20a%C3%A9reas/'
                  'Voo%20Regular%20Ativo%20%28VRA%29/2018/03%20-%20Mar%C3%A7o/VRA_20183.csv')
REPLACEMENTS = {(2014, 6): ARCHIVE.format('20190914033113', '06'),
                (2014, 7): ARCHIVE.format('20190915201920', '07'),
                (2018, 3): PORTAL_2018_03}
# Some of those older files lack these columns.
OPTIONAL = {'type', 'sched_dep', 'real_dep', 'sched_arr'}
KEY = ['origin_airport', 'destination_airport', 'date', 'type', 'airline']

AIRPORTS = json.loads((ROOT / 'front-end/data/filtered_airports.json').read_text())
STATES = {a['code']: a['state'] for a in AIRPORTS}
AIRLINES = {a['code'] for a in json.loads((ROOT / 'front-end/data/filtered_airlines.json').read_text())}


def list_files():
    files = {}
    for year in sorted({y for y, _ in MONTHS}):
        url = f'{BASE}/siros/registros/diversos/vra/{year}/'
        html = urllib.request.urlopen(url, timeout=60).read().decode('latin1')
        for href, month in re.findall(rf'HREF="([^"]+VRA_{year}_?(\d{{1,2}})\.csv)"', html, re.I):
            files[year, int(month)] = BASE + href
    missing = [m for m in MONTHS if m not in files]
    if missing:
        raise SystemExit(f'ANAC is missing these months: {missing}')
    return files | REPLACEMENTS


def download(url, path):
    tmp = path.with_suffix('.tmp')
    # ANAC connections often stall, so give up on slow ones and resume.
    for _ in range(20):
        done = subprocess.run(['curl', '-sfL', '-C', '-', '--connect-timeout', '30',
                               '--speed-limit', '10000', '--speed-time', '20',
                               '-o', str(tmp), url]).returncode == 0
        if done:
            tmp.rename(path)
            return
    raise RuntimeError(f'could not download {url}')


def read_csv(path):
    raw = path.read_bytes()
    try:
        raw.decode('utf-8-sig')
        encoding = 'utf-8-sig'
    except UnicodeDecodeError:
        encoding = 'latin1'
    lines = raw.decode(encoding).split('\n', 5)
    # Some files start with a "last updated" line before the header.
    skip = next(i for i, line in enumerate(lines) if max(line.count(';'), line.count(',')) >= 6)
    sep = max(';,\t', key=lines[skip].count)
    df = pd.read_csv(path, sep=sep, encoding=encoding, dtype=str, skiprows=skip,
                     index_col=False, on_bad_lines='warn')
    names = {}
    for column in df.columns:
        letters = re.sub(r'[^a-z]', '', column.lower())
        for name, pattern in COLUMNS.items():
            if name not in names.values() and re.search(pattern, letters):
                names[column] = name
                break
    missing = set(COLUMNS) - set(names.values()) - OPTIONAL
    if missing:
        raise ValueError(f'{path.name}: columns not found {missing} in {list(df.columns)}')
    df = df[list(names)].rename(columns=names)
    df = df.apply(lambda s: s.str.strip(' "'))
    for column in OPTIONAL - set(df.columns):
        df[column] = pd.Series(index=df.index, dtype='str')
    return df


def parse_date(series):
    iso = series.str.match(r'\d{4}-', na=False)
    out = pd.to_datetime(series.where(~iso), format='mixed', dayfirst=True, errors='coerce')
    return out.fillna(pd.to_datetime(series.where(iso), format='mixed', errors='coerce'))


def process(job):
    (year, month), url = job
    path = CACHE / f'{year}_{month:02d}.csv'
    part = PARTS / f'{year}_{month:02d}.csv'
    if part.exists():
        return part
    if not path.exists():
        download(url, path)

    df = read_csv(path)
    total = len(df)
    df = df[df['status'].str.upper().eq('REALIZADO')]
    df = df[df['origin'].isin(STATES.keys() - BAD_AIRPORTS)
            & df['destination'].isin(STATES.keys() - BAD_AIRPORTS)
            & df['airline'].isin(AIRLINES)].copy()
    for column in ['sched_dep', 'real_dep', 'sched_arr', 'real_arr']:
        df[column] = parse_date(df[column])
    df = df[~(df['sched_dep'] > df['sched_arr']) & ~(df['real_dep'] > df['real_arr'])]

    df['origin_state'] = df['origin'].map(STATES)
    df['destination_state'] = df['destination'].map(STATES)
    df = df[df['origin_state'].ne('') | df['destination_state'].ne('')]

    domestic = df['origin_state'].ne('') & df['destination_state'].ne('')
    kind = df['type'].str.upper().map(TYPES).fillna(5).astype(int)
    kind = kind.mask(domestic, kind.replace({3: 1, 4: 2}))
    df['type'] = kind.mask(~domestic, kind.replace({1: 3, 2: 4, 6: 3, 7: 4, 8: 3}))

    date = df['sched_dep'].fillna(df['real_dep']).fillna(df['real_arr'])
    df['date'] = (date - pd.to_timedelta(date.dt.weekday, unit='D')).dt.strftime('%Y-%m-%d')

    minutes = pd.Timedelta('1min')
    duration = (df['real_arr'] - df['real_dep']).fillna(df['sched_arr'] - df['sched_dep'])
    df['duration'] = duration / minutes
    dep_delay = (df['real_dep'] - df['sched_dep']) / minutes
    arr_delay = (df['real_arr'] - df['sched_arr']) / minutes
    df['delay'] = ((arr_delay + dep_delay) / 2).fillna(arr_delay).fillna(dep_delay)

    df = df.dropna(subset=['date']).rename(
        columns={'origin': 'origin_airport', 'destination': 'destination_airport'})
    routes = df.groupby(KEY + ['origin_state', 'destination_state']).agg(
        count=('date', 'size'), duration=('duration', 'sum'), delay=('delay', 'sum'))
    print(f'{year}-{month:02d}: {total} rows, {int(routes["count"].sum())} flights kept', flush=True)
    routes.reset_index().to_csv(part, index=False)
    return part


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    PARTS.mkdir(parents=True, exist_ok=True)
    files = list_files()
    with ProcessPoolExecutor(6) as pool:
        parts = list(pool.map(process, [(m, files[m]) for m in MONTHS]))

    routes = pd.concat(pd.read_csv(p, keep_default_na=False) for p in parts)
    # A week can span two monthly files.
    routes = routes.groupby(KEY + ['origin_state', 'destination_state'], as_index=False).sum()
    # Drop typos in the source such as flights dated 2099.
    routes = routes[routes['date'].between('1999-12-27', '2021-08-31') & (routes['count'] > 0)]
    routes = routes.sort_values('date')
    for column in ['duration', 'delay']:
        routes[column] = routes[column].round().astype('Int64').replace(0, pd.NA)
    routes.to_csv(DATA / 'routes_counts.csv', index=False)
    print(f'{len(routes)} rows, {int(routes["count"].sum())} flights,',
          f'{routes["date"].min()} to {routes["date"].max()}')


if __name__ == '__main__':
    main()
