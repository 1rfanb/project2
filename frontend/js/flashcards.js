// flashcards.js — Spaced Repetition Flashcards UI Controller

let currentSets = [];
let activeSetId = null;
let activeCards = [];
let currentCardIndex = 0;
let userSubjects = [];
let initialStudyViewHTML = '';

document.addEventListener('DOMContentLoaded', async () => {
  // Check auth
  if (!API.isAuthenticated()) {
    window.location.href = 'index.html';
    return;
  }

  const sv = document.getElementById('studyView');
  if (sv) initialStudyViewHTML = sv.innerHTML;

  await loadSubjects();
  await loadSets();
  bindKeyboardReviewShortcuts();
});

function bindKeyboardReviewShortcuts() {
  if (document.body.dataset.flashcardKeysBound) return;
  document.body.dataset.flashcardKeysBound = 'true';

  document.addEventListener('keydown', (e) => {
    const sv = document.getElementById('studyView');
    if (!sv || sv.style.display === 'none') return;
    const tag = (e.target && e.target.tagName) || '';
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;

    if (e.code === 'Space') {
      e.preventDefault();
      if (document.getElementById('flashcardElement')) flipCard();
    } else if (e.key === '1') {
      rateRecall('forgotten');
    } else if (e.key === '2') {
      rateRecall('hard');
    } else if (e.key === '3') {
      rateRecall('medium');
    } else if (e.key === '4') {
      rateRecall('easy');
    }
  });
}

async function loadSubjects() {
  try {
    const res = await API.get('/api/subjects');
    userSubjects = res.subjects || res.data || (Array.isArray(res) ? res : []);
    const select = document.getElementById('setSubjectSelect');
    if (select) {
      if (userSubjects.length === 0) {
        select.innerHTML = '<option value="">No subjects found — add subjects first</option>';
      } else {
        select.innerHTML = '<option value="">-- Choose Subject --</option>' +
          userSubjects.map(s => `<option value="${s.id}">${s.name || s.subject_name}</option>`).join('');
      }
    }
  } catch (err) {
    console.error('Error loading subjects:', err);
  }
}

async function loadSets() {
  const container = document.getElementById('setsContainer');
  if (!container) return;

  try {
    const user = API.getCurrentUser();
    if (!user || !user.id) throw new Error('Missing user session');
    const res = await API.get(`/api/flashcards/sets/${user.id}`);
    currentSets = res.sets || [];

    if (currentSets.length === 0) {
      container.innerHTML = `
        <div style="grid-column:1/-1; text-align:center; padding:50px 20px; background:var(--bg-card); border-radius:20px; border:1px dashed var(--border);">
          <div style="font-size:3rem; margin-bottom:12px;">📇</div>
          <h3 style="font-size:1.2rem; font-weight:800; margin-bottom:6px;">No Flashcard Sets Yet</h3>
          <p style="color:var(--text-muted); font-size:0.9rem; max-width:400px; margin:0 auto 18px auto;">
            Create custom flashcard collections or let AI generate them from your subjects to practice active recall.
          </p>
          <button class="btn btn-primary" onclick="openCreateSetModal()">
            <i class="bi bi-plus-lg"></i> Create Your First Set
          </button>
        </div>
      `;
      return;
    }

    container.innerHTML = currentSets.map(set => {
      const cardCount = set.total_cards ?? set.card_count ?? 0;
      const dueCount = set.due_cards ?? set.due_count ?? 0;
      return `
        <div class="card" style="display:flex; flex-direction:column; justify-content:space-between; padding:22px; border-radius:18px; border:1px solid var(--border); background:var(--bg-card); transition:transform 0.15s, box-shadow 0.15s;">
          <div>
            <div style="display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:8px;">
              <span style="font-size:0.75rem; font-weight:700; padding:3px 8px; border-radius:6px; background:rgba(37,99,235,0.18); color:#60A5FA; border:1px solid rgba(59,130,246,0.3);">
                ${escapeHtml(set.subject_name || 'Subject')}
              </span>
              ${dueCount > 0 
                ? `<span style="font-size:0.75rem; font-weight:800; padding:3px 8px; border-radius:6px; background:rgba(239,68,68,0.16); color:#F87171; border:1px solid rgba(239,68,68,0.3);"><i class="bi bi-clock-history"></i> ${dueCount} Due</span>`
                : `<span style="font-size:0.75rem; font-weight:700; padding:3px 8px; border-radius:6px; background:rgba(148,163,184,0.15); color:#94A3B8; border:1px solid var(--border);">Up to date</span>`
              }
            </div>
            <h3 style="font-size:1.15rem; font-weight:800; margin:0 0 6px 0; color:var(--text);">${escapeHtml(set.title)}</h3>
            <p style="font-size:0.85rem; color:var(--text-muted); margin:0 0 16px 0; line-height:1.4;">
              ${escapeHtml(set.description || 'No description provided.')}
            </p>
          </div>
          <div>
            <div style="font-size:0.8rem; color:var(--text-muted); margin-bottom:12px;">
              <i class="bi bi-layers"></i> ${cardCount} card${cardCount === 1 ? '' : 's'} total
            </div>
            <div style="display:flex; gap:8px;">
              <button class="btn btn-primary" style="flex:1; font-size:0.85rem; padding:8px 12px;" onclick="startReview(${set.id})">
                <i class="bi bi-play-fill"></i> ${dueCount > 0 ? 'Study Now' : 'Review Set'}
              </button>
              <button class="btn btn-secondary" style="font-size:0.85rem; padding:8px 10px;" onclick="generateCardsForSet(${set.id})" title="Auto-generate cards from syllabus">
                <i class="bi bi-stars"></i>
              </button>
            </div>
          </div>
        </div>
      `;
    }).join('');
  } catch (err) {
    console.error('Error loading flashcard sets:', err);
    container.innerHTML = `<div style="grid-column:1/-1; color:var(--danger); text-align:center; padding:30px;">Failed to load sets: ${err.message}</div>`;
  }
}

