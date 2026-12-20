// ================= State & Route Navigation =================
let lastAnalysisData = null;
let allCandidates = [];
let activeCandidateId = null;
let currentDecision = null;
let currentMailtoUrl = '';
let currentRoute = 'intake';

const WORKSPACE_ROUTES = ['dashboard', 'skills', 'github', 'decision', 'assistant'];

function navigateTo(route, updateHash = true) {
  const target = route || 'intake';
  if (WORKSPACE_ROUTES.includes(target) && !lastAnalysisData) {
    return navigateTo('intake', updateHash);
  }

  currentRoute = target;
  if (updateHash) {
    const desiredHash = `#/${target}`;
    if (window.location.hash !== desiredHash) {
      window.location.hash = desiredHash;
    }
  }

  const intakeView = document.getElementById('view-intake');
  const analyzingView = document.getElementById('view-analyzing');
  const workspaceView = document.getElementById('results');
  const newEvalHeaderBtn = document.getElementById('newEvalHeaderBtn');
  const headerCandidatePill = document.getElementById('headerCandidatePill');
  const headerDefaultBadge = document.getElementById('headerDefaultBadge');

  hide(intakeView);
  hide(analyzingView);
  hide(workspaceView);

  if (target === 'intake') {
    show(intakeView);
    hide(newEvalHeaderBtn);
    hide(headerCandidatePill);
    show(headerDefaultBadge);
  } else if (target === 'analyzing') {
    show(analyzingView);
    show(newEvalHeaderBtn);
  } else {
    show(workspaceView);
    show(newEvalHeaderBtn);
    if (lastAnalysisData) {
      hide(headerDefaultBadge);
      show(headerCandidatePill);
    }

    WORKSPACE_ROUTES.forEach(r => {
      const panel = document.getElementById(`route-${r}`);
      if (r === target) show(panel);
      else hide(panel);
    });

    document.querySelectorAll('.saas-nav-pill[data-nav]').forEach(btn => {
      btn.classList.toggle('is-active', btn.dataset.nav === target);
    });
    document.querySelectorAll('.saas-tab[data-route]').forEach(tab => {
      tab.classList.toggle('is-active', tab.dataset.route === target);
    });
  }

  if (target === 'intake' || target === 'analyzing') {
    document.querySelectorAll('.saas-nav-pill[data-nav]').forEach(btn => {
      btn.classList.toggle('is-active', btn.dataset.nav === target);
    });
  }
}

