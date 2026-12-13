import { useEffect, useMemo, useState } from "react";
import {
  ArrowRight, ArrowUpRight, AudioLines, BookOpen, Brain, CalendarDays,
  Check, ChevronDown, ChevronRight, CircleHelp, Clock3, Flame, Headphones,
  Keyboard, LayoutDashboard, Lightbulb, LockKeyhole, Menu, Mic, Moon, MoreHorizontal,
  PenLine, Play, Send, Settings2, Sparkles, Target, Volume2, X,
} from "lucide-react";
import {
  Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";

type Screen = "Overview" | "Writing" | "Speaking" | "Reading" | "Listening" | "DET practice" | "Question library" | "Mock tests" | "Diagnostic" | "Mistake notebook" | "Revision" | "Reviewer" | "Study plan" | "Progress" | "Tutor";
type Activity = { id: string; skill: string; prompt: string; question?: string; kind: string; options: string[]; answer?: string };
type Dashboard = {
  profile: { proficiency: string; target_score: number; exam_date: string; days_remaining: number; streak: number };
  estimate: { score: number | null; range: number[] | null; confidence: number; label: string };
  skills: { skill: string; score: number | null; change: number | null }[];
  recent: { skill: string; title: string; date: string; score: number; detail: string }[];
  priorities: { skill: string; reason: string; impact: string }[];
  trend?: { day: string; score: number }[];
  trend_label?: string;
  question_bank?: { approved: number; automatically_validated: number; completed_by_learner: number; accuracy: number | null };
};
type Feedback = {
  corrected_version?: string;
  advanced_version?: string;
  model_answer?: string;
  metrics?: { dimension: string; score: number | null; note: string }[];
  strengths?: string[];
  issues?: { category: string; excerpt: string; explanation: string; suggestion: string }[];
  recommendations?: string[];
  practice_score?: number | null;
  score_range?: number[];
  label?: string;
  provider?: string;
  error?: string;
};
type SpeechFeedback = {
  transcript: string | null;
  practice_score: number | null;
  pronunciation_score?: number | null;
  accuracy_score?: number | null;
  fluency_score?: number | null;
  completeness_score?: number | null;
  prosody_score?: number | null;
  provider?: string;
  words?: { word: string; accuracy_score: number | null; error_type: string | null; phonemes: { phoneme: string; accuracy_score: number | null }[] }[];
  speech_rate_wpm: number | null;
  pause_count: number;
  fillers: string[];
  grammar_issues: { category: string; excerpt: string; explanation: string; suggestion: string }[];
  word_match_percent: number | null;
  expected_text_feedback: string | null;
  notes: string[];
  label: string;
};
type QuestionItem = {
  id: string;
  skill: string;
  task_type: string;
  difficulty: string;
  prompt: string;
  content: Record<string, unknown>;
  answer_options: string[] | null;
  answer_key: unknown;
  accepted_answers: string[];
  explanation: string;
  model_answers: string[];
  media: { type: string; reference: string | null; tts_locale?: string };
  lifecycle_status: string;
};

const API = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000";
async function apiFetch(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  if (window.clearpath?.desktop) {
    const token = await window.clearpath.getApiToken();
    headers.set("Authorization", `Bearer ${token}`);
  }
  return globalThis.fetch(input, { ...init, headers });
}

const skillNames = ["Writing", "Speaking", "Reading", "Listening"] as const;
const screens: Screen[] = ["Overview", ...skillNames, "DET practice", "Question library", "Mock tests", "Diagnostic", "Mistake notebook", "Revision", "Reviewer", "Study plan", "Progress", "Tutor"];
const iconMap = {
  Overview: LayoutDashboard,
  Writing: PenLine,
  Speaking: Mic,
  Reading: BookOpen,
  Listening: Headphones,
  "DET practice": Target,
  "Study plan": CalendarDays,
  Progress: AudioLines,
  Tutor: Sparkles,
  "Question library": BookOpen,
  "Mock tests": Target,
  Diagnostic: Brain,
  "Mistake notebook": Lightbulb,
  Revision: CalendarDays,
  Reviewer: Settings2,
};
const fallback: Dashboard = {
  profile: { proficiency: "Upper B2–C1", target_score: 150, exam_date: "November 23", days_remaining: 14, streak: 3 },
  estimate: { score: null, range: null, confidence: 0, label: "No validated DET baseline" },
  skills: [
    { skill: "Writing", score: null, change: null }, { skill: "Speaking", score: null, change: null },
    { skill: "Reading", score: null, change: null }, { skill: "Listening", score: null, change: null },
  ],
  priorities: [
    { skill: "Writing", reason: "Complete a baseline activity", impact: "Start here" },
    { skill: "Speaking", reason: "Complete a baseline activity", impact: "Start here" },
    { skill: "Reading", reason: "Complete a baseline activity", impact: "Start here" },
  ],
  recent: [],
  trend: [],
  trend_label: "Recorded practice results",
  question_bank: { approved: 0, automatically_validated: 1000, completed_by_learner: 0, accuracy: null },
};

function App() {
  const [active, setActive] = useState<Screen>("Overview");
  const [data, setData] = useState<Dashboard>(fallback);
  const [apiReady, setApiReady] = useState(false);
  const [apiError, setApiError] = useState("");
  const [pronunciationServiceConfigured, setPronunciationServiceConfigured] = useState(false);
  const [dark, setDark] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [loading, setLoading] = useState(false);
  const [writing, setWriting] = useState("");
  const [feedback, setFeedback] = useState<Feedback | null>(null);
  const [activities, setActivities] = useState<Activity[]>([]);
  const [activityIndex, setActivityIndex] = useState(0);
  const [choice, setChoice] = useState("");
  const [activityResult, setActivityResult] = useState<{ correct: boolean; explanation: string } | null>(null);
  const [toast, setToast] = useState("");
  const [profileOpen, setProfileOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [profileSaving, setProfileSaving] = useState(false);
  const [profileForm, setProfileForm] = useState({
    proficiency: fallback.profile.proficiency,
    target_score: fallback.profile.target_score,
    exam_date: new Date(Date.now() + 14 * 24 * 60 * 60 * 1000).toISOString().slice(0, 10),
  });
  const [timer, setTimer] = useState(0);
  const [recording, setRecording] = useState(false);
  const [speechFeedback, setSpeechFeedback] = useState<SpeechFeedback | null>(null);
  const [chat, setChat] = useState<{ role: "user" | "tutor"; text: string }[]>([
    { role: "tutor", text: "Welcome. I can explain advanced grammar, give feedback on sentences you share, and use your saved practice history to suggest a next step. With no AI service configured, I’ll use the app’s offline tutor and tell you when it can’t answer a question." },
  ]);
  const [tutorConfigured, setTutorConfigured] = useState(false);
  const [tutorLoading, setTutorLoading] = useState(false);
  const [message, setMessage] = useState("");
  const [plan, setPlan] = useState<{ day: number; focus: string; minutes: number; completed: boolean }[]>([]);
  const [questionItems, setQuestionItems] = useState<QuestionItem[]>([]);
  const [questionFilter, setQuestionFilter] = useState({ skill: "", taskType: "", difficulty: "" });

  const currentActivity = activities[activityIndex];
  const progressPercent = data.estimate.score === null ? 0 : Math.min(100, Math.round((data.estimate.score / data.profile.target_score) * 100));
  const remaining = data.estimate.score === null ? null : Math.max(0, data.profile.target_score - data.estimate.score);

  useEffect(() => {
    let cancelled = false;
    apiFetch(`${API}/api/dashboard`).then(async (res) => {
      if (!res.ok) throw await responseError(res, "Dashboard could not be loaded");
      return res.json() as Promise<Dashboard>;
    }).then((result) => {
      if (!cancelled) { setData(result); setApiReady(true); setApiError(""); }
    }).catch(() => {
      if (!cancelled) setApiError("Local API is offline. No sample scores are being shown; restart the bundled service to sync your history.");
    });
    apiFetch(`${API}/api/health`).then(async (res) => {
      if (!res.ok) throw await responseError(res, "Service status could not be loaded");
      return res.json();
    }).then((result) => {
      if (!cancelled) setPronunciationServiceConfigured(Boolean(
        result.pronunciation_assessment_configured && result.pronunciation_assessment_sdk_available,
      ));
    }).catch(() => undefined);
    apiFetch(`${API}/api/plan`).then(async (res) => {
      if (!res.ok) throw await responseError(res, "Study plan could not be loaded");
      return res.json();
    }).then((result) => {
      if (!cancelled) setPlan(Array.isArray(result) ? result : result.days ?? []);
    }).catch(() => undefined);
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    let cancelled = false;
    apiFetch(`${API}/api/tutor/history`).then(async (res) => {
      if (!res.ok) throw await responseError(res, "Tutor history could not be loaded");
      return res.json();
    }).then((result) => {
      if (cancelled) return;
      setTutorConfigured(Boolean(result.language_model_configured));
      if (Array.isArray(result.messages) && result.messages.length) {
        setChat(result.messages.map((item: { role: string; content: string }) => ({
          role: item.role === "user" ? "user" : "tutor",
          text: item.content,
        })));
      }
    }).catch(() => undefined);
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    if (!["Speaking", "Reading", "Listening", "DET practice"].includes(active)) return;
    setTimer(300);
    const interval = window.setInterval(() => setTimer((value) => Math.max(0, value - 1)), 1000);
    return () => window.clearInterval(interval);
  }, [active, activityIndex]);

  const loadActivities = async (skill: string) => {
    setLoading(true);
    setActivityIndex(0); setActivityResult(null); setChoice("");
    try {
      const res = await apiFetch(`${API}/api/activities/${skill.toLowerCase()}`);
      if (!res.ok) throw await responseError(res, "Activities could not be loaded");
      const body = await res.json();
      const items = Array.isArray(body) ? body : body.activities ?? [];
      setActivities(items);
      if (!items.length) setToast("No activities are available yet. Check the backend setup.");
    } catch (error) {
      setActivities([]);
      setToast(error instanceof Error ? error.message : "Could not load activities.");
    } finally { setLoading(false); }
  };

  const loadQuestions = async (skill = "", taskType = "", difficulty = "") => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ limit: "30", offset: "0" });
      if (skill) params.set("skill", skill);
      if (taskType) params.set("task_type", taskType);
      if (difficulty) params.set("difficulty", difficulty);
      const response = await apiFetch(`${API}/api/questions?${params}`);
      if (!response.ok) throw await responseError(response, "Question library could not be loaded");
      const body = await response.json();
      setQuestionItems(Array.isArray(body.items) ? body.items : []);
    } catch (error) {
      setQuestionItems([]);
      setToast(error instanceof Error ? error.message : "Could not load the question library.");
    } finally { setLoading(false); }
  };

  const navigate = (screen: Screen) => {
    setActive(screen); setFeedback(null); setActivityResult(null); setActivities([]);
    if (["Reading", "Listening", "DET practice"].includes(screen)) loadActivities(screen === "DET practice" ? "reading" : screen);
    if (screen === "Question library") void loadQuestions(questionFilter.skill, questionFilter.taskType, questionFilter.difficulty);
    if (screen === "Speaking" || screen === "DET practice") setTimer(300);
    setCollapsed(false);
  };

  const assessWriting = async () => {
    if (writing.trim().length < 20) { setToast("Write at least 20 characters for useful feedback."); return; }
    setLoading(true); setFeedback(null);
    try {
      const res = await apiFetch(`${API}/api/writing/assess`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: writing }),
      });
      if (!res.ok) throw await responseError(res, "Writing assessment failed");
      setFeedback(await res.json());
    } catch (error) { setToast(error instanceof Error ? error.message : "Assessment failed."); }
    finally { setLoading(false); }
  };

  const answerActivity = async () => {
    if (!currentActivity || !choice) return;
    setLoading(true);
    try {
      const res = await apiFetch(`${API}/api/activities/answer`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ activity_id: currentActivity.id, answer: choice }),
      });
      if (!res.ok) throw await responseError(res, "Answer could not be saved");
      const result = await res.json();
      setActivityResult({ correct: Boolean(result.correct ?? result.is_correct), explanation: result.explanation ?? result.feedback ?? "" });
      refreshDashboard();
    } catch (error) { setToast(error instanceof Error ? error.message : "Answer could not be saved."); }
    finally { setLoading(false); }
  };

  const refreshDashboard = () => {
    apiFetch(`${API}/api/dashboard`).then(async (res) => {
      if (!res.ok) throw await responseError(res, "Dashboard refresh failed");
      setData(await res.json());
    }).catch((error: unknown) => setToast(error instanceof Error ? error.message : "Could not refresh progress."));
  };

  const saveProfile = async () => {
    setProfileSaving(true);
    try {
      const response = await apiFetch(`${API}/api/profile`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(profileForm),
      });
      if (!response.ok) throw await responseError(response, "Profile could not be saved");
      setSettingsOpen(false);
      setToast("Your learning profile was saved.");
      refreshDashboard();
      apiFetch(`${API}/api/plan`).then(async (res) => {
        if (!res.ok) throw await responseError(res, "Study plan could not be refreshed");
        return res.json();
      }).then((result) => setPlan(result.days ?? [])).catch((error: unknown) => {
        setToast(error instanceof Error ? error.message : "Study plan could not be refreshed.");
      });
    } catch (error) {
      setToast(error instanceof Error ? error.message : "Profile could not be saved.");
    } finally { setProfileSaving(false); }
  };

  const deletePracticeData = async () => {
    const confirmation = window.prompt('This permanently deletes saved practice history and recordings. Type "DELETE MY PRACTICE DATA" to continue.');
    if (confirmation !== "DELETE MY PRACTICE DATA") return;
    try {
      const response = await apiFetch(`${API}/api/privacy/practice-data`, {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ confirmation }),
      });
      if (!response.ok) throw await responseError(response, "Practice data could not be deleted");
      setSettingsOpen(false);
      setSpeechFeedback(null);
      setChat([{ role: "tutor", text: "Your practice history was deleted. Your profile and question bank were preserved." }]);
      refreshDashboard();
      setToast("Practice history and recordings were deleted.");
    } catch (error) {
      setToast(error instanceof Error ? error.message : "Practice data could not be deleted.");
    }
  };

  const sendMessage = async () => {
    const text = message.trim();
    if (!text || tutorLoading) return;
    setChat((items) => [...items, { role: "user", text }]);
    setMessage("");
    setTutorLoading(true);
    try {
      const response = await apiFetch(`${API}/api/tutor/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text }),
      });
      if (!response.ok) throw await responseError(response, "Tutor request failed");
      const result = await response.json();
      setChat((items) => [...items, { role: "tutor", text: result.reply }]);
      setTutorConfigured(result.provider === "configured_language_model");
    } catch (error) {
      setChat((items) => [...items, {
        role: "tutor",
        text: error instanceof Error ? error.message : "The tutor request failed.",
      }]);
    } finally { setTutorLoading(false); }
  };

  const toggleRecording = async (expectedText: string, useSpeechRecognition: boolean, allowCloudAssessment: boolean) => {
    if (!navigator.mediaDevices?.getUserMedia) {
      setToast("Microphone recording requires a supported desktop browser and microphone permission.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      const chunks: Blob[] = [];
      const recognitionConstructor = useSpeechRecognition
        ? window.SpeechRecognition ?? window.webkitSpeechRecognition
        : undefined;
      const recognition = recognitionConstructor ? new recognitionConstructor() : null;
      const speechSegments: { text: string; elapsed_ms: number }[] = [];
      let recognitionEnded: Promise<void> = Promise.resolve();
      let finishRecognition: (() => void) | undefined;
      let recognitionStarted = false;
      const startedAt = Date.now();
      if (recognition) {
        recognition.lang = "en-US";
        recognition.continuous = true;
        recognition.interimResults = false;
        recognitionEnded = new Promise((resolve) => { finishRecognition = resolve; });
        recognition.onresult = (event) => {
          for (let index = event.resultIndex; index < event.results.length; index += 1) {
            const result = event.results[index];
            if (result.isFinal) {
              const text = result[0].transcript.trim();
              if (text) speechSegments.push({ text, elapsed_ms: Date.now() - startedAt });
            }
          }
        };
        recognition.onerror = () => {
          setToast("Browser speech recognition was interrupted. The recording will still be saved; try again or check browser speech-service access.");
          recognitionStarted = false;
          finishRecognition?.();
        };
        recognition.onend = () => finishRecognition?.();
      }
      recorder.ondataavailable = (event) => chunks.push(event.data);
      recorder.onstop = async () => {
        const recordedSeconds = Math.min(allowCloudAssessment ? 30 : 90, (Date.now() - startedAt) / 1000);
        setRecording(false);
        stream.getTracks().forEach((track) => track.stop());
        if (recognition && recognitionStarted) {
          try { recognition.stop(); }
          catch { finishRecognition?.(); }
        } else {
          finishRecognition?.();
        }
        await Promise.race([
          recognitionEnded,
          new Promise<void>((resolve) => window.setTimeout(resolve, 3000)),
        ]);
        try {
          const clip = new Blob(chunks, { type: recorder.mimeType });
          const upload = allowCloudAssessment ? await audioBlobToWav(clip) : clip;
          const formData = new FormData();
          formData.append("audio", upload, allowCloudAssessment ? "speaking-practice.wav" : "speaking-practice.webm");
          formData.append("transcript", speechSegments.map((segment) => segment.text).join(" "));
          formData.append("duration_seconds", String(recordedSeconds));
          formData.append("segments_json", JSON.stringify({ segments: speechSegments }));
          formData.append("expected_text", expectedText);
          formData.append("allow_cloud_assessment", String(allowCloudAssessment));
          const result = await apiFetch(`${API}/api/speaking/analyze`, { method: "POST", body: formData });
          if (!result.ok) throw await responseError(result, "Audio upload failed");
          setSpeechFeedback(await result.json() as SpeechFeedback);
          setToast(allowCloudAssessment
            ? "Recording assessed by Azure Speech. Review the model's accuracy, fluency, and reference-based word or phoneme feedback."
            : speechSegments.length
              ? "Recording saved with transcript timing signals; no pronunciation score was produced."
              : "Recording saved. No transcript was available; check browser speech recognition and microphone access.");
        } catch (error) { setToast(error instanceof Error ? error.message : "Could not upload recording."); }
      };
      recorder.start();
      window.setTimeout(() => { if (recorder.state === "recording") recorder.stop(); }, allowCloudAssessment ? 30000 : 90000);
      if (recognition) {
        try {
          recognition.start();
          recognitionStarted = true;
        } catch (error) {
          finishRecognition?.();
          recorder.stop();
          throw error;
        }
      } else if (useSpeechRecognition) {
        setToast("Browser speech recognition is unavailable. The audio will still be saved locally without a transcript.");
      }
      setRecording(true);
      window.addEventListener("clearpath-stop-recording", () => {
        if (recorder.state === "recording") recorder.stop();
      }, { once: true });
    } catch (error) { setToast(error instanceof Error ? error.message : "Microphone permission was denied."); }
  };
  const stopRecording = () => {
    window.dispatchEvent(new Event("clearpath-stop-recording"));
  };

  const navGroups = useMemo(() => [
    { title: "STUDIO", items: screens.slice(0, 1) },
    { title: "SKILLS", items: screens.slice(1, 5) },
    { title: "TEST PREP", items: screens.slice(5, 8) },
    { title: "PERSONALIZATION", items: screens.slice(8, 11) },
    { title: "CONTENT", items: screens.slice(11, 12) },
    { title: "YOUR PLAN", items: screens.slice(12, 13) },
    { title: "YOUR GROWTH", items: screens.slice(13, 15) },
  ], []);

  return (
    <div className={`app-shell ${dark ? "dark" : ""} ${collapsed ? "sidebar-collapsed" : ""}`}>
      <aside className="sidebar">
        <div className="brand-row">
          <div className="brand-mark"><Sparkles size={19} strokeWidth={2.2} /></div>
          {!collapsed && <div className="brand-copy"><strong>clearpath<span>.</span></strong><small>ENGLISH STUDIO</small></div>}
          <button className="icon-btn sidebar-toggle" aria-label="Toggle sidebar" onClick={() => setCollapsed(!collapsed)}><Menu size={17} /></button>
        </div>
        <button className="workspace-select" onClick={() => setProfileOpen(!profileOpen)}>
          <span className="avatar">K</span>{!collapsed && <><span className="workspace-name">Kazim’s workspace</span><ChevronDown size={14} /></>}
        </button>
        {profileOpen && !collapsed && <div className="profile-popover"><strong>Learning profile</strong><span>{data.profile.proficiency} · Target {data.profile.target_score}+</span><span>{data.profile.days_remaining} days until your exam</span><button onClick={() => { setProfileOpen(false); navigate("Study plan"); }}>View study plan <ArrowRight size={13} /></button></div>}
        <nav className="primary-nav">
          {navGroups.map((group) => <div className="nav-group" key={group.title}>
            {!collapsed && <div className="nav-label">{group.title}</div>}
            {group.items.map((item) => {
              const Icon = iconMap[item];
              return <button className={`nav-item ${active === item ? "active" : ""}`} key={item} title={collapsed ? item : undefined} onClick={() => navigate(item)}>
                <Icon size={17} strokeWidth={1.8} /><span>{item === "DET practice" ? "DET practice" : item}</span>
                {item === "DET practice" && !collapsed && <span className="nav-badge">14d</span>}
              </button>;
            })}
          </div>)}
        </nav>
        <div className="sidebar-bottom">
          <div className="streak-card"><div className="streak-flame"><Flame size={16} fill="currentColor" /></div>{!collapsed && <div><strong>{data.profile.streak} day streak</strong><span>You’re building a habit</span></div>}<div className="streak-spark">✳</div></div>
          <button className="nav-item settings-item" onClick={() => { setProfileForm({ proficiency: data.profile.proficiency, target_score: data.profile.target_score, exam_date: /^\d{4}-\d{2}-\d{2}$/.test(data.profile.exam_date) ? data.profile.exam_date : profileForm.exam_date }); setSettingsOpen(true); }}><Settings2 size={17} /><span>Settings</span></button>
          <button className="user-row" onClick={() => setProfileOpen(!profileOpen)}><span className="avatar user-avatar">K</span>{!collapsed && <><span className="user-name">Kazim Haidari<small>Personal plan</small></span><MoreHorizontal size={17} /></>}</button>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumbs"><span>Studio</span><ChevronRight size={14} /><strong>{active}</strong></div>
          <div className="topbar-actions"><div className="api-indicator"><i className={apiReady ? "online-dot" : "offline-dot"} />{apiReady ? "Synced" : "Local preview"}</div><button className="icon-btn theme-toggle" aria-label="Toggle dark mode" onClick={() => setDark(!dark)}><Moon size={16} /></button><button className="help-button" onClick={() => navigate("Tutor")}><CircleHelp size={15} /> Help</button><div className="top-avatar">K</div></div>
        </header>
        {apiError && <div className="offline-banner"><span><i className="offline-dot" /> {apiError}</span><button onClick={() => { setApiError(""); setToast("Restart the backend and refresh this app to sync saved progress."); }}>Dismiss</button></div>}
        <div className="page-scroll"><div className="content-wrap">{active === "Overview" ? <Overview data={data} progressPercent={progressPercent} remaining={remaining} onNavigate={navigate} /> :
          active === "Writing" ? <WritingPage text={writing} setText={setWriting} feedback={feedback} loading={loading} onAssess={assessWriting} /> :
          active === "Speaking" ? <SpeakingPage recording={recording} feedback={speechFeedback} onToggle={recording ? stopRecording : toggleRecording} timer={timer} onClearFeedback={() => setSpeechFeedback(null)} pronunciationServiceConfigured={pronunciationServiceConfigured} /> :
          active === "Reading" || active === "Listening" || active === "DET practice" ? <PracticePage skill={active} activity={currentActivity} index={activityIndex} count={activities.length} choice={choice} setChoice={setChoice} result={activityResult} loading={loading} timer={timer} onAnswer={answerActivity} onNext={() => { setActivityIndex((i) => Math.min(i + 1, activities.length)); setChoice(""); setActivityResult(null); }} /> :
          active === "Study plan" ? <PlanPage days={plan} profile={data.profile} onNavigate={navigate} /> :
          active === "Progress" ? <ProgressPage data={data} onNavigate={navigate} /> :
          active === "Question library" ? <QuestionLibraryPage items={questionItems} filter={questionFilter} setFilter={setQuestionFilter} onLoad={loadQuestions} loading={loading} /> :
          active === "Mock tests" ? <MockTestsPage /> :
          active === "Diagnostic" ? <DiagnosticPage /> :
          active === "Mistake notebook" ? <MistakeNotebookPage /> :
          active === "Revision" ? <RevisionPage /> :
          active === "Reviewer" ? <ReviewerPage /> :
          <TutorPage chat={chat} message={message} setMessage={setMessage} onSend={sendMessage} loading={tutorLoading} configured={tutorConfigured} />}</div></div>
      </main>
      {toast && <div className="toast"><span>{toast}</span><button aria-label="Dismiss" onClick={() => setToast("")}><X size={15} /></button></div>}
      {settingsOpen && <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setSettingsOpen(false); }}><form className="settings-modal panel" onSubmit={(event) => { event.preventDefault(); void saveProfile(); }}><div className="modal-heading"><div><span className="section-eyebrow">YOUR LEARNING PROFILE</span><h2>Make this plan yours.</h2></div><button type="button" className="icon-btn" aria-label="Close settings" onClick={() => setSettingsOpen(false)}><X size={17} /></button></div><label>Self-reported proficiency<select value={profileForm.proficiency} onChange={(event) => setProfileForm({ ...profileForm, proficiency: event.target.value })}><option>Upper B2–C1</option><option>B2</option><option>C1</option><option>C2</option></select><small>This is your preference, not an assessed level.</small></label><label>DET target score<input type="number" min="10" max="160" value={profileForm.target_score} onChange={(event) => setProfileForm({ ...profileForm, target_score: event.target.valueAsNumber })} /></label><label>Target exam date<input type="date" value={profileForm.exam_date} onChange={(event) => setProfileForm({ ...profileForm, exam_date: event.target.value })} /></label><div className="privacy-actions"><div><strong>Delete practice data</strong><small>Removes submissions, answers, recordings, mock sessions, and tutor history. Profile and question bank are preserved.</small></div><button type="button" className="soft-btn" onClick={() => void deletePracticeData()}>Delete data</button></div><div className="modal-actions"><button type="button" className="soft-btn" onClick={() => setSettingsOpen(false)}>Cancel</button><button type="submit" className="primary-btn" disabled={profileSaving || !Number.isFinite(profileForm.target_score) || !profileForm.exam_date}>{profileSaving ? <span className="spinner" /> : <Check size={14} />}{profileSaving ? " Saving…" : " Save profile"}</button></div></form></div>}
    </div>
  );
}

async function responseError(response: Response, message: string): Promise<Error> {
  try {
    const body = await response.json() as { detail?: unknown };
    if (typeof body.detail === "string") return new Error(body.detail);
  } catch {
    return new Error(`${message} (${response.status})`);
  }
  return new Error(`${message} (${response.status})`);
}

async function audioBlobToWav(blob: Blob): Promise<Blob> {
  const context = new AudioContext();
  try {
    const source = await context.decodeAudioData(await blob.arrayBuffer());
    const sourceChannels = Array.from({ length: source.numberOfChannels }, (_, index) => source.getChannelData(index));
    const sourceRate = source.sampleRate;
    const targetRate = 16000;
    const targetLength = Math.ceil(source.length * targetRate / sourceRate);
    const mono = new Float32Array(targetLength);
    for (let targetIndex = 0; targetIndex < targetLength; targetIndex += 1) {
      const sourceIndex = targetIndex * sourceRate / targetRate;
      const left = Math.floor(sourceIndex);
      const right = Math.min(left + 1, source.length - 1);
      const fraction = sourceIndex - left;
      for (const channel of sourceChannels) {
        mono[targetIndex] += (channel[left] * (1 - fraction) + channel[right] * fraction) / sourceChannels.length;
      }
    }

    const wav = new ArrayBuffer(44 + mono.length * 2);
    const view = new DataView(wav);
    const write = (offset: number, value: string) => {
      for (let index = 0; index < value.length; index += 1) view.setUint8(offset + index, value.charCodeAt(index));
    };
    write(0, "RIFF");
    view.setUint32(4, wav.byteLength - 8, true);
    write(8, "WAVE");
    write(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, targetRate, true);
    view.setUint32(28, targetRate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    write(36, "data");
    view.setUint32(40, mono.length * 2, true);
    for (let index = 0; index < mono.length; index += 1) {
      const sample = Math.max(-1, Math.min(1, mono[index]));
      view.setInt16(44 + index * 2, sample < 0 ? sample * 0x8000 : sample * 0x7fff, true);
    }
    return new Blob([wav], { type: "audio/wav" });
  } finally {
    await context.close();
  }
}

function Overview({ data, progressPercent, remaining, onNavigate }: { data: Dashboard; progressPercent: number; remaining: number | null; onNavigate: (screen: Screen) => void }) {
  const change = data.trend && data.trend.length > 1 ? data.trend[data.trend.length - 1].score - data.trend[0].score : null;
  const dayLabel = new Date().toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric" }).toUpperCase();
  return <>
    <div className="welcome-row"><div><div className="eyebrow"><span className="eyebrow-dot" /> {dayLabel}</div><h1>Your next chapter starts <em>here.</em></h1><p>Focused practice builds skills; it cannot guarantee a test score.</p></div><button className="date-chip"><CalendarDays size={15} /> {Math.max(1, 15 - data.profile.days_remaining)} of 14 days</button></div>
    <div className="hero-card">
      <div className="hero-content"><div className="hero-kicker"><span className="hero-star"><Sparkles size={14} /></span> YOUR DET NORTH STAR</div><h2>{data.profile.target_score}<span>+</span></h2><p>is your target. Let’s build toward it.</p><div className="hero-progress"><div className="progress-meta"><span>{data.estimate.score === null ? "No calibrated DET estimate" : "Unofficial estimate"}</span><strong>{data.estimate.score ?? "—"}<small>{data.estimate.score === null ? " · practice scores do not convert to DET" : ` / ${data.profile.target_score}`}</small></strong></div><div className="progress-track"><div style={{ width: `${progressPercent}%` }} /></div><div className="progress-ends"><span>{data.estimate.score === null ? "Your recorded practice builds skill history, not DET points." : "0"}</span>{data.estimate.score !== null && <><span>{remaining === null ? "" : `${remaining} points to your goal`}</span><span>160</span></>}</div></div><button className="hero-cta" onClick={() => onNavigate("DET practice")}>Continue your plan <ArrowRight size={15} /></button></div>
      <div className="hero-visual"><div className="hero-orbit orbit-outer" /><div className="hero-orbit orbit-inner" /><div className="hero-core"><div className="hero-core-glow" /><Target size={31} strokeWidth={1.4} /></div><div className="float-note note-top"><span className="note-icon green"><Check size={12} /></span><span>Every skill counts</span></div><div className="float-note note-bottom"><span className="note-icon orange"><Flame size={12} /></span><span>{data.profile.streak}-day streak</span></div><div className="tiny-orbit-dot" /></div>
    </div>
    <div className="section-heading"><div><span className="section-eyebrow">YOUR SNAPSHOT</span><h2>Every skill, moving forward.</h2></div><button className="text-button" onClick={() => onNavigate("Progress")}>Full report <ArrowRight size={14} /></button></div>
    <div className="skill-grid">{data.skills.map((skill) => <SkillCard key={skill.skill} {...skill} onClick={() => onNavigate(skill.skill as Screen)} />)}</div>
    {data.question_bank && <div className="panel bank-summary-strip">
      <div><span className="section-eyebrow">ORIGINAL PRACTICE BANK</span><strong>{data.question_bank.automatically_validated} structurally validated · {data.question_bank.approved} human-approved</strong></div>
      <div><span>Completed</span><strong>{data.question_bank.completed_by_learner}</strong></div>
      <div><span>Recorded accuracy</span><strong>{data.question_bank.accuracy === null ? "—" : `${data.question_bank.accuracy}%`}</strong></div>
      <button className="text-button" onClick={() => onNavigate("Question library")}>Open library <ArrowRight size={14} /></button>
    </div>}
    <div className="dashboard-lower">
      <section className="panel progress-panel"><div className="panel-heading"><div><span className="section-eyebrow">THE BIG PICTURE</span><h3>Your practice, in perspective.</h3></div><span className="period-select">Recorded sessions</span></div><div className="chart-caption">{change === null ? <><strong>Let’s get started</strong><span>Complete a task to build your history</span></> : <><strong>{change >= 0 ? "+" : ""}{change} practice points</strong><span>across {data.trend?.length} practice days</span>{change > 0 && <span className="chart-trend"><ArrowUpRight size={14} /> Improvement</span>}</>}</div><div className="chart-area">{data.trend && data.trend.length > 1 ? <ResponsiveContainer width="100%" height="100%"><AreaChart data={data.trend} margin={{ top: 8, right: 3, bottom: 0, left: -20 }}><defs><linearGradient id="scoreGlow" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#638f84" stopOpacity={0.19} /><stop offset="100%" stopColor="#638f84" stopOpacity={0.01} /></linearGradient></defs><CartesianGrid vertical={false} stroke="var(--line)" strokeDasharray="3 5" /><XAxis dataKey="day" axisLine={false} tickLine={false} tick={{ fill: "var(--muted)", fontSize: 10, fontFamily: "DM Sans" }} dy={8} /><YAxis domain={[0, 100]} axisLine={false} tickLine={false} tick={{ fill: "var(--muted)", fontSize: 10, fontFamily: "DM Sans" }} /><Tooltip contentStyle={{ background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 10, fontSize: 12, color: "var(--ink)" }} /><Area type="monotone" dataKey="score" stroke="#628c80" strokeWidth={2.4} fill="url(#scoreGlow)" activeDot={{ r: 4, fill: "#628c80", stroke: "var(--surface)", strokeWidth: 2 }} /></AreaChart></ResponsiveContainer> : <div className="chart-empty">Your recorded practice scores will appear here.</div>}</div><div className="chart-footnote"><span><i className="legend-dot" />Practice rubric scores</span><span>{data.trend_label ?? "Unofficial practice feedback"}</span></div></section>
      <section className="panel focus-panel"><div className="panel-heading"><div><span className="section-eyebrow">THE NEXT RIGHT THING</span><h3>A few things to focus on.</h3></div><button className="more-btn"><MoreHorizontal size={17} /></button></div><div className="focus-list">{data.priorities.slice(0, 3).map((item, index) => <button className="focus-item" key={item.skill} onClick={() => onNavigate(item.skill as Screen)}><span className={`focus-number n-${index + 1}`}>0{index + 1}</span><span className="focus-copy"><strong>{item.skill}</strong><small>{item.reason}</small></span><span className={`impact-badge impact-${index}`}>{item.impact}</span><ChevronRight size={15} /></button>)}</div><button className="focus-cta" onClick={() => onNavigate("Study plan")}>See today’s study plan <ArrowRight size={14} /></button></section>
    </div>
    <div className="section-heading recent-heading"><div><span className="section-eyebrow">A MOMENT AGO</span><h2>Little wins add up.</h2></div><button className="text-button" onClick={() => onNavigate("Progress")}>See all <ArrowRight size={14} /></button></div>
    <div className="recent-list">{data.recent.slice(0, 3).map((item) => <button className="recent-row" key={`${item.skill}-${item.title}`} onClick={() => onNavigate(item.skill as Screen)}><span className={`recent-icon recent-${item.skill.toLowerCase()}`}>{item.skill === "Reading" ? <BookOpen size={16} /> : item.skill === "Writing" ? <PenLine size={16} /> : item.skill === "Speaking" ? <Mic size={16} /> : <Headphones size={16} />}</span><span className="recent-main"><strong>{item.title}</strong><small>{item.skill} · {item.date}</small></span><span className="recent-detail">{item.detail}</span><span className="recent-score">{item.score}<small>/ 100</small></span><ChevronRight size={15} /></button>)}</div>
    <div className="disclaimer"><LockKeyhole size={13} /><span>Practice estimates are unofficial and do not guarantee an examination score.</span><button><CircleHelp size={13} /></button></div>
  </>;
}

function SkillCard({ skill, score, change, onClick }: { skill: string; score: number | null; change: number | null; onClick: () => void }) {
  const Icon = iconMap[skill as keyof typeof iconMap] ?? Brain;
  const barColor = skill === "Speaking" ? "bar-amber" : skill === "Writing" ? "bar-lilac" : skill === "Listening" ? "bar-blue" : "bar-green";
  return <button className="skill-card" onClick={onClick}><div className="skill-top"><span className={`skill-icon skill-${skill.toLowerCase()}`}><Icon size={17} /></span>{score === null || change === null ? <span className="skill-no-score">{score === null ? "Not assessed" : "New activity"}</span> : <span className="skill-change"><ArrowUpRight size={12} /> {change > 0 ? "+" : ""}{change}</span>}</div><div className="skill-name">{skill}</div><div className="skill-score"><strong>{score ?? "—"}</strong><span>{score === null ? "practice score" : "/ 100 · practice"}</span></div><div className="skill-bar"><span className={barColor} style={{ width: `${score === null ? 0 : Math.min(100, score)}%` }} /></div><div className="skill-footer"><span>{score === null ? "Start a practice task" : "Recorded practice"}</span><ArrowRight size={14} /></div></button>;
}

function PageHeader({ label, title, description, action }: { label: string; title: string; description: string; action?: React.ReactNode }) {
  return <div className="page-heading"><div><div className="eyebrow"><span className="eyebrow-dot" /> {label}</div><h1>{title}</h1><p>{description}</p></div>{action}</div>;
}

function WritingPage({ text, setText, feedback, loading, onAssess }: { text: string; setText: (text: string) => void; feedback: Feedback | null; loading: boolean; onAssess: () => void }) {
  const prompts = ["Some people believe that technology has made our lives more complicated. Do you agree?", "Describe a place where you feel most productive. What makes it effective?", "Should universities prioritize practical skills over theoretical knowledge?"];
  const [promptIndex, setPromptIndex] = useState(0);
  const [seconds, setSeconds] = useState(300);
  useEffect(() => {
    setSeconds(300);
    const interval = window.setInterval(() => setSeconds((value) => Math.max(0, value - 1)), 1000);
    return () => window.clearInterval(interval);
  }, [promptIndex]);
  const prompt = prompts[promptIndex];
  return <><PageHeader label="THE WRITING ROOM" title="Find the words that mean more." description="Practice DET-style writing. Get thoughtful feedback on grammar, vocabulary, structure, and clarity." action={<div className="writing-accuracy"><Sparkles size={14} /> Feedback is not an official score</div>} />
    <div className="writing-layout"><section className="writing-workspace panel"><div className="prompt-top"><div><span className="section-eyebrow">TODAY’S PROMPT</span><div className="prompt-tag"><Clock3 size={12} /> {formatTime(seconds)} <span>·</span> DET-INSPIRED</div></div><button className="prompt-change" onClick={() => { setPromptIndex((index) => (index + 1) % prompts.length); }}>New prompt <ArrowRight size={13} /></button></div><p className="writing-prompt">{prompt}</p><textarea value={text} onChange={(event) => setText(event.target.value)} placeholder="Take a breath, gather your thoughts, and start writing…" /><div className="editor-footer"><span>{text.trim() ? text.trim().split(/\s+/).length : 0} words <span>·</span> Aim for 50+</span><span><Keyboard size={13} /> American English</span></div><div className="writing-submit"><div><LockKeyhole size={12} /> Submitting saves your draft locally. A configured AI provider receives the text for feedback.</div><button className="primary-btn" disabled={loading} onClick={onAssess}>{loading ? <span className="spinner" /> : <Sparkles size={14} />}{loading ? " Reviewing…" : " Review my writing"} <ArrowRight size={14} /></button></div></section>
      <aside className="writing-aside"><div className="panel writing-tip"><span className="tip-icon"><Lightbulb size={17} /></span><span className="section-eyebrow">A SMALL REMINDER</span><h3>Clarity comes first.</h3><p>Strong responses develop one clear idea with specific details before reaching for more complex vocabulary.</p><div className="tip-rule" /><span className="tip-tag"><BookOpen size={12} /> Try: a reason, an example, a reflection</span></div><div className="panel criteria-panel"><span className="section-eyebrow">WHAT WE LOOK FOR</span>{["Idea development", "Sentence variety", "Grammar & accuracy", "Word choice"].map((item, index) => <div className="criteria-row" key={item}><span className={`criteria-dot dot-${index}`} />{item}<span className="criteria-weight">{[30, 25, 25, 20][index]}%</span></div>)}<p>Feedback is an unofficial practice rubric, not a certified DET rating.</p></div></aside></div>
    {feedback && <div className="feedback-panel panel"><div className="panel-heading"><div><span className="section-eyebrow">YOUR PERSONAL REVIEW</span><h3>Let’s look at what you did well — and what to try next.</h3></div><span className="unofficial-pill">{feedback.label ?? "Unofficial practice feedback"}</span></div>{feedback.error && <div className="error-note">{feedback.error}</div>}<div className="feedback-versions"><div><span className="section-eyebrow">CORRECTED VERSION</span><p>{feedback.corrected_version ?? text}</p></div><div><span className="section-eyebrow">{feedback.provider === "configured_language_model" ? "A MORE NATURAL ALTERNATIVE" : "ADVANCED REWRITE"}</span><p>{feedback.provider === "configured_language_model" ? feedback.advanced_version : "A meaning-preserving advanced rewrite requires a configured language model. Rule-based feedback only makes selected corrections and does not provide a proficiency score."}</p></div></div>{feedback.strengths && feedback.strengths.length > 0 && <div className="recommendations"><span className="section-eyebrow">WHAT’S WORKING</span>{feedback.strengths.map((item) => <p key={item}><Check size={13} />{item}</p>)}</div>}<div className="feedback-dimensions">{(feedback.metrics ?? []).map((metric) => <div key={metric.dimension}><span>{metric.dimension}</span><strong>{metric.score === null ? "—" : metric.score}<small>{metric.score === null ? "not scored" : "/100"}</small></strong><p>{metric.note}</p></div>)}</div>{(feedback.issues ?? []).length > 0 && <div className="feedback-issues"><span className="section-eyebrow">PATTERNS TO NOTICE</span>{feedback.issues?.map((issue, index) => <div className="issue-row" key={`${issue.category}-${index}`}><span className="issue-index">0{index + 1}</span><div><strong>{issue.category} · “{issue.excerpt}”</strong><p>{issue.explanation}</p><small>Try: {issue.suggestion}</small></div></div>)}</div>}{feedback.recommendations && <div className="recommendations"><span className="section-eyebrow">YOUR NEXT STEP</span>{feedback.recommendations.map((item) => <p key={item}><ArrowRight size={13} />{item}</p>)}</div>}{feedback.model_answer && <div className="model-answer"><span className="section-eyebrow">MODEL ANSWER EXAMPLE</span><p>{feedback.model_answer}</p></div>}</div>}
  </>;
}

function SpeakingPage({ recording, feedback, onToggle, timer, onClearFeedback, pronunciationServiceConfigured }: { recording: boolean; feedback: SpeechFeedback | null; onToggle: (expectedText: string, useSpeechRecognition: boolean, allowCloudAssessment: boolean) => void; timer: number; onClearFeedback: () => void; pronunciationServiceConfigured: boolean }) {
  const [mode, setMode] = useState<"response" | "read_aloud">("response");
  const [speechConsent, setSpeechConsent] = useState(false);
  const [pronunciationConsent, setPronunciationConsent] = useState(false);
  const responsePrompt = "Describe a challenge you faced and explain what you learned from the experience.";
  const readingPrompt = "Although the proposal appears straightforward, its long-term effects remain uncertain because the evidence comes from only a small group of participants. A careful reader should distinguish a promising result from a conclusive one and consider what further research might reveal.";
  const prompt = mode === "response" ? responsePrompt : readingPrompt;
  const recognitionAvailable = Boolean(window.SpeechRecognition ?? window.webkitSpeechRecognition);
  const speakPrompt = () => {
    if (!("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(prompt);
    utterance.lang = "en-US";
    window.speechSynthesis.speak(utterance);
  };
  return <>
    <PageHeader
      label="THE SPEAKING STUDIO"
      title="Your ideas, out loud."
      description="Get browser transcripts and optional Azure Speech assessment for pronunciation, fluency, and word-level feedback."
      action={<div className="timer-pill"><Clock3 size={14} /> {formatTime(timer)}</div>}
    />
    <div className="speaking-layout">
      <section className="panel speaking-main">
        <div className="answer-options">
          <button className={`answer-option ${mode === "response" ? "selected" : ""}`} onClick={() => { setMode("response"); onClearFeedback(); }}>Spoken response</button>
          <button className={`answer-option ${mode === "read_aloud" ? "selected" : ""}`} onClick={() => { setMode("read_aloud"); onClearFeedback(); }}>Read aloud</button>
        </div>
        <span className="section-eyebrow">{mode === "response" ? "ANSWER THE SPEAKING PROMPT" : "READ THIS PASSAGE ALOUD"}</span>
        <div className="speaking-prompt">{prompt}</div>
        <label className="coach-line">
          <input type="checkbox" checked={speechConsent} onChange={(event) => setSpeechConsent(event.target.checked)} />
          Use browser speech recognition for a transcript. Depending on your browser, its provider may process the audio.
        </label>
        <label className="coach-line">
          <input type="checkbox" checked={pronunciationConsent} disabled={!pronunciationServiceConfigured || recording} onChange={(event) => setPronunciationConsent(event.target.checked)} />
          Send this recording to the configured Azure Speech resource for model-based scoring. Up to 30 seconds; cloud processing may incur charges.
        </label>
        {!pronunciationServiceConfigured && <p className="service-note">Azure Speech is not configured. Add a Speech resource key and region to the app’s backend .env file to enable this option.</p>}
        {pronunciationConsent && mode === "response" && <p className="service-note">For an open response, Azure provides model-based speech signals; phoneme-level feedback requires reading the displayed reference passage.</p>}
        <div className={`record-orb ${recording ? "is-recording" : ""}`}>
          <div className="record-wave wave-one" />
          <div className="record-wave wave-two" />
          <button
            onClick={() => recording
              ? onToggle("", false, false)
              : onToggle(mode === "read_aloud" ? readingPrompt : "", speechConsent, pronunciationConsent && pronunciationServiceConfigured)}
            aria-label={recording ? "Stop recording" : "Start recording"}
          >{recording ? <span className="stop-square" /> : <Mic size={24} />}</button>
        </div>
        <div className="record-label">{recording ? "Listening… tap to finish" : "Take a breath, then begin when you’re ready."}</div>
        <div className="record-actions">
          <button className="soft-btn" onClick={speakPrompt}><Volume2 size={15} /> Hear browser-generated audio</button>
          <span>{pronunciationConsent ? "Up to 30 seconds" : "Up to 90 seconds"} · {recognitionAvailable ? "Speech recognition available" : "Recognition depends on browser support"}</span>
        </div>
        {feedback && <div className="feedback-panel">
          <div className="panel-heading">
            <div><span className="section-eyebrow">YOUR SPEAKING PRACTICE</span><h3>{feedback.pronunciation_score != null ? `Pronunciation ${Math.round(feedback.pronunciation_score)}/100` : "Recording saved"}</h3></div>
            <span className="unofficial-pill">{feedback.label}</span>
          </div>
          {feedback.transcript && <><span className="section-eyebrow">RECOGNIZED TRANSCRIPT</span><p>{feedback.transcript}</p></>}
          {feedback.pronunciation_score != null && <div className="assessment-grid">
            {[
              ["Pronunciation", feedback.pronunciation_score],
              ["Accuracy", feedback.accuracy_score],
              ["Fluency", feedback.fluency_score],
              ["Completeness", feedback.completeness_score],
              ["Prosody", feedback.prosody_score],
            ].filter((item): item is [string, number] => typeof item[1] === "number").map(([label, score]) =>
              <div key={label}><span>{label}</span><strong>{Math.round(score)}<small>/100</small></strong></div>,
            )}
          </div>}
          {feedback.words && feedback.words.length > 0 && <div className="feedback-issues">
            <span className="section-eyebrow">{mode === "read_aloud" ? "WORD & PHONEME DETAILS" : "RECOGNIZED WORD DETAILS"}</span>
            {feedback.words.map((word, index) => <div className="issue-row" key={`${word.word}-${index}`}>
              <span className="issue-index">{word.accuracy_score == null ? "—" : Math.round(word.accuracy_score)}</span>
              <div><strong>{word.word}{word.error_type ? ` · ${word.error_type}` : ""}</strong>
                {word.phonemes.length > 0 && <p>{word.phonemes.map((phoneme) => `${phoneme.phoneme}: ${phoneme.accuracy_score == null ? "—" : Math.round(phoneme.accuracy_score)}`).join(" · ")}</p>}
              </div>
            </div>)}
          </div>}
          {feedback.speech_rate_wpm !== null && <p>Transcript-based rate: {feedback.speech_rate_wpm} words per minute. This timing measure is not a fluency diagnosis.</p>}
          {feedback.notes.map((note) => <p key={note}>{note}</p>)}
        </div>}
      </section>
      <aside className="speaking-aside">
        <div className="panel speaking-coach">
          <span className="section-eyebrow">A GOOD RESPONSE HAS…</span>
          {["A direct answer to the prompt", "One specific, memorable detail", "A natural beginning and ending"].map((line, index) =>
            <div className="coach-line" key={line}><span>{index + 1}</span>{line}</div>,
          )}
          <div className="tip-rule" />
          <p>Automated pronunciation results are model-based practice feedback, not a certified accent or DET score. Review the audio as well as the scores.</p>
        </div>
        <div className="panel mic-check">
          <span className="mic-status"><AudioLines size={17} /></span>
          <div><strong>Microphone access on demand</strong><small>Permission is requested when recording starts</small></div>
        </div>
      </aside>
    </div>
    <div className="speaking-disclaimer"><CircleHelp size={14} /> Recordings are saved locally. If you opt into Azure assessment, audio is transmitted to your configured Azure Speech resource. Browser transcription may use a separate browser service.</div>
  </>;
}

function PracticePage({ skill, activity, index, count, choice, setChoice, result, loading, timer, onAnswer, onNext }: { skill: string; activity?: Activity; index: number; count: number; choice: string; setChoice: (value: string) => void; result: { correct: boolean; explanation: string } | null; loading: boolean; timer: number; onAnswer: () => void; onNext: () => void }) {
  const listening = skill === "Listening";
  const speakActivity = () => {
    if (!activity || !("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(activity.prompt);
    utterance.lang = "en-US";
    window.speechSynthesis.speak(utterance);
  };
  return <><PageHeader label={skill === "DET practice" ? "THE EXAM SIMULATOR" : `${skill.toUpperCase()} PRACTICE`} title={skill === "DET practice" ? "A little closer to test day." : listening ? "Tune in to the details." : "Read for what’s not said."} description={skill === "DET practice" ? "Short, timed practice based on common test task formats. Not an official DET simulation." : listening ? "Practice comprehension with browser-generated speech. Audio quality depends on your installed voice." : "Build inference, contextual vocabulary, and reading speed with advanced exercises."} action={<div className="timer-pill"><Clock3 size={14} /> {formatTime(timer)}</div>} />
    {!activity ? <div className="empty-activity panel"><div className="empty-icon">{count > 0 && index >= count ? <Check size={21} /> : <BookOpen size={21} />}</div><h3>{loading ? "Getting your practice ready…" : count > 0 && index >= count ? "Practice set complete" : "Practice is unavailable"}</h3><p>{count > 0 && index >= count ? "Your answers have been saved to your learning history. Choose another skill or return to the plan." : "Activities load from the local learning backend. Check the backend service and try again."}</p></div> :
      <div className="practice-layout"><section className="panel question-panel"><div className="question-top"><div className="question-count">QUESTION <strong>{index + 1}</strong><span> / {count}</span></div><span className="question-kind">{activity.kind || "Vocabulary in context"}</span><div className="question-progress"><span style={{ width: `${(index + 1) / count * 100}%` }} /></div></div><div className="reading-passage">{listening && <button className="audio-button" disabled={!("speechSynthesis" in window)} onClick={speakActivity}><Volume2 size={16} /> Listen to prompt <Play size={13} /></button>}<p>{activity.prompt}</p></div>{activity.question && <div className="activity-question">{activity.question}</div>}<span className="answer-label">CHOOSE THE BEST ANSWER</span><div className="answer-options">{activity.options.map((option, i) => <button key={option} disabled={Boolean(result)} className={`answer-option ${choice === option ? "selected" : ""} ${result && choice === option ? result.correct ? "correct" : "incorrect" : ""}`} onClick={() => setChoice(option)}><span className="option-letter">{String.fromCharCode(65 + i)}</span>{option}{result && choice === option && (result.correct ? <Check size={16} /> : <X size={16} />)}</button>)}</div>{result && <div className={`answer-explanation ${result.correct ? "explain-correct" : "explain-wrong"}`}><strong>{result.correct ? "Exactly right." : "Not quite — here’s why."}</strong><p>{result.explanation || (result.correct ? "Your answer is correct." : "Review the context and try to identify the best fit.")}</p></div>}<div className="question-footer"><span><Keyboard size={13} /> {activity.kind || "Practice"}</span>{result ? <button className="primary-btn" onClick={onNext}>Next question <ArrowRight size={14} /></button> : <button className="primary-btn" disabled={!choice || loading} onClick={onAnswer}>{loading ? <span className="spinner" /> : <Check size={14} />} Check answer <ArrowRight size={14} /></button>}</div></section><aside className="practice-aside"><div className="panel skill-hint"><span className="hint-icon"><Brain size={16} /></span><span className="section-eyebrow">A USEFUL HABIT</span><h3>Look for meaning first.</h3><p>Before looking at the options, use the surrounding context to predict what kind of word or idea belongs here.</p></div><div className="panel session-stats"><span className="section-eyebrow">YOUR SESSION</span><div><strong>{index}</strong><span>answered</span></div><div><strong>{formatTime(timer)}</strong><span>remaining</span></div></div></aside></div>}
    <div className="disclaimer"><LockKeyhole size={13} />Practice material is unofficial and won’t predict or guarantee a final DET score.</div></>;
}

function PlanPage({ days, profile, onNavigate }: { days: { day: number; focus: string; minutes: number; completed: boolean }[]; profile: Dashboard["profile"]; onNavigate: (screen: Screen) => void }) {
  const firstDay = Math.max(1, 15 - profile.days_remaining);
  return <><PageHeader label="YOUR TWO-WEEK SPRINT" title="Fourteen days. One focused goal." description="An adaptive plan built around your DET target. Recommendations update as you complete practice and reveal new priorities." action={<span className="plan-badge"><Target size={14} /> Target · {profile.target_score}+</span>} /><div className="plan-summary panel"><div><span className="section-eyebrow">YOUR SELF-REPORTED LEVEL</span><strong>{profile.proficiency}</strong><span>Not a formal proficiency assessment</span></div><div><span className="section-eyebrow">YOUR COMMITMENT</span><strong>60–90 min <small>/ day</small></strong><span>Focused practice over cramming</span></div><div><span className="section-eyebrow">DAYS TO EXAM</span><strong>{profile.days_remaining}</strong><span>Plan day {firstDay} of 14</span></div><button className="primary-btn" onClick={() => onNavigate("DET practice")}>Start today’s practice <ArrowRight size={14} /></button></div><div className="plan-list">{(days.length ? days : Array.from({ length: 14 }, (_, i) => ({ day: i + 1, focus: i === 0 ? "Start a reading practice baseline" : i % 4 === 1 ? "Speaking fluency and pacing" : i % 4 === 2 ? "Writing clarity and sentence variety" : i % 4 === 3 ? "Reading inference and vocabulary" : "Listening details and dictation", minutes: 75, completed: false }))).map((day) => <div className={`plan-day ${day.completed ? "day-complete" : ""} ${day.day === firstDay ? "today-day" : ""}`} key={day.day}><div className="plan-day-number">{day.completed ? <Check size={16} /> : String(day.day).padStart(2, "0")}</div><div className="plan-day-copy"><div><span className="section-eyebrow">{day.day === firstDay ? `TODAY · DAY ${day.day}` : `DAY ${String(day.day).padStart(2, "0")}`}</span><h3>{day.focus}</h3></div><span className="duration-chip"><Clock3 size={12} /> {day.minutes} min</span></div><button className="plan-day-go" onClick={() => onNavigate(day.day === firstDay ? "DET practice" : day.focus.toLowerCase().includes("speak") ? "Speaking" : day.focus.toLowerCase().includes("writ") ? "Writing" : day.focus.toLowerCase().includes("listen") ? "Listening" : "Reading")}>{day.completed ? "Review" : day.day === firstDay ? "Start" : "Preview"} <ArrowRight size={14} /></button></div>)}</div><div className="plan-disclaimer"><Lightbulb size={15} /><p>A demanding goal is worth pursuing, but results aren’t guaranteed. Plan completion tracks recorded submissions; schedule targets are guidance, not a prediction of your score.</p></div></>;
}

function ProgressPage({ data, onNavigate }: { data: Dashboard; onNavigate: (screen: Screen) => void }) {
  const estimateText = data.estimate.score === null
    ? "No calibrated DET estimate is available. Your practice history is useful for study planning but cannot be converted to DET points."
    : data.estimate.range
      ? `Unofficial estimated range: ${data.estimate.range[0]}–${data.estimate.range[1]}. Practice results are not an official DET score.`
      : "This practice score is not a DET estimate or official result.";
  return <><PageHeader label="YOUR LEARNING HISTORY" title="Progress that tells a story." description="Your saved practice results, skill-level history, and opportunities to focus next." action={<span className="period-select"><CalendarDays size={14} /> Recorded history</span>} /><div className="progress-hero-grid"><div className="panel progress-score-card"><span className="section-eyebrow">DET SCORE ESTIMATE</span><div><strong>{data.estimate.score ?? "—"}</strong><span> / {data.profile.target_score}</span>{data.estimate.score !== null && <span className="estimate-change">{data.estimate.label}</span>}</div><p>{estimateText}</p><div className="progress-track"><div style={{ width: `${data.estimate.score === null ? 0 : Math.min(100, data.estimate.score / 1.6)}%` }} /></div></div><div className="panel progress-stat"><span className="stat-icon"><Flame size={18} /></span><strong>{data.profile.streak} days</strong><span>Current streak</span></div><div className="panel progress-stat"><span className="stat-icon stat-time"><Clock3 size={18} /></span><strong>—</strong><span>Study minutes not tracked</span></div></div><div className="progress-skills panel"><div className="panel-heading"><div><span className="section-eyebrow">SKILL BY SKILL</span><h3>Practice signals, not a certified rating.</h3></div><span className="unofficial-pill">Practice rubrics · /100</span></div>{data.skills.map((skill) => <button className="progress-skill-row" key={skill.skill} onClick={() => onNavigate(skill.skill as Screen)}><span className={`skill-icon skill-${skill.skill.toLowerCase()}`}>{skill.skill === "Writing" ? <PenLine size={16} /> : skill.skill === "Speaking" ? <Mic size={16} /> : skill.skill === "Reading" ? <BookOpen size={16} /> : <Headphones size={16} />}</span><strong>{skill.skill}</strong><div className="skill-bar"><span style={{ width: `${skill.score === null ? 0 : Math.min(100, skill.score)}%` }} /></div><span className="progress-skill-score">{skill.score ?? "—"}</span><span className="skill-change">{skill.change === null ? "—" : <><ArrowUpRight size={12} />{skill.change > 0 ? "+" : ""}{skill.change}</>}</span><ChevronRight size={15} /></button>)}</div>{data.recent.length > 0 && <><div className="section-heading"><div><span className="section-eyebrow">RECENT SESSIONS</span><h2>Your practice history.</h2></div></div><div className="recent-list">{data.recent.map((item, index) => <button className="recent-row" key={`${item.title}-${item.date}-${index}`} onClick={() => onNavigate(item.skill as Screen)}><span className={`recent-icon recent-${item.skill.toLowerCase()}`}><BookOpen size={16} /></span><span className="recent-main"><strong>{item.title}</strong><small>{item.skill} · {formatDate(item.date)}</small></span><span className="recent-detail">{item.detail}</span><span className="recent-score">{item.score}<small>/ 100</small></span><ChevronRight size={15} /></button>)}</div></>}</>;
}

function QuestionLibraryPage({ items, filter, setFilter, onLoad, loading }: {
  items: QuestionItem[];
  filter: { skill: string; taskType: string; difficulty: string };
  setFilter: (value: { skill: string; taskType: string; difficulty: string }) => void;
  onLoad: (skill?: string, taskType?: string, difficulty?: string) => void;
  loading: boolean;
}) {
  const [selectedId, setSelectedId] = useState("");
  const [choice, setChoice] = useState("");
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const selected = items.find((item) => item.id === selectedId) ?? items[0];

  const evaluate = async () => {
    if (!selected) return;
    setResult(null);
    const answer = selected.task_type === "Read and Select" && choice ? [choice] : choice;
    try {
      const response = await apiFetch(`${API}/api/questions/${selected.id}/evaluate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ answer }),
      });
      if (!response.ok) throw await responseError(response, "Answer could not be evaluated");
      setResult(await response.json());
    } catch (error) {
      setResult({ error: error instanceof Error ? error.message : "Evaluation failed." });
    }
  };

  return <>
    <PageHeader label="ORIGINAL DET-STYLE PRACTICE" title="A 1,000-item library." description="Structurally validated original items are available for practice preview. Independent human review has not verified all content." action={<span className="plan-badge"><BookOpen size={14} /> 1,000 structurally validated</span>} />
    <div className="panel question-library-filters">
      <select value={filter.skill} onChange={(event) => setFilter({ ...filter, skill: event.target.value })}>
        <option value="">All skills</option><option>Reading</option><option>Listening</option><option>Writing</option><option>Speaking</option>
      </select>
      <input value={filter.taskType} onChange={(event) => setFilter({ ...filter, taskType: event.target.value })} placeholder="Task type (optional)" />
      <select value={filter.difficulty} onChange={(event) => setFilter({ ...filter, difficulty: event.target.value })}>
        <option value="">All difficulties</option>{["Beginner", "Lower-intermediate", "Intermediate", "Upper-intermediate", "Advanced"].map((difficulty) => <option key={difficulty}>{difficulty}</option>)}
      </select>
      <button className="primary-btn" disabled={loading} onClick={() => onLoad(filter.skill, filter.taskType, filter.difficulty)}>{loading ? <span className="spinner" /> : "Search"} <ArrowRight size={14} /></button>
    </div>
    {selected ? <div className="question-library-layout">
      <section className="panel question-list">
        {items.map((item) => <button key={item.id} className={selected.id === item.id ? "selected" : ""} onClick={() => { setSelectedId(item.id); setChoice(""); setResult(null); }}>
          <span><strong>{item.task_type}</strong><small>{item.skill} · {item.difficulty}</small></span><ChevronRight size={14} />
        </button>)}
      </section>
      <section className="panel question-detail">
        <span className="section-eyebrow">{selected.skill} · {selected.task_type}</span>
        <h3>{selected.prompt}</h3>
        {selected.media?.type === "browser_tts" && <button className="soft-btn" onClick={() => {
          if (!("speechSynthesis" in window)) return;
          const utterance = new SpeechSynthesisUtterance(selected.media.reference || selected.prompt);
          utterance.lang = "en-US";
          window.speechSynthesis.cancel();
          window.speechSynthesis.speak(utterance);
        }}><Volume2 size={14} /> Hear prompt</button>}
        {selected.answer_options && <div className="answer-options">
          {selected.answer_options.map((option, index) => <button key={option} className={`answer-option ${choice === option ? "selected" : ""}`} onClick={() => setChoice(option)}><span className="option-letter">{String.fromCharCode(65 + index)}</span>{option}</button>)}
        </div>}
        {!selected.answer_options && selected.answer_key !== null && <input className="library-answer" value={choice} onChange={(event) => setChoice(event.target.value)} placeholder="Type your answer" />}
        {selected.answer_key === null && <div className="open-question-note"><Lightbulb size={14} /> This open-response task uses the Writing or Speaking studio for full assessment. Review the structured rubric and model answer in the item metadata.</div>}
        {selected.answer_key !== null && <button className="primary-btn" disabled={!choice} onClick={() => void evaluate()}><Check size={14} /> Check answer</button>}
        {result && <div className="answer-explanation explain-correct">
          {"error" in result ? <p>{String(result.error)}</p> : <>
            <strong>{Boolean(result.correct) ? "Correct." : "Not quite."}</strong>
            <p>{String(result.explanation ?? "")}</p>
            {typeof result.correct_answer !== "undefined" && <p><b>Verified answer:</b> {String(Array.isArray(result.correct_answer) ? result.correct_answer.join(", ") : result.correct_answer)}</p>}
            {typeof result.follow_up !== "undefined" && <p>{String(result.follow_up)}</p>}
          </>}
        </div>}
        {selected.model_answers.length > 0 && <div className="model-answer"><span className="section-eyebrow">MODEL ANSWER EXAMPLE</span><p>{selected.model_answers[0]}</p></div>}
      </section>
    </div> : <div className="empty-activity panel"><h3>{loading ? "Loading the approved bank…" : "No matching questions"}</h3><p>The practice library is loaded from the local SQLite question bank.</p></div>}
  </>;
}

