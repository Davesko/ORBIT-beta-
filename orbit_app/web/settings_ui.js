/* The version shown at the bottom of Settings. */
const ORBIT_VERSION='v1.31 beta';
const colorThemes=[
  {"id": "emerald", "name": "Forest", "color": "#a6e3a1", "rgb": "166,227,161", "colors": ["#101e1b", "#0b1513", "#1d302a", "#e3efe5", "#b2cbb9", "#a6e3a1"]},
  {"id": "cyan", "name": "Ocean", "color": "#89dceb", "rgb": "137,220,235", "colors": ["#0b1e30", "#081524", "#163247", "#e1eef7", "#aac9da", "#89dceb"]},
  {"id": "violet", "name": "Midnight", "color": "#cba6f7", "rgb": "203,166,247", "colors": ["#191525", "#110f1b", "#2c243e", "#eee7fa", "#c5b8dc", "#cba6f7"]},
  {"id": "amber", "name": "Copper", "color": "#fab387", "rgb": "250,179,135", "colors": ["#241a17", "#181210", "#382a24", "#f5e9dc", "#d4bfaa", "#fab387"]},
  {"id": "rose", "name": "Sakura", "color": "#f5c2e7", "rgb": "245,194,231", "colors": ["#261923", "#1b121a", "#3b2936", "#f5e6ef", "#d6bbcd", "#f5c2e7"]},
  {"id": "slate", "name": "Paper", "color": "#8839ef", "rgb": "136,57,239", "colors": ["#eff1f5", "#e6e9ef", "#ccd0da", "#4c4f69", "#4c4f69", "#8839ef"]},
  {"id": "sunset", "name": "Sunset", "color": "#ffba88", "rgb": "255,186,136", "colors": ["#211b30", "#14101f", "#33283e", "#f5e7d9", "#d6bfca", "#ffba88"]},
  {"id": "arctic", "name": "Arctic", "color": "#a4d7ff", "rgb": "164,215,255", "colors": ["#12242a", "#0a171c", "#20363e", "#e3f5f2", "#b5d3d0", "#a4d7ff"]},
  {"id": "cyber", "name": "Cyber Noir", "color": "#ff5c8f", "rgb": "255,92,143", "colors": ["#0a0d12", "#05070a", "#121821", "#e6fbf8", "#a7bcbf", "#ff5c8f"], "scene": true},
  {"id": "contour", "name": "Éjféli kontúr", "color": "#7ce7ff", "rgb": "124,231,255", "colors": ["#0b0b10", "#07070b", "#14141d", "#ededf4", "#a6a6b8", "#7ce7ff"], "scene": true},
  {"id": "blueprint", "name": "Tervrajz", "color": "#ffd166", "rgb": "255,209,102", "colors": ["#0f2a46", "#0b2038", "#16375b", "#eaf3ff", "#b4cbe6", "#ffd166"], "scene": true},
  {"id": "hairline", "name": "Hajszál", "color": "#2448e8", "rgb": "36,72,232", "colors": ["#fafafa", "#f0f0f2", "#ffffff", "#141418", "#55555f", "#2448e8"], "scene": true},
  {"id": "aurora", "name": "Sarki fény", "color": "#6ef2c3", "rgb": "110,242,195", "colors": ["#07141a", "#040d11", "#0f2329", "#e4f6f1", "#a2c4bc", "#6ef2c3"], "scene": true},
  {"id": "meteor", "name": "Hullócsillag", "color": "#8fb4ff", "rgb": "143,180,255", "colors": ["#0a0f24", "#070a1a", "#141a38", "#eef0ff", "#aab0d6", "#8fb4ff"], "scene": true, "motion": true},
  {"id": "wave", "name": "Hullám", "color": "#4fd1ff", "rgb": "79,209,255", "colors": ["#061722", "#04101a", "#0e2533", "#e2f4fb", "#9fc3d2", "#4fd1ff"], "scene": true, "motion": true},
  {"id": "coder", "name": "Kódoló", "color": "#57f29a", "rgb": "87,242,154", "colors": ["#07100c", "#040a07", "#0e1a14", "#d9f7e6", "#8fb8a2", "#57f29a"], "scene": true, "motion": true},
  {"id": "campfire", "name": "Tábortűz", "color": "#ffa94d", "rgb": "255,169,77", "colors": ["#150d09", "#0d0806", "#25170f", "#fbeee2", "#d2b49c", "#ffa94d"], "scene": true, "motion": true},
  {"id": "graphite", "name": "Grafit", "color": "#b1d1dd", "rgb": "177,209,221", "colors": ["#13171a", "#0d1013", "#20272b", "#f2f5f6", "#b0bec3", "#b1d1dd"], "scene": true, "motion": true, "description": "Jégfehér fénycsík fut körbe az acélkék kereten"},
  {"id": "prism", "name": "Prizma", "color": "#c3b4ff", "rgb": "195,180,255", "colors": ["#151427", "#0d0e1c", "#23223b", "#f1eeff", "#c0b9dc", "#c3b4ff"], "scene": true, "motion": true, "description": "Cián fénycsóva ibolya és bíbor színű uszállyal"},
  {"id": "moire", "name": "Moiré", "color": "#f0c99c", "rgb": "240,201,156", "colors": ["#211918", "#160f10", "#302321", "#f9eee4", "#dbc4b8", "#f0c99c"], "scene": true, "motion": true, "description": "Kettős rézimpulzus fut körbe a bronz kereten"},
  {"id": "porcelain", "name": "Porcelán", "color": "#286062", "rgb": "40,96,98", "colors": ["#f5f5ee", "#e8ebe3", "#fffdf8", "#202f2b", "#505f59", "#286062"], "scene": true, "motion": true, "description": "Jádezöld fénycsík siklik végig a porcelánszínű kereten"}
];
let personalSettings = {theme: 'violet', motion: true};
try {
  Object.assign(personalSettings, JSON.parse(localStorage.getItem('orbitPersonalSettings') || '{}'));
} catch {}