window.addEventListener('hashchange', () => {
  const raw = (window.location.hash || '').replace(/^#\/?/, '').trim();
  if (!raw) return navigateTo('intake', false);
  if (raw === 'intake' || raw === 'analyzing' || WORKSPACE_ROUTES.includes(raw)) {
    navigateTo(raw, false);
  }
});

// ================= Utility =================
function show(el) {
  if (el) el.classList.remove('d-none');
}

function hide(el) {
  if (el) el.classList.add('d-none');
}

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function scoreColor(score) {
  if (score >= 80) return '#059669';
  if (score >= 50) return '#D97706';
  return '#DC2626';
}

function renderAtsScore(score) {
  const atsScoreEl = document.getElementById('atsScore');
  const gaugeEl = document.getElementById('atsGaugeProgress');
  const verdictEl = document.getElementById('atsVerdictPill');

  const val = Math.max(0, Math.min(100, Number(score || 0)));
  const color = scoreColor(val);

  const sidebarChip = document.getElementById('sidebarScoreChip');
  if (sidebarChip) {
    sidebarChip.textContent = `${val}/100`;
    sidebarChip.classList.remove('is-good', 'is-mid');
    if (val >= 80) sidebarChip.classList.add('is-good');
    else if (val >= 50) sidebarChip.classList.add('is-mid');
    show(sidebarChip);
  }

  if (atsScoreEl) {
    atsScoreEl.textContent = val + '%';
    atsScoreEl.style.color = color;
  }

  if (gaugeEl) {
    const radius = 66;
    const circumference = 2 * Math.PI * radius;
    const offset = circumference * (1 - val / 100);
    gaugeEl.style.stroke = color;
    gaugeEl.style.strokeDasharray = circumference.toFixed(2);
    // Trigger transition cleanly on next frame
    requestAnimationFrame(() => {
      gaugeEl.style.strokeDashoffset = offset.toFixed(2);
    });
  }

  if (verdictEl) {
    if (val >= 80) {
      verdictEl.textContent = 'Strong Match';
      verdictEl.style.color = '#059669';
      verdictEl.style.backgroundColor = '#ECFDF5';
      verdictEl.style.borderColor = '#A7F3D0';
    } else if (val >= 50) {
      verdictEl.textContent = 'Moderate Fit';
      verdictEl.style.color = '#D97706';
      verdictEl.style.backgroundColor = '#FFFBEB';
      verdictEl.style.borderColor = '#FDE68A';
    } else {
      verdictEl.textContent = 'Needs Review';
      verdictEl.style.color = '#DC2626';
      verdictEl.style.backgroundColor = '#FEF2F2';
      verdictEl.style.borderColor = '#FECACA';
    }
    show(verdictEl);
  }
}

function renderScoreBreakdown(breakdown) {
  const container = document.getElementById('scoreBreakdown');
  if (!breakdown) {
    hide(container);
    return;
  }

  document.getElementById('skillMatchScore').textContent = Number(breakdown.skill_match || 0) + '%';
  document.getElementById('expMatchScore').textContent = Number(breakdown.experience_match || 0) + '%';
  document.getElementById('projMatchScore').textContent = Number(breakdown.project_match || 0) + '%';

  const ghCol = document.getElementById('githubBreakdownCol');
  if (typeof breakdown.github_project_match === 'number') {
    document.getElementById('githubMatchScore').textContent = breakdown.github_project_match + '%';
    show(ghCol);
  } else {
    hide(ghCol);
  }

  show(container);
}

function renderGithubAnalysis(gh) {
  const resultsEl = document.getElementById('githubResults');
  const errorEl = document.getElementById('githubError');
  const badgeEl = document.getElementById('githubScoreBadge');
  const reposGrid = document.getElementById('githubReposGrid');
  const skillsSummary = document.getElementById('githubSkillsSummary');
  const summaryEl = document.getElementById('githubSummary');

  if (!gh) {
    hide(resultsEl);
    hide(errorEl);
    hide(badgeEl);
    return;
  }

  const repos = gh.repos || [];
  if (!repos.length) {
    hide(resultsEl);
    hide(badgeEl);
    errorEl.textContent = gh.summary || (gh.errors && gh.errors[0]) || 'No GitHub repositories found.';
    show(errorEl);
    return;
  }

  if (gh.errors && gh.errors.length) {
    errorEl.textContent = 'Partial warning: ' + gh.errors.join(' | ');
    show(errorEl);
  } else {
    hide(errorEl);
  }

  const overall = Number(gh.overall_score || 0);
  const coverage = Number(gh.skill_coverage_score || 0);
  const topAvg = Number(gh.top_repo_score || 0);

  badgeEl.textContent = `Project Match: ${overall}%`;
  badgeEl.style.color = scoreColor(overall);
  badgeEl.style.borderColor = scoreColor(overall);
  show(badgeEl);

  document.getElementById('ghOverallScore').textContent = overall + '%';
  document.getElementById('ghOverallScore').style.color = scoreColor(overall);
  document.getElementById('ghCoverageScore').textContent = coverage + '%';
  document.getElementById('ghTopAvgScore').textContent = topAvg + '%';
  summaryEl.textContent = gh.summary || '';

  const matched = gh.matched_skills || [];
  const partial = gh.partial_matches || [];
  const missing = gh.missing_skills || [];

  let skillsHtml = '';
  if (matched.length || partial.length || missing.length) {
    skillsHtml += '<div class="small">';
    if (matched.length) {
      skillsHtml += `<div class="mb-2"><span class="text-muted-ink me-1">Matched in GitHub:</span>` +
        matched.map(s => `<span class="skill-badge skill-badge-match">✓ ${escapeHtml(s)}</span>`).join('') +
        `</div>`;
    }
    if (partial.length) {
      skillsHtml += `<div class="mb-2"><span class="text-muted-ink me-1">Partial:</span>` +
        partial.map(s => `<span class="skill-badge skill-badge-partial">~ ${escapeHtml(s)}</span>`).join('') +
        `</div>`;
    }
    if (missing.length) {
      skillsHtml += `<div class="mb-1"><span class="text-muted-ink me-1">Not found in GitHub:</span>` +
        missing.map(s => `<span class="skill-badge skill-badge-missing">✕ ${escapeHtml(s)}</span>`).join('') +
        `</div>`;
    }
    skillsHtml += '</div>';
  }
  skillsSummary.innerHTML = skillsHtml;

  reposGrid.innerHTML = repos.map(repo => {
    const score = Number(repo.match_score || 0);
    const langs = (repo.languages || []).slice(0, 4);
    const topics = (repo.topics || []).slice(0, 4);
    const repoMatched = repo.matched_skills || [];
    const repoPartial = repo.partial_matches || [];
    const safeUrl = /^https?:\/\//i.test(repo.url || '') ? repo.url : '#';

    const metaParts = [];
    if (repo.stars) metaParts.push(`★ ${Number(repo.stars)}`);
    if (repo.updated_at) metaParts.push(`Updated ${escapeHtml(repo.updated_at)}`);
    const metaText = metaParts.join(' · ');

    const tagBadges = [...langs, ...topics]
      .filter((item, idx, arr) => arr.findIndex(x => x.toLowerCase() === item.toLowerCase()) === idx)
      .slice(0, 6)
      .map(t => `<span class="skill-badge">${escapeHtml(t)}</span>`)
      .join('');

    const matchBadges = [
      ...repoMatched.map(s => `<span class="skill-badge skill-badge-match">✓ ${escapeHtml(s)}</span>`),
      ...repoPartial.map(s => `<span class="skill-badge skill-badge-partial">~ ${escapeHtml(s)}</span>`),
    ].join('');

    const pillClass = score >= 80 ? 'is-high' : score >= 50 ? 'is-mid' : 'is-low';
    const initials = escapeHtml((repo.name || 'GH').slice(0, 2).toUpperCase());

    return `
      <div class="repo-row-card">
        <div class="repo-row-left">
          <div class="repo-row-avatar" aria-hidden="true">${initials}</div>
          <div class="flex-grow-1">
            <div class="d-flex flex-wrap align-items-center gap-2">
              <a class="repo-link" href="${escapeHtml(safeUrl)}" target="_blank" rel="noopener noreferrer">${escapeHtml(repo.full_name || repo.name)}</a>
              ${metaText ? `<span class="repo-meta">${metaText}</span>` : ''}
            </div>
            ${repo.description ? `<p class="repo-desc mt-1">${escapeHtml(repo.description)}</p>` : ''}
            <div class="small fw-semibold mt-1" style="color: var(--text-primary);">Match Score: ${score}%</div>
            ${tagBadges ? `<div class="mt-1">${tagBadges}</div>` : ''}
            ${matchBadges ? `<div class="mt-1">${matchBadges}</div>` : ''}
            ${repo.reason ? `<div class="repo-reason mt-2">${escapeHtml(repo.reason)}</div>` : ''}
          </div>
        </div>
        <div class="d-flex align-items-center gap-2 flex-shrink-0">
          <span class="repo-row-pill ${pillClass}">${score >= 80 ? '✓ Strong Match' : score >= 50 ? '~ Partial Fit' : 'Low Fit'} · ${score}%</span>
        </div>
      </div>
    `;
  }).join('');

  show(resultsEl);
}

// ================= GITHUB STANDALONE ANALYSIS =================
async function analyzeGithubProjects() {
  const input = document.getElementById('githubInlineInput');
  const btn = document.getElementById('analyzeGithubBtn');
  const loading = document.getElementById('githubLoading');
  const errorEl = document.getElementById('githubError');

  const githubUrl = (input.value || '').trim();
  if (!githubUrl) {
    errorEl.textContent = 'Please enter a GitHub profile URL, username, or repository URL.';
    show(errorEl);
    return;
  }

  hide(errorEl);
  show(loading);
  btn.disabled = true;
  input.disabled = true;

  try {
    const response = await fetch('/analyze-github', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ github_url: githubUrl, candidate_id: activeCandidateId })
    });

    const data = await response.json();
    if (!response.ok) {
      errorEl.textContent = data.error || 'Could not analyze GitHub repositories.';
      show(errorEl);
      if (data.github_analysis) {
        renderGithubAnalysis(data.github_analysis);
      }
      return;
    }

    renderGithubAnalysis(data.github_analysis);

    if (typeof data.updated_final_ats_score === 'number') {
      renderAtsScore(data.updated_final_ats_score);
    }
    if (data.updated_score_breakdown) {
      renderScoreBreakdown(data.updated_score_breakdown);
    }
  } catch (err) {
    errorEl.textContent = 'Network error while analyzing GitHub repositories.';
    show(errorEl);
    console.error('GitHub analysis error:', err);
  } finally {
    hide(loading);
    btn.disabled = false;
    input.disabled = false;
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const inlineInput = document.getElementById('githubInlineInput');
  if (inlineInput) {
    inlineInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        analyzeGithubProjects();
      }
    });
  }

  const chatInput = document.getElementById('chatInput');
  if (chatInput) {
    chatInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        sendMessage();
      }
    });
  }
});

