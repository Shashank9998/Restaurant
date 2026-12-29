(()=> {
 function init(){
  const wrap=document.querySelector('.back-top-wrap'),link=wrap?.querySelector('.back-top');
  if(!link)return;
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  let pending=false;
  function update(){
   const target=document.scrollingElement||document.documentElement;
   const y=Math.max(0,target.scrollTop),maximum=Math.max(0,target.scrollHeight-target.clientHeight);
   const fraction=maximum?Math.min(1,y/maximum):0;
   wrap.style.setProperty('--scroll-progress',Math.round(fraction*360)+'deg');
   link.classList.toggle('at-top',y<5);
   pending=false;
  }
  function schedule(){if(!pending){pending=true;requestAnimationFrame(update);}}
  window.addEventListener('scroll',schedule,{passive:true});
  window.addEventListener('resize',schedule,{passive:true});
  link.addEventListener('click',e=>{
   e.preventDefault();
   window.scrollTo({top:0,left:0,behavior:reduced.matches?'instant':'smooth'});
   schedule();
  });
  update();
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init,{once:true});else init();
})();
