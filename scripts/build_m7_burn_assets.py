"""Make the annual SIG layer and map tiles for MapBiomas burns in Charagua."""

import argparse
import io
import json
import math
from pathlib import Path
import shutil
from zipfile import ZIP_DEFLATED, ZipFile

import mercantile
import numpy as np
from openpyxl import load_workbook
from PIL import Image
from pmtiles.tile import Compression, TileType, zxy_to_tileid
from pmtiles.writer import Writer
import rasterio as rio
from rasterio.enums import Resampling
from rasterio.features import rasterize, shapes
from rasterio.transform import from_origin
from rasterio.warp import reproject, transform_bounds, transform_geom
from rasterio.windows import Window
import shapefile


PORTAL = Path(__file__).resolve().parents[1]
UTM = 'EPSG:32720'
WGS = 'EPSG:4326'
YEARS = range(2015, 2026)
AREAS = {
    'Guajukaka': 2, 'Serranía Irenda': 4, 'Yande Yari': 8,
    'Ñembi Guasu': 16, 'Kaa-iya del Gran Chaco': 32, 'Otuquis': 64,
}
STEM = 'Quemas_Charagua_2015_2025'
MAX_ZOOM = 12


def load_geometry(file, field=None):
    with shapefile.Reader(str(file), encoding='utf8') as reader:
        items = [(r.record[field] if field else None, r.shape.__geo_interface__)
                 for r in reader.iterShapeRecords()
                 if not field or r.record[field] in AREAS]
    crs = file.with_suffix('.prj').read_text()
    return [(name, transform_geom(crs, UTM, geom)) for name, geom in items]


def save_limits(items):
    data = {'type': 'FeatureCollection', 'features': [
        {'type': 'Feature', 'properties': {'nombre_ap': name},
         'geometry': transform_geom(UTM, WGS, geom, precision=7)}
        for name, geom in items
    ]}
    (PORTAL / 'assets/capas/m7_limites_aps.geojson').write_text(
        json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf8')


def workbook_data(source):
    workbook = load_workbook(source, read_only=True, data_only=True)
    scopes, names, detail = {}, {}, {}
    try:
        for name, scope, year, total, forest, other in workbook.worksheets[0].iter_rows(min_row=5, values_only=True):
            if year not in YEARS:
                continue
            if name in AREAS:
                include = AREAS[name] | (1 if scope == 'AP dentro de Charagua' else 0)
                exclude = 0
                label = f'{name} · dentro del municipio' if include & 1 else f'{name} · AP completa'
            else:
                include, exclude, label = 1, (126 if name=='Charagua fuera de AP' else 0), name
            require_ap = name == 'Charagua dentro de AP'
            key = f'{include}-{exclude}-{int(require_ap)}'
            names[(name, scope)] = key
            record = scopes.setdefault(key, dict(name=label, include=include, exclude=exclude,
                                                  requireAP=require_ap, rows={}, detail={}))
            record['rows'][year] = dict(total=total, bosque=forest, no_bosque=other,
                                        sin_clase=max(0, round(total - forest - other, 8)))
        for name, scope, code, label, group, *values in workbook.worksheets[1].iter_rows(min_row=5, values_only=True):
            if (name, scope) not in names or not isinstance(code, int):
                continue
            key = names[name, scope]
            metric = {'Bosque':'bosque', 'No bosque':'no_bosque', 'Sin clase observada':'sin_clase'}[group]
            detail[code] = dict(label=label, group=metric)
            scopes[key]['detail'][code] = dict(zip(YEARS, values))
    finally:
        workbook.close()
    assert len(scopes)==15 and all(len(r['rows'])==11 for r in scopes.values())
    return dict(scopes=scopes, years=list(YEARS), coverage=detail)


def annual_and_filters(root, out, items, municipality):
    burns = root / 'Quemas/MapBiomas_Quemas_CapasCharagua_2015_2025_Mosaico.tif'
    land = root / 'Quemas/MapBiomas_Cobertura_C4_CapasCharagua_2015_2025_Mosaico.tif'
    raster = out / (STEM + '_filtros.tif')
    annual = out / (STEM + '_anual.shp')
    with rio.open(burns) as fire, rio.open(land) as cover:
        assert fire.descriptions == tuple(f'burned_area_{y}' for y in YEARS)
        assert cover.descriptions == tuple(f'classification_{y}' for y in YEARS)
        left, bottom, right, top = transform_bounds(fire.crs, UTM, *fire.bounds, densify_pts=21)
        left, bottom = [math.floor(v/30)*30 for v in (left,bottom)]
        right, top = [math.ceil(v/30)*30 for v in (right,top)]
        width, height = int((right-left)/30), int((top-bottom)/30)
        transform = from_origin(left,top,30,30)
        shape=(height,width)
        codes=np.zeros(shape,dtype=np.uint8)
        geom_options=dict(out_shape=shape, transform=transform, dtype='uint8')
        codes |= rasterize([(municipality,1)], **geom_options)
        for name in AREAS:
            codes |= rasterize([(geom, AREAS[name]) for ap,geom in items if ap==name], **geom_options)
        warp_options=dict(dst_crs=UTM,dst_transform=transform,dst_nodata=255,
                          resampling=Resampling.nearest,warp_mem_limit=96,num_threads=2)
        profile=dict(driver='GTiff',width=width,height=height,crs=UTM,transform=transform,
                     tiled=True,blockxsize=256,blockysize=256,compress='deflate',
                     dtype='uint16',count=11,nodata=0,bigtiff='IF_SAFER')
        with (rio.open(raster,'w',**profile) as dst,
              shapefile.Writer(str(annual),shapeType=shapefile.POLYGON) as writer):
            writer.field('ANIO','N',4)
            writer.field('AREA_HA','N',17,2)
            writer.field('PIX_30M','N',12)
            for band,year in enumerate(YEARS,1):
                raw=np.empty(shape,dtype=np.uint8)
                reproject(rio.band(fire,band),raw,**warp_options)
                burned=(raw==1)
                burned &= codes!=0
                pixels=int(np.count_nonzero(burned))
                assert pixels,year
                reproject(rio.band(cover,band),raw,**warp_options)
                packed=np.zeros(shape,dtype=np.uint16)
                packed[burned]=(codes[burned].astype(np.uint16)<<8)|raw[burned]
                dst.write(packed,band)
                dst.set_band_description(band,str(year))
                del packed, raw
                binary=burned.view(np.uint8)
                rings=[]
                for geom,_ in shapes(binary,mask=burned,transform=transform):
                    for i,ring in enumerate(geom['coordinates']):
                        # Shapefile exterior rings are clockwise; holes are counterclockwise.
                        signed=sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(ring,ring[1:]))
                        rings.append(ring if (signed<0)==(i==0) else ring[::-1])
                writer.poly(rings)
                writer.record(year,pixels*.09,pixels)
                print(year,pixels,len(rings),flush=True)
            dst.update_tags(encoding='value = 256 * membership + MapBiomas C4 code',
                            membership='1 municipio; 2 Guajukaka; 4 Irenda; 8 Yande Yari; 16 Nembi Guasu; 32 Kaa-Iya; 64 Otuquis')
    annual.with_suffix('.prj').write_text(rio.crs.CRS.from_string(UTM).to_wkt(version='WKT1_ESRI'))
    return raster,annual


