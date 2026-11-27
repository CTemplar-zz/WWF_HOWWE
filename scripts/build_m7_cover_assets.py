"""Build common-grid MapBiomas coverage and pairwise conversion indicators."""
import argparse
import json
from pathlib import Path

import numpy as np
import rasterio as rio
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.warp import reproject, transform_bounds
from rasterio.windows import Window, from_bounds

from build_m7_burn_assets import AREAS, PORTAL, UTM, WGS, load_geometry, pack_tiles

YEARS = tuple(range(2020, 2026))
NATURAL = (10,11,12,13,23,29,61,63,66,68,77,81,82,92)
ANTHROPIC = (14,15,18,21,24,25,30,31,39,40,72)
CLASSES = {
    1:('Formación boscosa','#1f8d49'),3:('Bosque','#1f8d49'),4:('Bosque abierto','#7dc975'),
    6:('Bosque inundable','#026975'),10:('Herbazal y arbustal','#d6bc74'),
    11:('Herbazal y arbustal inundable','#519799'),12:('Herbazal y arbustal','#d6bc74'),
    13:('Otra formación natural no forestal','#d89f5c'),14:('Agropecuario','#ffefc3'),
    15:('Pastura','#edde8e'),18:('Agricultura','#e974ed'),21:('Mosaico de usos','#ffefc3'),
    22:('Área sin vegetación','#d4271e'),23:('Playa, duna y banco de arena','#ffa07a'),
    24:('Infraestructura urbana','#d4271e'),25:('Otra área antrópica sin vegetación','#db4d4f'),
    26:('Cuerpo de agua','#2532e4'),27:('Sin observación','#ffffff'),
    29:('Afloramiento rocoso','#ffaa5f'),30:('Minería','#9c0027'),31:('Acuicultura','#091077'),
    33:('Río o lago','#2532e4'),34:('Glaciar','#93dfe6'),39:('Soya (beta)','#f5b3c8'),
    40:('Arroz inundado (beta)','#c71585'),61:('Salar','#f5d5d5'),
    63:('Estepa (beta)','#c7e0ab'),66:('Matorral','#a89358'),68:('Otra área natural sin vegetación','#e97a7a'),
    72:('Otros cultivos','#c1799c'),77:('Arbustal abierto (beta)','#86b074'),
    81:('Pajonal y arbustal andino','#c8c099'),82:('Pajonal y arbustal andino inundable','#66b2a3'),
    92:('Superficie rocosa','#d98a45')
}
PALETTE_4 = {6:'#007785',81:'#dfeb62'}
SCOPES = {'union':(0,'Unión territorial de Charagua'),'municipio':(1,'Municipio de Charagua'),
          **{str(bit):(bit,name) for name,bit in AREAS.items()}}


def aligned(file, band, transform, shape, bounds):
    dst=np.zeros(shape,dtype=np.uint8)
    with rio.open(file) as source:
        bounds_src=transform_bounds(UTM,source.crs,*bounds,densify_pts=21)
        window=from_bounds(*bounds_src,transform=source.transform).round_offsets().round_lengths()
        window=window.intersection(Window(0,0,source.width,source.height))
        raw=source.read(band,window=window)
        reproject(raw,dst,src_crs=source.crs,src_transform=source.window_transform(window),
                  src_nodata=255,dst_crs=UTM,dst_transform=transform,dst_nodata=0,
                  resampling=Resampling.nearest,num_threads=2)
    dst[dst==255]=0
    return dst


