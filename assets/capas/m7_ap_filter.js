const m7ProtectedAreas=[
  {name:'Guajukaka',key:'guajukaka',bit:2},
  {name:'Serranía Irenda',key:'irenda',bit:4},
  {name:'Yande Yari',key:'yande_yari',bit:8},
  {name:'Ñembi Guasu',key:'nembi_guasu',bit:16},
  {name:'Kaa-iya del Gran Chaco',key:'kaa_iya',bit:32},
  {name:'Otuquis',key:'otuquis',bit:64}
];
let m7SelectedAP=null;

function m7FilterAreas(){
  return m7ProtectedAreas.map(area=>{
    const existing=APN.find(ap=>normalizeAPKey(ap.name)===normalizeAPKey(area.name));
    return {...existing,name:area.name};
  });
}

function setM7ProtectedArea(name){
  const area=name?m7ProtectedAreas.find(ap=>normalizeAPKey(ap.name)===normalizeAPKey(name)):null;
  if(name&&!area) return;
  setM7Scope(m7DeforestationId,area?.key||'union');
}

function setM7Scope(layerId,scope){
  const area=m7ProtectedAreas.find(ap=>{
    if(layerId===m7DeforestationId) return ap.key===scope;
    if(layerId===m7BurnsId) return (Number(scope.split('-')[0])&126)===ap.bit;
    return String(ap.bit)===scope;
  });
  const municipality=scope==='municipio'||(layerId===m7BurnsId&&scope!=='union'&&!area);
  const broad=municipality?'municipio':'union';
  m7SelectedAP=area?.name||null;
  m7DeforestationFilter.scope=layerId===m7DeforestationId?scope:(area?.key||broad);
  m7BurnFilter.scope=layerId===m7BurnsId?scope:(area?`${area.bit}-0-0`:municipality?'1-0-0':'union');
  m7CoverFilter.scope=layerId===m7CoverId?scope:(area?String(area.bit):broad);
  const burns=window.M7_BURNS?.scopes[m7BurnFilter.scope];
  const code=m7BurnFilter.coverage.split(':')[1];
  if(code&&!burns?.detail[code]&&!burns?.mapDetail?.[code]) m7BurnFilter.coverage='total';

  for(const id of [m7DeforestationId,m7BurnsId,m7CoverId]){
    if(activeLayers.has(id)) refreshM7LayerFilter(id,false);
  }
  for(const id of ['m7_limites_aps','m7_areas_protegidas']){
    moduleLayers['7:'+id]?.eachLayer(layer=>layer.refreshM7Boundaries?.());
  }
  renderMapLegend('7');
  renderAPList();
  window.refreshProtectedAreaFilterList?.();
  window.renderM7DeforestationPanel?.('7');
  document.getElementById('crumbArea').textContent=m7SelectedAP||(municipality?'Municipio de Charagua':'6 Áreas Protegidas');
  if(area){
    const feature=geoData.m7_limites_aps?.features.find(item=>item.properties.nombre_ap===area.name);
    if(feature){
      const bounds=L.geoJSON(feature).getBounds();
      if(bounds.isValid()) map.fitBounds(bounds.pad(.10),{maxZoom:10});
    }else{
      const ap=m7FilterAreas().find(candidate=>candidate.name===area.name);
      if(ap?.center) map.flyTo(ap.center,8,{duration:.5});
    }
  }
}
