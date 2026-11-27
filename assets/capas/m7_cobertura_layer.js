const m7CoverId='m7_cobertura_charagua';
const m7CoverFilter={year:2025,base:2024,scope:'union',mode:'cover'};

function m7CoverClass(code,year){
  const data=window.M7_COVER;
  const [label,color]=data.classes[code];
  return {label,color:Number(year)===2025?(data.palette4[code]||color):color};
}

function m7CoverLegend(){
  const {year,base,mode,scope}=m7CoverFilter;
  const data=window.M7_COVER;
  const changes=mode==='change';
  const period=data.pairs[`${base}-${year}`]?.[scope];
  const codes=changes?[...new Set((period?.classes||[]).map(row=>row[0]))]:data.codes[year];
  return {
    title:changes?`Conversión ${base}–${year} · cobertura de origen`:`MapBiomas ${year}`,
    items:codes.length?codes.map(code=>{
      const item=m7CoverClass(code,changes?base:year);
      return {c:item.color,l:item.label,v:''};
    }):[{c:'transparent',l:'Sin conversiones detectadas',v:''}]
  };
}

function createM7CoverLayer(layerDef){
  const data=window.M7_COVER;
  const archiveByYear=new Map();
  const natural=new Set(data.natural), anthropic=new Set(data.anthropic);
  if(!map.getPane('m7-cover-grid')){
    const pane=map.createPane('m7-cover-grid');
    pane.style.zIndex=430;
    pane.style.pointerEvents='none';
  }
  const layer=L.gridLayer({pane:'m7-cover-grid',tileSize:256,maxNativeZoom:12,maxZoom:18,
    attribution:'MapBiomas Bolivia',bounds:boundsFromLonLatArray(layerDef.bounds)});

  async function tilePixels(year,coords,context){
    if(!archiveByYear.has(year)){
      archiveByYear.set(year,createPMTilesArchive(`assets/tiles/m7_cobertura/${year}.pmtiles`));
    }
    const tile=await archiveByYear.get(year).getZxy(coords.z,coords.x,coords.y);
    if(!tile) return null;
    const bitmap=await createImageBitmap(new Blob([tile.data],{type:'image/png'}),{colorSpaceConversion:'none'});
    context.clearRect(0,0,256,256);
    context.drawImage(bitmap,0,0);
    bitmap.close();
    return context.getImageData(0,0,256,256);
  }

  layer.createTile=function(coords,done){
    const canvas=document.createElement('canvas');
    canvas.width=canvas.height=256;
    const context=canvas.getContext('2d',{willReadFrequently:true});
    const {year,base,mode,scope}=m7CoverFilter;
    const bit=data.scopes[scope][0];
    const changes=mode==='change';
    const palette=Object.fromEntries(Object.keys(data.classes).map(code=>{
      const hex=m7CoverClass(code,changes?base:year).color.slice(1);
      return [code,[0,2,4].map(i=>parseInt(hex.slice(i,i+2),16))];
    }));
    (async()=>{
      const final=await tilePixels(year,coords,context);
      if(!final) return;
      const origin=changes?await tilePixels(base,coords,context):null;
      if(changes&&!origin){context.clearRect(0,0,256,256);return;}
      const values=final.data;
      for(let i=0;i<values.length;i+=4){
        if(!values[i+3]) continue;
        const end=values[i], flags=values[i+1];
        const start=origin?.data[i];
        const visible=(!bit||(flags&bit)!==0)&&(!changes||(origin.data[i+3]&&natural.has(start)&&anthropic.has(end)));
        const rgb=palette[changes?start:end];
        if(!visible||!rgb){values[i+3]=0;continue;}
        values[i]=rgb[0]; values[i+1]=rgb[1]; values[i+2]=rgb[2];
      }
      context.putImageData(final,0,0);
    })().then(()=>done(null,canvas),error=>done(error,canvas));
    return canvas;
  };
  return layer;
}