function selectedColorTheme() {
  return colorThemes.find(theme => theme.id === personalSettings.theme) || colorThemes[0];
}

function applyPersonalSettings(persist = false) {
  const theme = selectedColorTheme();
  const root = document.documentElement;
  root.style.setProperty('--accent', theme.color);
  root.style.setProperty('--lime', theme.color);
  root.style.setProperty('--accent-rgb', theme.rgb);
  root.style.setProperty('--mint', theme.color);
  root.dataset.theme = theme.id;
  root.dataset.motion = personalSettings.motion ? 'on' : 'off';
  if (typeof layoutSignature !== 'undefined' && typeof state !== 'undefined' && state) {
    layoutSignature = '';
    syncStation();
  }
  localStorage.setItem('orbitPersonalSettings', JSON.stringify(personalSettings));
  const picker = $('modalBody').querySelector('.settings-themes');
  if (picker) refreshThemePicker(picker);
  if (persist) saveAssistantPreferences({theme: theme.id, motion: personalSettings.motion});
}

/* Frissítés: asks the public repository what is new and updates this ORBIT from the folder it was installed from (updater.py). */
function updateCard(){
 const box=el('div','update-card');const line=el('p','hint','Frissítés: még nem kérdeztem meg.');line.setAttribute('role', 'status');box.append(line);
 const op=async(name,args={})=>(await call('project_app',{op:name,args})).result;
 // A private repository needs a read-only access key once; then the update is one click.
 const keyRow=el('div','hub-row');keyRow.hidden=true;const key=el('input');key.type='password';key.placeholder='Frissítési kulcs (GitHub, csak olvasás)';
 keyRow.append(key,button('Kulcs mentése',async()=>{try{const r=await op('update_token',{value:key.value});line.textContent=r.message;key.value='';check.click();}catch(e){line.textContent=e.message;}},'secondary'));
 const check=button('Van újabb verzió?',async()=>{line.textContent='Megnézem…';try{const r=await op('update_check');
   keyRow.hidden=!r.needs_key;
   if(r.error){line.textContent=r.error;apply.hidden=true;return;}
   line.textContent=r.available?'Új verzió érhető el ('+(r.latest||'')+').':'A legfrissebb verziót használod ('+(r.version||ORBIT_VERSION)+').';apply.hidden=!r.available;}catch(e){line.textContent=e.message;}},'secondary');
 const apply=button('Frissítés most',async()=>{apply.hidden=true;try{const r=await op('update_apply');line.textContent=r.message;if(r.started)poll();}catch(e){line.textContent=e.message;apply.hidden=false;}});apply.hidden=true;
 const poll=()=>{const t=setInterval(async()=>{try{const r=await op('update_status');if(r.finished){clearInterval(t);line.textContent=(r.version?'Telepítve: '+r.version+'.':'Kész.')+' Zárd be és nyisd meg újra az ORBIT-ot (Cmd+Q).';}else if(r.failed){clearInterval(t);line.textContent='A frissítés nem sikerült. Napló: ~/Library/Application Support/Orbit/logs/update.log';}else line.textContent='Frissítés folyamatban… (a videós rész első frissítése tovább tarthat)';}catch(e){clearInterval(t);}},4000);};
 box.append(check,apply,keyRow);return box;
}
function refreshThemePicker(picker) {
  const theme = selectedColorTheme();
  const current = picker.querySelector('.settings-theme-current');
  current.textContent = theme.name;
  current.style.setProperty('--current-theme-color', theme.color);
  picker.querySelector('.settings-motion-input').checked = personalSettings.motion;
  for (const choice of picker.querySelectorAll('.theme-choice')) {
    choice.setAttribute('aria-pressed', choice.dataset.theme === theme.id);
  }
}

