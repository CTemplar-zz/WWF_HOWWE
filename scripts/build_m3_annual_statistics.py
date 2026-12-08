"""Calculate annual SIMB areas on the ellipsoid's equal-area projection (EPSG:6933).

Split geometry at a 50 km grid for bounded overlays. Dissolve each annual footprint
within each cell, intersect it with ecoregions and the individual protected areas.
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import shapely as s
from pyogrio import raw
from pyproj import Transformer

from build_m3_annual_tiles import YEARS, PORTAL, source, source_modified

ASSETS = PORTAL / 'assets/capas'
CELL = 50000
UNASSIGNED = 'Sin ecorregión asignada'


def read_layer(path, columns):
    info, _, blobs, values = raw.read(str(path), columns=columns)
    transform = Transformer.from_crs(info['crs'], 6933, always_xy=True)
    geom = s.transform(s.from_wkb(blobs), transform.transform, interleaved=False)
    return geom, dict(zip(info['fields'], values))


def valid_parts(geom):
    parts = s.get_parts(geom)
    invalid = ~s.is_valid(parts)
    if invalid.any():
        parts[invalid] = s.make_valid(parts[invalid])
    # make_valid may return nested multipolygons, lines or collections.
    while np.any(np.isin(s.get_type_id(parts), [6, 7])):
        parts = s.get_parts(parts)
    return parts[s.get_type_id(parts) == 3]


class GridLayer:
    def __init__(self, geometries):
        self.geom = geometries
        self.tree = s.STRtree(geometries)

    def fragments(self, box):
        indices = self.tree.query(box)
        if not len(indices):
            return indices, np.array([], dtype=object)
        shapes = self.geom[indices].copy()
        boundary = ~s.covers(box, shapes)
        if boundary.any():
            shapes[boundary] = s.clip_by_rect(shapes[boundary], *box.bounds)
        keep = s.area(shapes) > 0
        shapes = shapes[keep]
        invalid = ~s.is_valid(shapes)
        if invalid.any():
            shapes[invalid] = s.make_valid(shapes[invalid])
        return indices[keep], shapes


def zones_by_cell():
    eco, attr = read_layer(PORTAL / 'assets/downloads/ecoregiones.zip', ['name'])
    ap, codes = read_layer(ASSETS / 'AreasProtegidas_Bolivia.geojson', ['cod_ap'])
    eco_index, ap_index = GridLayer(eco), GridLayer(ap)
    # Build only cells used by the SIMB input bounds.
    west, south, east, north = Transformer.from_crs(4326, 6933, always_xy=True).transform_bounds(
        -70.1, -23.0, -57.1, -9.4)
    zones = []
    for col in range(int(west // CELL), int(east // CELL) + 1):
        for row in range(int(south // CELL), int(north // CELL) + 1):
            box = s.box(col * CELL, row * CELL, (col+1) * CELL, (row+1) * CELL)
            ei, ep = eco_index.fragments(box)
            ai, ap_parts = ap_index.fragments(box)
            zones.append((box, list(zip(attr['name'][ei], ep)), list(zip(codes['cod_ap'][ai], ap_parts))))
    return zones


def intersect(a, b):
    if s.covers(b, a):
        return a
    if s.covers(a, b):
        return b
    return s.intersection(a, b)


def calculate(path, zones, include_ap):
    geom, _ = read_layer(path, [])
    index = GridLayer(valid_parts(geom))
    national, by_ap = defaultdict(float), defaultdict(lambda: defaultdict(float))
    total = 0
    for box, ecosystems, aps in zones:
        _, parts = index.fragments(box)
        if not len(parts):
            continue
        footprint = s.disjoint_subset_union_all(parts)
        area = footprint.area / 10000
        total += area
        allocated = 0
        for name, ecosystem in ecosystems:
            portion = intersect(footprint, ecosystem)
            hectares = portion.area / 10000
            if hectares <= 0:
                continue
            national[name] += hectares
            allocated += hectares
            if include_ap:
                for code, ap in aps:
                    ha = intersect(portion, ap).area / 10000
                    if ha > 0:
                        by_ap[code][name] += ha
        if allocated > area + .01:
            raise ValueError(f'Overlapping ecoregions: {allocated-area:.3f} ha')
        if area - allocated > .000001:
            national[UNASSIGNED] += area - allocated
            if include_ap:
                remainder = s.difference(footprint, s.union_all([p for _, p in ecosystems]))
                for code, ap in aps:
                    ha = intersect(remainder, ap).area / 10000
                    if ha > .000001:
                        by_ap[code][UNASSIGNED] += ha
    if total <= 0 or abs(sum(national.values()) - total) > .1:
        raise ValueError(f'Invalid national total for {path}')
    return dict(national=national, aps=by_ap, total=total)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('work', type=Path)
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    boundary_time = max((PORTAL / 'assets/downloads/ecoregiones.zip').stat().st_mtime,
                        (ASSETS / 'AreasProtegidas_Bolivia.geojson').stat().st_mtime)
    zones = None
    results = {}
    for year in [2024, 2025, 2023, *range(2016, 2023)]:
        checkpoint = args.work / f'stats_{year}.json'
        path = source(args.folder, year)
        if checkpoint.exists() and checkpoint.stat().st_mtime >= max(source_modified(path), boundary_time):
            results[year] = json.loads(checkpoint.read_text(encoding='utf8'))
            continue
        if zones is None:
            zones = zones_by_cell()
        result = calculate(path, zones, year >= 2023)
        results[year] = result
        tmp = checkpoint.with_suffix('.partial')
        tmp.write_text(json.dumps(result, ensure_ascii=False), encoding='utf8')
        tmp.replace(checkpoint)
        print(year, round(result['total'], 2), flush=True)
    names = sorted(set().union(*(r['national'] for r in results.values())))
    national = [dict(ecoregion=name, annual={y:round(results[y]['national'].get(name, 0),4) for y in YEARS}) for name in names]
    historic = (ASSETS / 'geo_deforestation_m3.js').read_text(encoding='utf-8-sig')
    original = json.loads(historic.split('=', 1)[1].strip().rstrip(';'))['rows']
    ap_names = {r['code']: r['name'] for r in original}
    pairs = {(r['code'], r['ecoregion']): r['annual'] for r in original}
    for y in range(2023, 2026):
        for code, eco_areas in results[y]['aps'].items():
            for ecosystem in eco_areas:
                pairs.setdefault((code, ecosystem), {})
    rows = []
    for (code, ecosystem), historic_annual in pairs.items():
        annual = {
            y: round(historic_annual.get(str(y), 0) if y < 2023 else
                     results[y]['aps'].get(code, {}).get(ecosystem, 0), 4)
            for y in YEARS
        }
        rows.append(dict(code=code, name=ap_names[code], ecoregion=ecosystem, annual=annual))
    output = dict(years=list(YEARS), national=national, rows=rows)
    (ASSETS / 'geo_deforestation_m3_annual.js').write_text(
        'window.DEFORESTATION_M3_ANNUAL = '+json.dumps(output, ensure_ascii=False, separators=(',', ':'))+';\n', encoding='utf8')

if __name__ == '__main__':
    main()