// ================= LIVE ANALYSIS STEPS =================
function resetAnalysisSteps() {
  const panel = document.getElementById('analysisStepsPanel');
  const list = document.getElementById('analysisStepsList');
  const dot = document.getElementById('stepsHeaderDot');
  const title = document.getElementById('stepsHeaderTitle');
  const toggleBtn = document.getElementById('toggleStepsBtn');
  const completeBar = document.getElementById('analysisCompleteBar');

  list.innerHTML = '';
  dot.classList.remove('done');
  title.textContent = 'Analyzing candidate profile…';
  show(list);
  hide(completeBar);
  toggleBtn.textContent = 'Hide steps';
  show(panel);
}

function toggleAnalysisSteps() {
  const list = document.getElementById('analysisStepsList');
  const toggleBtn = document.getElementById('toggleStepsBtn');
  if (list.classList.contains('d-none')) {
    show(list);
    toggleBtn.textContent = 'Hide steps';
  } else {
    hide(list);
    toggleBtn.textContent = 'Show steps';
  }
}

function upsertAnalysisStep(ev) {
  const list = document.getElementById('analysisStepsList');
  const stepId = `step-row-${ev.id}`;
  let row = document.getElementById(stepId);

  if (!row) {
    row = document.createElement('div');
    row.id = stepId;
    row.className = 'analysis-step-item';
    list.appendChild(row);
  }

  row.classList.remove('is-running', 'is-done', 'is-warn');
  let iconHtml = '•';
  if (ev.status === 'running') {
    row.classList.add('is-running');
    iconHtml = '<span class="spinner-border spinner-border-sm text-dark" role="status"></span>';
  } else if (ev.status === 'done') {
    row.classList.add('is-done');
    iconHtml = '<span class="text-success">✓</span>';
  } else if (ev.status === 'warn') {
    row.classList.add('is-warn');
    iconHtml = '<span class="text-warning">!</span>';
  } else if (ev.status === 'skipped') {
    iconHtml = '<span class="text-muted-ink">—</span>';
  }

  row.innerHTML = `
    <div class="step-icon">${iconHtml}</div>
    <div>
      <div class="step-label">${escapeHtml(ev.label || '')}</div>
      ${ev.detail ? `<div class="step-detail">${escapeHtml(ev.detail)}</div>` : ''}
    </div>
  `;
}

