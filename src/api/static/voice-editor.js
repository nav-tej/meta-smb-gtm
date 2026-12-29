'use strict';
/**
 * Profile "Your voice" editor (/profile#voice), Growth Memory P1 (Dec 28).
 *
 * Edits VoiceProfile fields (tone, formality, emojis, hashtags, caption length, words to use,
 * words to avoid, phrases to avoid, writing rules up to 10, sign-off, example lines) via
 * PUT /api/v1/voice/profile. Seller edits always win over scanned or learned traits, and the
 * voice profile stays out of PUT /api/v1/account/workspace.
 *
 * Rules: seller copy uses plain first-person plural "we"; no em dashes; DOM-only rendering;
 * outlined/quiet buttons only (preserving Profile's one-filled-button rule); owner-bound headers.
 */
(() => {
  const MAX_RULES = 10;
  const MAX_RULE_LEN = 140;
  const MAX_SAMPLE_LINES = 8;

  const TONE_OPTIONS = [
    {
      value: 'warm_story',
      label: 'Warm & story-led',
      guide: 'Share the personal story and care behind the work in a friendly, grounded voice.',
    },
    {
      value: 'expert_clear',
      label: 'Expert & clear',
      guide: 'Lead with plain, practical value and explain clearly how it helps.',
    },
    {
      value: 'polished_premium',
      label: 'Polished & premium',
      guide: 'Use calm, refined phrasing that highlights craft, detail and quality.',
    },
    {
      value: 'direct_offer',
      label: 'Direct & offer-led',
      guide: 'State what you offer, who it helps and the next step right away.',
    },
  ];

  const FORMALITY_OPTIONS = [
    { value: 'casual', label: 'Casual' },
    { value: 'neutral', label: 'Neutral' },
    { value: 'formal', label: 'Formal' },
  ];

  const LENGTH_OPTIONS = [
    { value: 'short', label: 'Short' },
    { value: 'medium', label: 'Medium' },
    { value: 'detailed', label: 'Detailed' },
  ];

  const LEGACY_TONE = {
    collector_gallery: 'polished_premium',
    direct_gift: 'direct_offer',
  };

  const SOURCE_LABELS = {
    read: 'Read from your pages',
    seller: 'Your edit',
    learned: 'Learned and confirmed',
  };

  let sessionGen = 0;
  let activeOwner = '';
  let workspaceVersion = 0;
  let draft = null;
  let touched = new Set();
  let pendingRuleText = '';
  let saving = false;
  let reloadAbort = null;
  let saveAbort = null;

  function abortCtrl(ctrl) {
    if (!ctrl) return;
    try {
      ctrl.abort();
    } catch (_) {}
  }

  function isCurrentSession(owner, gen) {
    return Boolean(owner && activeOwner === owner && gen === sessionGen);
  }

  function $(id) {
    return document.getElementById(id);
  }

  function el(tag, attrs = {}, text = '') {
    const node = document.createElement(tag);
    Object.entries(attrs).forEach(([k, v]) => {
      if (v === false || v === null || v === undefined) return;
      if (v === true) node.setAttribute(k, '');
      else node.setAttribute(k, String(v));
    });
    if (text) node.textContent = text;
    return node;
  }

  function normTone(raw) {
    const key = String(raw || '').trim().toLowerCase();
    if (!key) return '';
    const mapped = LEGACY_TONE[key] || key;
    return TONE_OPTIONS.some((t) => t.value === mapped) ? mapped : '';
  }

  function cleanList(raw, maxItems, maxLen) {
    const arr = Array.isArray(raw) ? raw : [];
    const out = [];
    const seen = new Set();
    for (const item of arr) {
      const cleaned = String(item || '').replace(/[\x00-\x1f\x7f]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, maxLen).trim();
      if (!cleaned) continue;
      const k = cleaned.toLowerCase();
      if (seen.has(k)) continue;
      seen.add(k);
      out.push(cleaned);
      if (out.length >= maxItems) break;
    }
    return out;
  }

  function parseCommaTokens(text, maxItems, maxLen) {
    return cleanList(String(text || '').split(/[\n,]+/), maxItems, maxLen);
  }

  function parseLines(text, maxItems, maxLen) {
    return cleanList(String(text || '').split(/\r?\n/), maxItems, maxLen);
  }

  function normalizeProfile(raw, fallbackTone = '') {
    const src = raw && typeof raw === 'object' ? raw : {};
    const formality = ['casual', 'neutral', 'formal'].includes(src.formality) ? src.formality : 'neutral';
    const captionLen = ['short', 'medium', 'detailed'].includes(src.caption_length) ? src.caption_length : '';
    const avgHashtags = Number.isFinite(Number(src.avg_hashtags)) ? Math.max(0, Math.min(30, Number(src.avg_hashtags))) : 0;
    const tone = normTone(src.tone) || normTone(fallbackTone);
    const fieldSources = {};
    if (src.field_sources && typeof src.field_sources === 'object') {
      Object.entries(src.field_sources).forEach(([k, v]) => {
        if (v === 'read' || v === 'seller' || v === 'learned') fieldSources[k] = v;
      });
    }
    return {
      tone,
      formality,
      uses_emojis: Boolean(src.uses_emojis),
      uses_hashtags: avgHashtags > 0,
      avg_hashtags: avgHashtags,
      caption_length: captionLen,
      recurring_words: cleanList(src.recurring_words, 20, 60),
      words_to_avoid: cleanList(src.words_to_avoid, 30, 60),
      phrases_to_avoid: cleanList(src.phrases_to_avoid, 30, 120),
      rules: cleanList(src.rules, MAX_RULES, MAX_RULE_LEN),
      sign_off: String(src.sign_off || '').replace(/[\x00-\x1f\x7f]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 120),
      sample_lines: cleanList(src.sample_lines, MAX_SAMPLE_LINES, 240),
      field_sources: fieldSources,
    };
  }

  function publishWorkspaceVersion(version, profileObj) {
    const v = Number(version);
    if (!activeOwner || !Number.isFinite(v) || v <= 0) return;
    if (v > workspaceVersion) workspaceVersion = v;
    window.dispatchEvent(
      new CustomEvent('muse:workspace-version', {
        detail: { owner: activeOwner, version: workspaceVersion, voiceProfile: profileObj || undefined },
      })
    );
  }

  function sourcePill(fieldName) {
    const origin = draft?.field_sources?.[fieldName];
    if (!origin || !SOURCE_LABELS[origin]) return null;
    const cls = origin === 'seller' ? 'pf-pill pf-voice-origin is-seller' : 'pf-pill pf-voice-origin';
    return el('span', { class: cls, 'data-voice-origin': origin }, SOURCE_LABELS[origin]);
  }

  function fieldHead(labelText, htmlFor, fieldName) {
    const row = el('div', { class: 'pf-voice-field-head' });
    const lbl = htmlFor
      ? el('label', { class: 'pf-voice-label', for: htmlFor }, labelText)
      : el('span', { class: 'pf-voice-label', id: `pfVoiceLbl-${fieldName}` }, labelText);
    row.appendChild(lbl);
    const pill = sourcePill(fieldName);
    if (pill) row.appendChild(pill);
    return row;
  }

  function setVoiceStatus(msg, isError = false) {
    const node = $('pfVoiceStatus');
    if (!node) return;
    node.textContent = msg || '';
    node.classList.toggle('is-error', Boolean(isError));
    node.hidden = !msg;
  }

  function buildChoiceGroup({ fieldName, labelText, options, value, allowClear, clearLabel, onPick, hint }) {
    const wrap = el('div', { class: 'pf-voice-field', 'data-voice-field': fieldName });
    wrap.appendChild(fieldHead(labelText, '', fieldName));
    const group = el('div', {
      class: 'pf-voice-chips',
      role: 'group',
      'aria-labelledby': `pfVoiceLbl-${fieldName}`,
    });

    const allOpts = allowClear ? [...options, { value: '', label: clearLabel || 'No preference' }] : options;
    allOpts.forEach((opt) => {
      const active = value === opt.value;
      const btn = el(
        'button',
        {
          type: 'button',
          class: active ? 'pf-voice-chip is-selected' : 'pf-voice-chip',
          'aria-pressed': active ? 'true' : 'false',
          'data-voice-choice': `${fieldName}:${opt.value || 'none'}`,
        },
        opt.label
      );
      btn.addEventListener('click', () => {
        onPick(opt.value);
        render();
      });
      group.appendChild(btn);
    });
    wrap.appendChild(group);
    if (hint) {
      wrap.appendChild(el('p', { class: 'pf-voice-hint' }, hint));
    }
    return wrap;
  }

  function renderRulesBlock() {
    const wrap = el('div', { class: 'pf-voice-field pf-voice-full', 'data-voice-field': 'rules' });
    const head = fieldHead('Your writing rules', 'pfVoiceRuleInput', 'rules');
    head.appendChild(
      el('span', { class: 'pf-voice-count', id: 'pfVoiceRuleCount' }, `${draft.rules.length} of ${MAX_RULES} rules`)
    );
    wrap.appendChild(head);
    wrap.appendChild(
      el(
        'p',
        { class: 'pf-voice-hint' },
        'Add up to 10 short rules in your own words, like "Say clients, not customers" or "No exclamation marks".'
      )
    );

    if (draft.rules.length) {
      const ul = el('ul', { class: 'pf-voice-rule-list', id: 'pfVoiceRuleList' });
      draft.rules.forEach((rule, idx) => {
        const li = el('li', { class: 'pf-voice-rule-item' });
        li.appendChild(el('span', { class: 'pf-voice-rule-text' }, rule));
        const rm = el(
          'button',
          {
            type: 'button',
            class: 'pf-btn pf-btn-quiet pf-btn-sm',
            'aria-label': `Remove rule: ${rule}`,
            'data-remove-rule': String(idx),
          },
          'Remove'
        );
        rm.addEventListener('click', () => {
          draft.rules = draft.rules.filter((_, i) => i !== idx);
          touched.add('rules');
          setVoiceStatus('');
          render();
        });
        li.appendChild(rm);
        ul.appendChild(li);
      });
      wrap.appendChild(ul);
    }

    const addRow = el('div', { class: 'pf-voice-rule-add' });
    const ruleInput = el('input', {
      type: 'text',
      id: 'pfVoiceRuleInput',
      class: 'pf-input',
      maxlength: String(MAX_RULE_LEN),
      value: pendingRuleText,
      placeholder: 'Say clients, not customers',
      disabled: draft.rules.length >= MAX_RULES,
    });
    ruleInput.addEventListener('input', () => {
      pendingRuleText = ruleInput.value;
    });
    const addBtn = el(
      'button',
      {
        type: 'button',
        id: 'pfVoiceAddRuleBtn',
        class: 'pf-btn pf-btn-outline pf-btn-sm',
        disabled: draft.rules.length >= MAX_RULES,
      },
      'Add rule'
    );

    const addRule = () => {
      const val = String(ruleInput.value || '').replace(/[\x00-\x1f\x7f]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, MAX_RULE_LEN);
      if (!val) {
        ruleInput.focus();
        return;
      }
      if (draft.rules.length >= MAX_RULES) {
        setVoiceStatus(`You can save up to ${MAX_RULES} writing rules. Remove one to add another.`, true);
        return;
      }
      if (draft.rules.some((r) => r.toLowerCase() === val.toLowerCase())) {
        setVoiceStatus('That rule is already in your list.', true);
        return;
      }
      draft.rules = [...draft.rules, val];
      pendingRuleText = '';
      touched.add('rules');
      setVoiceStatus('');
      render();
      const nextInput = $('pfVoiceRuleInput');
      if (nextInput && !nextInput.disabled) nextInput.focus();
    };

    addBtn.addEventListener('click', addRule);
    ruleInput.addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter') {
        ev.preventDefault();
        addRule();
      }
    });

    addRow.append(ruleInput, addBtn);
    wrap.appendChild(addRow);
    return wrap;
  }

  async function reloadFromServer() {
    if (!activeOwner) return;
    const ownerAtStart = activeOwner;
    const genAtStart = sessionGen;
    abortCtrl(reloadAbort);
    const ctrl = typeof AbortController === 'function' ? new AbortController() : null;
    reloadAbort = ctrl;
    setVoiceStatus('Reloading your saved voice...');
    try {
      const resp = await fetch('/api/v1/voice/profile', {
        credentials: 'same-origin',
        cache: 'no-store',
        headers: { 'X-Muse-Owner': ownerAtStart },
        signal: ctrl ? ctrl.signal : undefined,
      });
      if (!isCurrentSession(ownerAtStart, genAtStart)) return;
      if (!resp.ok) {
        setVoiceStatus('We could not reload your voice right now. Try again.', true);
        return;
      }
      const data = await resp.json();
      if (!isCurrentSession(ownerAtStart, genAtStart)) return;
      if (data?.owner_id && data.owner_id !== ownerAtStart) {
        clear();
        return;
      }
      if (Number.isFinite(Number(data?.version)) && Number(data.version) > workspaceVersion) {
        workspaceVersion = Number(data.version);
      }
      draft = normalizeProfile(data?.profile);
      touched = new Set();
      render();
      setVoiceStatus('Reloaded your saved voice.');
    } catch (err) {
      if (err && err.name === 'AbortError') return;
      if (!isCurrentSession(ownerAtStart, genAtStart)) return;
      setVoiceStatus('We could not reach the server to reload your voice.', true);
    } finally {
      if (reloadAbort === ctrl) reloadAbort = null;
    }
  }

  async function saveVoice(ev) {
    ev.preventDefault();
    if (!activeOwner || !draft || saving) return;
    const ownerAtStart = activeOwner;
    const genAtStart = sessionGen;

    // Sync any typed text fields before sending.
    const wordsUseEl = $('pfVoiceRecurringInput');
    const wordsAvoidEl = $('pfVoiceAvoidWordsInput');
    const phrasesAvoidEl = $('pfVoiceAvoidPhrasesInput');
    const signOffEl = $('pfVoiceSignOffInput');
    const sampleLinesEl = $('pfVoiceSampleLinesInput');
    const pendingRuleEl = $('pfVoiceRuleInput');

    if (wordsUseEl) draft.recurring_words = parseCommaTokens(wordsUseEl.value, 20, 60);
    if (wordsAvoidEl) draft.words_to_avoid = parseCommaTokens(wordsAvoidEl.value, 30, 60);
    if (phrasesAvoidEl) draft.phrases_to_avoid = parseLines(phrasesAvoidEl.value, 30, 120);
    if (signOffEl) {
      draft.sign_off = String(signOffEl.value || '').replace(/[\x00-\x1f\x7f]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 120);
    }
    if (sampleLinesEl) draft.sample_lines = parseLines(sampleLinesEl.value, MAX_SAMPLE_LINES, 240);

    // If the seller typed a rule in the input box and clicked Save without pressing Add, include it.
    if (pendingRuleEl) {
      const pending = String(pendingRuleEl.value || '').replace(/[\x00-\x1f\x7f]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, MAX_RULE_LEN);
      if (pending) {
        if (draft.rules.length >= MAX_RULES) {
          setVoiceStatus(`You can save up to ${MAX_RULES} writing rules. Remove one first.`, true);
          return;
        }
        if (!draft.rules.some((r) => r.toLowerCase() === pending.toLowerCase())) {
          draft.rules = [...draft.rules, pending];
          touched.add('rules');
        }
      }
    }

    saving = true;
    const saveBtn = $('pfVoiceSaveBtn');
    if (saveBtn) {
      saveBtn.disabled = true;
      saveBtn.textContent = 'Saving...';
    }
    setVoiceStatus('');

    const payload = {
      tone: draft.tone || null,
      formality: draft.formality,
      uses_emojis: draft.uses_emojis,
      uses_hashtags: draft.uses_hashtags,
      avg_hashtags: draft.uses_hashtags ? Math.max(draft.avg_hashtags || 0, 3) : 0,
      caption_length: draft.caption_length || null,
      recurring_words: draft.recurring_words,
      words_to_avoid: draft.words_to_avoid,
      phrases_to_avoid: draft.phrases_to_avoid,
      rules: draft.rules,
      sign_off: draft.sign_off || null,
      sample_lines: draft.sample_lines,
      edited_fields: Array.from(touched),
      expected_owner: ownerAtStart,
      expected_version: Number.isInteger(workspaceVersion) ? workspaceVersion : 0,
    };

    abortCtrl(saveAbort);
    const ctrl = typeof AbortController === 'function' ? new AbortController() : null;
    saveAbort = ctrl;

    try {
      const resp = await fetch('/api/v1/voice/profile', {
        method: 'PUT',
        credentials: 'same-origin',
        headers: {
          'Content-Type': 'application/json',
          'X-Muse-Owner': ownerAtStart,
        },
        body: JSON.stringify(payload),
        signal: ctrl ? ctrl.signal : undefined,
      });
      const data = await resp.json().catch(() => ({}));
      if (!isCurrentSession(ownerAtStart, genAtStart)) return;
      if (resp.status === 409) {
        const hasServerVer = Number.isFinite(Number(data?.server_version));
        if (!hasServerVer && /account changed/i.test(String(data?.detail || ''))) {
          clear();
          return;
        }
        renderConflict(
          data?.detail || 'Your voice settings changed in another tab. Reload before saving.',
          data?.server_profile,
          hasServerVer ? Number(data.server_version) : null
        );
        return;
      }
      if (!resp.ok) {
        setVoiceStatus(data?.detail || 'We could not save your voice right now. Try again.', true);
        return;
      }
      if (data?.owner_id && data.owner_id !== ownerAtStart) {
        clear();
        return;
      }
      draft = normalizeProfile(data?.profile);
      touched = new Set();
      pendingRuleText = '';
      publishWorkspaceVersion(data?.version, data?.profile);
      render();
      setVoiceStatus('Saved your voice. Your edits will guide future posts.');
    } catch (err) {
      if (err && err.name === 'AbortError') return;
      if (!isCurrentSession(ownerAtStart, genAtStart)) return;
      setVoiceStatus('We could not reach the server to save your voice. Try again.', true);
    } finally {
      if (saveAbort === ctrl) saveAbort = null;
      if (isCurrentSession(ownerAtStart, genAtStart)) {
        saving = false;
        const btn = $('pfVoiceSaveBtn');
        if (btn) {
          btn.disabled = false;
          btn.textContent = 'Save voice';
        }
      }
    }
  }

  function renderConflict(message, serverProfile, serverVersion = null) {
    const box = $('pfVoiceConflict');
    if (!box) {
      setVoiceStatus(message, true);
      return;
    }
    box.textContent = '';
    box.setAttribute('data-voice-conflict', 'true');
    box.hidden = false;
    box.appendChild(el('span', {}, message));
    const reloadBtn = el(
      'button',
      { type: 'button', class: 'pf-btn pf-btn-outline pf-btn-sm', id: 'pfVoiceReloadBtn' },
      'Reload saved voice'
    );
    reloadBtn.addEventListener('click', () => {
      box.hidden = true;
      box.removeAttribute('data-voice-conflict');
      if (serverProfile && typeof serverProfile === 'object') {
        if (Number.isFinite(Number(serverVersion)) && Number(serverVersion) > workspaceVersion) {
          workspaceVersion = Number(serverVersion);
        }
        draft = normalizeProfile(serverProfile);
        touched = new Set();
        render();
        setVoiceStatus('Loaded the latest saved voice.');
      } else {
        reloadFromServer();
      }
    });
    box.appendChild(reloadBtn);
  }

  function render() {
    const mount = $('pfVoiceMount');
    if (!mount || !draft) return;
    mount.textContent = '';

    const form = el('form', { class: 'pf-card pf-voice-card', id: 'pfVoiceForm', novalidate: true });
    form.addEventListener('submit', saveVoice);

    const statusP = el('p', {
      class: 'pf-status',
      id: 'pfVoiceStatus',
      role: 'status',
      'aria-live': 'polite',
      hidden: true,
    });
    const conflictBox = el('div', {
      class: 'pf-old-note',
      id: 'pfVoiceConflict',
      role: 'status',
      hidden: true,
    });
    form.append(statusP, conflictBox);

    const grid = el('div', { class: 'pf-voice-grid' });

    const activeToneObj = TONE_OPTIONS.find((t) => t.value === draft.tone);
    grid.appendChild(
      buildChoiceGroup({
        fieldName: 'tone',
        labelText: 'Brand tone',
        options: TONE_OPTIONS,
        value: draft.tone,
        allowClear: true,
        clearLabel: 'No preference',
        hint: activeToneObj ? activeToneObj.guide : 'Pick a tone that fits how you talk to customers.',
        onPick: (val) => {
          draft.tone = val;
          touched.add('tone');
        },
      })
    );

    grid.appendChild(
      buildChoiceGroup({
        fieldName: 'formality',
        labelText: 'Formality',
        options: FORMALITY_OPTIONS,
        value: draft.formality,
        allowClear: false,
        onPick: (val) => {
          draft.formality = val;
          touched.add('formality');
        },
      })
    );

    grid.appendChild(
      buildChoiceGroup({
        fieldName: 'uses_emojis',
        labelText: 'Use emojis',
        options: [
          { value: 'on', label: 'On' },
          { value: 'off', label: 'Off' },
        ],
        value: draft.uses_emojis ? 'on' : 'off',
        allowClear: false,
        onPick: (val) => {
          draft.uses_emojis = val === 'on';
          touched.add('uses_emojis');
        },
      })
    );

    grid.appendChild(
      buildChoiceGroup({
        fieldName: 'avg_hashtags',
        labelText: 'Use hashtags',
        options: [
          { value: 'on', label: 'On' },
          { value: 'off', label: 'Off' },
        ],
        value: draft.uses_hashtags ? 'on' : 'off',
        allowClear: false,
        onPick: (val) => {
          draft.uses_hashtags = val === 'on';
          draft.avg_hashtags = draft.uses_hashtags ? Math.max(draft.avg_hashtags || 0, 3) : 0;
          touched.add('avg_hashtags');
        },
      })
    );

    grid.appendChild(
      buildChoiceGroup({
        fieldName: 'caption_length',
        labelText: 'Caption length',
        options: LENGTH_OPTIONS,
        value: draft.caption_length,
        allowClear: true,
        clearLabel: 'No preference',
        onPick: (val) => {
          draft.caption_length = val;
          touched.add('caption_length');
        },
      })
    );

    // Words to use
    const useWrap = el('div', { class: 'pf-voice-field', 'data-voice-field': 'recurring_words' });
    useWrap.appendChild(fieldHead('Words to use', 'pfVoiceRecurringInput', 'recurring_words'));
    const useInput = el('input', {
      type: 'text',
      id: 'pfVoiceRecurringInput',
      class: 'pf-input',
      value: draft.recurring_words.join(', '),
      placeholder: 'handcrafted, small-batch, studio',
    });
    useInput.addEventListener('input', () => {
      draft.recurring_words = parseCommaTokens(useInput.value, 20, 60);
      touched.add('recurring_words');
    });
    useWrap.append(
      useInput,
      el('p', { class: 'pf-voice-hint' }, 'Comma-separated words that sound like you (up to 20).')
    );
    grid.appendChild(useWrap);

    // Words to avoid
    const avoidWrap = el('div', { class: 'pf-voice-field', 'data-voice-field': 'words_to_avoid' });
    avoidWrap.appendChild(fieldHead('Words to avoid', 'pfVoiceAvoidWordsInput', 'words_to_avoid'));
    const avoidInput = el('input', {
      type: 'text',
      id: 'pfVoiceAvoidWordsInput',
      class: 'pf-input',
      value: draft.words_to_avoid.join(', '),
      placeholder: 'cheap, hustle, luxury',
    });
    avoidInput.addEventListener('input', () => {
      draft.words_to_avoid = parseCommaTokens(avoidInput.value, 30, 60);
      touched.add('words_to_avoid');
    });
    avoidWrap.append(
      avoidInput,
      el('p', { class: 'pf-voice-hint' }, 'Comma-separated words we should leave out (up to 30).')
    );
    grid.appendChild(avoidWrap);

    // Sign-off
    const signOffWrap = el('div', { class: 'pf-voice-field', 'data-voice-field': 'sign_off' });
    signOffWrap.appendChild(fieldHead('Sign-off (optional)', 'pfVoiceSignOffInput', 'sign_off'));
    const signOffInput = el('input', {
      type: 'text',
      id: 'pfVoiceSignOffInput',
      class: 'pf-input',
      maxlength: '120',
      value: draft.sign_off,
      placeholder: 'e.g. Warmly, Maya',
    });
    signOffInput.addEventListener('input', () => {
      draft.sign_off = signOffInput.value.slice(0, 120);
      touched.add('sign_off');
    });
    signOffWrap.append(
      signOffInput,
      el('p', { class: 'pf-voice-hint' }, 'How you like to close a post or note.')
    );
    grid.appendChild(signOffWrap);

    // Phrases to avoid
    const phraseWrap = el('div', { class: 'pf-voice-field pf-voice-full', 'data-voice-field': 'phrases_to_avoid' });
    phraseWrap.appendChild(fieldHead('Phrases to avoid', 'pfVoiceAvoidPhrasesInput', 'phrases_to_avoid'));
    const phraseInput = el('textarea', {
      id: 'pfVoiceAvoidPhrasesInput',
      class: 'pf-input pf-voice-textarea',
      rows: '3',
      placeholder: 'One phrase per line, e.g. game-changer for your business',
    });
    phraseInput.value = draft.phrases_to_avoid.join('\n');
    phraseInput.addEventListener('input', () => {
      draft.phrases_to_avoid = parseLines(phraseInput.value, 30, 120);
      touched.add('phrases_to_avoid');
    });
    phraseWrap.append(
      phraseInput,
      el('p', { class: 'pf-voice-hint' }, 'One phrase per line (up to 30).')
    );
    grid.appendChild(phraseWrap);

    // Writing rules (up to 10)
    grid.appendChild(renderRulesBlock());

    // Example lines
    const linesWrap = el('div', { class: 'pf-voice-field pf-voice-full', 'data-voice-field': 'sample_lines' });
    linesWrap.appendChild(fieldHead('Example lines in your voice', 'pfVoiceSampleLinesInput', 'sample_lines'));
    const linesInput = el('textarea', {
      id: 'pfVoiceSampleLinesInput',
      class: 'pf-input pf-voice-textarea',
      rows: '4',
      placeholder: 'Paste short lines from your own writing, one per line',
    });
    linesInput.value = draft.sample_lines.join('\n');
    linesInput.addEventListener('input', () => {
      draft.sample_lines = parseLines(linesInput.value, MAX_SAMPLE_LINES, 240);
      touched.add('sample_lines');
    });
    linesWrap.append(
      linesInput,
      el('p', { class: 'pf-voice-hint' }, 'Up to 8 short lines from your pages or your own posts.')
    );
    grid.appendChild(linesWrap);

    form.appendChild(grid);

    const footer = el('div', { class: 'pf-voice-actions' });
    const saveBtn = el(
      'button',
      {
        type: 'submit',
        id: 'pfVoiceSaveBtn',
        class: 'pf-btn pf-btn-outline',
      },
      'Save voice'
    );
    footer.appendChild(saveBtn);
    form.appendChild(footer);

    mount.appendChild(form);
  }

  function clear() {
    sessionGen += 1;
    abortCtrl(reloadAbort);
    abortCtrl(saveAbort);
    reloadAbort = null;
    saveAbort = null;
    activeOwner = '';
    workspaceVersion = 0;
    draft = null;
    touched = new Set();
    pendingRuleText = '';
    saving = false;
    const mount = $('pfVoiceMount');
    if (mount) {
      if (typeof mount.querySelectorAll === 'function') {
        mount.querySelectorAll('input, textarea, select').forEach((field) => {
          try {
            field.value = '';
          } catch (_) {}
        });
      }
      mount.textContent = '';
    }
  }

  function sync({ ownerId, doc, version } = {}) {
    if (!ownerId || window.museModes?.isSampleMode?.()) {
      clear();
      return;
    }
    const ownerChanged = ownerId !== activeOwner;
    if (ownerChanged) {
      clear();
      activeOwner = ownerId;
    }
    const v = Number(version || 0);
    if (ownerChanged || v > workspaceVersion) workspaceVersion = v;
    const fallbackTone = doc?.preferences?.taste?.tone || '';
    draft = normalizeProfile(doc?.voice_profile, fallbackTone);
    touched = new Set();
    pendingRuleText = '';
    render();
  }

  window.addEventListener('muse:account-change', (ev) => {
    const detail = ev?.detail;
    const user = detail?.user;
    if (
      !user ||
      !user.id ||
      user.email_verified === false ||
      (activeOwner && String(user.id) !== activeOwner)
    ) {
      clear();
    }
  });

  window.addEventListener('muse:mode-change', (ev) => {
    const mode = ev?.detail;
    if (mode?.isSample || mode?.mode === 'sample' || (activeOwner && mode?.ownerId && mode.ownerId !== activeOwner)) {
      clear();
    }
  });

  window.addEventListener('muse:workspace-version', (ev) => {
    const owner = ev?.detail?.owner;
    const v = Number(ev?.detail?.version);
    if (activeOwner && owner === activeOwner && Number.isFinite(v) && v > workspaceVersion) {
      workspaceVersion = v;
    }
  });

  window.museVoiceEditor = Object.freeze({ sync, clear, reload: reloadFromServer });
})();
