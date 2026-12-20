from flask import Flask, Response, redirect, render_template, request, jsonify, session, stream_with_context, url_for
from resume_parser import extract_text, extract_github_links_from_pdf, extract_candidate_info
from email_utils import build_decision_email, send_decision_email
from gemini_utils import (
    analyze_resume_jobdesc,
    evaluate_experience_and_projects,
    extract_skills,
    gemini_chat,
    semantic_skill_matching,
)
from github_utils import analyze_github_projects, parse_github_input
import hmac
import json
import re
import uuid
import os

app = Flask(__name__)
app.secret_key = 'super-secret-key'

AUTH_USERNAME = 'arthi'
AUTH_PASSWORD = os.getenv('HR_LOGIN_PASSWORD', '12345678')
_API_ENDPOINTS = {
    'analyze',
    'analyze_stream',
    'analyze_github',
    'select_candidate',
    'draft_decision_email',
    'send_decision_email_route',
    'chat',
}


@app.before_request
def require_login():
    if request.endpoint in {'login', 'static'} or request.endpoint is None:
        return None
    if session.get('authenticated'):
        return None
    if request.endpoint in _API_ENDPOINTS:
        return jsonify({'error': 'Authentication required. Please log in.'}), 401
    return redirect(url_for('login'))

UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

ANALYSIS_STORE = {}
MAX_STORED_SESSIONS = 50
_EMAIL_VALIDATE_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _save_analysis_context(
    chat_id,
    resume_text,
    jd_text,
    jd_skills,
    base_scores,
    candidate_info=None,
    analysis_data=None,
    candidates=None,
    active_candidate_id=None,
):
    if len(ANALYSIS_STORE) >= MAX_STORED_SESSIONS:
        oldest_key = next(iter(ANALYSIS_STORE))
        ANALYSIS_STORE.pop(oldest_key, None)
    ANALYSIS_STORE[chat_id] = {
        'resume_text': resume_text,
        'jd_text': jd_text,
        'jd_skills': jd_skills,
        'base_scores': base_scores,
        'candidate_info': candidate_info or {'name': '', 'email': ''},
        'analysis_data': analysis_data or {
            'ats_score': 0,
            'matched_skills': [],
            'missing_skills': [],
            'improvements': [],
            'summary': '',
        },
        'candidates': candidates or {},
        'active_candidate_id': active_candidate_id,
    }


def _get_analysis_context(candidate_id=None):
    chat_id = session.get('chat_id')
    if chat_id and chat_id in ANALYSIS_STORE:
        store = ANALYSIS_STORE[chat_id]
        cid = candidate_id or store.get('active_candidate_id')
        candidates = store.get('candidates') or {}
        if cid and cid in candidates:
            cand = candidates[cid]
            return {
                'resume_text': cand.get('resume_text', ''),
                'jd_text': store.get('jd_text', ''),
                'jd_skills': cand.get('jd_skills', store.get('jd_skills', [])),
                'base_scores': cand.get('base_scores', store.get('base_scores')),
                'candidate_info': cand.get('candidate_info', {'name': '', 'email': ''}),
                'analysis_data': cand.get('analysis_data', {}),
                'candidate_id': cid,
            }
        return store
    return {
        'resume_text': session.get('resume_text', ''),
        'jd_text': session.get('jd_text', ''),
        'jd_skills': session.get('jd_skills', []),
        'base_scores': session.get('base_scores'),
        'candidate_info': {'name': '', 'email': ''},
        'analysis_data': {
            'ats_score': 0,
            'matched_skills': [],
            'missing_skills': [],
            'improvements': [],
            'summary': '',
        },
    }


def _resolve_github_input(manual_input: str, resume_path: str):
    """
    Combine manual GitHub input with GitHub links extracted from the resume PDF.
    Prefer explicit repo links over bare profile links if both are detected.
    """
    detected_links = extract_github_links_from_pdf(resume_path)
    combined_raw = "\n".join(x for x in [manual_input.strip(), *detected_links] if x)
    if not combined_raw:
        return "", []

    usernames, repos = parse_github_input(combined_raw)
    if repos and not manual_input.strip():
        # Candidate linked specific project repos in their resume; analyze those directly
        targets = [f"https://github.com/{owner}/{repo}" for owner, repo in repos]
        return "\n".join(targets), detected_links

    return combined_raw, detected_links