def pack_tiles(raster, years=YEARS, tile_dir=PORTAL/'assets/tiles/m7_quemas', title='Quemas'):
    tile_dir.mkdir(parents=True,exist_ok=True)
    with rio.open(raster) as source:
        bounds=transform_bounds(source.crs,WGS,*source.bounds)
        west,south,east,north=bounds
        tile_header=dict(tile_compression=Compression.NONE,tile_type=TileType.PNG,
                         min_lon_e7=round(west*1e7),min_lat_e7=round(south*1e7),
                         max_lon_e7=round(east*1e7),max_lat_e7=round(north*1e7),
                         center_lon_e7=round((west+east)*5e6),center_lat_e7=round((south+north)*5e6),
                         center_zoom=8)
        native=list(mercantile.tiles(*bounds,[MAX_ZOOM]))
        x0,x1=min(t.x for t in native),max(t.x for t in native)
        y0,y1=min(t.y for t in native),max(t.y for t in native)
        b=mercantile.xy_bounds(x0,y0,MAX_ZOOM)
        px=(b.right-b.left)/256
        tile_list=sorted(mercantile.tiles(*bounds,range(MAX_ZOOM+1)),
                         key=lambda tile:zxy_to_tileid(tile.z,tile.x,tile.y))
        indices=np.arange(256)
        for band,year in enumerate(years,1):
            count=0
            # Reproject once. Coarser zooms sample the native Mercator grid by nearest neighbor.
            web=np.zeros(((y1-y0+1)*256,(x1-x0+1)*256),dtype=np.uint16)
            reproject(rio.band(source,band),web,dst_crs='EPSG:3857',
                      dst_transform=from_origin(b.left,b.top,px,px),dst_nodata=0,
                      resampling=Resampling.nearest,warp_mem_limit=96,num_threads=2)
            with (tile_dir/f'{year}.pmtiles').open('wb') as file:
                writer=Writer(file)
                for tile in tile_list:
                    step=1<<(MAX_ZOOM-tile.z)
                    if step==1:
                        x,y=(tile.x-x0)*256,(tile.y-y0)*256
                        values=web[y:y+256,x:x+256]
                    else:
                        offset=indices*step+step//2
                        x=offset+(tile.x*step-x0)*256
                        y=offset+(tile.y*step-y0)*256
                        cols,rows=(x>=0)&(x<web.shape[1]),(y>=0)&(y<web.shape[0])
                        values=np.zeros((256,256),dtype=np.uint16)
                        values[np.ix_(rows,cols)]=web[np.ix_(y[rows],x[cols])]
                    burned=values!=0
                    if not burned.any():
                        continue
                    rgb=np.zeros((256,256,4),np.uint8)
                    rgb[:,:,0]=values&255
                    rgb[:,:,1]=values>>8
                    rgb[:,:,3]=burned.astype(np.uint8)*255
                    buf=io.BytesIO()
                    Image.fromarray(rgb).save(buf,format='PNG',compress_level=4)
                    writer.write_tile(zxy_to_tileid(tile.z,tile.x,tile.y),buf.getvalue())
                    count+=1
                assert count,year
                writer.finalize(tile_header.copy(),dict(name=f'{title} {year}',bounds=list(bounds)))
            del web
            print(f'{year}: {count} tiles',flush=True)
    return bounds


