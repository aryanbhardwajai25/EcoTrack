(() => {
  const csrf = document.querySelector('meta[name="csrf-token"]').content;
  const cards = document.getElementById('food-cards'), plate = document.getElementById('meal-plate'), items = document.getElementById('meal-items');
  const status = document.getElementById('food-status'), retry = document.getElementById('food-retry'), estimateRetry = document.getElementById('food-estimate-retry');
  const meal = new Map(); let factors = [], timer, selected = null, dragging = null, requestNumber = 0;
  const api = async (url, options = {}) => { const r = await fetch(url, { ...options, headers: { ...(options.headers || {}), ...(options.method ? { 'X-CSRF-Token': csrf } : {}) } }); const data = await r.json(); if (!r.ok) throw new Error(data.error || 'Unable to get the estimate.'); return data; };
  async function refresh() {
    const version = ++requestNumber, entries = [...meal.entries()];
    if (!entries.length) { document.getElementById('meal-total').textContent = '0.000'; document.getElementById('meal-comparison').textContent = 'Add a food to see your meal estimate.'; document.getElementById('save-meal').disabled = true; estimateRetry.hidden = true; return; }
    document.getElementById('meal-comparison').textContent = 'Updating your estimate…'; estimateRetry.hidden = true;
    try {
      const previews = await Promise.all(entries.map(([item, count]) => api('/api/preview', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ category: 'food', item, quantity: count }) })));
      if (version !== requestNumber) return;
      const total = previews.reduce((sum, p) => sum + p.co2e_kg, 0);
      document.getElementById('meal-total').textContent = total.toFixed(3);
      document.getElementById('meal-comparison').textContent = `About the same CO₂e as driving ${(total / .1708).toFixed(1)} km by car.`;
      document.getElementById('save-meal').disabled = false;
      entries.forEach(([item], i) => { const node = [...items.children].find(row => row.dataset.item === item); if (node) node.querySelector('.food-clouds').textContent = '☁️'.repeat(Math.max(1, Math.min(5, Math.ceil(previews[i].co2e_kg)))); });
    } catch (_) { if (version === requestNumber) { document.getElementById('meal-comparison').textContent = 'We couldn’t update this estimate.'; estimateRetry.hidden = false; document.getElementById('save-meal').disabled = true; } }
  }
  function add(item) { if (!item) return; meal.set(item, (meal.get(item) || 0) + 1); drawPlate(); clearTimeout(timer); timer = setTimeout(refresh, 150); }
  function drawPlate() {
    items.replaceChildren(); document.querySelector('.plate-instruction').hidden = meal.size > 0;
    for (const [item, count] of meal) { const factor = factors.find(f => f.item === item), row = document.createElement('article'); row.className = 'meal-item'; row.dataset.item = item;
      row.innerHTML = `<span aria-hidden="true">${factor?.diet_type === 'veg' ? '🥬' : '🍗'}</span><strong>${item.replaceAll('_', ' ')}</strong><span class="diet-badge ${factor?.diet_type || ''}">${factor?.diet_type || 'Mixed'}</span><span class="food-clouds" aria-label="Estimated emissions">☁️</span><div class="serving-controls"><button type="button" data-change="-1" aria-label="Remove serving of ${item.replaceAll('_', ' ')}">−</button><span>${count} serving${count === 1 ? '' : 's'}</span><button type="button" data-change="1" aria-label="Add serving of ${item.replaceAll('_', ' ')}">+</button></div>`;
      row.querySelectorAll('[data-change]').forEach(b => b.addEventListener('click', () => { const n = count + Number(b.dataset.change); if (n <= 0) meal.delete(item); else meal.set(item, n); drawPlate(); refresh(); })); items.append(row);
    }
  }
  async function init() {
    status.textContent = 'Loading foods…'; retry.hidden = true;
    try { const data = await api('/api/factors'); factors = data.categories.food || []; cards.replaceChildren(); factors.forEach(f => { const button = document.createElement('button'); button.type = 'button'; button.className = 'food-card'; button.draggable = true; button.setAttribute('aria-label', `Add ${f.item.replaceAll('_', ' ')} to meal`); button.innerHTML = `<span aria-hidden="true">${f.diet_type === 'veg' ? '🥗' : '🍽️'}</span><strong>${f.item.replaceAll('_', ' ')}</strong><small class="diet-badge ${f.diet_type || ''}">${f.diet_type || 'Mixed'}</small>`; button.addEventListener('click', () => add(f.item)); button.addEventListener('keydown', e => { if (e.key === ' ') { e.preventDefault(); selected = f.item; status.textContent = `${f.item.replaceAll('_', ' ')} selected. Press Enter on the meal plate to add it.`; } }); button.addEventListener('dragstart', e => e.dataTransfer.setData('text/plain', f.item)); button.addEventListener('pointerdown', e => { if (e.pointerType !== 'mouse') { selected = f.item; dragging = f.item; } }); cards.append(button); }); status.textContent = factors.length ? 'Tap or press Enter on a food to add it. For keyboard placement, press Space to select and Enter on the plate.' : 'No foods are available right now.'; }
    catch (_) { status.textContent = 'We couldn’t load foods. Please try again.'; retry.hidden = false; }
  }
  retry.addEventListener('click', init); estimateRetry.addEventListener('click', refresh);
  plate.addEventListener('dragover', e => e.preventDefault()); plate.addEventListener('drop', e => { e.preventDefault(); const item = e.dataTransfer.getData('text/plain'); if (factors.some(f => f.item === item)) add(item); });
  document.addEventListener('pointerup', e => { if (e.pointerType === 'mouse' || !dragging) return; const target = document.elementFromPoint(e.clientX, e.clientY); if (target?.closest('#meal-plate')) add(dragging); dragging = null; });
  plate.addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && selected) { e.preventDefault(); add(selected); selected = null; } });
  document.getElementById('save-meal').addEventListener('click', async e => { const button = e.currentTarget; button.disabled = true; document.getElementById('meal-comparison').textContent = 'Saving meal…'; try { await api('/api/activities', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ activity_date: new Date().toISOString().slice(0, 10), items: [...meal].map(([item, quantity]) => ({ category: 'food', item, quantity, notes: document.getElementById('meal-time').value })) }) }); document.getElementById('meal-comparison').textContent = 'Meal saved! Your dashboard is up to date.'; setTimeout(() => { window.location.href = '/dashboard'; }, 700); } catch (_) { document.getElementById('meal-comparison').textContent = 'We couldn’t save your meal. Please try again.'; button.disabled = false; } });
  init();
})();