def _apply_github_score(breakdown, github_analysis):
    skill_score = int(breakdown.get('skill_match', 0))
    exp_score = int(breakdown.get('experience_match', 0))
    resume_proj = int(breakdown.get('resume_project_match', breakdown.get('project_match', 0)))
    gh_score = int(github_analysis.get('overall_score', 0))

    combined_proj = round(resume_proj * 0.40 + gh_score * 0.60) if resume_proj > 0 else gh_score
    updated_breakdown = {
        'skill_match': skill_score,
        'experience_match': exp_score,
        'resume_project_match': resume_proj,
        'github_project_match': gh_score,
        'project_match': combined_proj,
    }
    final_ats = round(skill_score * 0.70 + exp_score * 0.20 + combined_proj * 0.10)
    return updated_breakdown, final_ats


def _evaluate_single_resume(resume_path, orig_filename, jd_text, manual_github):
    resume_text = extract_text(resume_path)
    resolved_github, detected_links = _resolve_github_input(manual_github, resume_path)
    result = analyze_resume_jobdesc(resume_text, jd_text)

    base_breakdown = dict(result.get('score_breakdown', {}))
    base_scores = {
        'skill_match': int(base_breakdown.get('skill_match', 0)),
        'experience_match': int(base_breakdown.get('experience_match', 0)),
        'resume_project_match': int(base_breakdown.get('project_match', 0)),
    }

    if resolved_github:
        gh_result = analyze_github_projects(resolved_github, jd_text, result.get('jd_skills', []))
        gh_result['detected_from_resume'] = detected_links
        result['github_analysis'] = gh_result
        if gh_result.get('repos'):
            updated_breakdown, updated_ats = _apply_github_score(base_scores, gh_result)
            result['score_breakdown'] = updated_breakdown
            result['final_ats_score'] = updated_ats

    candidate_info = extract_candidate_info(resume_text)
    candidate_id = uuid.uuid4().hex[:10]
    result['candidate_id'] = candidate_id
    result['filename'] = orig_filename
    result['candidate_info'] = candidate_info

    store_entry = {
        'resume_text': resume_text,
        'jd_skills': result.get('jd_skills', []),
        'base_scores': base_scores,
        'candidate_info': candidate_info,
        'analysis_data': {
            'ats_score': result.get('final_ats_score', 0),
            'matched_skills': result.get('matched_skills', []),
            'missing_skills': result.get('missing_skills', []),
            'improvements': result.get('improvements', []),
            'summary': result.get('summary', ''),
        },
    }
    return result, store_entry


@app.route('/login', methods=['GET', 'POST'])
def login():
    if session.get('authenticated'):
        return redirect(url_for('index'))

    error = None
    username_val = ''
    if request.method == 'POST':
        username_val = (request.form.get('username') or '').strip()
        password_val = request.form.get('password') or ''
        user_ok = hmac.compare_digest(username_val, AUTH_USERNAME)
        pass_ok = hmac.compare_digest(password_val, AUTH_PASSWORD)
        if user_ok and pass_ok:
            session['authenticated'] = True
            session['hr_user'] = AUTH_USERNAME
            return redirect(url_for('index'))
        error = 'Invalid username or password.'

    return render_template('login.html', error=error, username=username_val)


@app.route('/logout', methods=['GET', 'POST'])
def logout():
    session.pop('authenticated', None)
    session.pop('hr_user', None)
    return redirect(url_for('login'))


@app.route('/')
def index():
    return render_template('index.html')

