const m7BurnsId='m7_quemas_charagua';
const m7BurnFilter={year:2025,scope:'1-0-0',coverage:'total'};
const m7BurnStyle={
  bosque:{label:'Bosque',color:'#8d1f46',rgb:[141,31,70]},
  no_bosque:{label:'No bosque',color:'#f27c24',rgb:[242,124,36]},
  sin_clase:{label:'Sin clase observada',color:'#737280',rgb:[115,114,128]}
};
const m7PersistenceColors=[
  '#fff59d','#ffe082','#ffca66','#ffad49','#ff8a65','#f36254',
  '#dc3c40','#b42141','#901648','#6b144f','#45125c'
];
const m7PersistenceRGB=m7PersistenceColors.map(hex=>[1,3,5].map(offset=>parseInt(hex.slice(offset,offset+2),16)));

function m7BurnGroup(code){
  if(code===1||code===3||code===4||code===6) return 'bosque';
  if(code===0||code===27||code===255) return 'sin_clase';
  return 'no_bosque';
}

function m7BurnLegend(){
  const {coverage,year}=m7BurnFilter;
  if(!year) return {
    title:'Persistencia de quemas · 2015–2025',
    items:m7PersistenceColors.map((c,i)=>({c,l:i===0?'1 año':`${i+1} años`,v:''}))
  };
  if(coverage.startsWith('code:')){
    const code=Number(coverage.slice(5));
    const item=window.M7_BURNS.coverage[code];
    return {title:`Quemas ${year}`,items:[{c:m7BurnStyle[item.group].color,l:item.label,v:''}]};
  }
  const groups=coverage==='total'?Object.keys(m7BurnStyle):[coverage];
  return {title:`Quemas ${year}`,items:groups.map(key=>({
    c:m7BurnStyle[key].color,l:m7BurnStyle[key].label,v:''
  }))};
}

function createM7BurnLayer(layerDef){
  const data=window.M7_BURNS;
  if(!data) return L.layerGroup();
  if(!map.getPane('m7-burn-grid')){
    const pane=map.createPane('m7-burn-grid');
    pane.style.zIndex=420;
    pane.style.pointerEvents='none';
  }
  const layer=L.gridLayer({pane:'m7-burn-grid',tileSize:256,minZoom:0,maxZoom:18,maxNativeZoom:12,
    bounds:boundsFromLonLatArray(layerDef.bounds),opacity:layerDef.opacity/100,
    attribution:'MapBiomas Fuego Bolivia · MapBiomas Bolivia'});
  const archives=new Map();
  async function readTile(year,coords,context){
    if(!archives.has(year)) archives.set(year,createPMTilesArchive(`assets/tiles/m7_quemas/${year}.pmtiles`));
    const tile=await archives.get(year).getZxy(coords.z,coords.x,coords.y);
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
    const {year,scope,coverage}=m7BurnFilter;
    const {include,exclude,requireAP}=data.scopes[scope];
    const wantedCode=coverage.startsWith('code:')?Number(coverage.slice(5)):null;
    const context=canvas.getContext('2d',{willReadFrequently:true});
    const matches=(flags,code,group)=>(flags&include)===include && !(flags&exclude)
      && (!requireAP||Boolean(flags&126))
      && (coverage==='total'||(wantedCode===null?coverage===group:code===wantedCode));
    (async()=>{
      if(year){
        const pixels=await readTile(year,coords,context);
        if(!pixels) return;
        const values=pixels.data;
        for(let i=0;i<values.length;i+=4){
          if(!values[i+3]) continue;
          const group=m7BurnGroup(values[i]);
          if(!matches(values[i+1],values[i],group)){values[i+3]=0;continue;}
          const rgb=m7BurnStyle[group].rgb;
          values[i]=rgb[0]; values[i+1]=rgb[1]; values[i+2]=rgb[2];
        }
        context.putImageData(pixels,0,0);
        return;
      }
      const counts=new Uint8Array(256*256);
      for(const annualYear of data.years){
        const pixels=await readTile(annualYear,coords,context);
        if(!pixels) continue;
        const values=pixels.data;
        for(let i=0;i<values.length;i+=4){
          if(values[i+3]&&matches(values[i+1],values[i],m7BurnGroup(values[i]))) counts[i/4]++;
        }
      }
      const output=context.createImageData(256,256);
      for(let i=0;i<counts.length;i++){
        if(!counts[i]) continue;
        const rgb=m7PersistenceRGB[counts[i]-1], offset=i*4;
        output.data[offset]=rgb[0]; output.data[offset+1]=rgb[1]; output.data[offset+2]=rgb[2];
        output.data[offset+3]=255;
      }
      context.putImageData(output,0,0);
    })().then(()=>done(null,canvas),error=>done(error,canvas));
    return canvas;
  };
  return layer;
}
