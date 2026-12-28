const clusterReview = (() => {
  const byId = id => document.getElementById(id);
  const form = byId('clusterForm'), groupList = byId('clusterGroups');
  const message = byId('clusterMessage'), validation = byId('clusterValidation');
  const filter = byId('clusterStatus'), tier = byId('clusterTier'), search = byId('clusterSearch');
  const photos = new Map(), ids = new Map();
  let groups = [], current, refreshPage, request = 0;
  const status = g => g.decision?.status || 'pending';
  const members = g => g.decision?.members || g.members;
  const label = id => String(photos.get(id)?.position ?? id);
  function element(tag, text) {
    const el = document.createElement(tag);
    el.textContent = text;
    return el;
  }
  function link(text, url) {
    const a = element('a', text);
    a.href = url;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    return a;
  }
  function photoLink(photo, inline) {
    const a = link('', '/benchmark#photo/'+encodeURIComponent(photo.example_id));
    const destination = photo.priority === 'remaining' ? 'Remaining photos' :
      photo.priority ? 'Adjudication' : 'Bundled samples';
    a.title = 'Open in '+destination+' · '+photo.file_title;
    // The full proposal editor stays open in its original tab.
    if (inline) a.onclick = event => jumpToPhoto(photo.example_id,event);
    return a;
  }
  function visible() {
    const q = search.value.trim().toLowerCase();
    return groups.filter(g => {
      if (filter.value === 'open' ? !['draft','pending'].includes(status(g)) :
          filter.value !== 'all' && status(g) !== filter.value) return false;
      if (tier.value && g.tier !== tier.value) return false;
      const keys = [...g.members, ...members(g)];
      if (q.startsWith('#')) return keys.some(id => label(id) === q.slice(1));
      return [g.title, g.proposal_id, g.decision?.cluster_id, ...keys.map(id => photos.get(id)?.file_title)]
        .join(' ').toLowerCase().includes(q);
    });
  }
  function showGroups() {
    const rows = visible();
    const count = s => groups.filter(g => status(g) === s).length;
    byId('clusterProgress').textContent = count('approved')+' approved · '+count('rejected')+
      ' rejected · '+count('draft')+' drafts · '+count('pending')+' pending';
    groupList.replaceChildren();
    if (!rows.length) groupList.append(element('p','No proposals match this filter.'));
    for (const g of rows) {
      const button = element('button',g.title);
      button.type = 'button';
      button.classList.toggle('active',current === g);
      button.append(element('span',g.tier+' · '+status(g)+' · '+members(g).map(label).join(', ')));
      button.onclick = () => { message.textContent = ''; select(g); };
      groupList.append(button);
    }
  }
  function select(g) {
    current = g;
    if (!byId('proposalDialog').open) showGroups();
    byId('clusterEditor').classList.toggle('hidden', !g);
    if (!g) return;
    byId('clusterTitle').textContent = g.title;
    byId('clusterEvidence').textContent = g.note;
    form.elements.cluster_id.value = g.decision?.cluster_id || g.proposal_id;
    form.elements.members.value = members(g).map(label).join(' | ');
    form.elements.note.value = g.decision?.note || '';
    form.querySelector('[value="draft"]').disabled = status(g) === 'approved';
    preview();
  }
  function readMembers() {
    return form.elements.members.value.split(/[|,\s]+/).filter(Boolean).map(k => k.replace(/^#/,''));
  }
  function preview() {
    const keys = readMembers();
    const grid = byId('clusterPhotos');
    grid.replaceChildren();
    const unknown = keys.filter(k => !ids.has(k));
    validation.textContent = unknown.length ? 'Unknown photos · '+unknown.join(', ') :
      new Set(keys).size !== keys.length ? 'Each photo can appear only once.' :
      keys.length < 2 ? 'Choose at least two photos.' : '';
    for (const key of new Set(keys)) {
      const photo = photos.get(ids.get(key));
      if (!photo) continue;
      const card = document.createElement('article');
      const url = '/benchmark/image/'+encodeURIComponent(photo.image_file);
      const jump = photoLink(photo,false), img = document.createElement('img');
      img.src = url;
      img.alt = photo.file_title;
      jump.append(img);
      const e = photo.evidence;
      const title = photo.position == null ? key : 'Pos '+key+' (B'+photo.batch+')';
      card.append(jump, element('strong',title), link('Full image ↗',url), link(photo.file_title,photo.permanent_link ||
        (e.revision ? 'https://commons.wikimedia.org/wiki/Special:PermanentLink/'+e.revision :
        'https://commons.wikimedia.org/wiki/'+encodeURIComponent(photo.file_title))));
      card.append(element('div',(photo.verified_subjects || []).join(' | ')));
      const meta = element('div',[e.time || 'Capture time unavailable',e.clock,e.model].filter(Boolean).join(' · '));
      meta.className = 'meta';
      card.append(meta);
      if (e.camera) {
        card.append(link(e.camera.map(n=>n.toFixed(6)).join(', ')+' · Google Maps ↗',
          'https://www.google.com/maps/search/?api=1&query='+encodeURIComponent(e.camera.join(','))));
      } else {
        card.append(element('div',e.gps_source==='Flagged'?'Disputed GPS excluded':'No camera coordinates'));
      }
      if (photo.cluster_id) card.append(element('strong','Assigned · '+photo.cluster_id));
      const remove = element('button','Remove from group');
      remove.type = 'button';
      remove.className = 'secondary';
      remove.onclick = () => {
        form.elements.members.value = keys.filter(k=>k!==key).join(' | ');
        preview();
      };
      card.append(remove);
      grid.append(card);
    }
  }
  for (const control of [filter,tier,search]) control.oninput = () => {
    message.textContent = '';
    select(visible()[0]);
  };
  form.elements.members.oninput = preview;
  byId('restoreCluster').onclick = () => {
    form.elements.cluster_id.value = current.original_cluster_id || current.proposal_id;
    form.elements.members.value = current.members.map(label).join(' | ');
    form.elements.note.value = '';
    preview();
  };
  form.onkeydown = event => {
    if (event.key === 'Enter' && event.target.tagName === 'INPUT') event.preventDefault();
  };
  async function saveDecision(g, values) {
    const response = await fetch('/benchmark/clusters',{
      method:'POST',headers:{'Content-Type':'application/json','X-SG-Cats':'review'},
      body:JSON.stringify({proposal_id:g.proposal_id,revision:g.decision?.revision || 0,...values})
    });
    const result = await response.json();
    if (!response.ok) throw new Error(typeof result.detail==='string' ? result.detail : 'Check the ID, positions and review note.');
    g.decision = result;
    return g.title+' · '+(values.status==='draft'?'Draft saved':values.status)+'.';
  }
  form.onsubmit = async event => {
    event.preventDefault();
    if (!current || !event.submitter?.value) return;
    preview();
    if (validation.textContent) return;
    const g = current, action = event.submitter.value;
    const payload = {
      status:action,
      cluster_id:form.elements.cluster_id.value.trim(),
      members:readMembers().map(k=>ids.get(k)), note:form.elements.note.value.trim()
    };
    const buttons = form.querySelectorAll('button');
    buttons.forEach(b=>b.disabled=true);
    const dialog = byId('proposalDialog');
    const inline = dialog.open;
    const report = inline ? validation : message;
    const refresh = refreshPage;
    report.textContent = '';
    byId('closeProposal').disabled = true;
    try {
      const text = await saveDecision(g,payload);
      if (inline) dialog.close();
      (inline ? byId('msg') : message).textContent = text;
      await refresh();
    } catch (err) {
      report.textContent = err.message || 'Unable to verify the save. Reload to check the decision.';
    } finally {
      buttons.forEach(b=>b.disabled=false);
      form.querySelector('[value="draft"]').disabled = current && status(current)==='approved';
      byId('closeProposal').disabled = false;
    }
  };
  function indexProposals(state, proposals) {
    const byPhoto = new Map();
    for (const g of proposals) {
      const stage = status(g);
      if (stage !== 'pending' && stage !== 'draft') continue;
      for (const id of members(g)) {
        if (!byPhoto.has(id)) byPhoto.set(id,[]);
        byPhoto.get(id).push({title:g.title, status:stage});
      }
    }
    for (const item of [...state.adjudication,...state.remaining]) {
      item.pendingClusters = byPhoto.get(item.example_id) || [];
    }
  }
  async function load(state, token) {
    const response = await fetch('/benchmark/clusters');
    if (!response.ok) throw new Error('Could not load cluster proposals.');
    const data = await response.json();
    if (token !== request) return false;
    const owner = new Map();
    for (const [cid, keys] of Object.entries(data.active || {})) {
      for (const key of keys) owner.set(key,cid);
    }
    groups = data.groups;
    indexProposals(state,groups);
    photos.clear();
    ids.clear();
    for (const p of [...data.samples,...state.adjudication,...state.remaining]) {
      if (data.active) p.cluster_id = owner.get(p.example_id) || null;
      photos.set(p.example_id,{...p,evidence:data.evidence[p.example_id] || {}});
      ids.set(label(p.example_id),p.example_id);
    }
    return true;
  }
  async function open(state,refresh) {
    const token = ++request;
    refreshPage = refresh;
    try {
      if (!await load(state,token)) return;
      const rows = visible();
      select(rows.find(g=>g.proposal_id===current?.proposal_id) || rows[0]);
    } catch {
      message.textContent = 'Unable to load cluster proposals. Reload this page to retry.';
    }
  }

  // Reuse the full editor outside the photo form. No nested forms or annotation refresh.
  function editHere(g,afterSave) {
    const dialog = byId('proposalDialog'), editor = byId('clusterEditor');
    const home = editor.parentElement, previous = current;
    byId('closeProposal').onclick = () => dialog.close();
    dialog.oncancel = event => { if (byId('closeProposal').disabled) event.preventDefault(); };
    dialog.onclose = () => {
      home.append(editor);
      current = previous;
    };
    refreshPage = afterSave;
    dialog.append(editor);
    dialog.showModal();
    select(g);
    dialog.scrollTop = 0;
  }

  function proposalCard(g,photo,afterSave) {
    const box = element('details','');
    box.open = ['pending','draft'].includes(status(g));
    const summary = element('summary','');
    const badge = element('span',status(g).toUpperCase());
    badge.className = 'badge '+status(g);
    summary.append(badge,'Cluster · '+g.title);
    const keys = members(g);
    const meta = element('div',g.tier+' · '+(g.decision?.cluster_id || g.proposal_id)+' · '+keys.length+' photos');
    meta.className = 'meta';
    box.append(summary,meta);
    const strip = element('div','');
    strip.className = 'proposal-members';
    for (const id of keys) {
      const member = photos.get(id);
      if (!member) continue;
      const url = '/benchmark/image/'+encodeURIComponent(member.image_file);
      const tile = element('div','');
      const selected = id===photo.example_id;
      const a = selected ? link('',url) : photoLink(member,true);
      const img = element('img','');
      img.src = url;
      img.alt = member.file_title;
      if (selected) a.className = 'selected';
      a.append(img,element('span',member.position==null?id:'Pos '+member.position));
      tile.append(a,link('Full image ↗',url));
      strip.append(tile);
    }
    box.append(strip,element('div',g.note));
    if (g.decision?.note) box.append(element('p',g.decision.note));
    const actions = element('div',''), error = element('div','');
    actions.className = 'cluster-tools';
    actions.style.marginTop = '.5rem';
    error.setAttribute('role','alert');
    async function decide(action) {
      const buttons = actions.querySelectorAll('button');
      buttons.forEach(btn=>btn.disabled=true);
      error.textContent = '';
      try {
        const text = await saveDecision(g,{
          status:action,cluster_id:g.decision?.cluster_id || g.proposal_id,
          members:keys,note:g.decision?.note || ''
        });
        byId('msg').textContent = text;
        await afterSave();
      } catch (err) {
        error.textContent = err.message || 'Unable to verify the cluster save.';
      } finally {
        buttons.forEach(btn=>btn.disabled=false);
      }
    }
    function button(text,style,action) {
      const control = element('button',text);
      control.type = 'button';
      control.className = style;
      control.onclick = action;
      actions.append(control);
    }
    if (status(g)!=='approved') button('Approve','',()=>decide('approved'));
    button('Edit','secondary',()=>editHere(g,afterSave));
    if (status(g)!=='rejected') button('Reject','reject',()=>decide('rejected'));
    box.append(actions,error);
    return box;
  }

  async function forPhoto(photo,state,changed) {
    const token = ++request, panel = byId('photoProposals');
    panel.replaceChildren();
    if (!photo) return;
    try {
      if (!await load(state,token)) return;
      const matches = groups.filter(g=>members(g).includes(photo.example_id));
      const afterSave = async () => {
        if (token!==request) return;
        await forPhoto(photo,state,changed);
        changed();
      };
      for (const g of matches) panel.append(proposalCard(g,photo,afterSave));
    } catch {
      if (token===request) panel.textContent = 'Unable to load cluster proposals. Reselect the photo to retry.';
    }
  }
  return {open,forPhoto,indexProposals};
})();

const photoClusters = (() => {
  const byId = id => document.getElementById(id);
  const dialog = byId('assignDialog'), form = byId('assignForm');
  const save = byId('assignSave'), cancel = byId('assignCancel');
  const error = byId('assignError'), grid = byId('assignPhotos');
  let request = 0;
  cancel.onclick = () => dialog.close();
  dialog.oncancel = event => { if (cancel.disabled) event.preventDefault(); };

  async function open(photo, state, create, done) {
    const token = ++request;
    const fields = form.elements;
    form.reset();
    form.onsubmit = event => event.preventDefault();
    form.oninput = null;
    grid.replaceChildren();
    fields.destination.replaceChildren();
    save.disabled = true;
    cancel.disabled = false;
    const buttonText = create ? 'Create cluster' : 'Add photos';
    save.textContent = buttonText;
    byId('assignHeading').textContent = create ? 'New cluster' : 'Add to an existing cluster';
    byId('assignCurrent').textContent = (photo.position == null ? photo.example_id : 'Pos '+photo.position)+' · '+photo.file_title;
    byId('assignSelectLabel').hidden = create;
    byId('assignTitleLabel').hidden = byId('assignIdLabel').hidden = !create;
    fields.cluster_id.disabled = !create;
    fields.destination.disabled = create;
    fields.cluster_id.value = 'cl_'+(photo.position == null ? photo.example_id : 'pos_'+photo.position);
    error.textContent = 'Loading clusters…';
    dialog.showModal();
    let data;
    try {
      const response = await fetch('/benchmark/clusters');
      if (!response.ok) throw Error();
      data = await response.json();
    } catch {
      if (token===request) error.textContent = 'Could not load the cluster list. Close and retry.';
      return;
    }
    if (!dialog.open || token!==request) return;
    const photos = new Map(), ids = new Map(), owner = new Map();
    const label = id => String(photos.get(id)?.position ?? id);
    for (const p of [...data.samples,...state.adjudication,...state.remaining]) {
      photos.set(p.example_id,p);
      ids.set(label(p.example_id),p.example_id);
    }
    for (const [cid,members] of Object.entries(data.active)) {
      for (const id of members) owner.set(id,cid);
    }
    const current = photo.example_id;
    const assigned = owner.get(current);
    const titles = new Map(data.groups.filter(g=>g.decision?.status==='approved')
      .map(g=>[g.decision.cluster_id,g.title]));
    if (!create) {
      fields.destination.add(new Option('Choose a cluster…',''));
      for (const cid of Object.keys(data.active).sort()) {
        const name = titles.get(cid);
        const summary = data.active[cid].map(label).join(' | ');
        fields.destination.add(new Option([cid,name!==cid?name:'',summary].filter(Boolean).join(' · '),cid));
      }
      fields.destination.value = assigned || '';
      fields.destination.disabled = !!assigned;
    }
    function preview() {
      save.disabled = true;
      grid.replaceChildren();
      const cid = create ? fields.cluster_id.value.trim() : fields.destination.value;
      const existing = !create && Object.hasOwn(data.active,cid) ? data.active[cid] : [];
      const selected = new Set([...existing,current]);
      const warnings = [];
      if (create && !/^[A-Za-z0-9_-]{1,128}$/.test(cid)) warnings.push('Use letters, numbers, underscores or hyphens for the ID.');
      if (create && Object.hasOwn(data.active,cid)) warnings.push('That cluster exists. Choose Add to cluster instead.');
      for (const key of fields.extra.value.split(/[|,\s]+/).filter(Boolean)) {
        const id = ids.get(key.replace(/^#/,''));
        if (id) selected.add(id);
        else warnings.push('Unknown position or sample ID · '+key);
      }
      for (const id of selected) {
        const p = photos.get(id);
        if (!p) { warnings.push('An existing member is unavailable. Reload to check.'); continue; }
        const prior = existing.includes(id);
        if (!prior && owner.has(id)) warnings.push(label(id)+' already belongs to '+owner.get(id)+'.');
        const card = document.createElement('div');
        const img = document.createElement('img');
        img.src = '/benchmark/image/'+encodeURIComponent(p.image_file);
        img.alt = p.file_title;
        const caption = document.createElement('strong');
        caption.textContent = (prior?'Existing':id===current?'Current':'Adding')+' · '+label(id);
        card.append(img,caption,document.createTextNode(p.file_title));
        grid.append(card);
      }
      error.textContent = warnings.join(' ');
      const additions = [...selected].filter(id=>!existing.includes(id));
      if (!cid || warnings.length || !additions.length || selected.size<2) {
        if (!warnings.length && cid) error.textContent = 'Enter at least one more photo.';
        save.textContent = buttonText;
        return null;
      }
      save.textContent = buttonText+' · '+selected.size+' total';
      save.disabled = false;
      return {cluster_id:cid, existing_members:existing, members:additions,
        title:create?fields.title.value.trim():''};
    }
    form.oninput = preview;
    form.onsubmit = async event => {
      event.preventDefault();
      if (cancel.disabled) return;
      const payload = preview();
      if (!payload) return;
      cancel.disabled = save.disabled = true;
      form.oninput = null;
      try {
        const response = await fetch('/benchmark/clusters/assign',{
          method:'POST',headers:{'Content-Type':'application/json','X-SG-Cats':'review'},
          body:JSON.stringify(payload)
        });
        const result = await response.json();
        if (!response.ok) {
          error.textContent = typeof result.detail==='string'?result.detail:'Check the cluster ID and photo list.';
          return;
        }
        for (const id of result.members) owner.set(id,result.cluster_id);
        for (const p of [...state.adjudication,...state.remaining]) p.cluster_id = owner.get(p.example_id) || null;
        dialog.close();
        done();
        byId('msg').textContent = 'Saved '+result.cluster_id+' · '+result.members.length+' photos.';
      } catch {
        error.textContent = 'Unable to verify the save. Reopen the dialog to check membership.';
      } finally {
        cancel.disabled = false;
        form.oninput = preview;
      }
    };
    preview();
    if (create) fields.cluster_id.select();
    else if (assigned) fields.extra.focus();
    else fields.destination.focus();
  }
  return {open};
})();
