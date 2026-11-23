"""Prepare Charagua protected-area zoning, preserving source zone labels."""
import json
from pathlib import Path
import zipfile
import shapefile
from pyproj import CRS, Transformer

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT.parent
AREAS = [
    ('AP1_Nembiguasu_zonas', 'nembi_guasu', 'Ñembi Guasu', 'Zonas'),
    ('AP1_Zn_Guajukaka', 'guajukaka', 'Guajukaka', 'Zona'),
    ('AP1_Zn_Irenda', 'irenda', 'Serranía Irenda', 'ZONA'),
    ('AP1_Zn_Kaa_Iya', 'kaa_iya', 'Kaa-Iya del Gran Chaco', 'ZONAS'),
    ('AP1_Zn_Otuquis', 'otuquis', 'Otuquis', 'Zonas'),
]
PALETTES = [
    ['#006d2c','#00441b','#238b45','#e6ab02','#a6d854'],
    ['#1b9e77','#a6d854','#006d2c','#984ea3'],
    ['#e6ab02','#c2a66b','#f4a340','#006d2c'],
    ['#006d2c','#b8d56b','#41ab5d','#e78a32','#66c2a4'],
    ['#80b1d3','#d9e8a0','#b8cf76','#8daf50','#c2a66b','#a6d854','#f4d35e','#984ea3','#00441b','#006d2c','#238b45','#41ab5d','#74c476','#b3cde3'],
]

def main():
    layers = []
    for (stem, slug, name, field), colors in zip(AREAS, PALETTES):
        source = SOURCE / (stem + '.shp')
        reader = shapefile.Reader(str(source), encoding='utf-8')
        transform = Transformer.from_crs(CRS.from_wkt(source.with_suffix('.prj').read_text()), 4326, always_xy=True)
        def coordinates(value):
            if isinstance(value[0], (float, int)):
                x,y=transform.transform(value[0],value[1])
                return [round(x,7),round(y,7)]
            return [coordinates(part) for part in value]
        features=[]
        legend=[]
        for i, item in enumerate(reader.iterShapeRecords()):
            label=item.record.as_dict()[field]
            color=colors[i % len(colors)]
            geom=item.shape.__geo_interface__
            geom['coordinates']=coordinates(geom['coordinates'])
            features.append({'type':'Feature','geometry':geom,'properties':{'AP':name,'ZONA':label,'COLOR':color}})
            legend.append({'c':color,'l':label,'v':''})
        ident='zonificacion_'+slug
        temp=ROOT/'outputs/charagua_zoning'
        temp.mkdir(parents=True,exist_ok=True)
        (temp/(ident+'.geojson')).write_text(json.dumps({'type':'FeatureCollection','features':features},ensure_ascii=False),encoding='utf-8')
        downloads=ROOT/'assets/downloads'
        downloads.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(downloads/(ident+'.zip'),'w',zipfile.ZIP_DEFLATED) as archive:
            for suffix in ['.shp','.shx','.dbf','.prj','.cpg']:
                part=source.with_suffix(suffix)
                if part.exists(): archive.write(part,part.name)
        layers.append({'id':ident,'name':'Zonificación · '+name,'group':'Zonificación de áreas protegidas','color':colors[0],'opacity':85,'on':False,'pmtiles':'assets/tiles/'+ident+'.pmtiles','pmlayer':ident,'maxDataZoom':12,'charaguaZoning':True,'zoningLegend':legend,'downloadUrl':'assets/downloads/'+ident+'.zip','downloadLabel':'Descargar shapefile ZIP'})
    target=ROOT/'assets/capas/charagua_zoning_config.js'
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text('const CHARAGUA_ZONING_LAYERS='+json.dumps(layers,ensure_ascii=False)+';\n',encoding='utf-8')
    print('Prepared',len(layers),'AP layers')

if __name__=='__main__': main()