@app.route('/analyze', methods=['POST'])
def analyze():
    try:
        resume_files = [f for f in request.files.getlist('resume') if f and f.filename]
        if not resume_files:
            return jsonify({
                "score": 0,
                "resume_skills": [],
                "jd_skills": [],
                "missing_skills": [],
                "improvements": [],
                "summary": "Please upload at least one resume PDF."
            }), 400

        jd_text = (request.form.get('jobdesc_text') or '').strip()
        if not jd_text:
            jd_file = request.files.get('jobdesc')
            if not jd_file or not jd_file.filename:
                return jsonify({
                    "score": 0,
                    "resume_skills": [],
                    "jd_skills": [],
                    "missing_skills": [],
                    "improvements": [],
                    "summary": "Please upload a job description PDF or paste the job description text."
                }), 400

            jd_path = os.path.join(UPLOAD_FOLDER, f"{uuid.uuid4().hex[:8]}_{os.path.basename(jd_file.filename)}")
            jd_file.save(jd_path)
            jd_text = extract_text(jd_path)

        github_input = (request.form.get('github_url') or '').strip()

        candidates = []
        candidates_store = {}
        for rf in resume_files:
            safe_name = os.path.basename(rf.filename)
            resume_path = os.path.join(UPLOAD_FOLDER, f"{uuid.uuid4().hex[:8]}_{safe_name}")
            rf.save(resume_path)
            cand_res, cand_store = _evaluate_single_resume(resume_path, safe_name, jd_text, github_input)
            candidates.append(cand_res)
            candidates_store[cand_res['candidate_id']] = cand_store

        candidates.sort(key=lambda c: c.get('final_ats_score', 0), reverse=True)
        top = candidates[0]
        top_id = top['candidate_id']
        top_store = candidates_store[top_id]

        chat_id = str(uuid.uuid4())
        session['chat_id'] = chat_id
        _save_analysis_context(
            chat_id,
            top_store['resume_text'],
            jd_text,
            top_store['jd_skills'],
            top_store['base_scores'],
            candidate_info=top_store['candidate_info'],
            analysis_data=top_store['analysis_data'],
            candidates=candidates_store,
            active_candidate_id=top_id,
        )

        response_payload = dict(top)
        response_payload['candidates'] = candidates
        response_payload['active_candidate_id'] = top_id
        return jsonify(response_payload)

    except Exception as e:
        return jsonify({
            "score": 0,
            "resume_skills": [],
            "jd_skills": [],
            "missing_skills": [],
            "improvements": [],
            "summary": f"Server error: {str(e)}"
        }), 500