function MockTestsPage() {
  const [mode, setMode] = useState<"practice" | "mock">("practice");
  const [skill, setSkill] = useState("");
  const [itemCount, setItemCount] = useState(10);
  const [session, setSession] = useState<{ id: string; question_ids: string[]; mode: string } | null>(null);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [currentQuestion, setCurrentQuestion] = useState<QuestionItem | null>(null);
  const [answer, setAnswer] = useState("");
  const [feedback, setFeedback] = useState<Record<string, unknown> | null>(null);
  const [result, setResult] = useState<Record<string, unknown> | null>(null);

  const createSession = async () => {
    setSession(null); setResult(null); setFeedback(null); setCurrentQuestion(null); setCurrentIndex(0);
    try {
      const response = await apiFetch(`${API}/api/mock/sessions`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode, skill: skill || null, item_count: itemCount }),
      });
      if (!response.ok) throw await responseError(response, "Could not create mock session");
      setSession(await response.json());
    } catch (error) { setResult({ error: error instanceof Error ? error.message : "Session could not be created." }); }
  };

  useEffect(() => {
    if (!session || currentIndex >= session.question_ids.length) return;
    let cancelled = false;
    apiFetch(`${API}/api/questions/${session.question_ids[currentIndex]}`)
      .then((response) => response.json())
      .then((question) => { if (!cancelled) { setCurrentQuestion(question); setAnswer(""); setFeedback(null); } });
    return () => { cancelled = true; };
  }, [session, currentIndex]);

  const submit = async () => {
    if (!session || !currentQuestion) return;
    try {
      const response = await apiFetch(`${API}/api/mock/sessions/${session.id}/submit`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question_id: currentQuestion.id, answer }),
      });
      if (!response.ok) throw await responseError(response, "Response could not be saved");
      setFeedback(await response.json());
    } catch (error) { setFeedback({ error: error instanceof Error ? error.message : "Submission failed." }); }
  };

  const complete = async () => {
    if (!session) return;
    const response = await apiFetch(`${API}/api/mock/sessions/${session.id}/complete`, { method: "POST" });
    if (response.ok) setResult(await response.json());
  };

  return <>
    <PageHeader label="DET-STYLE MOCK TEST" title="A timed, original practice session." description="Mock sessions hide answers in mock mode and reveal objective results after completion. This is not an official adaptive DET test." />
    {!session ? <div className="mock-setup panel">
      <label>Mode<select value={mode} onChange={(event) => setMode(event.target.value as "practice" | "mock")}><option value="practice">Practice — immediate feedback</option><option value="mock">Mock — reveal answers after completion</option></select></label>
      <label>Skill<select value={skill} onChange={(event) => setSkill(event.target.value)}><option value="">Mixed skills</option><option>Reading</option><option>Listening</option><option>Writing</option><option>Speaking</option></select></label>
      <label>Items<input type="number" min="1" max="100" value={itemCount} onChange={(event) => setItemCount(Number(event.target.value))} /></label>
      <button className="primary-btn" onClick={() => void createSession()}>Create session <ArrowRight size={14} /></button>
      {result && "error" in result && <p className="error-note">{String(result.error)}</p>}
    </div> : result ? <div className="panel mock-results"><span className="section-eyebrow">SESSION COMPLETE</span><h2>{typeof result.objective_average === "number" ? `${result.objective_average}% objective average` : "Open-response items require separate assessment"}</h2><p>{String(result.note)}</p><button className="primary-btn" onClick={() => { setSession(null); setResult(null); }}>Start another session</button></div> : currentQuestion ? <div className="practice-layout">
      <section className="panel question-panel">
        <span className="section-eyebrow">{currentQuestion.skill} · {currentQuestion.task_type} · {currentQuestion.difficulty}</span>
        <h3>{currentQuestion.prompt}</h3>
        {currentQuestion.answer_options ? <div className="answer-options">{currentQuestion.answer_options.map((option, index) => <button key={option} className={`answer-option ${answer === option ? "selected" : ""}`} onClick={() => setAnswer(option)}><span className="option-letter">{String.fromCharCode(65 + index)}</span>{option}</button>)}</div> : <textarea className="mock-answer" value={answer} onChange={(event) => setAnswer(event.target.value)} placeholder="Type or draft your response" />}
        {feedback && <div className="answer-explanation explain-correct">{("feedback" in feedback) ? <pre>{JSON.stringify(feedback.feedback, null, 2)}</pre> : <p>{String(feedback.error ?? "")}</p>}</div>}
        <div className="question-footer"><span>Question {currentIndex + 1} of {session.question_ids.length}</span>{feedback ? currentIndex + 1 >= session.question_ids.length ? <button className="primary-btn" onClick={() => void complete()}>View results <ArrowRight size={14} /></button> : <button className="primary-btn" onClick={() => setCurrentIndex((index) => index + 1)}>Next <ArrowRight size={14} /></button> : <button className="primary-btn" disabled={!answer} onClick={() => void submit()}>Submit <Check size={14} /></button>}</div>
      </section>
      <aside className="practice-aside"><div className="panel session-stats"><span className="section-eyebrow">SESSION MODE</span><strong>{session.mode === "mock" ? "Mock — answers hidden" : "Practice — immediate"}</strong><button className="text-button" onClick={() => void complete()}>End & see results</button></div></aside>
    </div> : <div className="empty-activity panel"><h3>Preparing session…</h3></div>}
  </>;
}

