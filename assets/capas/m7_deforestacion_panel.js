(function(){
  const data=window.M7_DEFORESTATION;
  const right=document.getElementById('right');
  if(!right||!data) return;
  const panel=document.createElement('section');
  panel.id='m7DeforestationPanel';
  panel.className='ts-card';
  panel.hidden=true;
  right.appendChild(panel);
  const {scopes,reference,years}=data;
  const ha=new Intl.NumberFormat('es-BO',{maximumFractionDigits:2});
  const format=value=>value==null?'—':ha.format(value);
  const options=(items,selected)=>items.map(([key,label])=>
    `<option value="${escapeHTML(key)}"${String(key)===String(selected)?' selected':''}>${escapeHTML(label)}</option>`
  ).join('');

  function render(){
    const {scope,protection,year}=m7DeforestationFilter;
    const selected=scopes[scope];
    const metric=protection==='all'?'total':protection;
    const rows=years.filter(y=>!year||Number(year)===y);
    const comparison=reference[scope];
    const total=rows.reduce((sum,y)=>sum+selected.rows[y][metric],0);
    panel.innerHTML=`
      <h4>Deforestación por año</h4>
      <div class="m7-defo-filters">
        <label>Ámbito<select data-key="scope">${options(Object.entries(scopes).map(([id,item])=>[id,item.name]),scope)}</select></label>
        <label>Protección<select data-key="protection">${options([['all','Todas las clases'],...Object.entries(m7ProtectionLabels)],protection)}</select></label>
        <label>Año<select data-key="year">${options([['','Todos los años'],...years.map(y=>[y,y])],year)}</select></label>
      </div>
      <div class="m7-defo-total"><strong>${format(total)} ha</strong><span>${year?'Superficie del año seleccionado':'Suma de superficies anuales'}</span></div>
      <table class="breakdown-table m7-defo-table">
        <caption>Superficie deforestada (ha)</caption>
        <thead><tr><th scope="col">Año</th><th scope="col">Mapa</th>${comparison?'<th scope="col">Excel</th>':''}</tr></thead>
        <tbody>${rows.map(y=>{
          const color=m7DeforestationColors[y-2016];
          return `<tr><th scope="row"><span class="m7-defo-swatch" style="background:${color}"></span>${y}</th><td>${format(selected.rows[y][metric])}</td>${comparison?`<td>${format(comparison[y]?.[metric])}</td>`:''}</tr>`;
        }).join('')}</tbody>
      </table>
      <div class="m3-panel-note">${comparison?'Mapa usa los límites actuales. Excel muestra la tabla de referencia por AP.':'Superficie calculada sobre el ámbito seleccionado. El Excel de referencia contiene resultados por AP.'}</div>
      <div class="m7-defo-downloads">
        <a href="assets/downloads/Deforestacion_Charagua_2016_2025_zonificacion.xlsx" download>Descargar Excel de referencia</a>
        <a href="assets/downloads/Deforestacion_Charagua_2016_2025_capas.zip" download>Descargar capas SIG</a>
      </div>`;
  }

  panel.addEventListener('change',event=>{
    const field=event.target.dataset.key;
    if(!field) return;
    if(field==='scope'){
      setM7Scope(m7DeforestationId,event.target.value);
      panel.querySelector('[data-key="scope"]')?.focus();
      return;
    }
    m7DeforestationFilter[field]=event.target.value;
    refreshM7LayerFilter(m7DeforestationId);
    render();
    panel.querySelector(`[data-key="${field}"]`)?.focus();
  });
  window.renderM7DeforestationPanel=function(modId){
    const active=modId==='7';
    right.classList.toggle('m7-defo-active',active);
    panel.hidden=!active;
    if(!active) return;
    document.getElementById('rightTitle').textContent='Deforestación en Charagua';
    document.getElementById('rightSub').textContent='2016–2025 · Municipio, áreas protegidas y zonificación';
    render();
  };
  if(currentModule==='7') window.renderM7DeforestationPanel('7');
})();
