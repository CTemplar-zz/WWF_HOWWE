(function(){
  const data=window.M7_COVER;
  const right=document.getElementById('right');
  if(!right||!data) return;
  const panel=document.createElement('section');
  panel.id='m7CoverPanel';
  panel.className='ts-card';
  panel.hidden=true;
  right.appendChild(panel);
  const ha=new Intl.NumberFormat('es-BO',{minimumFractionDigits:2,maximumFractionDigits:2});
  const pct=new Intl.NumberFormat('es-BO',{style:'percent',maximumFractionDigits:2});
  const option=(value,label,current)=>`<option value="${escapeHTML(value)}"${String(value)===String(current)?' selected':''}>${escapeHTML(label)}</option>`;
  const name=code=>escapeHTML(data.classes[code][0]);

  window.normalizeM7CoverYear=function(){
    const available=data.years.filter(y=>y<Number(m7CoverFilter.year));
    if(!available.includes(Number(m7CoverFilter.base))) m7CoverFilter.base=available.at(-1)||'';
    if(!available.length) m7CoverFilter.mode='cover';
  };

  function render(){
    normalizeM7CoverYear();
    const {year,base,scope,mode}=m7CoverFilter;
    const dates=data.years.filter(y=>y<Number(year));
    const result=data.pairs[`${base}-${year}`]?.[scope];
    const annual=data.years.slice(1).map((end,i)=>[
      data.years[i],end,data.pairs[`${data.years[i]}-${end}`][scope]
    ]);
    panel.innerHTML=`
      <h4>Cobertura y conversión</h4>
      <div class="m7-defo-filters">
        <label>Ámbito<select data-cover="scope">${Object.entries(data.scopes).map(([key,[,label]])=>option(key,label,scope)).join('')}</select></label>
        <label>Año del mapa<select data-cover="year">${[...data.years].reverse().map(y=>option(y,y,year)).join('')}</select></label>
        <label>Vista del mapa<select data-cover="mode">${option('cover','Cobertura MapBiomas',mode)}${dates.length?option('change','Conversión a usos antrópicos',mode):''}</select></label>
        ${dates.length?`<label>Año base<select data-cover="base">${dates.reverse().map(y=>option(y,y,base)).join('')}</select></label>`:''}
      </div>
      ${result?`
        <div class="m7-defo-total"><strong>${ha.format(result.converted)} ha</strong><span>Conversión detectada entre ${base} y ${year}</span></div>
        <table class="breakdown-table m7-defo-table">
          <tbody>
            <tr><th scope="row">Cobertura natural no boscosa al inicio</th><td>${ha.format(result.eligible)} ha</td></tr>
            <tr><th scope="row">Con observación en ambos años</th><td>${ha.format(result.observed)} ha</td></tr>
            <tr><th scope="row">Permanece natural no boscosa</th><td>${ha.format(result.retained)} ha${result.observed?` · ${pct.format(result.retained/result.observed)}`:''}</td></tr>
            <tr><th scope="row">Convertida a uso antrópico</th><td>${result.observed?pct.format(result.converted/result.observed):'—'}</td></tr>
          </tbody>
        </table>
        ${result.classes.length?`<details class="m7-cover-detail"><summary>Conversión por clase de origen y destino</summary>
          <table class="breakdown-table m7-defo-table"><thead><tr><th>Origen</th><th>Destino</th><th>ha</th></tr></thead><tbody>
          ${[...result.classes].sort((a,b)=>b[2]-a[2]).map(([from,to,area])=>`<tr><th scope="row"><span class="m7-defo-swatch" style="background:${m7CoverClass(from,base).color}"></span>${name(from)}</th><td>${name(to)}</td><td>${ha.format(area)}</td></tr>`).join('')}
          </tbody></table></details>`:''}
      `:'<div class="m3-panel-note">2020 es el primer año disponible para comparar.</div>'}
      <table class="breakdown-table m7-defo-table m7-cover-annual">
        <caption>Conversión entre años consecutivos</caption>
        <thead><tr><th>Periodo</th><th>ha</th></tr></thead>
        <tbody>${annual.map(([a,b,row])=>`<tr><th scope="row"><button class="m7-burn-year" type="button" data-cover-pair="${a}-${b}">${a}–${b}</button></th><td>${ha.format(row.converted)}</td></tr>`).join('')}</tbody>
      </table>
      <div class="m3-panel-note">Los porcentajes usan la superficie natural no boscosa del año base con observación en el año final. La comparación mide el cambio entre esos dos años, sin sumar los cambios intermedios. Las comparaciones con 2025 cruzan colecciones distintas.</div>
      <div class="m7-defo-downloads">
        <a href="https://bolivia.mapbiomas.org/iniciativas-y-productos/cobertura-y-uso-del-suelo/cobertura/" target="_blank" rel="noopener">Fuente y leyendas de MapBiomas</a>
      </div>`;
  }

  panel.addEventListener('change',event=>{
    const field=event.target.dataset.cover;
    if(!field) return;
    if(field==='scope'){
      setM7Scope(m7CoverId,event.target.value);
      panel.querySelector('[data-cover="scope"]')?.focus();
      return;
    }
    const previous=Number(m7CoverFilter.year)-1===Number(m7CoverFilter.base);
    m7CoverFilter[field]=event.target.value;
    if(field==='year'&&previous) m7CoverFilter.base=Number(m7CoverFilter.year)-1;
    if(field==='base') m7CoverFilter.mode='change';
    normalizeM7CoverYear();
    refreshM7LayerFilter(m7CoverId);
    render();
    panel.querySelector(`[data-cover="${field}"]`)?.focus();
  });
  panel.addEventListener('click',event=>{
    const pair=event.target.closest('[data-cover-pair]')?.dataset.coverPair;
    if(!pair) return;
    [m7CoverFilter.base,m7CoverFilter.year]=pair.split('-');
    m7CoverFilter.mode='change';
    refreshM7LayerFilter(m7CoverId);
    render();
    panel.querySelector(`[data-cover-pair="${pair}"]`)?.focus();
  });

  window.renderM7CoverPanel=function(active){
    panel.hidden=!active;
    if(!active) return;
    document.getElementById('rightTitle').textContent='Cobertura en Charagua';
    document.getElementById('rightSub').textContent='2020–2025 · Cobertura natural no boscosa';
    render();
  };
})();