function DiagnosticPage() {
  const [items, setItems] = useState<Array<{ id: string; skill: string; task_type: string; difficulty: string; prompt: string; answer_options: string[] | null }>>([]);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  useEffect(() => {
    apiFetch(`${API}/api/diagnostic/questions`).then((response) => response.json()).then((body) => setItems(body.items || [])).catch(() => setItems([]));
  }, []);
  const complete = async () => {
    const response = await apiFetch(`${API}/api/diagnostic/complete`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ answers }),
    });
    if (response.ok) setResult(await response.json());
  };
  return <>
    <PageHeader label="INDICATIVE DIAGNOSTIC" title="Find your current practice priorities." description="This short reading/listening check does not estimate CEFR or DET proficiency." />
    {result ? <div className="panel mock-results"><span className="section-eyebrow">DIAGNOSTIC COMPLETE</span><h2>Baseline recorded</h2><pre>{JSON.stringify(result.baseline, null, 2)}</pre><p>{String(result.limitations)}</p></div> : <div className="question-library-layout">
      <section className="panel question-list">{items.map((item) => <div className="diagnostic-row" key={item.id}><strong>{item.skill} · {item.task_type}</strong><p>{item.prompt}</p>{item.answer_options?.map((option) => <button key={option} className={`answer-option ${answers[item.id] === option ? "selected" : ""}`} onClick={() => setAnswers((current) => ({ ...current, [item.id]: option }))}>{option}</button>)}</div>)}</section>
      <aside className="panel session-stats"><span className="section-eyebrow">CONFIDENCE</span><p>Indicative only. Complete more tasks before interpreting a pattern.</p><button className="primary-btn" disabled={Object.keys(answers).length === 0} onClick={() => void complete()}>Complete diagnostic <Check size={14} /></button></aside>
    </div>}
  </>;
}

