const m7BurnsId='m7_quemas_charagua';
const m7BurnFilter={year:2025,scope:'1-0-0',coverage:'total'};
const m7BurnStyle={
  bosque:{label:'Bosque',color:'#8d1f46',rgb:[141,31,70]},
  no_bosque:{label:'No bosque',color:'#f27c24',rgb:[242,124,36]},
  sin_clase:{label:'Sin clase observada',color:'#737280',rgb:[115,114,128]}
};

function m7BurnGroup(code){
  if(code===1||code===3||code===4||code===6) return 'bosque';
  if(code===0||code===27||code===255) return 'sin_clase';
  return 'no_bosque';
}

function m7BurnLegend(){
  const {coverage,year}=m7BurnFilter;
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
  layer.createTile=function(coords,done){
    const canvas=document.createElement('canvas');
    canvas.width=canvas.height=256;
    const {year,scope,coverage}=m7BurnFilter;
    const {include,exclude,requireAP}=data.scopes[scope];
    if(!archives.has(year)) archives.set(year,createPMTilesArchive(`assets/tiles/m7_quemas/${year}.pmtiles`));
    archives.get(year).getZxy(coords.z,coords.x,coords.y).then(async tile=>{
      if(!tile) return;
      const bitmap=await createImageBitmap(new Blob([tile.data],{type:'image/png'}),{colorSpaceConversion:'none'});
      const context=canvas.getContext('2d',{willReadFrequently:true});
      context.drawImage(bitmap,0,0);
      bitmap.close();
      const pixels=context.getImageData(0,0,256,256);
      const values=pixels.data;
      const wantedCode=coverage.startsWith('code:')?Number(coverage.slice(5)):null;
      for(let i=0;i<values.length;i+=4){
        if(!values[i+3]) continue;
        const code=values[i], flags=values[i+1];
        const group=m7BurnGroup(code);
        const inScope=(flags&include)===include && !(flags&exclude) && (!requireAP||Boolean(flags&126));
        const inCoverage=coverage==='total'||(wantedCode===null?coverage===group:code===wantedCode);
        if(!inScope||!inCoverage){values[i+3]=0;continue;}
        const rgb=m7BurnStyle[group].rgb;
        values[i]=rgb[0]; values[i+1]=rgb[1]; values[i+2]=rgb[2];
      }
      context.putImageData(pixels,0,0);
    }).then(()=>done(null,canvas),error=>done(error,canvas));
    return canvas;
  };
  return layer;
}
