document.addEventListener('DOMContentLoaded',()=>{
  document.querySelectorAll('form[data-confirm]').forEach(form=>form.addEventListener('submit',e=>{if(!confirm(form.dataset.confirm))e.preventDefault()}));
  const checkout=document.getElementById('checkout-form'),type=document.getElementById('id_service_type');
  if(checkout&&type){const update=()=>{const groups={booking:'DINE_IN',pickup_at:'TAKEAWAY',delivery_address:'DELIVERY',contact_phone:'DELIVERY'};for(const [k,v] of Object.entries(groups)){const el=checkout.querySelector('[data-field="'+k+'"]');if(el)el.hidden=(type.value!==v&&!el.querySelector('.field-error'));}};type.addEventListener('change',update);update()}
  const live=document.getElementById('live-status');if(live){let initial=live.textContent.trim();setInterval(async()=>{try{const res=await fetch(live.dataset.track,{headers:{Accept:'application/json'},cache:'no-store'});if(res.ok){const d=await res.json();if(d.label!==initial || String(d.payment_pending)!==live.dataset.pending)location.reload()}}catch(e){}},15000)}
});