async function startReview(setId) {
  activeSetId = setId;
  try {
    const sv = document.getElementById('studyView');
    if (sv && !document.getElementById('flashcardElement') && initialStudyViewHTML) {
      sv.innerHTML = initialStudyViewHTML;
    }

    const res = await API.get(`/api/flashcards/sets/${setId}/cards`);
    activeCards = (res.data && res.data.cards) || res.cards || [];
    currentCardIndex = 0;

    if (activeCards.length === 0) {
      alert('This collection has no cards yet. Add cards or auto-generate them!');
      openAddCardModal();
      return;
    }

    document.getElementById('setsView').style.display = 'none';
    sv.style.display = 'block';

    renderCurrentCard();
  } catch (err) {
    alert('Failed to load flashcards: ' + err.message);
  }
}

async function generateCardsForSet(setId) {
  try {
    const res = await API.post(`/api/flashcards/sets/${setId}/generate`, {});
    const created = res.data?.cards_created ?? res.cards_created ?? 0;
    alert(created > 0 ? `Generated ${created} flashcards from your syllabus topics!` : 'No new topics available to generate cards.');
    await loadSets();
  } catch (err) {
    alert('Failed to auto-generate flashcards: ' + err.message);
  }
}

function renderCurrentCard(animateIn = true) {
  if (currentCardIndex >= activeCards.length) {
    // Finished session
    showSessionFinished();
    return;
  }

  const card = activeCards[currentCardIndex];
  const wrapper = document.getElementById('flashcardElement');
  wrapper.classList.remove('flipped', 'swipe-left', 'swipe-right', 'card-enter', 'is-flipping');

  if (animateIn) {
    void wrapper.offsetWidth;
    wrapper.classList.add('card-enter');
  }

  const remaining = activeCards.length - currentCardIndex;
  const g1 = document.getElementById('flashcardGhost1');
  const g2 = document.getElementById('flashcardGhost2');
  if (g1) g1.style.opacity = remaining > 1 ? '0.55' : '0';
  if (g2) g2.style.opacity = remaining > 2 ? '0.28' : '0';

  const progressBar = document.getElementById('flashcardProgressBar');
  if (progressBar && activeCards.length > 0) {
    const pct = Math.round(((currentCardIndex + 1) / activeCards.length) * 100);
    progressBar.style.width = `${pct}%`;
  }

  document.getElementById('studyProgressText').textContent = `Card ${currentCardIndex + 1} of ${activeCards.length}`;
  document.getElementById('cardQuestion').textContent = card.question;
  document.getElementById('cardAnswer').textContent = card.answer;

  const diffBadge = document.getElementById('cardDifficultyBadge');
  diffBadge.textContent = (card.difficulty || 'MEDIUM').toUpperCase();
  if (card.difficulty === 'easy') {
    diffBadge.style.background = 'rgba(37,99,235,0.2)'; diffBadge.style.color = '#60A5FA';
  } else if (card.difficulty === 'hard') {
    diffBadge.style.background = 'rgba(239,68,68,0.18)'; diffBadge.style.color = '#F87171';
  } else {
    diffBadge.style.background = 'rgba(245,158,11,0.18)'; diffBadge.style.color = '#FBBF24';
  }
}

function flipCard() {
  const wrapper = document.getElementById('flashcardElement');
  wrapper.classList.add('is-flipping');
  wrapper.classList.toggle('flipped');
  setTimeout(() => wrapper.classList.remove('is-flipping'), 320);
}