def add_map_surfaces(data, raster):
    union = dict(name='Unión territorial de Charagua',include=0,exclude=0,requireAP=False,rows={},detail={})
    data['scopes'] = {'union': union, **data['scopes']}
    membership = np.arange(128 * 256) >> 8
    forest = [1,3,4,6]
    unknown = [0,27,255]
    with rio.open(raster) as source:
        data['bounds'] = transform_bounds(source.crs,WGS,*source.bounds)
        for band,year in enumerate(YEARS,1):
            histogram = np.zeros(128*256,dtype=np.int64)
            for y in range(0,source.height,256):
                window = Window(0,y,source.width,min(256,source.height-y))
                pixels = source.read(band,window=window)
                histogram += np.bincount(pixels.ravel(),minlength=128*256)
            histogram[0] = 0
            for key,scope in data['scopes'].items():
                includes,excludes = scope['include'],scope['exclude']
                valid = ((membership&includes)==includes)&((membership&excludes)==0)
                if scope['requireAP']:
                    valid &= (membership&126)!=0
                by_code = (histogram * valid).reshape((128,256)).sum(axis=0)
                total, wood, unobserved = by_code.sum(), by_code[forest].sum(), by_code[unknown].sum()
                scope.setdefault('mapRows',{})[year] = {
                    'total':round(float(total)*.09,2), 'bosque':round(float(wood)*.09,2),
                    'no_bosque':round(float(total-wood-unobserved)*.09,2),
                    'sin_clase':round(float(unobserved)*.09,2),
                }
                for code in np.flatnonzero(by_code):
                    code = int(code)
                    if code in data['coverage']:
                        scope.setdefault('mapDetail',{}).setdefault(code,{})[year] = round(float(by_code[code])*.09,2)


def write_web_data(data):
    (PORTAL/'assets/capas/m7_quemas_data.js').write_text(
        'window.M7_BURNS='+json.dumps(data,ensure_ascii=False,indent=2)+';\n',encoding='utf8')