function finishAnalysisSteps(success) {
  const dot = document.getElementById('stepsHeaderDot');
  const title = document.getElementById('stepsHeaderTitle');
  const completeBar = document.getElementById('analysisCompleteBar');
  dot.classList.add('done');
  title.textContent = success ? 'Evaluation complete' : 'Evaluation stopped';
  if (success) show(completeBar);
  else hide(completeBar);
}

// ================= HR DECISION & CANDIDATE EMAIL =================
function resetDecisionComposer() {
  currentDecision = null;
  currentMailtoUrl = '';

  const selectBtn = document.getElementById('selectCandidateBtn');
  const rejectBtn = document.getElementById('rejectCandidateBtn');
  const statusBadge = document.getElementById('decisionStatusBadge');
  const subjectEl = document.getElementById('emailSubjectInput');
  const bodyEl = document.getElementById('emailBodyInput');
  const bannerEl = document.getElementById('emailStatusBanner');
  const mailtoLink = document.getElementById('mailtoFallbackLink');

  if (selectBtn) selectBtn.classList.remove('is-active');
  if (rejectBtn) rejectBtn.classList.remove('is-active');
  if (statusBadge) {
    statusBadge.className = 'decision-badge d-none';
    statusBadge.textContent = '';
  }
  if (subjectEl) subjectEl.value = '';
  if (bodyEl) bodyEl.value = '';
  if (bannerEl) {
    bannerEl.className = 'email-status-banner d-none mb-3';
    bannerEl.textContent = '';
  }
  if (mailtoLink) {
    mailtoLink.href = '#';
    hide(mailtoLink);
  }
}

function showEmailStatus(type, message) {
  const banner = document.getElementById('emailStatusBanner');
  if (!banner) return;
  banner.className = 'email-status-banner mb-3';
  if (type === 'success') banner.classList.add('is-success');
  else if (type === 'error') banner.classList.add('is-error');
  else banner.classList.add('is-info');
  banner.textContent = message;
  show(banner);
}