def prepare(root,out):
    grid=root/'outputs/Quemas_Charagua_2015_2025/Quemas_Charagua_2015_2025_filtros.tif'
    with rio.open(grid) as ref:
        shape,transform,bounds=ref.shape,ref.transform,ref.bounds
    aps=load_geometry(root/'apn/Areas_Protegidas.shp','nombre_ap')
    [(_,municipio)]=load_geometry(root/'Charagua.shp')
    options=dict(out_shape=shape,transform=transform,dtype='uint8')
    flags=rasterize([(municipio,1)],**options)
    for name,bit in AREAS.items():
        flags |= rasterize([(geom,bit) for label,geom in aps if name==label],**options)
    np.save(out/'ambitos.npy',flags)
    coverage=root/'Cobertura'
    packed_path=out/'Cobertura_Charagua_2020_2025.tif'
    codes={}
    with rio.open(packed_path,'w',driver='GTiff',width=shape[1],height=shape[0],crs=UTM,
                  transform=transform,count=len(YEARS),dtype='uint16',nodata=0,
                  tiled=True,blockxsize=256,blockysize=256,compress='deflate',interleave='band') as tif:
        for band,year in enumerate(YEARS,1):
            source=(coverage/f'mapbiomas-bolivia-collection-30-{year}.tif' if year<2025 else
                    coverage/'MapBiomas_Bolivia_C4_AP_Final_2025.tif')
            dst=aligned(source,1,transform,shape,bounds)
            if year==2025:
                mosaic=root/'Quemas/MapBiomas_Cobertura_C4_CapasCharagua_2015_2025_Mosaico.tif'
                with rio.open(mosaic) as f:
                    supplement_band=f.descriptions.index('classification_2025')+1
                supplement=aligned(mosaic,supplement_band,transform,shape,bounds)
                missing=(dst==0)&(flags!=0)
                print('2025 píxeles complementados:',int(np.count_nonzero(missing & (supplement!=0))),flush=True)
                dst[missing]=supplement[missing]
                del supplement,missing
            dst[flags==0]=0
            codes[year]=[int(code) for code in np.unique(dst) if code]
            assert set(codes[year])<=CLASSES.keys(),(year,codes[year])
            np.save(out/f'{year}.npy',dst)
            packed=flags.astype('uint16')<<8
            packed |= dst
            packed[dst==0]=0
            tif.write(packed,band)
            tif.set_band_description(band,str(year))
            print(year,codes[year],flush=True)
            del dst,packed
    return packed_path,codes


def indicators(out):
    flags=np.load(out/'ambitos.npy',mmap_mode='r')
    rasters={year:np.load(out/f'{year}.npy',mmap_mode='r') for year in YEARS}
    pairs={}
    natural=np.isin(np.arange(256),NATURAL)
    target=np.isin(np.arange(256),ANTHROPIC)
    for base_i,base in enumerate(YEARS[:-1]):
        for end in YEARS[base_i+1:]:
            totals={key:np.zeros(3,dtype='int64') for key in SCOPES}
            transitions={key:np.zeros(65536,dtype='int64') for key in SCOPES}
            for y in range(0,flags.shape[0],128):
                a,b=rasters[base][y:y+128],rasters[end][y:y+128]
                membership=flags[y:y+128]
                eligible=natural[a]
                r,c=np.nonzero(eligible)
                av,bv,mask=a[r,c],b[r,c],membership[r,c]
                observed=(bv!=0)&(bv!=27)
                retained=natural[bv]
                converted=target[bv]
                packed=(av.astype(np.uint16)<<8)|bv
                for key,(bit,_) in SCOPES.items():
                    scope=(mask&bit)!=0 if bit else mask!=0
                    totals[key] += [np.count_nonzero(scope),np.count_nonzero(scope&observed),
                                    np.count_nonzero(scope&retained)]
                    transitions[key] += np.bincount(packed[scope&converted],minlength=65536)
            def ha(n):
                return round(int(n)*.09,2)
            pairs[f'{base}-{end}']={}
            for key in SCOPES:
                candidates, valid, retained=totals[key]
                counts=transitions[key]
                assert retained+counts.sum()<=valid<=candidates,(base,end,key)
                pairs[f'{base}-{end}'][key]={
                    'eligible':ha(candidates),'observed':ha(valid),'retained':ha(retained),
                    'converted':ha(counts.sum()),
                    'classes':[[int(i>>8),int(i&255),ha(counts[i])] for i in np.flatnonzero(counts)]
                }
            print(f'Indicador {base}–{end}',flush=True)
    return pairs


def main(root,out):
    out.mkdir(parents=True,exist_ok=True)
    packed,codes=prepare(root,out)
    pairs=indicators(out)
    bounds=pack_tiles(packed,YEARS,PORTAL/'assets/tiles/m7_cobertura','Cobertura')
    data=dict(years=YEARS,scopes=SCOPES,pairs=pairs,bounds=bounds,codes=codes,classes=CLASSES,
              palette4=PALETTE_4,natural=NATURAL,anthropic=ANTHROPIC)
    (PORTAL/'assets/capas/m7_cobertura_data.js').write_text(
        'window.M7_COVER='+json.dumps(data,ensure_ascii=False,separators=(',',':'))+';\n',encoding='utf8')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    main(args.root,args.output)
