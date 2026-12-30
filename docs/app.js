/* Katalog podróży: logika strony. Bez bibliotek, dane z data/catalog.json. */
(() => {
  'use strict';

  const $ = (s, el = document) => el.querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const zl = (n) => (n == null ? '—' : new Intl.NumberFormat('pl-PL', { maximumFractionDigits: 0 }).format(n) + ' zł');
  const num = (n, d = 1) => (n == null ? '—' : new Intl.NumberFormat('pl-PL', { maximumFractionDigits: d }).format(n));
  const MONTHS = ['sty', 'lut', 'mar', 'kwi', 'maj', 'cze', 'lip', 'sie', 'wrz', 'paź', 'lis', 'gru'];
  const MONTHS_FULL = ['styczeń', 'luty', 'marzec', 'kwiecień', 'maj', 'czerwiec', 'lipiec', 'sierpień', 'wrzesień', 'październik', 'listopad', 'grudzień'];
  const WEIGHTS = { climate: 0.25, crowd: 0.25, access: 0.15, price: 0.15, hotel: 0.2, dog: 0.2 };
  const LABELS = { climate: 'Klimat', crowd: 'Mało tłumów', access: 'Dojazd z GDN', price: 'Cena lotu', hotel: 'Hotel dla rodziny', dog: 'Pies' };
  const store = {
    get(k, d) { try { const v = localStorage.getItem('kp:' + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
    set(k, v) { try { localStorage.setItem('kp:' + k, JSON.stringify(v)); } catch { /* tryb prywatny */ } },
  };

  let DATA = null;
  let HIST = null;
  const state = {
    month: null,
    dog: store.get('dog', false),
    direct: store.get('direct', false),
    room: store.get('room', false),
    favOnly: store.get('favOnly', false),
    favs: new Set(store.get('favs', [])),
    rbSort: { key: 'score', dir: -1 },
    dealTag: 'wszystkie',
  };

  const srcLink = (u) => (u ? `<span class="src">[<a href="${esc(u)}" target="_blank" rel="noopener">${esc(host(u))}</a>]</span>` : '<span class="src">[brak źródła]</span>');
  function host(u) { try { return new URL(u).hostname.replace(/^www\./, ''); } catch { return 'źródło'; } }

  function nextMonths(n = 12) {
    const d = new Date();
    const out = [];
    for (let i = 0; i < n; i++) {
      const x = new Date(d.getFullYear(), d.getMonth() + i, 1);
      out.push(`${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, '0')}`);
    }
    return out;
  }
  const mIdx = (ym) => Number(ym.slice(5, 7));
  const mLabel = (ym) => `${MONTHS_FULL[mIdx(ym) - 1]} ${ym.slice(0, 4)}`;

  function childAge(ym) {
    const [by, bm] = (DATA.child_birth_month || '2025-08').split('-').map(Number);
    const [y, m] = ym.split('-').map(Number);
    const months = (y - by) * 12 + (m - bm);
    const yrs = Math.floor(months / 12);
    const mo = months % 12;
    return { months, text: yrs > 0 ? `${yrs} ${yrs === 1 ? 'rok' : yrs < 5 ? 'lata' : 'lat'}${mo ? ` i ${mo} mies.` : ''}` : `${mo} mies.` };
  }

  // ---------- ocena kierunku ----------
  const clamp = (x) => Math.max(0, Math.min(1, x));
  function comfort(t) {
    if (t == null) return null;
    if (t >= 22 && t <= 28) return 1;
    if (t < 22) return clamp(1 - (22 - t) / 10);
    return clamp(1 - (t - 28) / 6);
  }
  const homeFlights = (d) => (d.flights || []).filter((f) => f.from === DATA.profile.home_airport);
  const hasDirect = (d) => homeFlights(d).some((f) => f.direct);

  function components(d, ym) {
    const m = String(mIdx(ym));
    const c = {};
    const why = {};
    const cl = d.climate && d.climate[m];
    c.climate = cl ? comfort(cl.tmax) : null;
    why.climate = cl ? `${num(cl.tmax)}°C w dzień, ${num(cl.rain_days)} dni z deszczem` : 'brak danych';

    if (d.crowd && d.season && d.season.share[m] != null) {
      const share = d.season.share[m];
      const idx = d.crowd.per_resident * (share / 8.333);
      c.crowd = 1 / (1 + idx / 12);
      why.crowd = `${num(d.crowd.per_resident)} noclegów turystów na mieszkańca rocznie; ${num(share)}% rocznego ruchu w kraju przypada na ten miesiąc`;
    } else if (d.crowd) {
      c.crowd = 1 / (1 + d.crowd.per_resident / 12);
      why.crowd = `${num(d.crowd.per_resident)} noclegów turystów na mieszkańca rocznie`;
    } else {
      c.crowd = null;
      why.crowd = 'brak porównywalnych danych (kraj spoza UE)';
    }

    const fare = d.fares && d.fares[ym];
    const hf = homeFlights(d);
    if (fare) { c.access = 1; why.access = `Ryanair bez przesiadki (${fare.airport})`; }
    else if (hf.some((f) => f.direct && !/Ryanair/.test(f.airline))) { c.access = 0.75; why.access = 'lot bez przesiadki: ' + [...new Set(hf.filter((f) => f.direct).map((f) => f.airline))].join(', ') + ' (cena poza automatem)'; }
    else if (hf.some((f) => f.direct)) { c.access = 0.3; why.access = 'trasa sezonowa: w tym miesiącu Ryanair nie ma lotów'; }
    else if (d.ground && d.ground.length) { c.access = 0.6; why.access = 'auto i prom'; }
    else { c.access = 0.35; why.access = 'tylko z przesiadką'; }

    if (fare) {
      c.price = clamp(1 - (fare.family_est - 300) / 2700);
      why.price = `${zl(fare.family_est)} za ${fare.seats_priced} miejsca w obie strony`;
    } else { c.price = null; why.price = 'brak ceny w automacie'; }

    let best = null;
    for (const h of d.hotels) {
      const v = (x) => (x === true ? 1 : x === false ? 0 : 0.4);
      const s = 0.45 * v(h.toddler_care) + 0.35 * v(h.separate_bedroom) + 0.2 * (h.kids ? 1 : 0.3);
      if (!best || s > best.s) best = { s, h };
    }
    c.hotel = best ? best.s : null;
    why.hotel = best ? `${best.h.name}: opieka dla 2-latka ${tri(best.h.toddler_care)}, osobna sypialnia ${tri(best.h.separate_bedroom)}` : 'brak';

    if (state.dog) {
      const ok = d.hotels.filter((h) => h.dogs && h.dogs.allowed === true);
      const limitOk = ok.filter((h) => !h.dogs.limit_kg || h.dogs.limit_kg >= 13.3);
      if (!ok.length) { c.dog = 0; why.dog = 'brak hotelu z potwierdzoną zgodą na psa'; }
      else if (d.car_with_dog) { c.dog = limitOk.length ? 1 : 0.6; why.dog = `${ok.map((h) => h.name).join(', ')}; dojazd autem`; }
      else { c.dog = limitOk.length ? 0.4 : 0.2; why.dog = `${ok.map((h) => h.name).join(', ')}; samolotem tylko w luku innej linii niż Ryanair`; }
    }
    let wsum = 0;
    let ssum = 0;
    for (const k of Object.keys(c)) if (c[k] != null) { wsum += WEIGHTS[k]; ssum += WEIGHTS[k] * c[k]; }
    return { c, why, total: wsum ? Math.round((100 * ssum) / wsum) : null, coverage: wsum / (state.dog ? 1.2 : 1), fare };
  }
  const tri = (x) => (x === true ? 'tak' : x === false ? 'nie' : 'niepotwierdzona');

  function filtered() {
    return DATA.destinations.filter((d) => {
      if (state.direct && !hasDirect(d)) return false;
      if (state.room && !d.hotels.some((h) => h.separate_bedroom === true)) return false;
      if (state.favOnly && !state.favs.has(d.id)) return false;
      return true;
    });
  }

  function barsHtml(r) {
    return Object.keys(r.c).map((k) => {
      const v = r.c[k];
      return `<span class="bar ${v == null ? 'bar--na' : ''}" title="${esc(r.why[k])}">${LABELS[k]} ${v == null ? '—' : Math.round(v * 100)}<i><b style="width:${v == null ? 0 : Math.round(v * 100)}%"></b></i></span>`;
    }).join('');
  }

  // ---------- render: ranking ----------
  function renderMonths() {
    const el = $('#months');
    el.innerHTML = nextMonths().map((ym, i) => `<button type="button" data-m="${ym}" aria-pressed="${ym === state.month}">${MONTHS[mIdx(ym) - 1]}${mIdx(ym) === 1 || i === 0 ? ' ' + ym.slice(2, 4) : ''}</button>`).join('');
  }

  function renderRanking() {
    const age = childAge(state.month);
    $('#child-age').textContent = `${mLabel(state.month)}: córka będzie mieć ${age.text}${age.months >= 24 ? ', więc potrzebuje własnego miejsca w samolocie' : ', więc może lecieć na kolanach (opłata za niemowlę)'}. Ranking łączy klimat, tłok, dojazd, cenę lotu i hotel.`;
    const rows = filtered().map((d) => ({ d, r: components(d, state.month) })).sort((a, b) => (b.r.total ?? -1) - (a.r.total ?? -1));
    const el = $('#ranking-list');
    if (!rows.length) { el.innerHTML = '<div class="empty">Żaden kierunek nie spełnia filtrów. Odznacz któryś z nich.</div>'; return; }
    el.innerHTML = rows.map(({ d, r }, i) => `
      <button class="rank" type="button" data-open="${d.id}" aria-label="${esc(d.name)}, wynik ${r.total}">
        <span class="rank__n">${i + 1}</span>
        <img class="rank__img" src="${esc(d.image)}" alt="" loading="lazy" width="120" height="80">
        <span>
          <h3>${esc(d.name)} <span class="meta">${esc(d.place)}, ${esc(d.country)}</span></h3>
          <span class="meta">${esc(r.why.climate)} · ${esc(r.why.access)}${r.fare ? ' · ' + esc(r.why.price) : ''}</span>
          <span class="bars">${barsHtml(r)}</span>
        </span>
        <span class="rank__score">${r.total ?? '—'}<small>na 100 · pewność oceny ${Math.round((d.ocena?.pewnosc || 0) * 100)}%</small></span>
      </button>`).join('');
  }

  // ---------- render: karty ----------
  function renderCards() {
    const list = filtered();
    $('#cards').innerHTML = list.map((d) => {
      const r = components(d, state.month);
      const hotels = d.hotels.map((h) => esc(h.name)).join(', ');
      const cl = d.climate && d.climate[String(mIdx(state.month))];
      const fav = state.favs.has(d.id);
      return `<article class="card">
        <img class="card__img" src="${esc(d.image)}" alt="Linoryt: ${esc(d.name)}" loading="lazy" width="820" height="615">
        <div class="card__body">
          <div class="card__top">
            <div><h3>${esc(d.name)}</h3><div class="meta">${esc(d.place)}, ${esc(d.country)}</div></div>
            <button class="fav" type="button" data-fav="${d.id}" aria-pressed="${fav}" aria-label="${fav ? 'Usuń z ulubionych' : 'Dodaj do ulubionych'}">${fav ? '♥' : '♡'}</button>
          </div>
          <dl>
            <dt>Hotele</dt><dd>${hotels}</dd>
            <dt>${MONTHS[mIdx(state.month) - 1]}</dt><dd>${cl ? `${num(cl.tmax)}°C, ${num(cl.rain_days)} dni deszczu` : 'brak danych'}</dd>
            <dt>Lot</dt><dd>${r.fare ? `${zl(r.fare.family_est)} dla rodziny` : esc(r.why.access)}</dd>
            <dt>Tłok</dt><dd>${d.crowd ? `${num(d.crowd.per_resident)} nocl./mieszk.` : 'brak danych'}</dd>
            <dt>Wynik</dt><dd><span class="chip chip--inv">${r.total ?? '—'}</span></dd>
          </dl>
          <p class="meta" style="margin:0">${esc(d.ocena?.t || '')}</p>
          <div class="card__actions"><button class="btn btn--fill" type="button" data-open="${d.id}">Szczegóły i źródła</button></div>
        </div>
      </article>`;
    }).join('') || '<div class="empty">Brak kierunków dla wybranych filtrów.</div>';
  }

  // ---------- wykresy SVG ----------
  function faresChart(d) {
    const months = nextMonths();
    const vals = months.map((m) => (d.fares && d.fares[m] ? d.fares[m].family_est : null));
    const max = Math.max(1, ...vals.filter((v) => v != null));
    const W = 560; const H = 150; const bw = W / 12;
    const bars = vals.map((v, i) => {
      const x = i * bw + 6; const h = v == null ? 0 : (v / max) * (H - 44);
      const sel = months[i] === state.month;
      return `${v == null ? `<text x="${x + bw / 2 - 6}" y="${H - 26}" text-anchor="middle">brak</text>` : `<rect x="${x}" y="${H - 22 - h}" width="${bw - 12}" height="${h}" class="${sel ? 'ink' : 'ink2'}" opacity="${sel ? 1 : 0.55}"></rect><text x="${x + (bw - 12) / 2}" y="${H - 26 - h}" text-anchor="middle">${Math.round(v / 100) / 10}k</text>`}
        <text x="${x + (bw - 12) / 2}" y="${H - 8}" text-anchor="middle">${MONTHS[mIdx(months[i]) - 1]}</text>`;
    }).join('');
    return `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Cena lotów Ryanair dla rodziny w kolejnych miesiącach">${bars}</svg>`;
  }

  function climateChart(d) {
    if (!d.climate) return '<p class="meta">Brak danych klimatycznych.</p>';
    const W = 560; const H = 150; const pad = 26;
    const t = Array.from({ length: 12 }, (_, i) => d.climate[String(i + 1)]?.tmax ?? null);
    const share = d.season ? Array.from({ length: 12 }, (_, i) => d.season.share[String(i + 1)] ?? null) : null;
    const x = (i) => pad + (i * (W - pad * 2)) / 11;
    const tv = t.filter((v) => v != null); const lo = Math.min(0, ...tv); const hi = Math.max(42, ...tv) + 2;
    const y = (v) => H - 22 - ((v - lo) / (hi - lo)) * (H - 40);
    const band = `<rect x="${pad}" y="${y(28)}" width="${W - pad * 2}" height="${y(22) - y(28)}" fill="rgba(237,229,211,0.08)"></rect><text x="${W - pad}" y="${y(28) - 3}" text-anchor="end">22–28°C: komfort z maluchem</text>`;
    const path = t.map((v, i) => (v == null ? '' : `${i === 0 ? 'M' : 'L'}${x(i).toFixed(1)},${y(v).toFixed(1)}`)).join(' ');
    const dots = t.map((v, i) => (v == null ? '' : `<circle cx="${x(i)}" cy="${y(v)}" r="${i + 1 === mIdx(state.month) ? 4 : 2.2}" class="ink"></circle>`)).join('');
    const sb = share ? share.map((s, i) => (s == null ? '' : `<rect x="${x(i) - 7}" y="${H - 22 - s * 2}" width="14" height="${s * 2}" fill="rgba(237,229,211,0.22)"></rect>`)).join('') : '';
    const labels = t.map((_, i) => `<text x="${x(i)}" y="${H - 8}" text-anchor="middle">${MONTHS[i]}</text>`).join('');
    return `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Temperatura maksymalna i sezonowość ruchu turystycznego">${band}${sb}<path d="${path}" class="stroke"></path>${dots}${labels}</svg>
      <p class="meta">Linia: średnia temperatura w dzień (Open-Meteo, 8 lat). ${share ? `Słupki: udział miesiąca w rocznych noclegach turystów w kraju (Eurostat ${esc(d.season.year)}).` : 'Sezonowości brak (kraj spoza UE).'}</p>`;
  }

  function sparkline(series) {
    if (!series || series.length < 2) return '<span class="meta">od tego tyg.</span>';
    const v = series.map((p) => p[1]); const min = Math.min(...v); const max = Math.max(...v);
    const W = 70; const H = 22;
    const pts = v.map((y, i) => `${(i * W) / (v.length - 1)},${H - 2 - ((y - min) / (max - min || 1)) * (H - 4)}`).join(' ');
    return `<svg class="spark" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" aria-hidden="true"><polyline points="${pts}" fill="none" stroke="#ede5d3" stroke-width="1.5"/></svg>`;
  }

  // ---------- dialog ----------
  function gflights(to, ym, cabin) {
    const q = `Flights from GDN to ${to} on ${ym}-15 returning ${ym}-22 ${cabin === 'business' ? 'business class' : ''} 2 adults 1 child`;
    return `https://www.google.com/travel/flights?q=${encodeURIComponent(q)}&hl=pl&curr=PLN`;
  }
  function bookingLink(h, ym) {
    const age = Math.max(0, Math.floor(childAge(ym).months / 12));
    return `https://www.booking.com/searchresults.pl.html?ss=${encodeURIComponent(h.name.replace(/\s*\(.*\)/, ''))}&group_adults=2&group_children=1&age=${age}&no_rooms=1&checkin=${ym}-15&checkout=${ym}-22`;
  }

  function openDest(id) {
    const d = DATA.destinations.find((x) => x.id === id);
    if (!d) return;
    const r = components(d, state.month);
    const factList = (arr) => (arr && arr.length ? `<ul class="facts">${arr.map((f) => `<li>${esc(f.t)} ${srcLink(f.src)}</li>`).join('')}</ul>` : '<p class="meta">Brak potwierdzonych informacji.</p>');
    const flights = (d.flights || []).map((f) => `<li>${esc(f.from)} → ${esc(f.to)}: ${esc(f.airline)}${f.direct ? ', bez przesiadki' : ''}. ${esc(f.note || '')} ${srcLink(f.src)}</li>`).join('');
    const ground = (d.ground || []).map((f) => `<li>${esc(f.t)} ${srcLink(f.src)}</li>`).join('');
    const fare = r.fare;
    const dests = [...new Set(homeFlights(d).map((f) => f.to))];
    const hotels = d.hotels.map((h) => `
      <div class="hotel">
        <div class="card__top"><div><h3><a href="${esc(h.url)}" target="_blank" rel="noopener">${esc(h.name)}</a></h3><div class="meta">${esc(h.kind)}</div></div></div>
        <div class="hotel__tags">
          <span class="chip">Opieka dla 2-latka: ${tri(h.toddler_care)}</span>
          <span class="chip">Osobna sypialnia: ${tri(h.separate_bedroom)}</span>
          <span class="chip ${h.dogs?.allowed ? '' : 'chip--warn'}">Psy: ${h.dogs?.allowed === true ? 'tak' + (h.dogs.limit_kg ? ` do ${h.dogs.limit_kg} kg` : '') : h.dogs?.allowed === false ? 'nie' : 'brak danych'}</span>
          ${h.price ? `<span class="chip chip--inv">${esc(h.price.t)}</span>` : '<span class="chip">Cena: sprawdź</span>'}
        </div>
        ${factList(h.facts)}
        ${h.dogs ? `<p class="meta" style="margin:0">Psy: ${esc(h.dogs.t)}${h.dogs.fee ? `, ${esc(h.dogs.fee)}` : ''} ${srcLink(h.dogs.src)}</p>` : ''}
        ${h.price ? `<p class="meta" style="margin:0">Cena: ${esc(h.price.t)}, stan na ${esc(h.price.date)} ${srcLink(h.price.src)}</p>` : ''}
        ${h.ig ? `<p class="meta" style="margin:0">Instagram: ${esc(h.ig)}</p>` : ''}
        ${h.history ? `<p class="meta" style="margin:0">${esc(h.history)}</p>` : ''}
        <div class="card__actions"><a class="btn btn--ghost" href="${bookingLink(h, state.month)}" target="_blank" rel="noopener">Sprawdź cenę na ${esc(MONTHS[mIdx(state.month) - 1])}</a></div>
      </div>`).join('');
    const rb = (d.rainbow || []).map((o) => `<li><a href="${esc(o.url)}" target="_blank" rel="noopener">${esc(o.hotel)}</a>: ${zl(o.price_total)} za rodzinę, ${o.nights} nocy od ${esc(o.start)} <span class="src">[Rainbow]</span></li>`).join('');
    $('#dlg-title').textContent = `${d.name}`;
    $('#dlg-body').innerHTML = `
      <img class="dlg__img" src="${esc(d.image)}" alt="Linoryt: ${esc(d.name)}">
      <p class="meta">${esc(d.place)}, ${esc(d.country)} · wynik na ${esc(mLabel(state.month))}: <b>${r.total ?? '—'}</b>/100</p>
      <div class="bars" style="margin-bottom:12px">${barsHtml(r)}</div>
      <div class="assess"><b>Moja ocena</b> (pewność ${Math.round((d.ocena?.pewnosc || 0) * 100)}%): ${esc(d.ocena?.t || '')}</div>
      <div class="cols">
        <div class="block"><h3>Loty z Gdańska</h3><ul class="facts">${flights || '<li>Brak lotu, dojazd autem i promem.</li>'}${ground}</ul>
          ${fare ? `<p><a class="btn btn--fill" href="${esc(fare.link)}" target="_blank" rel="noopener">Ryanair: ${esc(fare.out.slice(0, 10))} – ${esc(fare.in.slice(0, 10))}, ${zl(fare.family_est)}</a></p><p class="meta">Najtańszy znaleziony termin w ${esc(mLabel(state.month))}, sprawdzony ${esc(DATA.status?.Ryanair?.fetched?.slice(0, 10) || '')}. ${fare.child_infant ? 'Córka liczona jako niemowlę na kolanach (opłata wg Ryanair, nie jest wliczona).' : 'Córka ma już 2 lata: 3 miejsca.'}</p>` : ''}
          <div class="hotel__tags">${dests.map((t) => `<a class="chip" href="${gflights(t, state.month, 'economy')}" target="_blank" rel="noopener">Google Flights ${esc(t)}</a><a class="chip" href="${gflights(t, state.month, 'business')}" target="_blank" rel="noopener">${esc(t)} biznes</a>`).join('')}</div>
        </div>
        <div class="block"><h3>Ceny lotów na 12 miesięcy</h3>${faresChart(d)}<p class="meta">Najtańszy lot Ryanair w obie strony (5–10 nocy) dla rodziny, w tys. zł.</p></div>
      </div>
      <div class="block"><h3>Klimat i tłok</h3>${climateChart(d)}
        <p class="meta">${d.crowd ? `Natężenie turystyki w regionie ${esc(d.crowd.label)}: ${num(d.crowd.per_resident)} noclegów turystów na mieszkańca (${esc(d.crowd.nights_year)}), Eurostat tour_occ_nin2 i demo_r_pjangrp3.` : 'Brak porównywalnych danych o natężeniu turystyki.'}</p></div>
      <div class="block"><h3>Hotele</h3><div style="display:grid;gap:12px">${hotels}</div></div>
      <div class="cols">
        <div class="block"><h3>Dla 2-latka</h3>${factList(d.toddler)}</div>
        <div class="block"><h3>Dla Was</h3>${factList(d.adults)}</div>
      </div>
      ${d.dog_route ? `<div class="block"><h3>Z psem</h3><p class="muted">${esc(d.dog_route)} ${d.dog_src ? srcLink(d.dog_src) : ''}</p></div>` : ''}
      ${rb ? `<div class="block"><h3>Gotowe oferty Rainbow w tym regionie</h3><ul class="facts">${rb}</ul></div>` : ''}`;
    const dlg = $('#dlg');
    if (typeof dlg.showModal === 'function') dlg.showModal(); else dlg.setAttribute('open', '');
    history.replaceState(null, '', '#k/' + id);
  }

  // ---------- Rainbow ----------
  const RB_COLS = [
    { key: 'photo', label: '', sort: false },
    { key: 'hotel', label: 'Hotel' },
    { key: 'start', label: 'Termin' },
    { key: 'price_total', label: 'Cena rodzina', num: true },
    { key: 'price_per_night', label: 'Za noc', num: true },
    { key: 'rating', label: 'Ocena', num: true },
    { key: 'score', label: 'Dopasowanie', num: true },
    { key: 'trend', label: 'Trend', sort: false },
  ];
  function renderRainbow() {
    const rb = DATA.rainbow || {};
    const offers = rb.offers || [];
    $('#rb-intro').textContent = `Rainbow: hotele Elite, Premium i Światowe marki. Cena za całą rodzinę (2 dorosłych i dziecko) z lotem z Gdańska. Przejrzane oferty: ${offers.length} hoteli z ${rb.total_scanned || 0} terminów; hotele tylko dla dorosłych są pominięte.`;
    const sel = $('#rb-country');
    if (sel.options.length === 1) {
      [...new Set(offers.map((o) => o.country))].sort((a, b) => a.localeCompare(b, 'pl')).forEach((c) => sel.add(new Option(c, c)));
    }
    const country = sel.value; const max = Number($('#rb-max').value) || Infinity; const minR = Number($('#rb-rating').value); const cat = $('#rb-cat').checked;
    let rows = offers.filter((o) => (!country || o.country === country) && o.price_total <= max && (!minR || (o.rating || 0) >= minR) && (!cat || o.in_catalog || o.curated));
    const { key, dir } = state.rbSort;
    rows = rows.slice().sort((a, b) => {
      const x = a[key]; const y = b[key];
      if (x == null) return 1; if (y == null) return -1;
      return (typeof x === 'string' ? x.localeCompare(y, 'pl') : x - y) * dir;
    });
    $('#rb-table thead').innerHTML = `<tr>${RB_COLS.map((c) => `<th class="${c.num ? 'num' : ''}" ${c.sort === false ? '' : `data-sort="${c.key}" tabindex="0" aria-sort="${key === c.key ? (dir > 0 ? 'ascending' : 'descending') : 'none'}"`}>${c.label}</th>`).join('')}</tr>`;
    $('#rb-table tbody').innerHTML = rows.length ? rows.map((o) => {
      const t = o.trend || {};
      const ch = t.change_pct;
      return `<tr>
        <td>${o.photo ? `<img class="thumb" src="${esc(o.photo)}" alt="" loading="lazy" width="64" height="44" referrerpolicy="no-referrer">` : ''}</td>
        <td><a href="${esc(o.url)}" target="_blank" rel="noopener"><b>${esc(o.hotel)}</b></a> ${'★'.repeat(o.stars || 0)}<div class="meta">${esc(o.location)} · ${esc((o.board || []).join(', '))}</div>
          <div class="hotel__tags" style="margin-top:4px">${o.curated ? '<span class="chip chip--inv">z mojej listy</span>' : ''}${o.tags.includes('rodzinny') ? '<span class="chip">rodzinny</span>' : ''}${o.tags.includes('hotel-elite') ? '<span class="chip">Elite</span>' : ''}${(o.notes || []).filter((n) => !/kuratorowanej/.test(n)).map((n) => `<span class="chip chip--warn">${esc(n)}</span>`).join('')}</div></td>
        <td>${esc(o.start)}<div class="meta">${o.nights} nocy${o.dates && o.dates.length > 1 ? ` · ${o.dates.length} terminy` : ''}</div></td>
        <td class="num"><b>${zl(o.price_total)}</b>${o.price_before && o.price_before > o.price_total ? `<div class="meta"><s>${zl(o.price_before)}</s></div>` : ''}${o.price_omnibus ? `<div class="meta">min. 30 dni: ${zl(o.price_omnibus)}</div>` : ''}</td>
        <td class="num">${zl(o.price_per_night)}</td>
        <td class="num">${o.rating ? num(o.rating, 1) + '/6' : '—'}<div class="meta">${o.rating_count || 0} ocen</div></td>
        <td class="num"><span class="chip chip--inv">${o.score}</span></td>
        <td>${sparkline(HIST?.rainbow?.[o.hotel_id])}${ch != null ? `<div class="meta">${ch > 0 ? '+' : ''}${num(ch)}% t/t${t.is_min && t.weeks > 1 ? ' · najniższa' : ''}</div>` : ''}</td>
      </tr>`;
    }).join('') : `<tr><td colspan="8"><div class="empty">Brak ofert dla tych filtrów.</div></td></tr>`;

    const alt = rb.alt_bargains || [];
    const rule = DATA.profile.alt_rule;
    $('#alt').innerHTML = `<h3>Bardzo korzystne z innego lotniska</h3>
      <p class="meta">Reguła: ten sam hotel i ta sama liczba nocy, co najmniej ${rule.min_saving_pct}% i ${zl(rule.min_saving_pln)} taniej niż najtańszy termin z Gdańska. Terminy mogą się różnić, a dojazd do ${esc(DATA.profile.alt_airports.join(', '))} nie jest wliczony.</p>
      ${alt.length ? `<ul class="facts">${alt.map((o) => `<li><a href="${esc(o.url)}" target="_blank" rel="noopener">${esc(o.hotel)}</a> (${esc(o.location)}): z ${esc(o.airport)} ${zl(o.price_total)} od ${esc(o.start)} zamiast ${zl(o.vs_home_price)} z GDN od ${esc(o.vs_home_start)}, oszczędność ${zl(o.saving_pln)} (${num(o.saving_pct)}%)</li>`).join('')}</ul>` : '<p class="empty">W tym tygodniu brak ofert spełniających regułę.</p>'}`;
  }

  // ---------- okazje ----------
  const TAGS = { wszystkie: 'Wszystkie', gdansk: 'Z Gdańska', biznes: 'Biznes', kierunek: 'Kierunki z katalogu', luksus: 'Luksus' };
  function renderDeals() {
    const items = DATA.deals || [];
    $('#deal-tags').innerHTML = Object.entries(TAGS).map(([k, v]) => `<button type="button" data-tag="${k}" aria-pressed="${state.dealTag === k}">${v} <span class="meta">${k === 'wszystkie' ? items.length : items.filter((i) => i.tags.includes(k)).length}</span></button>`).join('');
    const rows = state.dealTag === 'wszystkie' ? items : items.filter((i) => i.tags.includes(state.dealTag));
    $('#deals').innerHTML = rows.length ? rows.map((i) => `<article class="deal">
      <div class="meta">${esc(i.source)} · ${i.published ? new Date(i.published).toLocaleDateString('pl-PL') : 'bez daty'}</div>
      <a href="${esc(i.link)}" target="_blank" rel="noopener">${esc(i.title)}</a>
      <div class="hotel__tags">${i.tags.map((t) => `<span class="chip">${esc(TAGS[t] || t)}</span>`).join('')}${(i.destinations || []).map((d) => `<span class="chip chip--inv">${esc(destName(d))}</span>`).join('')}</div>
    </article>`).join('') : '<div class="empty">W tym tygodniu brak okazji w tej kategorii.</div>';
  }
  const destName = (id) => DATA.destinations.find((d) => d.id === id)?.name || id;

  // ---------- biznes, pies, inspiracje ----------
  function renderStatic() {
    const b = DATA.business || {};
    $('#biz-rule').textContent = b.rule || '';
    $('#biz-facts').innerHTML = (b.facts || []).map((f) => `<li>${esc(f.t)} ${srcLink(f.src)}</li>`).join('');
    renderBizLinks();
    const bd = (DATA.deals || []).filter((i) => i.tags.includes('biznes'));
    $('#biz-deals').innerHTML = bd.length ? `<ul class="facts">${bd.map((i) => `<li><a href="${esc(i.link)}" target="_blank" rel="noopener">${esc(i.title)}</a> <span class="src">[${esc(i.source)}]</span></li>`).join('')}</ul>` : '<p class="empty">W tym tygodniu kanały okazji nie miały ofert w klasie biznes. Automat sprawdzi je znowu w poniedziałek.</p>';

    const rows = [];
    for (const d of DATA.destinations) for (const h of d.hotels) {
      if (!h.dogs) continue;
      const lim = h.dogs.limit_kg;
      rows.push(`<tr><td>${esc(h.name)}</td><td>${esc(d.name)}</td><td>${h.dogs.allowed === true ? 'tak' : h.dogs.allowed === false ? 'nie' : 'brak danych'}</td>
        <td class="num">${lim ? `${lim} kg${lim < 13.3 ? ' <span class="chip chip--warn">poniżej mediany</span>' : ''}` : '—'}</td><td>${esc(h.dogs.fee || '—')}</td><td>${srcLink(h.dogs.src)}</td></tr>`);
    }
    $('#dog-table tbody').innerHTML = rows.join('');

    $('#ig').innerHTML = (DATA.ig_signals || []).map((s) => `<article class="deal"><div class="meta"><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.who)}</a></div><div>${esc(s.t)}</div><div class="note">${esc(s.status)}</div></article>`).join('');
    $('#excluded').innerHTML = (DATA.excluded || []).map((e) => `<li>${esc(e.t)} ${srcLink(e.src)}</li>`).join('');
    $('#weights').innerHTML = Object.entries(WEIGHTS).map(([k, w]) => `<li><b>${LABELS[k]}</b> ${Math.round(w * 100)}%${k === 'dog' ? ' (tylko z włączonym psem)' : ''}: ${esc(WEIGHT_DESC[k])}</li>`).join('');
  }
  const WEIGHT_DESC = {
    climate: '100 punktów przy 22–28°C w dzień; każdy stopień chłodniej odejmuje 10, każdy stopień cieplej 17.',
    crowd: 'noclegi turystów na mieszkańca regionu (Eurostat) razy udział miesiąca w rocznym ruchu w kraju; im mniej, tym lepiej.',
    access: 'lot Ryanair bez przesiadki w tym miesiącu 100, inna linia bez przesiadki 75, auto i prom 60, przesiadka 35, trasa sezonowa bez lotów 30.',
    price: 'najtańszy lot Ryanair dla rodziny: 300 zł = 100 punktów, 3000 zł i więcej = 0.',
    hotel: 'najlepszy hotel w kierunku: potwierdzona opieka dla 2-latka (45%), osobna sypialnia (35%), oferta dla dzieci (20%); brak potwierdzenia liczy się jako 40% danego składnika.',
    dog: 'hotel przyjmujący psy i dojazd autem 100; limit wagi poniżej mediany 60; tylko samolot 40 lub mniej.',
  };
  function renderBizLinks() {
    const longhaul = [['SHJ', 'Szardża (Oman, Emiraty)'], ['DXB', 'Dubaj'], ['SEZ', 'Seszele'], ['MCT', 'Maskat'], ['MRU', 'Mauritius'], ['MLE', 'Malediwy']];
    $('#biz-links').innerHTML = longhaul.map(([c, n]) => `<a class="chip" href="${gflights(c, state.month, 'business')}" target="_blank" rel="noopener">${esc(n)} · ${esc(MONTHS[mIdx(state.month) - 1])}</a>`).join('');
  }

  function renderStatus() {
    const st = DATA.status || {};
    const gen = new Date(DATA.generated);
    const age = Math.floor((Date.now() - gen) / 86400000);
    $('#status').innerHTML = Object.entries(st).map(([k, v]) => `<span class="chip ${v.ok ? 'chip--ok' : 'chip--bad'}" title="${esc(v.ok ? 'pobrano ' + (v.fetched || '') + (v.cached ? ' (z pamięci podręcznej)' : '') : v.error)}">${esc(k)}</span>`).join('')
      + `<span class="status__meta">Odświeżono ${gen.toLocaleString('pl-PL', { dateStyle: 'long', timeStyle: 'short' })}${age > 8 ? ` · <b style="color:var(--warn)">dane mają ${age} dni</b>` : ''} · następne: ${esc(DATA.next_refresh)}</span>`;
    $('#foot').innerHTML = `Katalog prywatny, generowany automatycznie. Kuratorowane informacje o hotelach sprawdzone ${esc(DATA.checked_curated)}. Ceny i dostępność sprawdzaj u sprzedawcy przed rezerwacją.`;
  }

  function renderAll() {
    renderMonths(); renderRanking(); renderCards(); renderBizLinks();
  }

  // ---------- zdarzenia ----------
  function bind() {
    document.addEventListener('click', (e) => {
      if (!(e.target instanceof Element)) return;
      const m = e.target.closest('[data-m]');
      if (m) { state.month = m.dataset.m; store.set('month', state.month); renderAll(); return; }
      const o = e.target.closest('[data-open]');
      if (o) { openDest(o.dataset.open); return; }
      const f = e.target.closest('[data-fav]');
      if (f) { const id = f.dataset.fav; state.favs.has(id) ? state.favs.delete(id) : state.favs.add(id); store.set('favs', [...state.favs]); renderRanking(); renderCards(); return; }
      const t = e.target.closest('[data-tag]');
      if (t) { state.dealTag = t.dataset.tag; renderDeals(); return; }
      const s = e.target.closest('th[data-sort]');
      if (s) { sortBy(s.dataset.sort); }
    });
    document.addEventListener('keydown', (e) => { const s = e.target.closest && e.target.closest('th[data-sort]'); if (s && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); sortBy(s.dataset.sort); } });
    for (const [id, key] of [['opt-dog', 'dog'], ['opt-direct', 'direct'], ['opt-room', 'room'], ['opt-fav', 'favOnly']]) {
      const el = $('#' + id); el.checked = state[key];
      el.addEventListener('change', () => { state[key] = el.checked; store.set(key, el.checked); renderRanking(); renderCards(); });
    }
    ['rb-country', 'rb-max', 'rb-rating', 'rb-cat'].forEach((id) => $('#' + id).addEventListener('input', renderRainbow));
    $('#dlg-close').addEventListener('click', () => $('#dlg').close());
    $('#dlg').addEventListener('close', () => history.replaceState(null, '', location.pathname + location.search));
    $('#dlg').addEventListener('click', (e) => { if (e.target.id === 'dlg') $('#dlg').close(); });
    const links = [...document.querySelectorAll('.nav a')];
    const io = 'IntersectionObserver' in window ? new IntersectionObserver((ents) => {
      ents.forEach((en) => { if (en.isIntersecting) links.forEach((a) => a.setAttribute('aria-current', a.getAttribute('href') === '#' + en.target.id ? 'true' : 'false')); });
    }, { rootMargin: '-45% 0px -50% 0px' }) : null;
    if (io) document.querySelectorAll('main section').forEach((s) => io.observe(s));
  }
  function sortBy(k) {
    state.rbSort = state.rbSort.key === k ? { key: k, dir: -state.rbSort.dir } : { key: k, dir: k === 'hotel' || k === 'start' || k === 'price_total' || k === 'price_per_night' ? 1 : -1 };
    renderRainbow();
  }

  async function init() {
    try {
      const [c, h] = await Promise.all([
        fetch('data/catalog.json', { cache: 'no-cache' }).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }),
        fetch('data/history.json', { cache: 'no-cache' }).then((r) => (r.ok ? r.json() : null)).catch(() => null),
      ]);
      DATA = c; HIST = h;
    } catch (err) {
      $('#status').innerHTML = `<span class="chip chip--bad">Nie udało się wczytać danych: ${esc(err.message)}</span>`;
      $('#ranking-list').innerHTML = '<div class="empty">Brak danych. Odśwież stronę za chwilę.</div>';
      return;
    }
    const months = nextMonths();
    const saved = store.get('month', null);
    state.month = months.includes(saved) ? saved : months[Math.min(4, months.length - 1)];
    bind();
    renderStatus(); renderAll(); renderRainbow(); renderDeals(); renderStatic();
    const m = location.hash.match(/^#k\/([\w-]+)/);
    if (m) openDest(m[1]);
  }
  init();
})();