function buildClientSideDraft(decision, candidateName, candidateEmail, roleTitle) {
  const name = candidateName || 'Candidate';
  const roleLabel = roleTitle ? ` for the ${roleTitle} position` : '';
  const data = lastAnalysisData || {};
  const atsScore = Number(data.final_ats_score || 0);
  const missing = data.missing_skills || [];
  const improvements = data.improvements || [];
  const matched = (data.analysis || [])
    .filter(item => item.status === 'Full Match')
    .map(item => item.jd_skill)
    .slice(0, 5);

  let subject = '';
  let body = '';

  if (decision === 'selected') {
    subject = `Next Steps: Interview Invitation${roleTitle ? ' — ' + roleTitle : ''}`;
    const strengthsLine = matched.length
      ? `\nKey strengths aligned with the role include: ${matched.join(', ')}.\n`
      : '';
    body =
      `Dear ${name},\n\n` +
      `Thank you for applying${roleLabel}. We are pleased to inform you that your profile has been shortlisted for the next stage of our hiring process (ATS alignment score: ${atsScore}%).\n` +
      strengthsLine +
      `\nOur recruiting team will reach out shortly with available interview slots. Please reply with your preferred availability over the coming week.\n\n` +
      `Best regards,\nTalent Acquisition Team`;
  } else {
    subject = `Application Update${roleTitle ? ' — ' + roleTitle : ''}`;
    const missingBlock = missing.length
      ? `\nKey skill gaps identified:\n${missing.slice(0, 6).map(s => `- ${s}`).join('\n')}\n`
      : '';
    const improvementsBlock = improvements.length
      ? `\nRecommended areas to strengthen:\n${improvements.slice(0, 5).map(t => `- ${t}`).join('\n')}\n`
      : '';
    body =
      `Dear ${name},\n\n` +
      `Thank you for taking the time to apply${roleLabel}. After carefully reviewing your resume against the role requirements, we will not be moving forward with your application at this time.\n` +
      missingBlock +
      improvementsBlock +
      `\nWe appreciate your interest and encourage you to apply again as your experience evolves.\n\n` +
      `Best regards,\nTalent Acquisition Team`;
  }

  const mailtoUrl = `mailto:${encodeURIComponent(candidateEmail || '')}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
  return { subject, body, mailto_url: mailtoUrl };
}

async function draftDecisionEmail(decision) {
  currentDecision = decision;

  const selectBtn = document.getElementById('selectCandidateBtn');
  const rejectBtn = document.getElementById('rejectCandidateBtn');
  const statusBadge = document.getElementById('decisionStatusBadge');
  const draftLoading = document.getElementById('draftLoading');
  const banner = document.getElementById('emailStatusBanner');
  const mailtoLink = document.getElementById('mailtoFallbackLink');

  const candidateName = (document.getElementById('candidateNameInput')?.value || '').trim();
  const candidateEmail = (document.getElementById('candidateEmailInput')?.value || '').trim();
  const roleTitle = (document.getElementById('roleTitleInput')?.value || '').trim();

  if (selectBtn) selectBtn.classList.toggle('is-active', decision === 'selected');
  if (rejectBtn) rejectBtn.classList.toggle('is-active', decision === 'rejected');

  if (statusBadge) {
    statusBadge.className = 'decision-badge';
    if (decision === 'selected') {
      statusBadge.classList.add('is-selected');
      statusBadge.textContent = 'Shortlisted';
    } else {
      statusBadge.classList.add('is-rejected');
      statusBadge.textContent = 'Not Selected';
    }
    show(statusBadge);
  }

  hide(banner);
  show(draftLoading);

  try {
    const response = await fetch('/draft-decision-email', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        decision,
        candidate_name: candidateName,
        candidate_email: candidateEmail,
        role_title: roleTitle,
        candidate_id: activeCandidateId
      })
    });

    let draft;
    if (response.ok) {
      draft = await response.json();
    } else {
      draft = buildClientSideDraft(decision, candidateName, candidateEmail, roleTitle);
    }

    document.getElementById('emailSubjectInput').value = draft.subject || '';
    document.getElementById('emailBodyInput').value = draft.body || '';
    currentMailtoUrl = draft.mailto_url || '';

    if (mailtoLink && currentMailtoUrl) {
      mailtoLink.href = currentMailtoUrl;
      show(mailtoLink);
    }
  } catch (err) {
    console.warn('Falling back to client-side email draft:', err);
    const draft = buildClientSideDraft(decision, candidateName, candidateEmail, roleTitle);
    document.getElementById('emailSubjectInput').value = draft.subject;
    document.getElementById('emailBodyInput').value = draft.body;
    currentMailtoUrl = draft.mailto_url;
    if (mailtoLink && currentMailtoUrl) {
      mailtoLink.href = currentMailtoUrl;
      show(mailtoLink);
    }
  } finally {
    hide(draftLoading);
  }
}

async function sendDecisionEmail() {
  const toEmail = (document.getElementById('candidateEmailInput')?.value || '').trim();
  const subject = (document.getElementById('emailSubjectInput')?.value || '').trim();
  const body = (document.getElementById('emailBodyInput')?.value || '').trim();
  const sendBtn = document.getElementById('sendEmailBtn');
  const loading = document.getElementById('sendEmailLoading');
  const mailtoLink = document.getElementById('mailtoFallbackLink');

  if (!toEmail || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(toEmail)) {
    showEmailStatus('error', 'Please enter a valid candidate email address before sending.');
    return;
  }

  if (!subject || !body) {
    showEmailStatus('error', 'Please select a decision (or enter a subject and body) before sending.');
    return;
  }

  show(loading);
  if (sendBtn) sendBtn.disabled = true;

  try {
    const response = await fetch('/send-decision-email', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        to_email: toEmail,
        subject,
        body
      })
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
      showEmailStatus('error', data.error || data.message || 'Could not send email.');
      return;
    }

    if (data.mode === 'smtp' && data.sent) {
      showEmailStatus('success', data.message || `Email sent successfully to ${toEmail}.`);
      hide(mailtoLink);
    } else {
      const mailtoUrl =
        data.mailto_url ||
        currentMailtoUrl ||
        `mailto:${encodeURIComponent(toEmail)}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
      currentMailtoUrl = mailtoUrl;

      if (mailtoLink) {
        mailtoLink.href = mailtoUrl;
        show(mailtoLink);
      }

      showEmailStatus(
        'info',
        (data.message || 'SMTP is not configured; use the mail client link or Copy Email.') +
          ' Opening your default mail client…'
      );

      // Open mailto link cleanly
      window.location.href = mailtoUrl;
    }
  } catch (err) {
    console.error('Send email error:', err);
    showEmailStatus('error', 'Network error while sending email.');
  } finally {
    hide(loading);
    if (sendBtn) sendBtn.disabled = false;
  }
}