// A normalized rounded rectangle keeps the runner at constant speed through the corners.
function setEdgeTiming(node) {
  node.style.setProperty('--edge-delay', -(Math.random() * 14) + 's');
  node.style.setProperty('--edge-cycle', (8 + Math.random() * 7) + 's');
}

function makeEdgeFrame() {
  const ns = 'http://www.w3.org/2000/svg';
  const frame = document.createElementNS(ns, 'svg');
  frame.setAttribute('class', 'theme-edge-frame');
  frame.setAttribute('aria-hidden', 'true');
  frame.setAttribute('focusable', 'false');
  setEdgeTiming(frame);
  for (const layer of ['rail', 'wake', 'beam', 'tip']) {
    const rect = document.createElementNS(ns, 'rect');
    rect.setAttribute('class', 'edge-' + layer);
    rect.setAttribute('width', '100%');
    rect.setAttribute('height', '100%');
    rect.setAttribute('rx', '7');
    rect.setAttribute('pathLength', '100');
    frame.append(rect);
  }
  return frame;
}

function makeThemeChoice(theme) {
  const choice = el('button', 'theme-choice');
  choice.type = 'button';
  choice.dataset.theme = theme.id;
  choice.onclick = () => {
    personalSettings.theme = theme.id;
    applyPersonalSettings(true);
  };

  const preview = el('span', 'settings-theme-preview');
  preview.dataset.themePreview = theme.id;
  preview.setAttribute('aria-hidden', 'true');
  const [background, deep, surface, text, muted, accent] = theme.colors;
  for (const [key, value] of Object.entries({background, deep, surface, text, muted, accent})) {
    preview.style.setProperty('--preview-' + key, value);
  }
  preview.append(el('span', 'settings-theme-mini'));
  if (theme.description) preview.append(makeEdgeFrame());
  const name = el('span', 'settings-theme-choice-name', theme.name);
  choice.append(preview, name);
  if (theme.description) choice.title = theme.description;
  return choice;
}

