(function(){
  const data=window.M7_BURNS;
  const right=document.getElementById('right');
  const renderDeforestation=window.renderM7DeforestationPanel;
  if(!right||!data||!renderDeforestation) return;
  const tabs=document.createElement('div');
  tabs.className='m3-panel-tabs m7-impact-tabs';
  tabs.setAttribute('role','group');
  tabs.setAttribute('aria-label','Indicadores de Charagua');
  tabs.innerHTML='<button type="button" class="m3-panel-tab" data-impact="defo">Deforestación</button>'
    +'<button type="button" class="m3-panel-tab" data-impact="burn">Quemas</button>'
    +(window.M7_COVER?'<button type="button" class="m3-panel-tab" data-impact="cover">Cobertura</button>':'');
  right.insertBefore(tabs,right.querySelector('.info-h'));
  const panel=document.createElement('section');
  panel.className='ts-card';
  panel.id='m7BurnsPanel';
  right.appendChild(panel);
  let selectedTab='defo';
  const format=new Intl.NumberFormat('es-BO',{maximumFractionDigits:2});
  const option=(value,label,current)=>`<option value="${escapeHTML(value)}"${String(value)===String(current)?' selected':''}>${escapeHTML(label)}</option>`;

  function renderBurns(){
    const {year,scope,coverage}=m7BurnFilter;
    const area=data.scopes[scope];
    const code=coverage.startsWith('code:')?Number(coverage.slice(5)):null;
    const hasReference=Object.keys(area.rows).length>0;
    const availableCodes=[...new Set([...Object.keys(area.detail),...Object.keys(area.mapDetail||{})])].sort((a,b)=>a-b);
    const values=y=>code===null?area.mapRows[y][coverage]:(area.mapDetail?.[code]?.[y]??0);
    const reference=y=>code===null?area.rows[y][coverage]:(area.detail[code]?.[y]??0);
    panel.innerHTML=`
      <h4>Quemas por cobertura</h4>
      <div class="m7-defo-filters">
        <label>Ámbito<select data-filter="scope">${Object.entries(data.scopes).map(([key,entry])=>option(key,entry.name,scope)).join('')}</select></label>
        <label>Cobertura<select data-filter="coverage">
          ${option('total','Todas las coberturas',coverage)}
          ${Object.entries(m7BurnStyle).map(([key,entry])=>option(key,entry.label,coverage)).join('')}
          <optgroup label="Clases MapBiomas">${availableCodes.map(key=>option('code:'+key,data.coverage[key].label,coverage)).join('')}</optgroup>
        </select></label>
        <label>Año del mapa<select data-filter="year">${option('','Todos los años',year)}${data.years.map(y=>option(y,y,year)).join('')}</select></label>
      </div>
      <div class="m7-defo-total">${year
        ? `<strong>${format.format(values(year))} ha</strong><span>Superficie quemada en ${year} según el mapa</span>`
        : '<strong>Persistencia 2015–2025</strong><span>Cada píxel muestra el número de años con quema para el ámbito y la cobertura seleccionados.</span>'}</div>
      <table class="breakdown-table m7-defo-table">
        <caption>Superficie quemada por año (ha)</caption>
        <thead><tr><th scope="col">Año</th><th scope="col">Mapa</th>${hasReference?'<th scope="col">Excel</th>':''}</tr></thead>
        <tbody>${data.years.map(y=>`<tr${Number(year)===y?' class="m7-burn-current"':''}><th scope="row"><button class="m7-burn-year" type="button" data-year="${y}" aria-pressed="${Number(year)===y}">${y}</button></th><td>${format.format(values(y))}</td>${hasReference?`<td>${format.format(reference(y))}</td>`:''}</tr>`).join('')}</tbody>
      </table>
      <div class="m3-panel-note">${hasReference?'Mapa usa los límites actuales y las teselas disponibles. Excel conserva las cifras de referencia.':'Superficie con los límites actuales y las teselas disponibles. El Excel contiene los resultados por municipio y AP.'}</div>
      <div class="m7-defo-downloads">
        <a href="assets/downloads/Quemas_por_cobertura_Charagua_AP_2015_2025.xlsx" download>Descargar Excel de quemas</a>
        <a href="assets/downloads/Quemas_Charagua_2015_2025_SIG.zip" download>Descargar capas SIG de quemas</a>
      </div>`;
  }

  function updateFilter(field,value){
    m7BurnFilter[field]=value;
    const area=data.scopes[m7BurnFilter.scope];
    const code=m7BurnFilter.coverage.split(':')[1];
    if(code&&!area.detail[code]&&!area.mapDetail?.[code]) m7BurnFilter.coverage='total';
    refreshM7LayerFilter(m7BurnsId);
    renderBurns();
  }
  panel.addEventListener('change',event=>{
    const field=event.target.dataset.filter;
    if(!field) return;
    if(field==='scope'){
      setM7Scope(m7BurnsId,event.target.value);
      panel.querySelector('[data-filter="scope"]')?.focus();
      return;
    }
    updateFilter(field,event.target.value);
    panel.querySelector(`[data-filter="${field}"]`)?.focus();
  });
  panel.addEventListener('click',event=>{
    const year=event.target.closest('[data-year]')?.dataset.year;
    if(!year) return;
    updateFilter('year',year);
    panel.querySelector(`[data-year="${year}"]`)?.focus();
  });

  function render(modId){
    renderDeforestation(modId);
    tabs.hidden=modId!=='7';
    panel.hidden=modId!=='7'||selectedTab!=='burn';
    window.renderM7CoverPanel?.(modId==='7'&&selectedTab==='cover');
    if(modId!=='7') return;
    document.getElementById('m7DeforestationPanel').hidden=selectedTab!=='defo';
    tabs.querySelectorAll('[data-impact]').forEach(tab=>{
      const active=tab.dataset.impact===selectedTab;
      tab.classList.toggle('active',active);
      tab.setAttribute('aria-pressed',String(active));
    });
    if(panel.hidden) return;
    document.getElementById('rightTitle').textContent='Quemas en Charagua';
    document.getElementById('rightSub').textContent='2015–2025 · MapBiomas Fuego y cobertura';
    renderBurns();
  }
  window.renderM7DeforestationPanel=render;
  window.selectM7Impact=function(tab,activate=true){
    selectedTab=tab;
    const module=MODULES['7'];
    const id=tab==='defo'?m7DeforestationId:tab==='burn'?m7BurnsId:m7CoverId;
    const layer=module.layers.find(layer=>layer.id===id);
    if(activate&&!layer.on){
      layer.on=true;
      renderLayerList('7',module);
      renderMapLegend('7');
      updateStatusLayers();
    }
    render('7');
    if(tab==='burn'||tab==='cover'){
      const bounds=boundsFromLonLatArray(layer.bounds);
      if(bounds&&(map.getZoom()<7||!map.getBounds().intersects(bounds))) map.fitBounds(bounds.pad(.06),{maxZoom:9});
    }
  };
  tabs.addEventListener('click',event=>{
    const tab=event.target.closest('[data-impact]')?.dataset.impact;
    if(tab) window.selectM7Impact(tab);
  });
  render(currentModule);
})();