function MistakeNotebookPage() {
  const [mistakes, setMistakes] = useState<Array<{ id: string; skill: string; task_type: string; learner_answer: string; correct_answer: string; explanation: string; next_review_at: string; resolved: number }>>([]);
  const load = () => apiFetch(`${API}/api/mistakes`).then((response) => response.json()).then((body) => setMistakes(body.mistakes || [])).catch(() => setMistakes([]));
  useEffect(() => { void load(); }, []);
  return <>
    <PageHeader label="MISTAKE NOTEBOOK" title="Review patterns, not isolated failures." description="Saved mistakes become transparent spaced-repetition revision items." />
    <div className="panel mistake-list">
      {mistakes.length === 0 ? <div className="empty-activity"><h3>No saved mistakes yet</h3><p>Submit a practice answer or save a writing/speaking pattern to begin.</p></div> : mistakes.map((mistake) => <div className="mistake-row" key={mistake.id}>
        <span className="section-eyebrow">{mistake.skill} · {mistake.task_type}</span>
        <p><b>Your answer:</b> {mistake.learner_answer || "Not recorded"} <span>→</span> <b>Target:</b> {mistake.correct_answer || "Review in context"}</p>
        <small>{mistake.explanation || "Saved for targeted review."}</small>
        <div className="mistake-actions"><span>Next review: {new Date(mistake.next_review_at).toLocaleDateString()}</span><button className="soft-btn" onClick={async () => {
          await apiFetch(`${API}/api/mistakes/${mistake.id}/review`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ corrected: true, personal_note: "Reviewed in the mistake notebook." }) });
          await load();
        }}>Mark reviewed</button></div>
      </div>)}
    </div>
  </>;
}

