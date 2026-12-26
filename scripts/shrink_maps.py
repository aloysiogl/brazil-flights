"""Shrink the map outlines: round coordinates to ~1 km and drop unused properties."""

import json
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / 'front-end/data'
FILES = {'ne_50m_admin_0_countries.geojson': ['iso_a3'], 'brazil_states.geojson': ['sigla']}


def ring(points):
    out = []
    for x, y in points:
        point = [round(x, 2), round(y, 2)]
        if not out or out[-1] != point:
            out.append(point)
    # Islands smaller than the rounding collapse; d3 would fill the globe for them.
    return out if len(out) >= 4 else None


def polygon(rings):
    outer, *holes = [ring(r) for r in rings]
    return [outer] + [h for h in holes if h] if outer else None


for name, keep in FILES.items():
    geo = json.loads((DATA / name).read_text())
    for feature in geo['features']:
        feature['properties'] = {k: feature['properties'][k] for k in keep}
        shape = feature['geometry']
        if shape['type'] == 'Polygon':
            shape['coordinates'] = polygon(shape['coordinates'])
        else:
            shape['coordinates'] = [p for p in map(polygon, shape['coordinates']) if p]
        assert shape['coordinates'], (name, feature['properties'])
    (DATA / name).write_text(json.dumps(geo, separators=(',', ':')))
    print(name, (DATA / name).stat().st_size)
