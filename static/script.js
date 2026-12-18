/* ========== API HELPER (CSRF token + error handling) ========== */
const csrfToken = () => {
    const el = document.querySelector('meta[name="csrf-token"]');
    return el ? el.content : '';
};

async function api(url, body) {
    const opts = { headers: {} };
    if (body !== undefined) {
        opts.method = 'POST';
        opts.headers['Content-Type'] = 'application/json';
        opts.headers['X-CSRFToken'] = csrfToken();
        opts.body = JSON.stringify(body);
    }
    let res;
    try {
        res = await fetch(url, opts);
    } catch (e) {
        throw new Error('Network problem. Please check your connection and try again.');
    }
    let data = {};
    try { data = await res.json(); } catch (e) { /* non-JSON response */ }
    if (res.status === 401) { location.href = '/login?next=' + encodeURIComponent(location.pathname); throw new Error('Please log in.'); }
    if (res.status === 403 && data.error === 'email_not_verified') { location.href = '/verify-notice?next=' + encodeURIComponent(location.pathname); throw new Error('Please verify your email.'); }
    if (!res.ok) throw new Error(data.error || 'Something went wrong. Please try again.');
    return data;
}

function showError(container, message, retryFn) {
    let box = container.querySelector(':scope > .api-error');
    if (!box) {
        box = document.createElement('div');
        box.className = 'api-error';
        box.setAttribute('role', 'alert');
        container.prepend(box);
    }
    box.textContent = message;
    if (retryFn) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'btn btn-ghost btn-small';
        btn.textContent = 'Try again';
        btn.addEventListener('click', () => { box.remove(); retryFn(); });
        box.appendChild(btn);
    }
}
function clearError(container) {
    const box = container.querySelector(':scope > .api-error');
    if (box) box.remove();
}

/* ========== QUIZ ========== */
async function initQuiz() {
    const container = document.getElementById('quiz-container');
    if (!container) return;

    const progressEl = document.getElementById('quiz-progress');
    const questionEl = document.getElementById('quiz-question');
    const optionsEl = document.getElementById('quiz-options');
    const feedbackEl = document.getElementById('quiz-feedback');
    const nextBtn = document.getElementById('next-btn');
    const resultEl = document.getElementById('quiz-result');

    let questions = [];
    let current = 0;
    let score = 0;

    async function load() {
        clearError(container);
        questionEl.textContent = 'Loading questions…';
        try {
            questions = await api('/api/quiz');
            current = 0;
            score = 0;
            renderQuestion();
        } catch (e) {
            questionEl.textContent = '';
            showError(container, e.message, load);
        }
    }

    function renderQuestion() {
        const q = questions[current];
        progressEl.textContent = `Question ${current + 1} of ${questions.length}`;
        questionEl.textContent = q.q;
        optionsEl.innerHTML = '';
        feedbackEl.textContent = '';
        nextBtn.style.display = 'none';

        q.options.forEach((opt, i) => {
            const btn = document.createElement('button');
            btn.textContent = opt;
            btn.addEventListener('click', () => selectAnswer(i, q.id));
            optionsEl.appendChild(btn);
        });
    }

    async function selectAnswer(selectedIdx, questionId) {
        clearError(container);
        const buttons = optionsEl.querySelectorAll('button');
        buttons.forEach(b => b.disabled = true);
        try {
            const data = await api('/api/quiz/check', { id: questionId, selected: selectedIdx });
            buttons[data.correctIndex].classList.add('correct');
            if (data.correct) score++; else buttons[selectedIdx].classList.add('wrong');
            feedbackEl.textContent = (data.correct ? '✅ Correct! ' : '❌ Not quite. ') + data.explain;
            nextBtn.style.display = 'inline-block';
        } catch (e) {
            buttons.forEach(b => b.disabled = false);
            showError(container, e.message);
        }
    }

    async function finish() {
        clearError(container);
        try {
            const data = await api('/api/quiz/submit', {});
            container.querySelectorAll(':scope > *:not(#quiz-result)').forEach(el => el.style.display = 'none');
            resultEl.style.display = 'block';
            resultEl.textContent = `🎉 You scored ${data.score} / ${data.total}!`;

            const actions = document.createElement('div');
            actions.style.marginTop = '1.2rem';
            const again = document.createElement('button');
            again.textContent = 'Play Again';
            again.className = 'btn btn-primary';
            again.addEventListener('click', () => location.reload());
            const profile = document.createElement('a');
            profile.textContent = 'View Profile';
            profile.className = 'btn btn-ghost';
            profile.href = '/profile';
            profile.style.marginLeft = '0.5rem';
            actions.appendChild(again);
            actions.appendChild(profile);
            resultEl.appendChild(actions);
        } catch (e) {
            showError(container, "We couldn't save your score. " + e.message, finish);
        }
    }

    nextBtn.addEventListener('click', () => {
        current++;
        if (current < questions.length) renderQuestion(); else finish();
    });

    load();
}