function RevisionPage() {
  const [items, setItems] = useState<Array<{ id: string; skill: string; task_type: string; learner_answer: string; correct_answer: string }>>([]);
  useEffect(() => { apiFetch(`${API}/api/revisions/due`).then((response) => response.json()).then((body) => setItems(body.revisions || [])).catch(() => setItems([])); }, []);
  return <>
    <PageHeader label="SPACED REVISION" title="Review at the right interval." description="Revision intervals adjust after successful and unsuccessful reviews." />
    <div className="panel revision-list">{items.length ? items.map((item) => <div className="mistake-row" key={item.id}><span className="section-eyebrow">{item.skill} · {item.task_type}</span><p>{item.learner_answer} → {item.correct_answer}</p></div>) : <div className="empty-activity"><h3>No revisions are currently due</h3><p>Your mistake notebook will schedule items here.</p></div>}</div>
  </>;
}

function ReviewerPage() {
  const [report, setReport] = useState<Record<string, unknown> | null>(null);
  const [questions, setQuestions] = useState<QuestionItem[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [selectedQuestion, setSelectedQuestion] = useState<QuestionItem | null>(null);
  const [reviewerToken, setReviewerToken] = useState("");
  const [decision, setDecision] = useState("awaiting_human_review");
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const load = async () => {
    const [qualityResponse, questionsResponse] = await Promise.all([
      apiFetch(`${API}/api/questions/quality/report`),
      apiFetch(`${API}/api/questions?limit=30&include_unreviewed=true`),
    ]);
    if (!qualityResponse.ok || !questionsResponse.ok) throw new Error("The reviewer queue could not be loaded.");
    setReport(await qualityResponse.json());
    const body = await questionsResponse.json();
    setQuestions(body.items || []);
  };
  useEffect(() => {
    void load().catch((loadError: unknown) => setError(loadError instanceof Error ? loadError.message : "The reviewer queue could not be loaded."));
  }, []);
  const loadSelectedQuestion = async () => {
    if (!selectedId || !reviewerToken.trim()) return;
    setError("");
    setSelectedQuestion(null);
    try {
      const response = await apiFetch(`${API}/api/questions/${selectedId}/review`, {
        headers: { "X-Reviewer-Token": reviewerToken },
      });
      if (!response.ok) throw await responseError(response, "Reviewer credential was rejected");
      setSelectedQuestion(await response.json());
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "Question content could not be loaded.");
    }
  };
  const review = async () => {
    if (!selectedId || !selectedQuestion || !reviewerToken.trim()) return;
    setSaving(true);
    setError("");
    try {
      const response = await apiFetch(`${API}/api/questions/${selectedId}/review`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Reviewer-Token": reviewerToken },
        body: JSON.stringify({ lifecycle_status: decision, reviewer_note: reason }),
      });
      if (!response.ok) throw await responseError(response, "Review decision could not be saved");
      setSelectedQuestion(null);
      setReason("");
      await load();
    } catch (reviewError) {
      setError(reviewError instanceof Error ? reviewError.message : "Review decision could not be saved.");
    } finally {
      setSaving(false);
    }
  };
  return <>
    <PageHeader label="CONTENT REVIEW" title="Human review workspace." description="Automated validation is advisory. Approval and rejection decisions remain explicit and auditable." />
    <div className="panel reviewer-access">
      <label>Reviewer credential<input type="password" autoComplete="off" value={reviewerToken} onChange={(event) => { setReviewerToken(event.target.value); setSelectedQuestion(null); }} placeholder="Configure CLEARPATH_REVIEWER_TOKEN on the API" /></label>
      <p>The credential is held in memory for this view only. The API records the reviewer name configured on the server.</p>
    </div>
    {error && <div className="offline-banner" role="alert">{error}</div>}
    {report && <div className="panel quality-summary"><div><span>Total</span><strong>{String(report.total)}</strong></div><div><span>Passing</span><strong>{String(report.passing)}</strong></div><div><span>Require review</span><strong>{String(report.requiring_review)}</strong></div><div><span>Failing</span><strong>{String(report.failing)}</strong></div></div>}
    <div className="question-library-layout">
      <section className="panel question-list">{questions.map((question) => <button key={question.id} className={selectedId === question.id ? "selected" : ""} onClick={() => { setSelectedId(question.id); setSelectedQuestion(null); }}><span><strong>{question.task_type}</strong><small>{question.id} · {question.lifecycle_status}</small></span><ChevronRight size={14} /></button>)}</section>
      <section className="panel question-detail">
        <span className="section-eyebrow">REVIEW DECISION</span>
        {selectedId && !selectedQuestion && <button className="soft-btn" disabled={!reviewerToken.trim()} onClick={() => void loadSelectedQuestion()}>Load protected review content</button>}
        {selectedQuestion && <div className="review-content">
          <strong>{selectedQuestion.skill} · {selectedQuestion.task_type} · {selectedQuestion.difficulty}</strong>
          <p>{selectedQuestion.prompt}</p>
          <pre>{JSON.stringify(selectedQuestion.content, null, 2)}</pre>
          {selectedQuestion.answer_options && <p><b>Options:</b> {selectedQuestion.answer_options.join(" · ")}</p>}
          <p><b>Private answer key:</b> {JSON.stringify(selectedQuestion.answer_key ?? selectedQuestion.model_answers)}</p>
          <p><b>Explanation:</b> {selectedQuestion.explanation}</p>
          <label>Decision<select className="library-answer" value={decision} onChange={(event) => setDecision(event.target.value)}><option value="awaiting_human_review">Awaiting human review</option><option value="revision_required">Revision required</option><option value="pilot_testing">Pilot testing</option><option value="approved">Approved</option><option value="rejected">Rejected</option><option value="retired">Retired</option></select></label>
          <textarea className="mock-answer" value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Reviewer note or reason" />
          <button className="primary-btn" disabled={!selectedId || saving} onClick={() => void review()}>{saving ? <span className="spinner" /> : <Check size={14} />} Save review</button>
        </div>}
      </section>
    </div>
  </>;
}

