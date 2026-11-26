"""Package the ArcGIS annual and overlay outputs and the supplied AP workbook."""

import argparse
import json
from pathlib import Path
import shutil
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import load_workbook
from pyproj import CRS, Transformer
from shapefile import Reader


PORTAL = Path(__file__).resolve().parents[1]
ANNUAL = 'Deforestacion_Charagua_2016_2025_anual'
OVERLAY = 'Deforestacion_Charagua_2016_2025_filtros'
KEYS = {
    'Guajukaka': 'guajukaka', 'Serranía Irenda': 'irenda', 'Yande Yari': 'yande_yari',
    'Ñembi Guasu': 'nembi_guasu', 'Kaa-iya del Gran Chaco': 'kaa_iya', 'Otuquis': 'otuquis',
}
METRICS = ('total', 'estricta', 'no_estricta', 'solape', 'sin_zonificar')
YEARS = list(range(2016, 2026))


def build_data(gis_folder, workbook_file):
    scopes = json.loads((gis_folder / 'resumen_geometrias.json').read_text(encoding='utf8'))
    reference = {}
    with_workbook = load_workbook(workbook_file, read_only=True, data_only=True)
    try:
        for name, year, *values in with_workbook.worksheets[0].iter_rows(min_row=5, values_only=True):
            if name not in KEYS or year not in YEARS:
                continue
            reference.setdefault(KEYS[name], {})[year] = dict(zip(METRICS, values[:5]))
    finally:
        with_workbook.close()
    assert len(scopes) == 8 and len(reference) == 6
    assert all(sorted(rows) == YEARS for rows in reference.values())
    assert all(sorted(map(int, scope['rows'])) == YEARS for scope in scopes.values())
    order = ['union', 'municipio', *KEYS.values()]
    data = {'years': YEARS, 'scopes': {key: scopes[key] for key in order}, 'reference': reference}
    return 'window.M7_DEFORESTATION=' + json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + ';\n'


def geojson(gis_folder):
    crs = CRS.from_wkt((gis_folder / (OVERLAY + '.prj')).read_text())
    transformer = Transformer.from_crs(crs, 4326, always_xy=True)

    def transform_polygon(polygon):
        projected = []
        for ring in polygon:
            xs, ys = zip(*ring)
            lon, lat = transformer.transform(xs, ys, errcheck=True)
            projected.append([[round(x, 7), round(y, 7)] for x, y in zip(lon, lat)])
        return projected

    with Reader(str(gis_folder / (OVERLAY + '.shp')), encoding='utf8') as reader:
        for item in reader.iterShapeRecords():
            geometry = item.shape.__geo_interface__
            coordinates = geometry['coordinates']
            if geometry['type'] == 'Polygon':
                geometry['coordinates'] = transform_polygon(coordinates)
            elif geometry['type'] == 'MultiPolygon':
                geometry['coordinates'] = [transform_polygon(polygon) for polygon in coordinates]
            else:
                raise ValueError(geometry['type'])
            yield {'type': 'Feature', 'geometry': geometry, 'properties': item.record.as_dict()}


def main(gis_folder, workbook_file):
    data = build_data(gis_folder, workbook_file)
    (PORTAL / 'assets/capas/m7_deforestacion_data.js').write_text(data, encoding='utf8')
    (gis_folder / 'm7_deforestacion_charagua.geojson').write_text(
        json.dumps({'type': 'FeatureCollection', 'features': list(geojson(gis_folder))},
                   ensure_ascii=False, separators=(',', ':')),
        encoding='utf8',
    )
    downloads = PORTAL / 'assets/downloads'
    shutil.copy2(workbook_file, downloads / 'Deforestacion_Charagua_2016_2025_zonificacion.xlsx')
    with ZipFile(downloads / 'Deforestacion_Charagua_2016_2025_capas.zip', 'w', ZIP_DEFLATED) as archive:
        for stem in (ANNUAL, OVERLAY):
            for suffix in ('.shp', '.shx', '.dbf', '.prj', '.cpg'):
                part = gis_folder / (stem + suffix)
                if part.exists() or suffix != '.cpg':
                    archive.write(part, part.name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('gis_folder', type=Path)
    parser.add_argument('workbook', type=Path)
    args = parser.parse_args()
    main(args.gis_folder, args.workbook)