@app.route('/analyze-stream', methods=['POST'])
def analyze_stream():
    resume_files = [f for f in request.files.getlist('resume') if f and f.filename]
    if not resume_files:
        return jsonify({"summary": "Please upload at least one resume PDF."}), 400

    saved_resumes = []
    for rf in resume_files:
        safe_name = os.path.basename(rf.filename)
        resume_path = os.path.join(UPLOAD_FOLDER, f"{uuid.uuid4().hex[:8]}_{safe_name}")
        rf.save(resume_path)
        saved_resumes.append((safe_name, resume_path))

    jd_text_input = (request.form.get('jobdesc_text') or '').strip()
    jd_path = None
    if not jd_text_input:
        jd_file = request.files.get('jobdesc')
        if not jd_file or not jd_file.filename:
            return jsonify({"summary": "Please upload a job description PDF or paste the job description text."}), 400
        jd_path = os.path.join(UPLOAD_FOLDER, f"{uuid.uuid4().hex[:8]}_{os.path.basename(jd_file.filename)}")
        jd_file.save(jd_path)

    manual_github = (request.form.get('github_url') or '').strip()
    chat_id = str(uuid.uuid4())
    session['chat_id'] = chat_id

    def _emit(payload):
        return json.dumps(payload) + "\n"

    def generate():
        try:
            total = len(saved_resumes)
            yield _emit({"type": "step", "id": "parse_jd", "status": "running", "label": "Processing Job Description…"})
            jd_text = jd_text_input if jd_text_input else extract_text(jd_path)
            yield _emit({
                "type": "step",
                "id": "parse_jd",
                "status": "done",
                "label": "Job Description ready",
                "detail": f"{len(jd_text)} chars · Evaluating {total} resume(s)",
            })

            candidates = []
            candidates_store = {}

            for idx, (orig_name, resume_path) in enumerate(saved_resumes, start=1):
                prefix = f"[{idx}/{total}] " if total > 1 else ""
                cid = uuid.uuid4().hex[:10]
                step_prefix = f"c{idx}_"

                yield _emit({
                    "type": "step",
                    "id": f"{step_prefix}parse",
                    "status": "running",
                    "label": f"{prefix}Reading {orig_name} & scanning project links…",
                })
                resume_text = extract_text(resume_path)
                candidate_info = extract_candidate_info(resume_text)
                resolved_github, detected_links = _resolve_github_input(manual_github, resume_path)
                cand_label = candidate_info.get('name') or orig_name
                link_note = (
                    f"{cand_label} · Found {len(detected_links)} GitHub link(s)"
                    if detected_links
                    else f"{cand_label} · Extracted {len(resume_text)} chars"
                )
                yield _emit({
                    "type": "step",
                    "id": f"{step_prefix}parse",
                    "status": "done",
                    "label": f"{prefix}Parsed {orig_name}",
                    "detail": link_note,
                })

                yield _emit({
                    "type": "step",
                    "id": f"{step_prefix}skills",
                    "status": "running",
                    "label": f"{prefix}Extracting & matching technical skills…",
                })
                skills = extract_skills(resume_text, jd_text)
                resume_skills = skills.get("resume_skills", [])
                jd_skills = skills.get("jd_skills", [])
                skill_result = semantic_skill_matching(resume_skills, jd_skills)
                skill_score = skill_result["similarity_score"]
                yield _emit({
                    "type": "step",
                    "id": f"{step_prefix}skills",
                    "status": "done",
                    "label": f"{prefix}Skills matched ({skill_score}%)",
                    "detail": f"{len(skill_result['matched_skills'])} full · {len(skill_result['partial_matches'])} partial · {len(skill_result['missing_skills'])} missing",
                })

                yield _emit({
                    "type": "step",
                    "id": f"{step_prefix}exp",
                    "status": "running",
                    "label": f"{prefix}Evaluating experience & resume projects…",
                })
                exp_result = evaluate_experience_and_projects(resume_text, jd_text)
                exp_score = int(exp_result.get("experience_score", 0))
                proj_score = int(exp_result.get("project_score", 0))
                yield _emit({
                    "type": "step",
                    "id": f"{step_prefix}exp",
                    "status": "done",
                    "label": f"{prefix}Experience & projects evaluated",
                    "detail": f"Experience {exp_score}% · Resume Projects {proj_score}%",
                })

                base_scores = {
                    'skill_match': skill_score,
                    'experience_match': exp_score,
                    'resume_project_match': proj_score,
                }
                score_breakdown = {
                    'skill_match': skill_score,
                    'experience_match': exp_score,
                    'project_match': proj_score,
                }
                final_ats = round(skill_score * 0.70 + exp_score * 0.20 + proj_score * 0.10)

                github_analysis = None
                if resolved_github:
                    yield _emit({
                        "type": "step",
                        "id": f"{step_prefix}github",
                        "status": "running",
                        "label": f"{prefix}Analyzing GitHub repositories against JD…",
                        "detail": ", ".join(detected_links) if detected_links else manual_github,
                    })
                    github_analysis = analyze_github_projects(resolved_github, jd_text, jd_skills)
                    github_analysis['detected_from_resume'] = detected_links
                    if github_analysis.get('repos'):
                        score_breakdown, final_ats = _apply_github_score(base_scores, github_analysis)
                        repo_names = ", ".join(r['full_name'] for r in github_analysis['repos'][:3])
                        yield _emit({
                            "type": "step",
                            "id": f"{step_prefix}github",
                            "status": "done",
                            "label": f"{prefix}GitHub score {github_analysis['overall_score']}%",
                            "detail": repo_names,
                        })
                    else:
                        yield _emit({
                            "type": "step",
                            "id": f"{step_prefix}github",
                            "status": "warn",
                            "label": f"{prefix}No public GitHub repos found",
                            "detail": github_analysis.get('summary', ''),
                        })
                elif total == 1:
                    yield _emit({
                        "type": "step",
                        "id": f"{step_prefix}github",
                        "status": "skipped",
                        "label": "No GitHub URLs found in resume or input",
                        "detail": "You can paste a GitHub link in GitHub Projects anytime",
                    })

                cand_result = {
                    "candidate_id": cid,
                    "filename": orig_name,
                    "candidate_info": candidate_info,
                    "resume_skills": resume_skills,
                    "jd_skills": jd_skills,
                    "analysis": skill_result["analysis"],
                    "matched_skills": skill_result["matched_skills"],
                    "partial_matches": skill_result["partial_matches"],
                    "missing_skills": skill_result["missing_skills"],
                    "improvements": exp_result.get("improvements", []),
                    "summary": exp_result.get("summary", ""),
                    "score_breakdown": score_breakdown,
                    "final_ats_score": final_ats,
                }
                if github_analysis is not None:
                    cand_result["github_analysis"] = github_analysis

                candidates.append(cand_result)
                candidates_store[cid] = {
                    'resume_text': resume_text,
                    'jd_skills': jd_skills,
                    'base_scores': base_scores,
                    'candidate_info': candidate_info,
                    'analysis_data': {
                        'ats_score': final_ats,
                        'matched_skills': skill_result.get('matched_skills', []),
                        'missing_skills': skill_result.get('missing_skills', []),
                        'improvements': exp_result.get('improvements', []),
                        'summary': exp_result.get('summary', ''),
                    },
                }

            candidates.sort(key=lambda c: c.get('final_ats_score', 0), reverse=True)
            top = candidates[0]
            top_id = top['candidate_id']
            top_store = candidates_store[top_id]

            _save_analysis_context(
                chat_id,
                top_store['resume_text'],
                jd_text,
                top_store['jd_skills'],
                top_store['base_scores'],
                candidate_info=top_store['candidate_info'],
                analysis_data=top_store['analysis_data'],
                candidates=candidates_store,
                active_candidate_id=top_id,
            )

            final_payload = dict(top)
            final_payload['candidates'] = candidates
            final_payload['active_candidate_id'] = top_id

            yield _emit({
                "type": "step",
                "id": "final_score",
                "status": "done",
                "label": (
                    f"Completed {total} candidates — Top match: {top['candidate_info'].get('name') or top['filename']} ({top['final_ats_score']}%)"
                    if total > 1
                    else f"Final ATS Score ready: {top['final_ats_score']}%"
                ),
            })
            yield _emit({"type": "result", "data": final_payload})

        except Exception as exc:
            yield _emit({"type": "error", "error": f"Server error: {str(exc)}"})

    return Response(
        stream_with_context(generate()),
        mimetype='application/x-ndjson',
        headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'},
    )


