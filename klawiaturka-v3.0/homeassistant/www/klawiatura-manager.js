(() => {
  const STATE = 'sensor.klawiatura_manager';
  const MODES = ['single','double','hold'];
  const LABELS = ['Pojedyncze','Podwójne','Przytrzymanie'];
  const EFFECTS = ['Stały kolor','Reakcja na naciśnięcie','Stan encji','Pulsowanie','Tęcza','Fala'];
  const SERVICE_NAMES = {toggle:'Przełącz',turn_on:'Włącz / uruchom',turn_off:'Wyłącz',open_cover:'Otwórz',close_cover:'Zamknij',stop_cover:'Zatrzymaj',press:'Naciśnij',trigger:'Uruchom automatyzację',media_play_pause:'Odtwarzaj / pauza'};
  const norm = s => String(s||'').toLocaleLowerCase('pl').normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/ł/g,'l');
  class KeyboardManagerCard extends HTMLElement {
    setConfig(cfg) {
      this.config=cfg; this.selected=''; this.key=1; this.mode='single'; this.query=''; this.kind='all';
      if(!this.shadowRoot)this.attachShadow({mode:'open'});
      this.render(); if(this._hass)this.refresh();
    }
    set hass(hass) {this._hass=hass;if(this.shadowRoot?.querySelector('#device'))this.refresh();}
    getCardSize(){return 10;}
    $(id){return this.shadowRoot.getElementById(id);}
    get data(){return this._hass?.states?.[STATE]?.attributes||{};}
    get device(){return (this.data.devices||[]).find(d=>d.id===this.selected);}
    get entities(){return this._hass?.states||{};}
    option(value,label){return new Option(label,value);}
    render(){
      this.shadowRoot.innerHTML=`
      <style>
      :host{display:block}ha-card{padding:18px;display:block;color:var(--primary-text-color);font-family:inherit}
      *{box-sizing:border-box}h2,h3{margin:0}h2{font-size:21px}h3{font-size:16px;margin:16px 0 8px}
      .muted,small{color:var(--secondary-text-color);font-size:12px}
      .head{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:12px}
      .stats{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:12px 0}
      .stat{background:var(--secondary-background-color);border-radius:10px;padding:10px;overflow:hidden}
      .stat b{display:block;font-size:18px;white-space:nowrap}.grid{display:grid;gap:6px;margin:12px 0}
      button,select,input{font:inherit;color:var(--primary-text-color);background:var(--card-background-color,var(--secondary-background-color));border:1px solid var(--divider-color);border-radius:8px;padding:9px;min-width:0}
      button{cursor:pointer}button:disabled{opacity:.5;cursor:default}input,select{width:100%}input[type=checkbox]{width:auto}input[type=color]{height:38px;padding:3px}input[type=range]{padding:4px}
      .key{display:grid;justify-items:center;gap:4px;min-height:64px;overflow:hidden;border-bottom:3px solid var(--key-color,var(--divider-color))}
      .key b,.key small{max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.active{outline:2px solid var(--primary-color);outline-offset:-2px}
      .tabs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:5px;margin:10px 0}.tabs button{padding:9px 3px;font-size:12px}
      label{display:block;font-size:12px;color:var(--secondary-text-color);margin:10px 0 4px}
      .line{display:flex;gap:8px;align-items:center}.line>*{flex:1}
      .results{max-height:200px;overflow:auto;border:1px solid var(--divider-color);border-radius:9px}
      .result{display:block;text-align:left;width:100%;border:0;border-bottom:1px solid var(--divider-color);border-radius:0;padding:9px 10px}
      .result span,.result small{display:block;overflow-wrap:anywhere}
      .primary{background:var(--primary-color);color:var(--text-primary-color,white);border:0;margin-top:12px;width:100%;font-weight:600}
      .panel{border-top:1px solid var(--divider-color);margin-top:16px;padding-top:4px}.msg{min-height:18px;font-size:12px;margin-top:8px}
      [hidden]{display:none!important}.compact{display:flex;align-items:center;gap:8px}.compact label{margin:0}
      @media(max-width:420px){ha-card{padding:12px}.key{min-height:53px;padding:5px}.stats{gap:4px}.stat{padding:7px}.stat b{font-size:15px}}
      </style>
      <ha-card><div class="head"><h2>Menedżer klawiatur Zigbee</h2><ha-icon icon="mdi:keyboard"></ha-icon></div>
      <select id="device" aria-label="Wybierz klawiaturę"></select><p id="empty" class="muted"></p>
      <div id="body" hidden>
      <div class="stats"><div class="stat"><small>Akumulator</small><b id="battery">—</b></div><div class="stat"><small>Napięcie</small><b id="voltage">—</b></div><div class="stat"><small>Przypisania</small><b id="count">—</b></div></div>
      <div class="muted" id="last"></div><div id="grid" class="grid"></div>
      <h3 id="keytitle">K1</h3><div id="tabs" class="tabs"></div>
      <label for="domain">Typ encji</label><select id="domain"></select>
      <label for="search">Wyszukaj nazwę lub entity_id</label><input id="search" type="search" placeholder="np. salon, brama, light." autocomplete="off">
      <div class="muted" id="found"></div><div id="results" class="results"></div>
      <label for="entity">Identyfikator encji (można wpisać ręcznie)</label><input id="entity" placeholder="np. light.salon" autocomplete="off" spellcheck="false">
      <label for="service">Działanie</label><select id="service"></select>
      <div class="line"><button class="primary" id="save">Zapisz akcję</button><button id="clear" style="margin-top:12px">Usuń przypisanie</button></div>
      <div class="panel"><h3>Wygląd klawisza</h3><label for="name">Nazwa</label><input id="name" placeholder="np. Salon"><label for="icon">Ikona MDI</label><input id="icon" placeholder="mdi:lightbulb">
      <div id="keyrgb"><div class="line"><div><label for="color">Kolor aktywny</label><input type="color" id="color"></div><div><label for="off_color">Nieaktywny</label><input type="color" id="off_color"></div><div><label for="unknown_color">Brak stanu</label><input type="color" id="unknown_color"></div></div>
      <label for="state_entity">Encja sterująca kolorem (lub akcja Single)</label><input id="state_entity" placeholder="np. binary_sensor.brama"><label for="active_state">Stan aktywny</label><input id="active_state" placeholder="on / open / unlocked"></div>
      <button id="savekey" class="primary">Zapisz wygląd klawisza</button></div>
      <div class="panel" id="rgb"><h3>Podświetlenie RGB</h3><div class="compact"><input type="checkbox" id="enabled"><label for="enabled">Włącz RGB</label></div>
      <label for="brightness">Jasność (%) — limit testowy 25%</label><input type="number" min="0" max="25" id="brightness">
      <label for="effect">Efekt</label><select id="effect"></select>
      <label for="timeout">Wygaszanie (sekundy, 0 = stale włączone)</label><input type="number" id="timeout" min="0" max="60">
      <button id="savergb" class="primary">Zapisz RGB</button><button id="sync" style="margin-top:8px;width:100%">Ponów synchronizację RGB</button><div class="muted" id="rgbstatus"></div></div>
      <div id="status" role="status" class="msg"></div></div></ha-card>`;
      this.$('device').onchange=()=>{this.selected=this.$('device').value;this.key=1;this.mode='single';this.load();};
      this.$('search').oninput=()=>{this.query=this.$('search').value;this.search();};
      this.$('domain').onchange=()=>{this.kind=this.$('domain').value;this.search();};
      this.$('entity').oninput=()=>this.actions();
      this.$('save').onclick=()=>this.saveAction(false);this.$('clear').onclick=()=>this.saveAction(true);
      this.$('savekey').onclick=()=>this.send({kind:'key',key:this.key,...Object.fromEntries(['name','icon','state_entity','active_state','color','off_color','unknown_color'].map(id=>[id,this.$(id).value]))});
      this.$('savergb').onclick=()=>this.send({kind:'rgb',enabled:this.$('enabled').checked,brightness:+this.$('brightness').value,effect:+this.$('effect').value,timeout:+this.$('timeout').value});
      this.$('sync').onclick=()=>this.send({},'resync_rgb');
      EFFECTS.forEach((v,i)=>this.$('effect').add(this.option(i,v)));
      MODES.forEach((m,i)=>{const b=document.createElement('button');b.textContent=LABELS[i];b.onclick=()=>{this.mode=m;this.loadAction();this.drawGrid();};this.$('tabs').append(b);});
    }
    refresh(){
      const devices=this.data.devices||[];
      const signature=JSON.stringify(devices.map(d=>[d.id,d.name]));
      if(signature!==this.signature){this.signature=signature;this.$('device').replaceChildren(this.option('','Wybierz klawiaturę'));devices.forEach(d=>this.$('device').add(this.option(d.id,d.name)));if(!devices.some(d=>d.id===this.selected))this.selected=devices[0]?.id||'';this.$('device').value=this.selected;this.load();}
      this.$('empty').textContent=devices.length?'':(this._hass?.states?.[STATE]?'Brak wykrytych klawiatur. Sprawdź parowanie i konwerter.':'Brak integracji klawiatura_manager.');
      this.$('body').hidden=!this.device;
      if(!this.device)return;
      const d=this.device;this.$('battery').textContent=Number.isFinite(d.battery)?d.battery+'%':'—';
      this.$('voltage').textContent=Number.isFinite(d.voltage)?(d.voltage/1000).toFixed(3)+' V':'—';
      this.$('count').textContent=Object.keys(d.config.actions).length+'/'+d.rows*d.cols*3;
      this.$('last').textContent=d.last_action?'Ostatnia akcja: '+d.last_action:'Brak zarejestrowanych akcji';
      this.$('rgbstatus').textContent=d.rgb_status||'Ustawienia dotrą przy dostępnym połączeniu.';
      this.drawGrid();
    }
    drawGrid(){
      const d=this.device;if(!d)return;const grid=this.$('grid');grid.style.gridTemplateColumns='repeat('+d.cols+',minmax(0,1fr))';
      const signature=JSON.stringify([d.id,this.key,d.rows,d.cols,d.config.keys,d.config.actions]);
      if(this.gridSignature!==signature){this.gridSignature=signature;grid.replaceChildren();
        for(let i=1;i<=d.rows*d.cols;i++){const k=d.config.keys[i]||{},b=document.createElement('button');b.className='key'+(i===this.key?' active':'');if(d.rgb)b.style.setProperty('--key-color',k.color||'#168aff');
          const icon=document.createElement('ha-icon');icon.setAttribute('icon',/^mdi:[a-z0-9-]+$/.test(k.icon||'')?k.icon:'mdi:keyboard');b.append(icon);
          const title=document.createElement('b');title.textContent=k.name||'K'+i;b.append(title);
          const sm=document.createElement('small');sm.textContent=MODES.filter(m=>d.config.actions[i+'_'+m]).length+'/3';b.append(sm);
          b.onclick=()=>{this.key=i;this.loadKey();this.loadAction();this.drawGrid();};grid.append(b);
        }}
      this.$('keytitle').textContent='K'+this.key;
      [...this.$('tabs').children].forEach((b,i)=>b.classList.toggle('active',MODES[i]===this.mode));
    }
    load(){const d=this.device;this.$('body').hidden=!d;if(!d)return;this.key=Math.min(this.key,d.rows*d.cols);
      this.$('domain').replaceChildren(this.option('all','Wszystkie obsługiwane typy'));Object.keys(this.data.services||{}).sort().forEach(k=>this.$('domain').add(this.option(k,k)));this.kind='all';this.query='';this.$('search').value='';
      this.$('rgb').hidden=!d.rgb;this.$('keyrgb').hidden=!d.rgb;
      this.$('enabled').checked=d.config.rgb.enabled;['brightness','effect','timeout'].forEach(k=>this.$(k).value=d.config.rgb[k]);
      this.loadKey();this.loadAction();this.drawGrid();
    }
    loadKey(){const k=this.device?.config.keys[this.key]||{};for(const id of ['name','icon','state_entity','active_state'])this.$(id).value=k[id]||(id==='active_state'?'on':'');for(const [id,v] of Object.entries({color:'#168aff',off_color:'#000000',unknown_color:'#ff9900'}))this.$(id).value=k[id]||v;}
    loadAction(){const m=this.device?.config.actions[this.key+'_'+this.mode]||{};this.$('entity').value=m.entity||'';this.actions(m.service);this.search();}
    actions(want){const e=this.$('entity').value.trim(),sel=this.$('service'),prev=want||sel.value;const list=this.data.services?.[e.split('.')[0]]||[];sel.replaceChildren(...list.map(v=>this.option(v,SERVICE_NAMES[v]||v)));if(list.includes(prev))sel.value=prev;this.$('save').disabled=!this.entities[e]||!list.length;}
    search(){
      const q=norm(this.query).split(/\s+/).filter(Boolean),domains=this.data.services||{};
      const list=Object.values(this.entities).filter(e=>domains[e.entity_id.split('.')[0]]&&(this.kind==='all'||e.entity_id.startsWith(this.kind+'.'))&&q.every(t=>norm(e.entity_id+' '+e.attributes.friendly_name).includes(t))).sort((a,b)=>(a.attributes.friendly_name||a.entity_id).localeCompare(b.attributes.friendly_name||b.entity_id,'pl'));
      this.$('found').textContent=list.length+' encji'+(list.length>60?' · pierwsze 60, doprecyzuj wyszukiwanie':'');const el=this.$('results');el.replaceChildren();
      for(const e of list.slice(0,60)){const b=document.createElement('button');b.className='result';const title=document.createElement('span'),sm=document.createElement('small');title.textContent=e.attributes.friendly_name||e.entity_id;sm.textContent=e.entity_id;b.append(title,sm);b.onclick=()=>{this.$('entity').value=e.entity_id;this.actions();};el.append(b);}
    }
    async saveAction(clear){await this.send({kind:'action',key:this.key,mode:this.mode,entity:clear?'':this.$('entity').value.trim(),service:clear?'':this.$('service').value});if(clear){this.$('entity').value='';this.actions();}}
    async send(data,service='configure'){if(!this.device)return;const status=this.$('status');status.textContent='Zapisywanie…';try{await this._hass.callService('klawiatura_manager',service,{device:this.selected,...data});status.textContent='Zapisano w Home Assistant.';}catch(e){status.textContent='Błąd: '+(e.message||e);}}
  }
  if(!customElements.get('klawiatura-manager'))customElements.define('klawiatura-manager',KeyboardManagerCard);
  window.customCards=window.customCards||[];
  if(!window.customCards.some(c=>c.type==='klawiatura-manager'))window.customCards.push({type:'klawiatura-manager',name:'Menedżer klawiatur Zigbee',description:'Przypisania klawiszy i RGB'});
})();