function makeThemePicker() {
  const picker = el('details', 'settings-themes');
  const summary = el('summary', 'settings-theme-summary');
  summary.append(el('strong', '', 'Témák'), el('span', 'settings-theme-current'));
  picker.append(summary);

  const content = el('div', 'settings-theme-content');
  const motion = el('label', 'settings-motion');
  const toggle = el('input', 'settings-motion-input');
  toggle.type = 'checkbox';
  toggle.onchange = () => {
    personalSettings.motion = toggle.checked;
    applyPersonalSettings(true);
  };
  motion.append(toggle, el('span', '', 'Felületi animációk és fénycsíkok'));
  content.append(motion);

  const groups = [
    ['Új animált témák', colorThemes.filter(theme => theme.description)],
    ['További háttértémák', colorThemes.filter(theme => theme.scene && !theme.description)],
    ['Színpaletták', colorThemes.filter(theme => !theme.scene)],
  ];
  for (const [title, themes] of groups) {
    const group = el('section', 'settings-theme-group');
    const choices = el('div', 'settings-theme-grid');
    choices.append(...themes.map(makeThemeChoice));
    group.append(el('h3', '', title), choices);
    content.append(group);
  }
  picker.append(content);
  refreshThemePicker(picker);
  return picker;
}

function showSettings(initialCategory = 0) {
  const body = el('div', 'orbit-settings');
  const sidebar = el('aside', 'settings-sidebar');
  const search = el('input', 'settings-search');
  search.type = 'search';
  search.placeholder = 'Beállítás keresése…';
  search.setAttribute('aria-label', 'Keresés a beállítások között');
  const navigation = el('nav', 'settings-categories');
  navigation.setAttribute('aria-label', 'Beállításkategóriák');
  const panel = el('section', 'settings-panel');
  const empty = el('p', 'settings-empty', 'Nincs találat. Próbálj másik keresőszót.');
  empty.setAttribute('role', 'status');
  const openView = id => () => { $('modal').close(); $(id).click(); };
  const action = (name, detail, run) => {
    const row = el('div', 'settings-row');
    const copy = el('div');
    copy.append(el('strong', '', name), el('p', '', detail));
    const control = button('Megnyitás', async () => {
      const previous = current;
      await run();
      const host = $('modalBody');
      if ($('modal').open && !host.contains(body) && !host.querySelector('.settings-back')) {
        const back = button('‹ Beállítások', () => showSettings(previous), 'settings-back secondary');
        host.prepend(back);
        back.focus();
      }
    }, 'secondary');
    control.setAttribute('aria-label', name + ' megnyitása');
    row.append(copy, control);
    return row;
  };
  const themes = makeThemePicker();
  themes.open = true;
  const pages = [
    ['Megjelenés', [themes, action('Műhely és karakterek', 'Háttér és ügynökavatárok.', showAppearance)]],
    ['Asszisztens', [
      action('Asszisztensprofil', 'Személyes memória és a rólad mentett adatok.', showAssistantProfile),
      action('Memóriatérkép', 'A projektekhez kapcsolódó emlékek és összefüggések.', openView('navMemory'))]],
    ['Modellek', [
      action('Modellkönyvtár', 'Modellek böngészése és keresése.', openView('navModels')),
      action('Helyi modellek és SSD', 'Telepítés, tárhely és a helyi modellek kezelése.', showModelHub),
      button('Automatikus modellválasztás bekapcsolása', () => {
        localStorage.setItem('orbitPersonalModel', 'auto');
        $('commandModel').dataset.models = '';
        commandKey = '';
        renderCommand();
        toast('Automatikus modellválasztás bekapcsolva.');
      }, 'secondary')]],
    ['Hozzáférés', [
      action('Kapcsolatok', 'Fiókok, szolgáltatások és hibrid AI.', showConnections),
      action('Engedélyezett mappák', 'Az ORBIT által használható helyi mappák.', showAccess)]],
    ['Frissítés', [el('p', 'settings-version', 'Telepített verzió · ORBIT ' + ORBIT_VERSION), updateCard()]]
  ];
  if (window.showHands) pages[3][1].push(action('Gépvezérlés', 'A számítógép vezérlésének engedélyei.', () => {
    $('modal').close(); showHands();
  }));
  const fold = value => value.toLocaleLowerCase('hu').normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  let current = Number.isInteger(initialCategory) ? initialCategory : 0;
  const sections = pages.map(([title, rows], index) => {
    const section = el('section', 'settings-section');
    section.append(el('h3', '', title), ...rows);
    const tab = el('button', 'settings-category', title);
    tab.onclick = () => { current = index; search.value = ''; filter(); };
    navigation.append(tab);
    panel.append(section);
    return {title, rows, section, tab};
  });
  function filter() {
    const term = fold(search.value.trim());
    let count = 0;
    for (const [index, item] of sections.entries()) {
      const matchTitle = fold(item.title).includes(term);
      for (const row of item.rows) row.hidden = !(matchTitle || fold(row.textContent).includes(term));
      const match = item.rows.some(row => !row.hidden);
      item.tab.hidden = !match;
      item.section.hidden = term ? !match : index !== current;
      if (!item.section.hidden) count++;
      item.tab.setAttribute('aria-current', !term && index === current ? 'page' : 'false');
    }
    empty.hidden = count > 0;
    panel.scrollTop = 0;
  }
  search.oninput = filter;
  panel.append(empty);
  sidebar.append(search, navigation);
  body.append(sidebar, panel);
  filter();
  showModal('Beállítások', body);
  search.focus();
}