@app.route('/select-candidate', methods=['POST'])
def select_candidate():
    payload = request.get_json(silent=True) or {}
    candidate_id = (payload.get('candidate_id') or '').strip()
    chat_id = session.get('chat_id')
    if not chat_id or chat_id not in ANALYSIS_STORE:
        return jsonify({'error': 'No active evaluation session.'}), 400
    store = ANALYSIS_STORE[chat_id]
    if candidate_id not in store.get('candidates', {}):
        return jsonify({'error': 'Candidate not found in session.'}), 404
    store['active_candidate_id'] = candidate_id
    return jsonify({'active_candidate_id': candidate_id})


@app.route('/analyze-github', methods=['POST'])
def analyze_github():
    try:
        payload = request.get_json(silent=True) or {}
        github_input = (payload.get('github_url') or '').strip()
        override_jd = (payload.get('jd_text') or '').strip()

        if not github_input:
            return jsonify({'error': 'Please enter a GitHub profile URL, username, or repository URL.'}), 400

        candidate_id = (payload.get('candidate_id') or '').strip() or None
        ctx = _get_analysis_context(candidate_id)
        if override_jd:
            jd_text = override_jd
            jd_skills = []
        else:
            jd_text = ctx['jd_text']
            jd_skills = ctx['jd_skills']

        if not jd_text:
            return jsonify({'error': 'Please analyze a resume with a Job Description first.'}), 400

        gh_result = analyze_github_projects(github_input, jd_text, jd_skills)
        response = {'github_analysis': gh_result}

        if not gh_result.get('repos'):
            response['error'] = gh_result.get('summary') or 'No GitHub repositories could be analyzed.'
            return jsonify(response), 400

        base_scores = ctx['base_scores']
        if not override_jd and base_scores:
            updated_breakdown, updated_ats = _apply_github_score(base_scores, gh_result)
            response['updated_score_breakdown'] = updated_breakdown
            response['updated_final_ats_score'] = updated_ats
            chat_id = session.get('chat_id')
            if chat_id and chat_id in ANALYSIS_STORE:
                store = ANALYSIS_STORE[chat_id]
                target_cid = ctx.get('candidate_id') or store.get('active_candidate_id')
                if target_cid and target_cid in store.get('candidates', {}):
                    store['candidates'][target_cid]['analysis_data']['ats_score'] = updated_ats
                store['analysis_data']['ats_score'] = updated_ats

        return jsonify(response)

    except Exception as e:
        return jsonify({'error': f'GitHub analysis error: {str(e)}'}), 500