let isTransitioningCard = false;

async function rateRecall(rating) {
  if (currentCardIndex >= activeCards.length || isTransitioningCard) return;
  isTransitioningCard = true;
  const card = activeCards[currentCardIndex];
  const wrapper = document.getElementById('flashcardElement');

  const swipeCls = (rating === 'forgotten' || rating === 'hard') ? 'swipe-left' : 'swipe-right';
  if (wrapper) {
    wrapper.classList.remove('card-enter');
    wrapper.classList.add(swipeCls);
    if ((rating === 'easy' || rating === 'medium') && window.MotionEngine && typeof window.MotionEngine.burstSparks === 'function') {
      window.MotionEngine.burstSparks(wrapper, rating === 'easy' ? 16 : 9);
    }
  }

  const reviewPromise = API.post(`/api/flashcards/cards/${card.id}/review`, { rating }).catch((err) => {
    console.error('Failed to log review:', err);
  });

  setTimeout(async () => {
    await reviewPromise;
    currentCardIndex++;
    renderCurrentCard(true);
    isTransitioningCard = false;
  }, 260);
}

function showSessionFinished() {
  if (window.MotionEngine && typeof window.MotionEngine.burstConfetti === 'function') {
    window.MotionEngine.burstConfetti({ originY: 0.45 });
  }
  document.getElementById('studyView').innerHTML = `
    <div class="motion-pop-in" style="text-align:center; padding:60px 20px; background:var(--bg-card); border-radius:24px; border:1px solid var(--border); max-width:600px; margin:0 auto;">
      <div style="font-size:3.5rem; margin-bottom:14px;">🎉</div>
      <h2 style="font-size:1.6rem; font-weight:800; margin-bottom:8px;">Review Completed!</h2>
      <p style="color:var(--text-muted); font-size:0.95rem; margin-bottom:24px;">
        You've reviewed all ${activeCards.length} cards in this session. The SuperMemo SM-2 algorithm has updated your recall intervals.
      </p>
      <div style="display:flex; justify-content:center; gap:12px;">
        <button class="btn btn-secondary" onclick="exitReviewSession()">Back to Collections</button>
        <button class="btn btn-primary" onclick="startReview(${activeSetId})">Practice Again</button>
      </div>
    </div>
  `;
}

function exitReviewSession() {
  document.getElementById('studyView').style.display = 'none';
  document.getElementById('setsView').style.display = 'block';
  // Re-load sets to refresh due counts
  loadSets();
}

// Modal Handlers
function openCreateSetModal() {
  document.getElementById('createSetModal').style.display = 'flex';
}
function closeCreateSetModal() {
  document.getElementById('createSetModal').style.display = 'none';
}

async function handleCreateSet(e) {
  e.preventDefault();
  const subjectId = document.getElementById('setSubjectSelect').value;
  const title = document.getElementById('setTitle').value.trim();
  const description = document.getElementById('setDescription').value.trim();

  if (!subjectId || !title) {
    alert('Please choose a subject and provide a title.');
    return;
  }

  try {
    await API.post('/api/flashcards/sets', {
      subject_id: parseInt(subjectId, 10),
      title,
      description
    });
    closeCreateSetModal();
    document.getElementById('setTitle').value = '';
    document.getElementById('setDescription').value = '';
    await loadSets();
  } catch (err) {
    alert('Failed to create collection: ' + err.message);
  }
}

function openAddCardModal() {
  document.getElementById('addCardModal').style.display = 'flex';
}
function closeAddCardModal() {
  document.getElementById('addCardModal').style.display = 'none';
}

async function handleAddCard(e) {
  e.preventDefault();
  if (!activeSetId) return;

  const question = document.getElementById('cardQInput').value.trim();
  const answer = document.getElementById('cardAInput').value.trim();
  const difficulty = document.getElementById('cardDiffSelect').value;

  if (!question || !answer) {
    alert('Please enter both question and answer.');
    return;
  }

  try {
    await API.post('/api/flashcards/cards', {
      set_id: activeSetId,
      question,
      answer,
      difficulty
    });
    closeAddCardModal();
    document.getElementById('cardQInput').value = '';
    document.getElementById('cardAInput').value = '';
    
    // Refresh active session cards
    const res = await API.get(`/api/flashcards/sets/${activeSetId}/cards`);
    activeCards = (res.data && res.data.cards) || res.cards || [];
    currentCardIndex = 0;
    const sv = document.getElementById('studyView');
    if (sv && sv.style.display !== 'none') {
      renderCurrentCard();
    } else {
      await loadSets();
    }
  } catch (err) {
    alert('Failed to save flashcard: ' + err.message);
  }
}

function escapeHtml(str) {
  if (!str) return '';
  return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
