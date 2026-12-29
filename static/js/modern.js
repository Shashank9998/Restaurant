/* Progressive UI enhancement. Native HTML fields and server validation remain functional. */
document.addEventListener('DOMContentLoaded', () => {
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // Accessible mobile navigation with native Bootstrap collapse and custom animations.
  const menu = document.getElementById('navigation');
  const menuToggle = document.querySelector('.menu-toggle');
  if (menu && menuToggle && window.bootstrap) {
    const instance = () => bootstrap.Collapse.getOrCreateInstance(menu, {toggle:false});
    menu.addEventListener('shown.bs.collapse', () => menu.classList.add('menu-entered'));
    menu.addEventListener('hide.bs.collapse', () => menu.classList.remove('menu-entered'));
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape' && menu.classList.contains('show')) {
        instance().hide(); menuToggle.focus();
      }
    });
    document.addEventListener('click', e => {
      if (menu.classList.contains('show') && !menu.contains(e.target) && !menuToggle.contains(e.target)) instance().hide();
    });
    window.matchMedia('(min-width:1200px)').addEventListener('change', e => {
      if (e.matches && menu.classList.contains('show')) instance().hide();
    });
  }

  if ('IntersectionObserver' in window && !reduced) {
    const panels = document.querySelectorAll('[data-animate], .section-heading, .food-card, .experience-card, .offer-band, .value-card');
    const observer = new IntersectionObserver(entries => {
      entries.forEach(entry => {
        if (entry.isIntersecting) {
          entry.target.classList.add('reveal-visible'); observer.unobserve(entry.target);
        }
      });
    }, {threshold: .08, rootMargin: '0px 0px -12px 0px'});
    panels.forEach((element, i) => {
      // Reveal only below the initial viewport and never hide focused content.
      if (element.getBoundingClientRect().top > window.innerHeight - 20) {
        element.classList.add('reveal-ready');
        element.style.setProperty('--reveal-delay', (i%3)*55+'ms');
        observer.observe(element);
      }
    });
  }

  function markTouched(control) {
    const shell = control.closest('.field');
    if (!shell) return;
    if (control.validity && !control.validity.valid) shell.classList.add('client-invalid');
    else shell.classList.remove('client-invalid');
    shell.classList.toggle('has-value', control.type === 'checkbox' ? control.checked : !!control.value);
  }
  document.querySelectorAll('input:not([type=hidden]), textarea, select').forEach(control => {
    control.addEventListener('blur', () => markTouched(control));
    control.addEventListener('change', () => markTouched(control));
    control.addEventListener('input', () => {
      if (control.closest('.client-invalid')) markTouched(control);
    });
    control.addEventListener('invalid', () => markTouched(control));
  });

  // Password visibility: the original password field retains its name and value.
  document.querySelectorAll('input[type=password]').forEach(input => {
    const parent = input.parentElement;
    parent.classList.add('password-shell');
    const toggle = document.createElement('button');
    toggle.type = 'button'; toggle.className = 'password-toggle';
    toggle.setAttribute('aria-label','Show password'); toggle.setAttribute('aria-pressed','false');
    toggle.innerHTML = '<i class="bi bi-eye" aria-hidden="true"></i>';
    toggle.addEventListener('click', () => {
      const showing = input.type === 'text';
      input.type = showing ? 'password' : 'text';
      toggle.setAttribute('aria-label', showing ? 'Show password' : 'Hide password');
      toggle.setAttribute('aria-pressed', String(!showing));
      toggle.firstElementChild.className = showing ? 'bi bi-eye' : 'bi bi-eye-slash';
    });
    parent.append(toggle);
  });

  // Searchable dropdowns: the library synchronizes the original select and change events.
  if (window.TomSelect) {
    document.querySelectorAll('select:not([multiple])').forEach(select => {
      if (select.disabled || select.tomselect || select.options.length <= 1) return;
      try {
        const panelSelect = Boolean(select.closest('.panel-body'));
        const empty = [...select.options].find(option => !option.value);
        const placeholder = select.getAttribute('data-placeholder') || (select.required ? 'Choose an option' : '');
        if (empty && /^-+$/.test(empty.text.trim())) empty.text = select.required ? placeholder : 'None';
        const selectSettings = {
          create:false, allowEmptyOption:!select.required, maxItems:1, maxOptions:null,
          hideSelected:false, searchField:['text'],
          dropdownParent:'body', copyClassesToDropdown:false,
          closeAfterSelect:true, selectOnTab:true,
          placeholder,
        };
        if(panelSelect){ selectSettings.searchField=[]; selectSettings.controlInput=null; }
        const instance = new TomSelect(select, selectSettings);
        instance.wrapper.classList.remove('form-select','form-control','form-select-dark','form-control-dark');
        // Keep the options inside the visible viewport, including on small phones.
        const originalPosition = instance.positionDropdown.bind(instance);
        instance.positionDropdown = () => {
          originalPosition();
          const rect = instance.control.getBoundingClientRect();
          const viewport = window.visualViewport;
          const top = viewport ? viewport.offsetTop : 0;
          const bottom = top + (viewport ? viewport.height : innerHeight);
          const below = bottom-rect.bottom-14;
          const above = rect.top-top-14;
          const flip = below < 220 && above > below;
          const space = Math.max(80, Math.min(250, flip ? above : below));
          instance.dropdown_content.style.maxHeight = space+'px';
          instance.dropdown.classList.toggle('opens-up',flip);
          if (flip) {
            instance.dropdown.style.top = window.scrollY+rect.top-instance.dropdown.offsetHeight-8+'px';
          }
        };
        instance.on('dropdown_open', () => {
          instance.dropdown.classList.add('copper-dropdown');
          instance.positionDropdown();
        });
        const reposition = () => { if (instance.isOpen) instance.positionDropdown(); };
        window.addEventListener('scroll',reposition,{passive:true});
        window.visualViewport?.addEventListener('resize',reposition);
        window.visualViewport?.addEventListener('scroll',reposition);
        instance.on('change', () => { markTouched(select); instance.wrapper.classList.remove('field-invalid'); });
        select.addEventListener('invalid', () => {
          instance.wrapper.classList.add('field-invalid');
          if (select.offsetParent !== null || instance.wrapper.offsetParent !== null) instance.focus();
        });
      } catch (error) { console.warn('Dropdown enhancement unavailable',error); }
    });
  }

  // The original field continues submitting Django-compatible ISO values; the visible
  // field has a friendlier format and a themed calendar/time control.
  if (window.flatpickr) {
    document.querySelectorAll('input[type="datetime-local"],input[type="date"],input[type="time"]').forEach(input => {
      if (input.disabled || input.readOnly) return;
      const type = input.type;
      const isDateTime = type==='datetime-local';
      const isTime = type==='time';
      const value = input.value;
      const oldId = input.id;
      try {
        flatpickr(input,{
          altInput:true, allowInput:true, disableMobile:true,
          enableTime:isDateTime || isTime, noCalendar:isTime,
          time_24hr:false, minuteIncrement:5,
          dateFormat:isDateTime ? 'Y-m-d\\TH:i' : isTime ? 'H:i' : 'Y-m-d',
          altFormat:isDateTime ? 'd M Y, h:i K' : isTime ? 'h:i K' : 'd M Y',
          defaultDate:value || undefined,
          onReady:(dates,dateStr,fp)=>{
            const visible=fp.altInput;
            visible.classList.add('copper-picker');
            visible.placeholder=isDateTime?'Choose date & time':isTime?'Choose time':'Choose date';
            visible.setAttribute('autocomplete','off');
            if(oldId){
              visible.id=oldId+'__display';
              document.querySelectorAll('label').forEach(label=>{
                if(label.htmlFor===oldId) label.htmlFor=visible.id;
              });
            }
            ['aria-label','aria-describedby','aria-invalid','aria-required'].forEach(attr=>{
              if(input.hasAttribute(attr)) visible.setAttribute(attr,input.getAttribute(attr));
            });
            if(input.required) visible.required=true;
            const wrapper=visible.parentElement;
            wrapper.classList.add('picker-shell');
            const icon=document.createElement('i');
            icon.className='picker-icon bi '+(isTime?'bi-clock':'bi-calendar3');
            icon.setAttribute('aria-hidden','true'); wrapper.append(icon);
            fp.calendarContainer.classList.add('copper-calendar');
          },
          onChange:()=>markTouched(input),
        });
      } catch(error) { console.warn('Date/time enhancement unavailable',error); }
    });
    // Pair reservation start/end. Changing start updates the earliest selectable end,
    // while the backend still checks exact ordering and slot conflicts.
    document.querySelectorAll('form').forEach(form=>{
      const start=form.querySelector('input[name=start_at]');
      const end=form.querySelector('input[name=end_at]');
      if(start?._flatpickr && end?._flatpickr){
        const sync=()=>{
          const date=start._flatpickr.selectedDates[0];
          if(date) end._flatpickr.set('minDate',date);
        };
        start.addEventListener('change',sync);
        if(start._flatpickr.selectedDates.length && !end._flatpickr.selectedDates.length) sync();
      }
    });
  }

  // Quantity and guest count steppers preserve the native number input.
  document.querySelectorAll('input[type=number][name=quantity],input[type=number][name=guest_count]').forEach(input=>{
    const box=document.createElement('div');box.className='number-stepper'+(input.name==='guest_count'?' guest-stepper':'');
    input.parentNode.insertBefore(box,input);box.appendChild(input);
    const make=(label,icon,delta)=>{
      const b=document.createElement('button');b.type='button';b.className='step-button';
      b.setAttribute('aria-label',label);b.innerHTML='<i class="bi '+icon+'" aria-hidden="true"></i>';
      b.addEventListener('click',()=>{
        try { delta>0 ? input.stepUp() : input.stepDown(); }
        catch { input.value=Number(input.value||input.min||0)+delta; }
        input.dispatchEvent(new Event('input',{bubbles:true}));
        input.dispatchEvent(new Event('change',{bubbles:true}));
      });
      return b;
    };
    box.insertBefore(make('Decrease '+input.name.replace('_',' '),'bi-dash',-1),input);
    box.appendChild(make('Increase '+input.name.replace('_',' '),'bi-plus',1));
  });
});