@app.route('/draft-decision-email', methods=['POST'])
def draft_decision_email():
    try:
        payload = request.get_json(silent=True) or {}
        decision = (payload.get('decision') or '').strip().lower()
        if decision not in {'selected', 'rejected'}:
            return jsonify({'error': "Invalid decision. Must be 'selected' or 'rejected'."}), 400

        candidate_id = (payload.get('candidate_id') or '').strip() or None
        ctx = _get_analysis_context(candidate_id)
        stored_candidate = ctx.get('candidate_info') or {}
        analysis_data = ctx.get('analysis_data') or {}

        candidate_name = (payload.get('candidate_name') or '').strip() or stored_candidate.get('name', '')
        candidate_email = (payload.get('candidate_email') or '').strip() or stored_candidate.get('email', '')
        role_title = (payload.get('role_title') or '').strip()

        draft = build_decision_email(
            decision=decision,
            candidate_name=candidate_name,
            candidate_email=candidate_email,
            ats_score=analysis_data.get('ats_score', 0),
            matched_skills=analysis_data.get('matched_skills', []),
            missing_skills=analysis_data.get('missing_skills', []),
            improvements=analysis_data.get('improvements', []),
            summary=analysis_data.get('summary', ''),
            role_title=role_title,
        )
        return jsonify(draft)
    except Exception as e:
        return jsonify({'error': f'Failed to draft decision email: {str(e)}'}), 500


@app.route('/send-decision-email', methods=['POST'])
def send_decision_email_route():
    try:
        payload = request.get_json(silent=True) or {}
        to_email = (payload.get('to_email') or '').strip()
        subject = (payload.get('subject') or '').strip()
        body = (payload.get('body') or '').strip()

        if not to_email or not _EMAIL_VALIDATE_RE.match(to_email):
            return jsonify({'sent': False, 'error': 'Please provide a valid recipient email address.'}), 400

        if not subject or not body:
            return jsonify({'sent': False, 'error': 'Email subject and body are required.'}), 400

        result = send_decision_email(to_email, subject, body)
        return jsonify(result)
    except Exception as e:
        return jsonify({'sent': False, 'error': f'Failed to send email: {str(e)}'}), 500


@app.route('/chat', methods=['POST'])
def chat():
    try:
        payload = request.get_json(silent=True) or {}
        candidate_id = (payload.get('candidate_id') or '').strip() or None
        ctx = _get_analysis_context(candidate_id)
        user_message = payload.get('message', '')
        response = gemini_chat(ctx['resume_text'], ctx['jd_text'], user_message)
        return jsonify({'response': response})
    except Exception as e:
        return jsonify({'response': f"Chat error: {str(e)}"}), 500

if __name__ == '__main__':
    app.run(debug=True)