async function copyDecisionEmail() {
  const subject = (document.getElementById('emailSubjectInput')?.value || '').trim();
  const body = (document.getElementById('emailBodyInput')?.value || '').trim();
  const labelEl = document.getElementById('copyEmailLabel');

  if (!subject && !body) {
    showEmailStatus('error', 'Nothing to copy yet. Generate or write an email draft first.');
    return;
  }

  const fullText = subject ? `Subject: ${subject}\n\n${body}` : body;

  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(fullText);
    } else {
      const temp = document.createElement('textarea');
      temp.value = fullText;
      document.body.appendChild(temp);
      temp.select();
      document.execCommand('copy');
      document.body.removeChild(temp);
    }

    if (labelEl) {
      labelEl.textContent = 'Copied!';
      setTimeout(() => {
        labelEl.textContent = 'Copy Email';
      }, 2000);
    }
  } catch (err) {
    console.error('Copy failed:', err);
    showEmailStatus('error', 'Could not copy to clipboard.');
  }
}

// ================= CANDIDATE LEADERBOARD & SWITCHING =================
function renderCandidateLeaderboard() {
  const bar = document.getElementById('candidateLeaderboardBar');
  const list = document.getElementById('candidateLeaderboardList');
  const countLabel = document.getElementById('candidateCountLabel');
  if (!bar || !list) return;

  if (!allCandidates || allCandidates.length <= 1) {
    hide(bar);
    list.innerHTML = '';
    return;
  }

  if (countLabel) countLabel.textContent = `${allCandidates.length} candidates ranked`;
  list.innerHTML = allCandidates
    .map((cand, idx) => {
      const name = (cand.candidate_info && cand.candidate_info.name) || cand.filename || `Candidate ${idx + 1}`;
      const score = Number(cand.final_ats_score || 0);
      const isActive = cand.candidate_id === activeCandidateId;
      return `
        <button
          type="button"
          class="candidate-switch-pill ${isActive ? 'is-active' : ''}"
          onclick="selectCandidateProfile('${escapeHtml(cand.candidate_id)}')"
        >
          <span class="candidate-rank-tag">#${idx + 1}</span>
          <span>${escapeHtml(name)}</span>
          <span class="candidate-score-tag">${score}%</span>
        </button>
      `;
    })
    .join('');

  show(bar);
}

async function selectCandidateProfile(candidateId) {
  const target = allCandidates.find(c => c.candidate_id === candidateId);
  if (!target) return;

  activeCandidateId = candidateId;
  fetch('/select-candidate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ candidate_id: candidateId }),
  }).catch(() => {});

  const chatBox = document.getElementById('chatBox');
  if (chatBox) chatBox.innerHTML = '';

  renderCandidateLeaderboard();
  renderSingleCandidateView(target);
}

// ================= RENDER ANALYSIS RESULTS =================
function renderAnalysisResults(data) {
  allCandidates = Array.isArray(data.candidates) && data.candidates.length ? data.candidates : [data];
  activeCandidateId = data.active_candidate_id || data.candidate_id || allCandidates[0].candidate_id || null;
  renderCandidateLeaderboard();

  const initialCandidate =
    allCandidates.find(c => c.candidate_id === activeCandidateId) || allCandidates[0] || data;
  renderSingleCandidateView(initialCandidate);
}