def write_overlay(raster, output):
    """Export burned polygons with attributes for geographic and coverage filters."""
    fields = ['MUNICIPIO','GUAJUKAKA','IRENDA','YANDE_YARI','NEMBI','KAA_IYA','OTUQUIS']
    with rio.open(raster) as source, shapefile.Writer(str(output),shapeType=shapefile.POLYGON) as writer:
        writer.field('ANIO','N',4)
        writer.field('COD_COB','N',3)
        writer.field('COBERTURA','C',20)
        writer.field('AREA_HA','N',15,2)
        for field in fields:
            writer.field(field,'N',1)
        for band,year in enumerate(YEARS,1):
            for row in range(0,source.height,512):
                window=Window(0,row,source.width,min(512,source.height-row))
                values=source.read(band,window=window)
                burned=values!=0
                if not burned.any():
                    continue
                transform=source.window_transform(window)
                # Measure rings in local pixel coordinates before projecting them.
                for geom,value in shapes(values,mask=burned):
                    code,flags=int(value)&255,int(value)>>8
                    group=('Bosque' if code in (1,3,4,6) else
                           'Sin clase observada' if code in (0,27,255) else 'No bosque')
                    rings=[]
                    pixel_count=0
                    for i,ring in enumerate(geom['coordinates']):
                        signed=sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(ring,ring[1:]))
                        pixel_count+=abs(signed)/2*(1 if i==0 else -1)
                        projected=[transform*(x,y) for x,y in ring]
                        rings.append(projected if (signed>0)==(i==0) else projected[::-1])
                    writer.poly(rings)
                    writer.record(year,code,group,pixel_count*.09,
                                  *(int(bool(flags&(1<<bit))) for bit in range(7)))
            print(f'{year}: polígonos con atributos listos',flush=True)
    output.with_suffix('.prj').write_text(rio.crs.CRS.from_string(UTM).to_wkt(version='WKT1_ESRI'))


def package(root, out):
    source=root/'DRIVE/Quemas_por_cobertura_Charagua_AP_2015_2025.xlsx'
    raster=out/(STEM+'_filtros.tif')
    subgroup=[out/(STEM+suffix+'.shp') for suffix in ('_anual','_intersecciones')]
    write_overlay(raster,subgroup[1])
    downloads=PORTAL/'assets/downloads'
    shutil.copy2(source,downloads/source.name)
    with ZipFile(downloads/(STEM+'_SIG.zip'),'w',ZIP_DEFLATED,compresslevel=4) as archive:
        for layer in subgroup:
            for suffix in ('.shp','.shx','.dbf','.prj'):
                part=layer.with_suffix(suffix)
                archive.write(part,part.name)
        archive.write(raster,raster.name)
        archive.writestr('LEEME.txt',
            'Cada registro del shapefile anual representa un año. WGS 84 / UTM 20S, 30 m.\n'
            'El shapefile de intersecciones incluye año, cobertura e indicadores territoriales (1 dentro, 0 fuera).\n'
            'Un registro puede pertenecer a más de un territorio. Los polígonos están subdivididos en franjas durante el procesamiento.\n'
            'En el TIFF, una banda por año 2015–2025. Cero significa sin quema disponible.\n'
            'Código MapBiomas = valor módulo 256. Máscara territorial = parte entera de valor / 256.\n'
            'Bits acumulables: 1 Municipio, 2 Guajukaka, 4 Irenda, 8 Yande Yari, 16 Ñembi Guasu, 32 Kaa-Iya, 64 Otuquis.\n'
            'Bosque: 1, 3, 4, 6. Sin clase observada: 0, 27, 255. Resto: no bosque.\n')


def main(root, out):
    out.mkdir(parents=True,exist_ok=True)
    source=root/'DRIVE/Quemas_por_cobertura_Charagua_AP_2015_2025.xlsx'
    data=workbook_data(source)
    items=load_geometry(root/'apn/Areas_Protegidas.shp','nombre_ap')
    assert {name for name,_ in items}==set(AREAS)
    [(_,municipality)]=load_geometry(root/'Charagua.shp')
    save_limits(items)
    raster,_=annual_and_filters(root,out,items,municipality)
    pack_tiles(raster)
    add_map_surfaces(data,raster)
    write_web_data(data)
    package(root,out)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--stats-only', action='store_true', help='Refresh web statistics from an existing crossed GeoTIFF.')
    parser.add_argument('--package-only', action='store_true', help='Package SIG outputs from an existing crossed GeoTIFF.')
    parser.add_argument('--tiles-only', action='store_true', help='Finish publication assets from the existing SIG rasters.')
    args=parser.parse_args()
    if args.tiles_only:
        raster=args.output/(STEM+'_filtros.tif')
        workbook=args.root/'DRIVE/Quemas_por_cobertura_Charagua_AP_2015_2025.xlsx'
        data=workbook_data(workbook)
        pack_tiles(raster)
        add_map_surfaces(data,raster)
        write_web_data(data)
        package(args.root,args.output)
    elif args.package_only:
        package(args.root,args.output)
    elif args.stats_only:
        workbook=args.root/'DRIVE/Quemas_por_cobertura_Charagua_AP_2015_2025.xlsx'
        data=workbook_data(workbook)
        add_map_surfaces(data,args.output/(STEM+'_filtros.tif'))
        write_web_data(data)
    else:
        main(args.root,args.output)