function TutorPage({ chat, message, setMessage, onSend, loading, configured }: { chat: { role: string; text: string }[]; message: string; setMessage: (text: string) => void; onSend: () => void; loading: boolean; configured: boolean }) {
  return <><PageHeader label="YOUR PERSONAL ENGLISH TUTOR" title="Let’s think it through together." description="Ask about grammar, share a sentence for review, or plan your next practice session." /><div className="tutor-layout panel"><div className="tutor-top"><div className="tutor-avatar"><Sparkles size={17} /></div><div><strong>Your tutor</strong><span>Professional · patient · American English</span></div><span className="tutor-status"><i className={configured ? "online-dot" : ""} /> {configured ? "Generative model configured" : "Offline tutor · local guidance"}</span></div><div className="chat-log">{chat.map((item, i) => <div className={`chat-message ${item.role === "user" ? "user-message" : ""}`} key={i}><div className="chat-avatar">{item.role === "user" ? "K" : <Sparkles size={13} />}</div><div className="chat-bubble"><span className="chat-name">{item.role === "user" ? "You" : "Your tutor"}</span><p>{item.text}</p></div></div>)}  {loading && <div className="chat-message"><div className="chat-avatar"><Sparkles size={13} /></div><div className="chat-bubble"><span className="chat-name">Your tutor</span><p>Preparing a personalized response…</p></div></div>}</div><div className="chat-suggestions">{["Can you explain inversion?", "Help me vary sentence structure", "Give me a speaking prompt"].map((item) => <button onClick={() => setMessage(item)} key={item}>{item}<ArrowUpRight size={12} /></button>)}</div><div className="chat-input-wrap"><textarea value={message} onChange={(event) => setMessage(event.target.value)} placeholder="Ask your tutor a question…" onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); onSend(); } }} /><button aria-label="Send message" disabled={loading || !message.trim()} onClick={onSend}>{loading ? <span className="spinner" /> : <Send size={16} />}</button></div><div className="tutor-note"><LockKeyhole size={12} /> Offline guidance and your practice history stay on this computer. When configured, a language-model provider also receives your message and recent learning context.</div></div></>;
}

function formatTime(seconds: number) {
  const minutes = Math.floor(seconds / 60);
  return `${String(minutes).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
}

function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

export default App;
