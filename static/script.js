/* ========== QUIZ ========== */
async function initQuiz() {
    const container = document.getElementById('quiz-container');
    if (!container) return;

    const res = await fetch('/api/quiz');
    const questions = await res.json();

    let current = 0;
    let score = 0;

    const progressEl = document.getElementById('quiz-progress');
    const questionEl = document.getElementById('quiz-question');
    const optionsEl = document.getElementById('quiz-options');
    const feedbackEl = document.getElementById('quiz-feedback');
    const nextBtn = document.getElementById('next-btn');
    const resultEl = document.getElementById('quiz-result');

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
            btn.addEventListener('click', () => selectAnswer(i, q.q));
            optionsEl.appendChild(btn);
        });
    }

    async function selectAnswer(selectedIdx, questionText) {
        const buttons = optionsEl.querySelectorAll('button');
        buttons.forEach(b => b.disabled = true);

        const res = await fetch('/api/quiz/check', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ question: questionText, selected: selectedIdx })
        });
        const data = await res.json();

        buttons[data.correctIndex].classList.add('correct');
        if (!data.correct) {
            buttons[selectedIdx].classList.add('wrong');
        } else {
            score++;
        }

        feedbackEl.textContent = (data.correct ? '✅ Correct! ' : '❌ Not quite. ') + data.explain;
        nextBtn.style.display = 'inline-block';
    }

    nextBtn.addEventListener('click', async () => {
        current++;
        if (current < questions.length) {
            renderQuestion();
        } else {
            container.querySelectorAll(':scope > *:not(#quiz-result)').forEach(el => el.style.display = 'none');
            resultEl.style.display = 'block';
            resultEl.textContent = `🎉 You scored ${score} / ${questions.length}!`;

            try {
                await fetch('/api/quiz/submit', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ score, total: questions.length })
                });
            } catch (e) { /* ignore */ }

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
        }
    });

    renderQuestion();
}

/* ========== MYTH VS FACT ========== */
function initMythFact() {
    const items = document.querySelectorAll('.mf-item');
    if (!items.length) return;

    const scoreEl = document.getElementById('mf-score-value');
    let score = 0;
    let answered = 0;

    items.forEach(item => {
        const answer = item.dataset.answer;
        const explain = item.dataset.explain;
        const feedback = item.querySelector('.mf-feedback');

        item.querySelectorAll('.myth-btn, .fact-btn').forEach(btn => {
            btn.addEventListener('click', async () => {
                const guess = btn.classList.contains('myth-btn') ? 'myth' : 'fact';
                const isCorrect = guess === answer;
                if (isCorrect) {
                    score++;
                    scoreEl.textContent = score;
                }
                feedback.textContent = (isCorrect ? '✅ Correct! ' : '❌ Incorrect. ') + explain;
                feedback.className = 'mf-feedback ' + (isCorrect ? 'correct' : 'wrong');
                item.querySelectorAll('button').forEach(b => b.disabled = true);

                answered++;
                if (answered === items.length) {
                    try {
                        await fetch('/api/myth-fact/submit', {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({ score, total: items.length })
                        });
                    } catch (e) { /* ignore */ }
                }
            });
        });
    });
}

/* ========== STORIES ========== */
function initStories() {
    const stories = document.querySelectorAll('.story');
    if (!stories.length) return;

    const totalStories = stories.length;
    let answeredCount = 0;
    let points = 0;

    const answeredEl = document.getElementById('stories-answered');
    const pointsEl = document.getElementById('stories-points');
    const progressFill = document.getElementById('stories-progress-fill');
    const resultBanner = document.getElementById('stories-result');
    const finalPoints = document.getElementById('final-points');

    stories.forEach(story => {
        const feedback = story.querySelector('.story-feedback');
        const buttons = story.querySelectorAll('.story-btn');

        buttons.forEach(btn => {
            btn.addEventListener('click', async () => {
                const type = btn.dataset.type || 'ok';
                const message = btn.dataset.feedback || '';

                // Award points for "good" responses
                if (type === 'good') points += 1;

                // Show feedback with color
                feedback.style.display = 'block';
                feedback.className = 'story-feedback story-feedback-' + type;

                let icon = '✅';
                if (type === 'bad') icon = '❌';
                if (type === 'ok') icon = '⚠️';

                feedback.textContent = icon + ' ' + message;

                // Disable all buttons and mark the chosen one
                buttons.forEach(b => {
                    b.disabled = true;
                    b.classList.add('dimmed');
                });
                btn.classList.remove('dimmed');
                btn.classList.add('chosen', 'chosen-' + type);

                answeredCount += 1;

                // Update progress UI
                if (answeredEl) answeredEl.textContent = answeredCount;
                if (pointsEl) pointsEl.textContent = points;
                if (progressFill) {
                    const pct = Math.round((answeredCount / totalStories) * 100);
                    progressFill.style.width = pct + '%';
                }

                // When all stories answered, save + show result
                if (answeredCount === totalStories) {
                    if (finalPoints) finalPoints.textContent = points;
                    if (resultBanner) {
                        resultBanner.style.display = 'block';
                        resultBanner.scrollIntoView({ behavior: 'smooth', block: 'center' });
                    }

                    try {
                        await fetch('/api/stories/submit', {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({ score: points, total: totalStories })
                        });
                    } catch (e) { /* ignore */ }
                }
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

        // Close button
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'flash-close';
        close.setAttribute('aria-label', 'Dismiss notification');
        close.innerHTML = '&times;';
        flash.appendChild(close);

        // Countdown bar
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

        // Pause the timer while the mouse is over the message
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

document.addEventListener('DOMContentLoaded', () => {
    initQuiz();
    initMythFact();
    initStories();
    initNavToggle();
    initUserMenu();
    initFlashMessages();
});