function renderSingleCandidateView(data) {
  lastAnalysisData = data;

  const results = document.getElementById('results');
  const skillsSection = document.getElementById('skillsSection');
  const summary = document.getElementById('summary');
  const skillList = document.getElementById('missingSkills');
  const improvementList = document.getElementById('improvements');
  const resumeSkillsEl = document.getElementById('resumeSkills');
  const jdSkillsEl = document.getElementById('jdSkills');

  show(results);

  // ================= CANDIDATE INFO & HR DECISION RESET =================
  resetDecisionComposer();
  const candidateInfo = data.candidate_info || {};
  const nameInput = document.getElementById('candidateNameInput');
  const emailInput = document.getElementById('candidateEmailInput');
  const headerCandidateText = document.getElementById('headerCandidateText');
  if (nameInput) nameInput.value = candidateInfo.name || '';
  if (emailInput) emailInput.value = candidateInfo.email || '';
  if (headerCandidateText) {
    const scoreVal = Number(data.final_ats_score || 0);
    headerCandidateText.textContent = candidateInfo.name
      ? `${candidateInfo.name} · ${scoreVal}% ATS`
      : `Candidate · ${scoreVal}% ATS`;
  }
  const bannerTitle = document.getElementById('bannerCandidateTitle');
  if (bannerTitle) {
    bannerTitle.textContent = candidateInfo.name
      ? `${candidateInfo.name} — Evaluation Ready`
      : 'Candidate Evaluation Complete';
  }

  // ================= ATS SCORE =================
  const score = Number(data.final_ats_score || 0);
  renderAtsScore(score);
  renderScoreBreakdown(data.score_breakdown);

  // ================= GITHUB PROJECTS =================
  const formGithubInput = document.getElementById('githubUrlInput');
  const inlineGithubInput = document.getElementById('githubInlineInput');
  if (inlineGithubInput) {
    const manualVal = formGithubInput ? formGithubInput.value.trim() : '';
    const detected = (data.github_analysis && data.github_analysis.detected_from_resume) || [];
    inlineGithubInput.value = manualVal || detected.join(', ');
  }
  renderGithubAnalysis(data.github_analysis || null);

  // ================= SUMMARY =================
  summary.innerText = data.summary || 'No summary generated.';

  // ================= MISSING SKILLS =================
  skillList.innerHTML = '';
  (data.missing_skills || []).forEach(skill => {
    const li = document.createElement('li');
    li.className = 'list-group-item';
    li.innerText = skill;
    skillList.appendChild(li);
  });

  // ================= IMPROVEMENTS =================
  improvementList.innerHTML = '';
  (data.improvements || []).forEach(tip => {
    const li = document.createElement('li');
    li.className = 'list-group-item';
    li.innerText = tip;
    improvementList.appendChild(li);
  });

  // ================= SKILLS MATCH SECTION =================
  resumeSkillsEl.innerHTML = '';
  jdSkillsEl.innerHTML = '';

  const resumeSkills = data.resume_skills || [];
  const analysis = data.analysis || [];

  if (resumeSkills.length || analysis.length) {
    resumeSkills.forEach(skill => {
      const li = document.createElement('li');
      li.className = 'list-group-item text-success';
      li.innerHTML = `✓ ${escapeHtml(skill)}`;
      resumeSkillsEl.appendChild(li);
    });

    analysis.forEach(item => {
      const li = document.createElement('li');
      li.classList.add('list-group-item');

      if (item.status === 'Full Match') {
        li.innerHTML = `✓ ${escapeHtml(item.jd_skill)}`;
        li.classList.add('text-success');
      } else if (item.status === 'Partial Match') {
        li.innerHTML = `~ ${escapeHtml(item.jd_skill)}`;
        li.classList.add('text-warning');
      } else {
        li.innerHTML = `✕ ${escapeHtml(item.jd_skill)}`;
        li.classList.add('text-danger');
      }

      jdSkillsEl.appendChild(li);
    });

    show(skillsSection);
  } else {
    hide(skillsSection);
  }
}

// ================= FORM SUBMISSION =================
document.getElementById('uploadForm').addEventListener('submit', async function (e) {
  e.preventDefault();

  const analyzeBtn = document.getElementById('analyzeBtn');
  const spinner = document.getElementById('loadingSpinner');
  const results = document.getElementById('results');

  const jdFileInput = document.getElementById('jdFileInput');
  const jdTextInput = document.getElementById('jdTextInput');
  const hasJdFile = jdFileInput && jdFileInput.files && jdFileInput.files.length > 0;
  const hasJdText = jdTextInput && jdTextInput.value.trim().length > 0;

  if (!hasJdFile && !hasJdText) {
    alert('Please upload a Job Description PDF or paste the Job Description text.');
    return;
  }

  hide(spinner);
  hide(results);
  resetAnalysisSteps();
  navigateTo('analyzing');
  if (analyzeBtn) analyzeBtn.disabled = true;

  const formData = new FormData(this);

  try {
    const response = await fetch('/analyze-stream', {
      method: 'POST',
      body: formData
    });

    if (!response.ok) {
      const errData = await response.json().catch(() => ({}));
      finishAnalysisSteps(false);
      alert(errData.summary || 'Analysis failed. Please try again.');
      return;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let finalData = null;

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const lines = buffer.split('\n');
      buffer = lines.pop();

      for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed) continue;
        const msg = JSON.parse(trimmed);

        if (msg.type === 'step') {
          upsertAnalysisStep(msg);
        } else if (msg.type === 'result') {
          finalData = msg.data;
        } else if (msg.type === 'error') {
          finishAnalysisSteps(false);
          alert(msg.error || 'Analysis failed.');
          return;
        }
      }
    }

    if (buffer.trim()) {
      const msg = JSON.parse(buffer.trim());
      if (msg.type === 'result') finalData = msg.data;
    }

    if (finalData) {
      finishAnalysisSteps(true);
      renderAnalysisResults(finalData);
      setTimeout(() => {
        if (currentRoute === 'analyzing') {
          navigateTo('dashboard');
        }
      }, 650);
    } else {
      finishAnalysisSteps(false);
      alert('No analysis result received.');
    }
  } catch (error) {
    finishAnalysisSteps(false);
    alert('Something went wrong. Please try again.');
    console.error('Error during analysis:', error);
  } finally {
    if (analyzeBtn) analyzeBtn.disabled = false;
  }
});

