(() => {
  'use strict';
  function init() {
    const side = document.querySelector('#sidebar');
    const scrim = document.querySelector('.panel-scrim');
    const menu = document.querySelector('#side-toggle');
    const mq = matchMedia('(max-width: 991px)');
    const nav = side?.querySelector('.sidebar-links');
    const links = Array.from(nav?.querySelectorAll('a') || []);
    const here = location.pathname.replace(/\/$/, '') || '/';
    const best = links.map(link => ({link, path:new URL(link.href).pathname.replace(/\/$/, '')}))
      .filter(({path}) => here === path || here.startsWith(path + '/'))
      .sort((a,b) => b.path.length-a.path.length)[0];
    if(best) {
      best.link.classList.add('current');
      best.link.setAttribute('aria-current','page');
    }
    function setNav(open, focus=false) {
      if(!side || !menu || !scrim) return;
      open = !!open && mq.matches;
      side.classList.toggle('open',open);
      scrim.hidden = !open;
      menu.setAttribute('aria-expanded', String(open));
      menu.setAttribute('aria-label', open?'Close navigation':'Open navigation');
      side.inert = mq.matches && !open;
      if(focus && !open) menu.focus();
    }
    menu?.addEventListener('click',() => setNav(!side.classList.contains('open')));
    scrim?.addEventListener('click',() => setNav(false,true));
    document.addEventListener('keydown',e => { if(e.key==='Escape' && side?.classList.contains('open')) setNav(false,true); });
    mq.addEventListener('change',() => setNav(false));
    setNav(false);
    // Keep every operational action clearly separated, including legacy panel screens.
    document.querySelectorAll('.panel-content table').forEach(table=>{
      const cells=Array.from(table.querySelectorAll('thead tr:first-child th'));
      if(!cells.length)return;
      const rows=Array.from(table.querySelectorAll('tbody tr'));
      if(rows.every(row=>row.cells.length===cells.length || (row.cells.length===1 && row.cells[0].colSpan>1))){
        table.classList.add('mobile-card-table');
        rows.forEach(row=>{
          if(row.cells.length!==cells.length){row.classList.add('empty-table-row');return;}
          Array.from(row.cells).forEach((td,i)=>{
            if(!td.dataset.label)td.dataset.label=cells[i].textContent.trim();
          });
        });
      }
    });
    document.querySelectorAll('.panel-content :is(td, .paper) form').forEach(form=>{
      if(form.matches('[data-switch]'))return;
      if(form.querySelectorAll('.btn').length>1)form.classList.add('action-form');
    });
    document.querySelectorAll('.panel-content td').forEach(td=>{
      if(td.closest('.catalog-table'))return;
      const direct=Array.from(td.children).filter(el=>el.matches('.btn, form'));
      if(direct.length>1){
        const group=document.createElement('div');group.className='panel-actions';
        direct[0].before(group);
        direct.forEach(el=>group.appendChild(el));
      }
    });
    function toast(message, error=false){
      if(window.Toastify){
        window.Toastify({text:message,duration:5000,close:true,gravity:'top',position:'right',stopOnFocus:true,className:'cc-toast '+(error?'cc-toast-error':'cc-toast-success'),style:{background:error?'linear-gradient(135deg,#9f3e32,#bc6038)':'linear-gradient(135deg,#163b2d,#285b43)'}}).showToast();
        return;
      }
      const region=document.querySelector('.panel-toast-region');
      if(!region)return;
      const el=document.createElement('div');el.className='panel-toast'+(error?' error':'');
      const icon=document.createElement('i');icon.className='bi '+(error?'bi-exclamation-circle':'bi-check-circle-fill');icon.setAttribute('aria-hidden','true');
      const msg=document.createElement('span');msg.textContent=message;
      const close=document.createElement('button');close.type='button';close.textContent='×';close.setAttribute('aria-label','Dismiss notification');
      close.addEventListener('click',()=>el.remove());
      el.append(icon,msg,close);region.replaceChildren(el);
      setTimeout(()=>el.remove(),4500);
    }
    document.querySelectorAll('form[data-switch]').forEach(form=>{
      form.addEventListener('submit',async e=>{
        if(!window.fetch)return;
        e.preventDefault();
        const button=form.querySelector('.catalog-switch'), desired=form.querySelector('input[name=enabled]');
        if(button.disabled)return;
        button.disabled=true;button.setAttribute('aria-busy','true');
        try{
          const response=await fetch(form.action,{method:'POST',body:new FormData(form),headers:{Accept:'application/json'},credentials:'same-origin'});
          if(!response.ok)throw new Error('Save failed');
          const data=await response.json();
          if(typeof data.enabled!=='boolean')throw new Error('Invalid response');
          button.classList.toggle('is-on',data.enabled);
          button.setAttribute('aria-checked',String(data.enabled));
          button.querySelector('.switch-label').textContent=data.enabled?form.dataset.onLabel:form.dataset.offLabel;
          desired.value=data.enabled?'0':'1';
          for(const [key,value] of Object.entries(data.stats||{})){
            const item=document.querySelector('[data-stat="'+key+'"]');
            if(item && value!==null)item.textContent=value;
          }
          toast(data.message||'Changes saved.');
          if(form.closest('[data-catalog]')?.dataset.filterActive==='yes'){
            setTimeout(()=>location.reload(),650);
          }
        }catch(err){toast('Could not update. Refresh the page and check the saved status.',true);}
        finally{button.disabled=false;button.removeAttribute('aria-busy');}
      });
    });
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init,{once:true});else init();
})();