/* ========== MYTH VS FACT ========== */
function initMythFact() {
    const items = document.querySelectorAll('.mf-item');
    if (!items.length) return;
    const wrap = document.getElementById('mf-container');
    const scoreEl = document.getElementById('mf-score-value');
    let score = 0;
    let answered = 0;

    async function submit() {
        clearError(wrap);
        try {
            await api('/api/myth-fact/submit', {});
        } catch (e) {
            showError(wrap, "We couldn't save your score. " + e.message, submit);
        }
    }

    items.forEach(item => {
        const id = Number(item.dataset.id);
        const feedback = item.querySelector('.mf-feedback');

        item.querySelectorAll('.myth-btn, .fact-btn').forEach(btn => {
            btn.addEventListener('click', async () => {
                const guess = btn.classList.contains('myth-btn') ? 'myth' : 'fact';
                const buttons = item.querySelectorAll('button');
                buttons.forEach(b => b.disabled = true);
                try {
                    const data = await api('/api/myth-fact/check', { id, guess });
                    if (data.correct) { score++; scoreEl.textContent = score; }
                    feedback.textContent = (data.correct ? '✅ Correct! ' : '❌ Incorrect. ') + data.explain;
                    feedback.className = 'mf-feedback ' + (data.correct ? 'correct' : 'wrong');
                    answered++;
                    if (answered === items.length) submit();
                } catch (e) {
                    buttons.forEach(b => b.disabled = false);
                    showError(wrap, e.message);
                }
            });
        });
    });
}

/* ========== STORIES ========== */
function initStories() {
    const stories = document.querySelectorAll('.story');
    if (!stories.length) return;

    const wrap = document.getElementById('stories-container');
    const totalStories = stories.length;
    let answeredCount = 0;
    let points = 0;

    const answeredEl = document.getElementById('stories-answered');
    const pointsEl = document.getElementById('stories-points');
    const progressFill = document.getElementById('stories-progress-fill');
    const resultBanner = document.getElementById('stories-result');
    const finalPoints = document.getElementById('final-points');

    async function finish() {
        clearError(wrap);
        try {
            const data = await api('/api/stories/submit', {});
            if (finalPoints) finalPoints.textContent = data.score;
            if (resultBanner) {
                resultBanner.style.display = 'block';
                resultBanner.scrollIntoView({ behavior: 'smooth', block: 'center' });
            }
        } catch (e) {
            showError(wrap, "We couldn't save your score. " + e.message, finish);
        }
    }

    stories.forEach(story => {
        const storyId = Number(story.dataset.storyId);
        const feedback = story.querySelector('.story-feedback');
        const buttons = story.querySelectorAll('.story-btn');

        buttons.forEach(btn => {
            btn.addEventListener('click', async () => {
                buttons.forEach(b => b.disabled = true);
                let data;
                try {
                    data = await api('/api/stories/check', { story_id: storyId, oid: Number(btn.dataset.oid) });
                } catch (e) {
                    buttons.forEach(b => b.disabled = false);
                    showError(wrap, e.message);
                    return;
                }
                const type = data.type;
                points += data.points;

                feedback.style.display = 'block';
                feedback.className = 'story-feedback story-feedback-' + type;
                const icon = type === 'good' ? '✅' : type === 'bad' ? '❌' : '⚠️';
                feedback.textContent = icon + ' ' + data.feedback;

                buttons.forEach(b => b.classList.add('dimmed'));
                btn.classList.remove('dimmed');
                btn.classList.add('chosen', 'chosen-' + type);

                answeredCount += 1;
                if (answeredEl) answeredEl.textContent = answeredCount;
                if (pointsEl) pointsEl.textContent = points;
                if (progressFill) progressFill.style.width = Math.round((answeredCount / totalStories) * 100) + '%';

                if (answeredCount === totalStories) finish();
            });
        });
    });
}

/* ========== FLASH NOTIFICATIONS (auto-dismiss timer) ========== */
function initFlashMessages() {
    const container = document.querySelector('.flash-container');
    if (!container) return;

    const DURATIONS = { success: 4000, warning: 6000, error: 7000 };

    container.querySelectorAll('.flash').forEach(flash => {
        const type = ['success', 'warning', 'error'].find(t => flash.classList.contains('flash-' + t)) || 'success';
        const duration = DURATIONS[type];

        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'flash-close';
        close.setAttribute('aria-label', 'Dismiss notification');
        close.innerHTML = '&times;';
        flash.appendChild(close);

        const bar = document.createElement('div');
        bar.className = 'flash-timer';
        flash.style.setProperty('--flash-duration', duration + 'ms');
        flash.appendChild(bar);

        let remaining = duration;
        let startedAt = Date.now();
        let timer = null;

        function dismiss() {
            clearTimeout(timer);
            flash.classList.add('hiding');
            setTimeout(() => {
                flash.remove();
                if (!container.querySelector('.flash')) container.remove();
            }, 350);
        }
        function start() {
            startedAt = Date.now();
            timer = setTimeout(dismiss, remaining);
        }

        flash.addEventListener('mouseenter', () => {
            clearTimeout(timer);
            remaining -= Date.now() - startedAt;
        });
        flash.addEventListener('mouseleave', start);
        close.addEventListener('click', dismiss);
        start();
    });
}