$('navSettings').onclick = showSettings;
applyPersonalSettings();

// Sample visible cards only. A light travels a short distance along one edge and disappears.
(()=>{
  const palettes=new Set(['graphite','prism','moire','porcelain']);
  const surfaces=['.command-turn','.turn-work','.command-composer','.library-item','.ap-hub-box','.ap-hub-row',
    '.memory-row','.mem-section','.mem-profile','.mem-taught-fact','.automation-card','.automation-run',
    '.publication-item','.settings-row','.theme-choice','.finder-card','.command-action','.inline-media-card',
    '.inspector','#portrait','.rail-button','.gallery-card','.ap-fold'];
  const selector=surfaces.join(',');
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  let last=null,timer;
  function schedule(){
    clearTimeout(timer);
    if(document.hidden||reduced.matches||document.documentElement.dataset.motion==='off'||
       !palettes.has(document.documentElement.dataset.theme))return;
    timer=setTimeout(pass,420+Math.random()*800);
  }
  function pass(){
    const scope=document.querySelector('dialog[open]')||document;
    const visible=[];
    for(const node of scope.querySelectorAll(selector)){
      if(node===last||node.querySelector(':scope > .edge-glint'))continue;
      const r=node.getBoundingClientRect();
      if(r.width<45||r.height<16||r.bottom<0||r.top>innerHeight||r.right<0||r.left>innerWidth)continue;
      const at=document.elementFromPoint(Math.max(0,Math.min(innerWidth-1,r.left+r.width/2)),Math.max(0,Math.min(innerHeight-1,r.top+r.height/2)));
      if(at&&node.contains(at))visible.push(node);
    }
    const card=visible[Math.floor(Math.random()*visible.length)];
    if(card){
      last=card;
      const light=el('span','edge-glint');
      light.setAttribute('aria-hidden','true');
      if(getComputedStyle(card).position==='static')card.classList.add('edge-anchor');
      const width=card.clientWidth,length=Math.min(width*.38,76+Math.random()*82);
      light.style.width=length+'px';
      light.style[Math.random()<.65?'bottom':'top']='1px';
      const range=Math.max(0,width-length-4),reverse=Math.random()<.5;
      const start=range*Math.random()*.25,end=range*(.75+Math.random()*.25);
      card.append(light);
      const animation=light.animate([
        {transform:'translateX('+(reverse?end:start)+'px)',opacity:0},
        {opacity:.94,offset:.25},{opacity:.87,offset:.7},
        {transform:'translateX('+(reverse?start:end)+'px)',opacity:0}
      ],{duration:900+Math.random()*800,easing:'ease-in-out'});
      animation.onfinish=animation.oncancel=()=>light.remove();
    }
    schedule();
  }
  function reset(){
    document.querySelectorAll('.edge-glint').forEach(n=>{n.getAnimations().forEach(a=>a.cancel());n.remove();});
    schedule();
  }
  new MutationObserver(reset).observe(document.documentElement,{attributes:true,attributeFilter:['data-theme','data-motion']});
  reduced.addEventListener('change',reset);
  document.addEventListener('visibilitychange',reset);
  schedule();
})();
