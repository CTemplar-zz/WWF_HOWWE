"""Render yearly SIMB footprints independently on the Web Mercator tile grid."""
import argparse
import io
import subprocess
from pathlib import Path

import mercantile
import numpy as np
import rasterio
from PIL import Image
from pmtiles.tile import Compression, TileType, zxy_to_tileid
from pmtiles.writer import Writer
from rasterio.transform import from_origin
from rasterio.windows import Window

YEARS = range(2016, 2026)
COLORS = ['ffdd81','ffbd59','ff9e48','fb813b','f36532','df482e','c93330','a92138','84173f','5c1041']
BOUNDS = (-70.1, -23.0, -57.1, -9.4)
ZOOM = 12
ORIGIN = 20037508.342789244
TILES = list(mercantile.tiles(*BOUNDS, ZOOM))
XMIN, YMIN = min(t.x for t in TILES), min(t.y for t in TILES)
XMAX, YMAX = max(t.x for t in TILES), max(t.y for t in TILES)
PORTAL = Path(__file__).resolve().parents[1]

def source(folder, y):
    if y == 2023:
        return folder / 'Deforestacion_2023_recuperada.shp'
    if y > 2023:
        return folder / f'_06030401_AREAS_DEFORESTADAS_{y}.shp'
    return folder / 'Deforestacion_2016_2023' / f'Deforestacion_{y}.shp'

def source_modified(path):
    return max(path.with_suffix(ext).stat().st_mtime for ext in ('.shp','.shx','.dbf','.prj'))

def burn(folder, work, year, binary):
    tif = work / f'{year}.tif'
    tmp = tif.with_suffix('.partial.tif')
    if tif.exists() and tif.stat().st_mtime >= source_modified(source(folder,year)):
        return tif
    res = 2 * ORIGIN / (256 << ZOOM)
    with rasterio.open(tmp, 'w',driver='GTiff',width=(XMAX-XMIN+1)*256,height=(YMAX-YMIN+1)*256,
                       count=1,dtype='uint8',crs='EPSG:3857',transform=from_origin(
                           -ORIGIN+XMIN*256*res,ORIGIN-YMIN*256*res,res,res),
                       tiled=True,blockxsize=256,blockysize=256,compress='lzw',SPARSE_OK='TRUE'):
        pass
    subprocess.run([binary,'-q','-burn','1',str(source(folder,year)),str(tmp)],check=True)
    tmp.replace(tif)
    return tif

def write_archive(year, rasters, out):
    # Indices 1..10 identify years. In the composite, the first observation wins.
    palette = [0,0,0]
    for color in COLORS:
        palette.extend(bytes.fromhex(color))
    palette += [0]*(768-len(palette))
    name = str(year or 'todos')
    path = out / (name+'.pmtiles')
    tmp = path.with_suffix('.partial')
    tiles = {}
    years = [year] if year else list(reversed(YEARS))
    with tmp.open('wb') as stream:
        writer = Writer(stream)
        count = 0
        def emit(z,x,y,data):
            nonlocal count
            img = Image.frombytes('P',(256,256),data.tobytes())
            img.putpalette(palette)
            buf=io.BytesIO()
            img.save(buf,'PNG',bits=4,transparency=0,compress_level=4)
            writer.write_tile(zxy_to_tileid(z,x,y),buf.getvalue())
            count += 1
        for t in TILES:
            window=Window((t.x-XMIN)*256,(t.y-YMIN)*256,256,256)
            data=np.zeros((256,256),dtype=np.uint8)
            for y in years:
                mask=rasters[y].read(1,window=window)
                data[mask!=0]=y-2015
            if data.any():
                emit(ZOOM,t.x,t.y,data)
                tiles[t.x,t.y]=data.reshape(128,2,128,2).max(axis=(1,3))
        if not count:
            raise ValueError(f'Empty map: {name}')
        for z in reversed(range(ZOOM)):
            parents={}
            for (x,y),small in tiles.items():
                key=(x//2,y//2)
                if key not in parents:
                    parents[key]=np.zeros((256,256),dtype=np.uint8)
                row,col=(y%2)*128,(x%2)*128
                parents[key][row:row+128,col:col+128]=small
            tiles={}
            for (x,y),data in parents.items():
                emit(z,x,y,data)
                tiles[x,y]=data.reshape(128,2,128,2).max(axis=(1,3))
        header=dict(tile_compression=Compression.NONE,tile_type=TileType.PNG,
                    min_lon_e7=round(BOUNDS[0]*1e7),min_lat_e7=round(BOUNDS[1]*1e7),
                    max_lon_e7=round(BOUNDS[2]*1e7),max_lat_e7=round(BOUNDS[3]*1e7),
                    center_lon_e7=-641000000,center_lat_e7=-165000000,center_zoom=5)
        writer.finalize(header,{'name':'Deforestación SIMB '+name,'attribution':'SIMB','format':'png'})
    tmp.replace(path)
    print(f'{name}: {count} tiles, {path.stat().st_size:,} bytes',flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('work',type=Path)
    p.add_argument('--gdal',default='gdal_rasterize')
    args=p.parse_args()
    out=PORTAL/'assets/tiles/m3_deforestacion'
    out.mkdir(exist_ok=True);args.work.mkdir(parents=True,exist_ok=True)
    from contextlib import ExitStack
    with ExitStack() as stack:
        rasters={}
        for year in YEARS:
            tif=burn(args.source,args.work,year,args.gdal)
            rasters[year]=stack.enter_context(rasterio.open(tif))
            write_archive(year,rasters,out)
        write_archive(None,rasters,out)
if __name__=='__main__':
    main()