/* ========== MOBILE NAV TOGGLE ========== */
function initNavToggle() {
    const toggle = document.querySelector('.nav-toggle');
    const navLinks = document.getElementById('nav-links');
    if (!toggle || !navLinks) return;

    toggle.addEventListener('click', () => {
        const open = navLinks.classList.toggle('open');
        toggle.classList.toggle('active', open);
        toggle.setAttribute('aria-expanded', open);
    });

    navLinks.querySelectorAll('a').forEach(a => {
        a.addEventListener('click', () => {
            navLinks.classList.remove('open');
            toggle.classList.remove('active');
            toggle.setAttribute('aria-expanded', 'false');
        });
    });

    document.addEventListener('click', (e) => {
        if (!navLinks.classList.contains('open')) return;
        if (navLinks.contains(e.target) || toggle.contains(e.target)) return;
        navLinks.classList.remove('open');
        toggle.classList.remove('active');
        toggle.setAttribute('aria-expanded', 'false');
    });

    window.addEventListener('resize', () => {
        if (window.innerWidth > 768) {
            navLinks.classList.remove('open');
            toggle.classList.remove('active');
            toggle.setAttribute('aria-expanded', 'false');
        }
    });
}

/* ========== USER DROPDOWN MENU ========== */
function initUserMenu() {
    const btn = document.getElementById('user-menu-btn');
    const dropdown = document.getElementById('user-dropdown');
    if (!btn || !dropdown) return;

    btn.addEventListener('click', (e) => {
        e.stopPropagation();
        const open = dropdown.classList.toggle('open');
        btn.setAttribute('aria-expanded', open);
    });

    document.addEventListener('click', (e) => {
        if (!dropdown.classList.contains('open')) return;
        if (dropdown.contains(e.target) || btn.contains(e.target)) return;
        dropdown.classList.remove('open');
        btn.setAttribute('aria-expanded', 'false');
    });

    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && dropdown.classList.contains('open')) {
            dropdown.classList.remove('open');
            btn.setAttribute('aria-expanded', 'false');
        }
    });
}

/* ========== CSP-SAFE REPLACEMENTS FOR FORMER INLINE HANDLERS ========== */
function initGlobalHandlers() {
    // <img data-fallback="..."> / <img data-hide-on-error> (error events don't bubble, so capture)
    document.addEventListener('error', (e) => {
        const el = e.target;
        if (!(el instanceof HTMLImageElement)) return;
        if (el.dataset.fallback && !el.dataset.fallbackUsed) {
            el.dataset.fallbackUsed = '1';
            el.src = el.dataset.fallback;
        } else if (el.hasAttribute('data-hide-on-error') || el.dataset.fallbackUsed) {
            el.style.display = 'none';
        }
    }, true);
    // images that failed before this script ran
    document.querySelectorAll('img[data-hide-on-error], img[data-fallback]').forEach(img => {
        if (img.complete && img.naturalWidth === 0) img.dispatchEvent(new Event('error'));
    });

    document.addEventListener('click', (e) => {
        if (e.target.closest('[data-print]')) window.print();
        if (e.target.closest('[data-reload]')) location.reload();
    });

    document.addEventListener('submit', (e) => {
        const msg = e.target.dataset && e.target.dataset.confirm;
        if (msg && !window.confirm(msg)) e.preventDefault();
    });
}

function initAvatarPreview() {
    const input = document.getElementById('avatar-input');
    const preview = document.getElementById('avatar-preview');
    const saveBtn = document.getElementById('save-avatar-btn');
    if (!input || !preview || !saveBtn) return;
    input.addEventListener('change', () => {
        const file = input.files && input.files[0];
        if (!file) { saveBtn.style.display = 'none'; return; }
        const url = URL.createObjectURL(file);
        preview.src = url;
        preview.onload = () => URL.revokeObjectURL(url);
        saveBtn.style.display = 'inline-flex';
    });
}

function initCertificate() {
    const input = document.getElementById('cert-name-input');
    const target = document.getElementById('cert-name');
    if (!input || !target) return;
    input.addEventListener('input', () => { target.textContent = input.value || ' '; });
}

document.addEventListener('DOMContentLoaded', () => {
    initGlobalHandlers();
    initAvatarPreview();
    initCertificate();
    initQuiz();
    initMythFact();
    initStories();
    initNavToggle();
    initUserMenu();
    initFlashMessages();
});