// ================= INIT =================
document.addEventListener('DOMContentLoaded', () => {
  const greetingEl = document.getElementById('topbarGreeting');
  if (greetingEl) {
    const hr = new Date().getHours();
    const part = hr < 12 ? 'Good Morning' : hr < 17 ? 'Good Afternoon' : 'Good Evening';
    greetingEl.textContent = `${part}, HR Team!`;
  }

  const resumeInput = document.getElementById('resumeFileInput');
  const selectedInfo = document.getElementById('selectedResumesInfo');
  if (resumeInput && selectedInfo) {
    resumeInput.addEventListener('change', () => {
      const files = Array.from(resumeInput.files || []);
      if (!files.length) {
        hide(selectedInfo);
        selectedInfo.textContent = '';
        return;
      }
      const names = files.map(f => f.name).join(', ');
      selectedInfo.textContent = `${files.length} resume${files.length > 1 ? 's' : ''} selected: ${names}`;
      show(selectedInfo);
    });
  }
});
function renderMarkdown(rawText) {
  const safe = escapeHtml(rawText || '');

  const formatInline = (line) =>
    line
      .replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/\*([^*\n]+?)\*/g, '<em>$1</em>');

  const lines = safe.split(/\r?\n/);
  const html = [];
  let inUl = false;
  let inOl = false;

  const closeLists = () => {
    if (inUl) {
      html.push('</ul>');
      inUl = false;
    }
    if (inOl) {
      html.push('</ol>');
      inOl = false;
    }
  };

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line) {
      closeLists();
      continue;
    }

    const headingMatch = line.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      closeLists();
      html.push(`<h4 class="chat-md-heading">${formatInline(headingMatch[2])}</h4>`);
      continue;
    }

    const olMatch = line.match(/^\d+\.\s+(.+)$/);
    if (olMatch) {
      if (inUl) {
        html.push('</ul>');
        inUl = false;
      }
      if (!inOl) {
        html.push('<ol class="chat-md-list">');
        inOl = true;
      }
      html.push(`<li>${formatInline(olMatch[1])}</li>`);
      continue;
    }

    const ulMatch = line.match(/^[-*•]\s+(.+)$/);
    if (ulMatch) {
      if (inOl) {
        html.push('</ol>');
        inOl = false;
      }
      if (!inUl) {
        html.push('<ul class="chat-md-list">');
        inUl = true;
      }
      html.push(`<li>${formatInline(ulMatch[1])}</li>`);
      continue;
    }

    closeLists();
    html.push(`<p class="chat-md-p">${formatInline(line)}</p>`);
  }

  closeLists();
  return html.join('');
}

async function sendMessage() {
  const input = document.getElementById('chatInput');
  const sendBtn = document.getElementById('sendBtn');
  const loading = document.getElementById('chatLoading');
  const chatBox = document.getElementById('chatBox');

  const message = input.value.trim();
  if (!message) return;

  const userMsg = document.createElement('div');
  userMsg.className = 'chat-msg chat-msg-user';
  userMsg.innerHTML = `<strong>You:</strong> ${escapeHtml(message)}`;
  chatBox.appendChild(userMsg);

  input.disabled = true;
  sendBtn.disabled = true;
  show(loading);
  input.value = '';

  try {
    const response = await fetch('/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message, candidate_id: activeCandidateId })
    });

    const data = await response.json();
    const text = data.response || 'No response.';

    const aiMsg = document.createElement('div');
    aiMsg.className = 'chat-msg chat-msg-ai';
    aiMsg.innerHTML = `<div class="chat-msg-role">Arthi AI</div><div class="chat-md-body">${renderMarkdown(text)}</div>`;
    chatBox.appendChild(aiMsg);
  } catch (err) {
    const errMsg = document.createElement('div');
    errMsg.className = 'chat-msg chat-msg-ai text-danger';
    errMsg.innerText = 'Error: Could not get a response.';
    chatBox.appendChild(errMsg);
  } finally {
    input.disabled = false;
    sendBtn.disabled = false;
    hide(loading);
    chatBox.scrollTop = chatBox.scrollHeight;
  }
}
