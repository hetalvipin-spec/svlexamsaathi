(() => {
  const { ApiClient, I18N, ExamComponents } = window;
  const {
    COMPETITIVE_EXAMS,
    COMPETITIVE_STATES,
    SCHOOL_BOARDS,
    SCHOOL_CLASSES,
    SCHOOL_STREAMS,
    SUBJECT_LIST,
    MAX_CLASSES_PER_QUESTION,
    parseGrades,
    formatGrades,
    gradeMatches,
    isSeniorClass,
    getSubjectsForCriteria,
    formatSubjectLabel,
    escapeHtml,
    pickQuestionContent,
    renderPracticeCard,
    evaluateAnswer,
    isQuestionAnswered,
    toServerAnswerPayload,
    defaultDraft,
    renderQuestionForm,
    buildPayloadFromDraft,
    compressImageFile
  } = ExamComponents;

  const rawSavedMedium = localStorage.getItem("svlexamsaathi_medium") || localStorage.getItem("examsetu_medium") || "en";
  const initialMedium = rawSavedMedium === "hi" ? "hi" : "en";
  if (rawSavedMedium === "gu") localStorage.setItem("svlexamsaathi_medium", "en");

  const state = {
    medium: initialMedium,
    authTab: "login", // 'login' | 'register' | 'reset'
    regCategory: "student", // 'student' | 'teacher'
    regClass: "",
    otpChannel: "email", // 'email' | 'mobile'
    otpHint: null,    // { target, channel, purpose, demoOtp, sentVia }
    serverInfo: null, // /api/health metadata
    tab: "mock",      // Second screen right after login = Mock Test
    user: null,
    stats: null,
    catalog: [],
    verifiedQuestions: [],
    myQuestions: [],
    adminQueue: [],
    adminUsers: [],
    adminUserSearch: "",
    adminUserFilter: "all", // 'all' | 'active' | 'blocked' | 'student' | 'admin'
    adminSection: "questions", // 'questions' | 'users' | 'history'
    adminSubTab: "all",
    adminHistory: [],
    adminHistorySummary: null,
    adminHistoryFilters: {
      user_id: "all",
      exam_category: "all",
      search: ""
    },
    historyFilter: {
      exam_category: "all",
      search: ""
    },
    adminFilters: {
      exam_category: "all",
      exam_name: "all",
      state_name: "all",
      grade: "all",
      stream: "all",
      subject: "all",
      topic: "all",
      qtype: "all",
      difficulty: "all",
      medium: "all",
      search: ""
    },
    adminExcelBanner: null,
    adminExcelDefaultStatus: "verified",
    adminExcelUploading: false,
    userExcelBanner: null,
    userExcelUploading: false,
    submitBanner: null,
    mockHistory: [],
    mockSummary: null,
    connError: null,
    filters: {
      examName: "all",
      qtype: "all",
      subject: "all",
      mediumFilter: "all",
      difficulty: "all"
    },
    practiceIdx: 0,
    practiceState: {},
    mockConfig: {
      exam_category: "competitive",
      exam_name: "all",
      state_name: "all",
      grade: "all",
      stream: "all",
      medium: "all",
      subject: "all",
      topic: "all",
      difficulty: "all",
      num_questions: 10
    },
    mockSession: null,
    submitDraft: defaultDraft()
  };

  const els = {
    main: document.getElementById("app-main"),
    footer: document.getElementById("app-footer"),
    nav: document.getElementById("bottom-nav"),
    desktopNav: document.getElementById("desktop-nav"),
    appTitle: document.getElementById("app-title"),
    appSubtitle: document.getElementById("app-subtitle"),
    btnMedEn: document.getElementById("btn-med-en"),
    btnMedHi: document.getElementById("btn-med-hi"),
    btnAccount: document.getElementById("btn-account"),
    userAvatar: document.getElementById("user-avatar"),
    userChipLabel: document.getElementById("user-chip-label"),
    connBanner: document.getElementById("conn-banner"),
    modalBackdrop: document.getElementById("modal-backdrop"),
    modalSheet: document.getElementById("modal-sheet"),
    toast: document.getElementById("toast")
  };

  let toastTimer = null;
  let mockTimerHandle = null;

  function showToast(msg) {
    els.toast.textContent = msg;
    els.toast.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => els.toast.classList.add("hidden"), 3400);
  }

  function t() {
    return I18N[state.medium] || I18N.en;
  }

  function getStudentClassLock(user = state.user) {
    if (!user) return "";
    if (user.role === "admin") return "";
    if ((user.user_category || "student").toLowerCase() === "teacher") return "";
    const cls = String(user.student_class || "").trim();
    return cls && cls.toLowerCase() !== "all" ? cls : "";
  }

  function formatUserCategoryBadge(user) {
    if (!user) return "";
    if (user.role === "admin") return "🛡️ ADMIN";
    if ((user.user_category || "student").toLowerCase() === "teacher") return "👨‍🏫 TEACHER • All Classes";
    const cls = getStudentClassLock(user);
    return cls ? `🎓 STUDENT • ${cls}` : "🎓 STUDENT";
  }

  function blankInteractionState() {
    return {
      selectedOption: null,
      selectedBool: null,
      oneWordText: "",
      showHint: false,
      activeLeft: null,
      matchPairs: {},
      checked: false,
      isCorrect: false
    };
  }

  function resetPracticeInteraction() {
    state.practiceState = blankInteractionState();
  }

  function stopMockTimer() {
    if (mockTimerHandle) {
      clearInterval(mockTimerHandle);
      mockTimerHandle = null;
    }
  }

  function formatSeconds(sec) {
    const safe = Math.max(0, Number(sec) || 0);
    const m = Math.floor(safe / 60);
    const s = safe % 60;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  function startMockTimer() {
    stopMockTimer();
    mockTimerHandle = setInterval(() => {
      const ms = state.mockSession;
      if (!ms || ms.result) {
        stopMockTimer();
        return;
      }
      ms.elapsedSec += 1;
      const curQ = ms.questions[ms.currentIdx];
      if (curQ && !ms.locked[curQ.id]) {
        ms.questionTimeLeft[curQ.id] = Math.max(0, (ms.questionTimeLeft[curQ.id] ?? 60) - 1);
        const qRem = ms.questionTimeLeft[curQ.id];
        const qPill = document.getElementById("mock-q-timer-pill");
        const qBar = document.getElementById("mock-q-progress");
        const examPill = document.getElementById("mock-exam-timer-pill");
        if (qPill) {
          qPill.textContent = `${formatSeconds(qRem)} / 01:00`;
          qPill.classList.toggle("warn", qRem <= 20 && qRem > 10);
          qPill.classList.toggle("danger", qRem <= 10);
        }
        if (qBar) {
          qBar.style.width = `${Math.round((qRem / 60) * 100)}%`;
          qBar.classList.toggle("warn", qRem <= 20 && qRem > 10);
          qBar.classList.toggle("danger", qRem <= 10);
        }
        if (examPill) {
          const totalLeft = Math.max(0, ms.questions.length * 60 - ms.elapsedSec);
          examPill.textContent = `${formatSeconds(ms.elapsedSec)} (${formatSeconds(totalLeft)})`;
        }

        if (qRem <= 0) {
          ms.locked[curQ.id] = true;
          const nextUnlocked = findNextUnlockedIndex(ms, ms.currentIdx);
          if (nextUnlocked !== -1) {
            ms.currentIdx = nextUnlocked;
            showToast(`Q${ms.questions.indexOf(curQ) + 1} 1-min time up — moved to Q${nextUnlocked + 1}.`);
            renderMock();
          } else {
            showToast("Exam time completed — submitting automatically!");
            finalizeMockSubmission();
          }
        }
      }
    }, 1000);
  }

  function findNextUnlockedIndex(ms, fromIdx) {
    const n = ms.questions.length;
    for (let step = 1; step <= n; step++) {
      const idx = (fromIdx + step) % n;
      const q = ms.questions[idx];
      if (!ms.locked[q.id]) return idx;
    }
    return -1;
  }

  async function refreshSessionAndData() {
    if (ApiClient.getToken()) {
      try {
        const res = await ApiClient.me();
        state.user = res.user;
      } catch (err) {
        if (err.status === 401 || err.status === 403) {
          ApiClient.setToken("");
          state.user = null;
        }
      }
    } else {
      state.user = null;
    }
    await loadAllTabData();
  }

  let _loadSeq = 0;
  let _lastFullLoadAt = 0;
  let _verifiedQuestionsLoaded = false;

  function isUserTypingOrInExam() {
    if (state.mockSession) return true;
    if (els.modalBackdrop && !els.modalBackdrop.classList.contains("hidden")) return true;
    const active = document.activeElement;
    if (!active) return false;
    const tag = active.tagName;
    return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
  }

  async function refreshVerifiedQuestionsOnly() {
    try {
      const qRes = await ApiClient.listQuestions({
        scope: "verified",
        exam_name: state.filters.examName,
        qtype: state.filters.qtype,
        subject: state.filters.subject,
        difficulty: state.filters.difficulty,
        medium: state.filters.mediumFilter === "mine"
          ? state.medium
          : (state.filters.mediumFilter === "all" ? "" : state.filters.mediumFilter)
      });
      state.verifiedQuestions = qRes.questions || [];
      _verifiedQuestionsLoaded = true;
      if (state.practiceIdx >= state.verifiedQuestions.length) {
        state.practiceIdx = 0;
        resetPracticeInteraction();
      }
      if (!isUserTypingOrInExam()) render();
    } catch (err) {
      showToast(err.message || "Failed to load questions.");
    }
  }

  async function refreshStatsOnly() {
    try {
      state.stats = await ApiClient.stats();
      if (!isUserTypingOrInExam() && (state.tab === "mock" || state.tab === "history")) render();
    } catch {}
  }

  async function loadAllTabData() {
    const seq = ++_loadSeq;
    const currentUser = state.user;
    const isAdmin = currentUser && currentUser.role === "admin";

    // Fire ALL requests in parallel so there is no 3-step sequential waterfall!
    const fastPromise = Promise.all([
      ApiClient.stats(),
      ApiClient.catalog(),
      ApiClient.health().catch(() => null)
    ]);

    const verifiedPromise = ApiClient.listQuestions({
      scope: "verified",
      exam_name: state.filters.examName,
      qtype: state.filters.qtype,
      subject: state.filters.subject,
      difficulty: state.filters.difficulty,
      medium: state.filters.mediumFilter === "mine"
        ? state.medium
        : (state.filters.mediumFilter === "all" ? "" : state.filters.mediumFilter)
    });

    const userPromise = currentUser
      ? Promise.all([ApiClient.listQuestions({ scope: "mine" }), ApiClient.mockHistory()])
      : Promise.resolve(null);

    const adminPromise = isAdmin
      ? Promise.all([
          ApiClient.listQuestions({ scope: "admin_queue", status: "all" }),
          ApiClient.adminListUsers(),
          ApiClient.adminMockHistory()
        ])
      : Promise.resolve(null);

    try {
      // Stage 1: Render UI immediately once lightweight metadata (stats/catalog/health) arrives
      const [statsRes, catRes, healthRes] = await fastPromise;
      if (seq !== _loadSeq) return;
      state.connError = null;
      state.stats = statsRes;
      if (healthRes) state.serverInfo = healthRes;
      if (!isSmsOtpEnabled()) state.otpChannel = "email";
      state.catalog = catRes.items || [];
      if (!state._autoPickedCategory && state.catalog.length > 0) {
        state._autoPickedCategory = true;
        const hasCurrent = state.catalog.some((x) => x.exam_category === state.mockConfig.exam_category);
        if (!hasCurrent) {
          state.mockConfig.exam_category = state.catalog[0].exam_category;
        }
      }
      if (!isUserTypingOrInExam()) render();

      // Stage 2: Finish remaining parallel requests and refresh smoothly
      const [qRes, userRes, adminRes] = await Promise.all([verifiedPromise, userPromise, adminPromise]);
      if (seq !== _loadSeq) return;

      state.verifiedQuestions = qRes.questions || [];
      _verifiedQuestionsLoaded = true;
      if (state.practiceIdx >= state.verifiedQuestions.length) {
        state.practiceIdx = 0;
        resetPracticeInteraction();
      }

      if (userRes) {
        state.myQuestions = userRes[0].questions || [];
        state.mockHistory = userRes[1].history || [];
        state.mockSummary = userRes[1].summary || null;
      } else {
        state.myQuestions = [];
        state.mockHistory = [];
        state.mockSummary = null;
      }

      if (adminRes) {
        state.adminQueue = adminRes[0].questions || [];
        state.adminUsers = adminRes[1].users || [];
        state.adminHistory = adminRes[2].history || [];
        state.adminHistorySummary = adminRes[2].summary || null;
      } else {
        state.adminQueue = [];
        state.adminUsers = [];
        state.adminHistory = [];
        state.adminHistorySummary = null;
      }
      _lastFullLoadAt = Date.now();
    } catch (err) {
      if (seq !== _loadSeq) return;
      state.connError = err.message || "Cannot reach server.";
      showToast(state.connError);
    }
    if (seq === _loadSeq) render();
  }

  function setMedium(newMed) {
    const safeMed = newMed === "hi" ? "hi" : "en";
    state.medium = safeMed;
    if (state.mockConfig.medium !== "all") {
      state.mockConfig.medium = safeMed;
    }
    localStorage.setItem("svlexamsaathi_medium", safeMed);
    localStorage.removeItem("examsetu_medium");
    if (state.user) {
      ApiClient.updateMe({ preferred_medium: safeMed }).catch(() => {});
    }
    render();
  }

  function renderHeader() {
    const tr = t();
    els.appTitle.textContent = tr.appTitle;
    els.appSubtitle.textContent = tr.appSubtitle;
    els.btnMedEn.classList.toggle("active", state.medium === "en");
    els.btnMedHi.classList.toggle("active", state.medium === "hi");

    if (state.user) {
      const initials = (state.user.display_name || state.user.username || "?").charAt(0).toUpperCase();
      els.userAvatar.textContent = initials;
      els.userAvatar.classList.toggle("admin", state.user.role === "admin");
      els.userChipLabel.textContent = state.user.display_name.split(" ")[0];
      els.btnAccount.classList.remove("hidden");
    } else {
      els.userAvatar.textContent = "?";
      els.userAvatar.classList.remove("admin");
      els.userChipLabel.textContent = tr.signIn;
      els.btnAccount.classList.add("hidden");
    }

    if (state.connError) {
      const retryLbl = state.medium === "hi" ? "पुनः प्रयास" : "Retry";
      const srvLbl = state.medium === "hi" ? "सर्वर" : "Server";
      els.connBanner.classList.remove("hidden");
      els.connBanner.innerHTML = `
        <span>⚠️ ${escapeHtml(state.connError)}</span>
        <div style="display:flex;gap:6px;flex-shrink:0">
          ${ApiClient.isBundledAppOrigin() ? `<button type="button" class="btn btn-outline btn-sm" id="btn-conn-config">${escapeHtml(srvLbl)}</button>` : ""}
          <button type="button" class="btn btn-primary btn-sm" id="btn-conn-retry">${escapeHtml(retryLbl)}</button>
        </div>`;
    } else {
      els.connBanner.classList.add("hidden");
      els.connBanner.innerHTML = "";
    }
  }

  function renderNavBars() {
    if (!state.user) {
      els.nav.classList.add("hidden");
      els.nav.innerHTML = "";
      els.desktopNav.classList.add("hidden");
      els.desktopNav.innerHTML = "";
      return;
    }
    els.nav.classList.remove("hidden");
    els.desktopNav.classList.remove("hidden");
    const tr = t();
    const pendingCnt = state.user?.role === "admin" ? (state.stats?.admin_pending_count || 0) : 0;

    const items = [
      {
        id: "mock",
        label: tr.navMock,
        icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 1.5M9 2h6"/></svg>`
      },
      {
        id: "practice",
        label: tr.navPractice,
        icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>`
      },
      {
        id: "history",
        label: tr.navHistory || "History",
        icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l3 2"/></svg>`
      },
      {
        id: "submit",
        label: tr.navSubmit,
        icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="M12 8v8M8 12h8"/></svg>`
      },
      {
        id: "mine",
        label: tr.navMine,
        icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M16 13H8M16 17H8M10 9H8"/></svg>`
      }
    ];

    if (state.user?.role === "admin") {
      items.push({
        id: "admin",
        label: tr.navAdmin,
        pending: pendingCnt,
        icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/></svg>`
      });
    }

    els.nav.innerHTML = items
      .map(
        (it) => `
        <button type="button" class="nav-item ${state.tab === it.id ? "active" : ""}" data-tab="${it.id}">
          ${it.pending > 0 ? `<span class="nav-badge">${it.pending}</span>` : ""}
          ${it.icon}
          <span>${escapeHtml(it.label)}</span>
        </button>`
      )
      .join("");

    els.desktopNav.innerHTML = items
      .map(
        (it) => `
        <button type="button" class="desktop-nav-btn ${state.tab === it.id ? "active" : ""}" data-tab="${it.id}">
          <span>${escapeHtml(it.label)}</span>
          ${it.pending > 0 ? `<span class="desktop-badge">${it.pending}</span>` : ""}
        </button>`
      )
      .join("");
  }

  function renderServerConfigBlock() {
    if (!ApiClient.isBundledAppOrigin()) return "";
    const currentUrl = ApiClient.getServerUrl();
    const lbl = state.medium === "hi" ? "बैकएंड सर्वर URL" : "Backend Server URL";
    const help = "Enter production HTTPS URL or local PC IP (e.g. http://192.168.1.5:8080)";
    const btnLbl = "Save & Connect";
    return `
      <div class="divider"></div>
      <div class="form-group" style="margin-bottom:8px">
        <label class="form-label">${escapeHtml(lbl)}</label>
        <div style="display:flex;gap:6px">
          <input type="url" class="input" id="input-server-url" value="${escapeHtml(currentUrl)}" placeholder="https://svlexamsaathi.example.com" />
          <button type="button" class="btn btn-soft btn-sm" id="btn-save-server">${escapeHtml(btnLbl)}</button>
        </div>
        <span style="font-size:0.72rem;color:var(--text-soft)">${escapeHtml(help)}</span>
      </div>`;
  }

  function isSmsOtpEnabled() {
    return Boolean(state.serverInfo?.sms_otp_configured);
  }

  function renderOtpBannerHtml() {
    if (!state.otpHint) return "";
    if (state.otpHint.error) {
      return `
        <div class="info-banner" style="margin-bottom:10px;background:#fef2f2;border-color:#fecaca;color:#991b1b">
          <strong>OTP Delivery Error:</strong>
          <span>${escapeHtml(state.otpHint.error)}</span>
        </div>`;
    }
    if (state.otpHint.demoOtp) {
      return `
        <div class="info-banner" style="margin-bottom:10px">
          <strong>Demo OTP (${escapeHtml(state.otpHint.target)}):</strong>
          <span style="font-size:1.05rem;font-weight:900;letter-spacing:2px">${escapeHtml(state.otpHint.demoOtp)}</span>
          <div style="font-size:0.74rem;margin-top:2px">Local offline demo OTP shown because no external gateway is configured.</div>
        </div>`;
    }
    if (state.otpHint.sentVia) {
      return `
        <div class="info-banner" style="margin-bottom:10px">
          <strong>OTP sent via ${escapeHtml(state.otpHint.sentVia)}:</strong>
          <span>${escapeHtml(state.otpHint.target)}</span>
          <div style="font-size:0.74rem;margin-top:2px">Please check your Inbox (and Spam/Junk folder).</div>
        </div>`;
    }
    return "";
  }

  function renderOtpChannelToggle() {
    if (!isSmsOtpEnabled()) return "";
    const tr = t();
    return `
      <div class="form-group">
        <label class="form-label">${escapeHtml(tr.otpChannelLabel)}</label>
        <div class="seg-tabs">
          <button type="button" class="seg-tab ${state.otpChannel === "email" ? "active" : ""}" data-otp-channel="email">📧 ${escapeHtml(tr.otpViaEmail)}</button>
          <button type="button" class="seg-tab ${state.otpChannel === "mobile" ? "active" : ""}" data-otp-channel="mobile">📱 ${escapeHtml(tr.otpViaMobile)}</button>
        </div>
      </div>`;
  }

  // ---- FIRST SCREEN: Welcome + Login + OTP Registration + OTP Password Reset ----
  function renderWelcome() {
    const tr = t();
    const totalVerified = state.stats?.total_verified ?? 0;
    const smsEnabled = isSmsOtpEnabled();
    const activeChannel = smsEnabled ? state.otpChannel : "email";

    const customNotice = (state.serverInfo?.otp_front_notice || "").trim();
    const noticeBody = customNotice || (smsEnabled ? tr.otpFrontNoticeBody : (tr.otpFrontNoticeEmailBody || tr.otpFrontNoticeBody));
    const frontNoticeHtml = `
      <div class="front-notice-banner" role="note">
        <div class="front-notice-title">📢 ${escapeHtml(tr.otpFrontNoticeTitle)}</div>
        <div>${escapeHtml(noticeBody)}</div>
      </div>`;

    const otpBanner = `<div id="welcome-otp-banner">${renderOtpBannerHtml()}</div>`;
    const forgotLinkText = smsEnabled ? tr.forgotPasswordLink : (tr.forgotPasswordEmailLink || tr.forgotPasswordLink);
    const welcomeDescText = smsEnabled ? tr.welcomeDesc : (tr.welcomeDescEmail || tr.welcomeDesc);

    let formHtml = "";
    if (state.authTab === "login") {
      formHtml = `
        <form id="welcome-login-form">
          <div class="form-group">
            <label class="form-label">${escapeHtml(tr.userOrMobileLabel)}</label>
            <input type="text" class="input" name="username" required autocomplete="username" placeholder="admin, email or 9000000001" />
          </div>
          <div class="form-group">
            <label class="form-label">${escapeHtml(tr.passwordLabel)}</label>
            <input type="password" class="input" name="password" required autocomplete="current-password" />
          </div>
          <button type="submit" class="btn btn-primary btn-block">${escapeHtml(tr.signIn)}</button>
        </form>
        <div style="text-align:center;margin-top:10px">
          <button type="button" class="btn btn-outline btn-sm" data-auth-tab="reset">${escapeHtml(forgotLinkText)}</button>
        </div>
        <div class="divider"></div>
        <div class="form-label" style="margin-bottom:6px">${escapeHtml(tr.demoAccountsTitle)}</div>
        <div class="btn-row">
          <button type="button" class="btn btn-outline btn-sm" data-demo-login="admin:admin123">Admin</button>
        </div>`;
    } else if (state.authTab === "register") {
      const isEmail = activeChannel === "email";
      const emailVal = state.otpHint?.purpose === "register" && state.otpHint?.channel === "email" ? state.otpHint.target : "";
      const mobVal = state.otpHint?.purpose === "register" && state.otpHint?.channel === "mobile" ? state.otpHint.target : "";
      formHtml = `
        ${otpBanner}
        <form id="welcome-register-form">
          <div class="form-group">
            <label class="form-label">${escapeHtml(tr.userCategoryLabel || "Designation")}</label>
            <input type="hidden" name="user_category" id="reg-user-category" value="${escapeHtml(state.regCategory)}" />
            <div class="cat-card-grid" style="margin-bottom:4px">
              <button type="button" class="cat-card ${state.regCategory === "student" ? "active" : ""}" data-reg-category="student">
                <div class="cat-card-title">🎓 ${escapeHtml(tr.catStudent || "Student")}</div>
                <div class="cat-card-sub">${escapeHtml(tr.studentClassOnlyNote || "Class-specific content")}</div>
              </button>
              <button type="button" class="cat-card ${state.regCategory === "teacher" ? "active" : ""}" data-reg-category="teacher">
                <div class="cat-card-title">👨‍🏫 ${escapeHtml(tr.catTeacher || "Teacher")}</div>
                <div class="cat-card-sub">${escapeHtml(tr.teacherAllClassesNote || "All classes & content")}</div>
              </button>
            </div>
          </div>
          <div class="form-group ${state.regCategory === "student" ? "" : "hidden"}" id="reg-class-wrap">
            <label class="form-label">${escapeHtml(tr.selectClassLabel || "Select Your Class")}</label>
            <select class="select" id="reg-student-class" name="student_class" ${state.regCategory === "student" ? "required" : ""}>
              <option value="">${escapeHtml(tr.chooseClassPlaceholder || "-- Select Class --")}</option>
              ${SCHOOL_CLASSES.map((c) => `<option value="${escapeHtml(c)}" ${state.regClass === c ? "selected" : ""}>${escapeHtml(c)}</option>`).join("")}
            </select>
          </div>
          ${state.regCategory === "teacher" ? `<div class="info-banner" style="margin-bottom:12px">👨‍🏫 ${escapeHtml(tr.teacherAllClassesNote || "Teachers get access to all classes and all exam content.")}</div>` : ""}
          ${renderOtpChannelToggle()}
          ${isEmail ? `
            <div class="form-group">
              <label class="form-label">${escapeHtml(tr.emailLabel)}</label>
              <div style="display:flex;gap:6px">
                <input type="email" class="input" id="reg-email" name="email" value="${escapeHtml(emailVal)}" placeholder="student@gmail.com" required />
                <button type="button" class="btn btn-soft btn-sm" style="white-space:nowrap" id="btn-send-reg-otp">${escapeHtml(tr.sendOtpBtn)}</button>
              </div>
            </div>
            <div class="form-group">
              <label class="form-label">${escapeHtml(tr.mobileLabel)} (Optional)</label>
              <input type="tel" class="input" id="reg-mobile" name="mobile_number" value="${escapeHtml(mobVal)}" placeholder="9876543210" />
            </div>` : `
            <div class="form-group">
              <label class="form-label">${escapeHtml(tr.mobileLabel)}</label>
              <div style="display:flex;gap:6px">
                <input type="tel" class="input" id="reg-mobile" name="mobile_number" value="${escapeHtml(mobVal)}" placeholder="9876543210" required />
                <button type="button" class="btn btn-soft btn-sm" style="white-space:nowrap" id="btn-send-reg-otp">${escapeHtml(tr.sendOtpBtn)}</button>
              </div>
            </div>
            <div class="form-group">
              <label class="form-label">${escapeHtml(tr.emailLabel)}</label>
              <input type="email" class="input" id="reg-email" name="email" value="${escapeHtml(emailVal)}" placeholder="student@gmail.com" required />
            </div>`}
          <div class="form-group">
            <label class="form-label">${escapeHtml(tr.otpCodeLabel)}</label>
            <input type="text" class="input" name="otp_code" maxlength="6" placeholder="123456" required />
          </div>
          <div class="form-row-2">
            <div class="form-group">
              <label class="form-label">${escapeHtml(tr.firstNameLabel)}</label>
              <input type="text" class="input" name="first_name" required maxlength="60" placeholder="Rahul" />
            </div>
            <div class="form-group">
              <label class="form-label">${escapeHtml(tr.surnameLabel)}</label>
              <input type="text" class="input" name="surname" required maxlength="60" placeholder="Verma" />
            </div>
          </div>
          <div class="form-row-2">
            <div class="form-group">
              <label class="form-label">${escapeHtml(tr.cityLabel)}</label>
              <input type="text" class="input" name="city" required maxlength="80" placeholder="Ahmedabad" />
            </div>
            <div class="form-group">
              <label class="form-label">${escapeHtml(tr.districtLabel)}</label>
              <input type="text" class="input" name="district" required maxlength="80" placeholder="Ahmedabad" />
            </div>
          </div>
          <div class="form-row-2">
            <div class="form-group">
              <label class="form-label">${escapeHtml(tr.stateLabel)}</label>
              <input type="text" class="input" name="state_name" required maxlength="80" placeholder="Gujarat" />
            </div>
            <div class="form-group">
              <label class="form-label">${escapeHtml(tr.usernameLabel)}</label>
              <input type="text" class="input" name="username" required placeholder="rahul_01" />
            </div>
          </div>
          <div class="form-group">
            <label class="form-label">${escapeHtml(tr.passwordLabel)}</label>
            <input type="password" class="input" name="password" minlength="6" required />
          </div>
          <label class="consent-check">
            <input type="checkbox" name="accept_disclaimer" value="1" required />
            <span>${escapeHtml(tr.agreeDisclaimerPrefix || "I have read and agree to the")} <a href="disclaimer.html" target="_blank" rel="noopener">${escapeHtml(tr.disclaimerLink || "Disclaimer")}</a> &amp; <a href="privacy-policy.html" target="_blank" rel="noopener">${escapeHtml(tr.privacyLink)}</a>.</span>
          </label>
          <button type="submit" class="btn btn-emerald btn-block">${escapeHtml(tr.verifyRegisterBtn)}</button>
        </form>`;
    } else if (state.authTab === "reset") {
      const isEmail = activeChannel === "email";
      const emailVal = state.otpHint?.purpose === "reset_password" && state.otpHint?.channel === "email" ? state.otpHint.target : "";
      const mobVal = state.otpHint?.purpose === "reset_password" && state.otpHint?.channel === "mobile" ? state.otpHint.target : "";
      formHtml = `
        ${otpBanner}
        <form id="welcome-reset-form">
          ${renderOtpChannelToggle()}
          ${isEmail ? `
            <div class="form-group">
              <label class="form-label">${escapeHtml(tr.emailLabel)}</label>
              <div style="display:flex;gap:6px">
                <input type="email" class="input" id="reset-email" name="email" value="${escapeHtml(emailVal)}" placeholder="student@gmail.com" required />
                <button type="button" class="btn btn-soft btn-sm" style="white-space:nowrap" id="btn-send-reset-otp">${escapeHtml(tr.sendOtpBtn)}</button>
              </div>
            </div>` : `
            <div class="form-group">
              <label class="form-label">${escapeHtml(tr.mobileLabel)}</label>
              <div style="display:flex;gap:6px">
                <input type="tel" class="input" id="reset-mobile" name="mobile_number" value="${escapeHtml(mobVal)}" placeholder="9000000002" required />
                <button type="button" class="btn btn-soft btn-sm" style="white-space:nowrap" id="btn-send-reset-otp">${escapeHtml(tr.sendOtpBtn)}</button>
              </div>
            </div>`}
          <div class="form-group">
            <label class="form-label">${escapeHtml(tr.otpCodeLabel)}</label>
            <input type="text" class="input" name="otp_code" maxlength="6" placeholder="123456" required />
          </div>
          <div class="form-group">
            <label class="form-label">${escapeHtml(tr.newPasswordLabel)}</label>
            <input type="password" class="input" name="new_password" minlength="6" required />
          </div>
          <button type="submit" class="btn btn-primary btn-block">${escapeHtml(tr.resetPasswordBtn)}</button>
        </form>`;
    }

    els.main.innerHTML = `
      <div class="welcome-grid">
        <div class="welcome-showcase">
          <section class="hero-card hero-showcase">
            <div class="hero-brand-row">
              <img src="assets/icon.svg" alt="svlexamsaathi" class="hero-logo" />
              <div>
                <div class="hero-kicker">Smart Exam Companion</div>
                <h2 class="hero-heading">${escapeHtml(tr.welcomeTitle)}</h2>
              </div>
            </div>
            <p class="hero-desc">${escapeHtml(welcomeDescText)}</p>
            <div class="hero-stat-pills">
              <div class="hero-pill"><strong>${totalVerified}+</strong> ${escapeHtml(tr.statVerified)}</div>
              <div class="hero-pill"><strong>2</strong> EN / हिंदी</div>
              <div class="hero-pill"><strong>5</strong> Question Formats</div>
            </div>
          </section>

          <div class="feature-grid">
            <div class="feature-tile">
              <span class="feature-icon">🏆</span>
              <div>
                <strong>Competitive &amp; School</strong>
                <span>Timed mock tests with real marking rules</span>
              </div>
            </div>
            <div class="feature-tile">
              <span class="feature-icon">📊</span>
              <div>
                <strong>Analytics &amp; History</strong>
                <span>Track scores &amp; review full explanations</span>
              </div>
            </div>
            <div class="feature-tile">
              <span class="feature-icon">🌐</span>
              <div>
                <strong>Bilingual Support</strong>
                <span>Instant English &amp; Hindi switch</span>
              </div>
            </div>
            <div class="feature-tile">
              <span class="feature-icon">🛡️</span>
              <div>
                <strong>Admin Verified Bank</strong>
                <span>Quality-checked questions &amp; secure records</span>
              </div>
            </div>
          </div>

          ${frontNoticeHtml}
        </div>

        <div class="welcome-auth-col">
          <section class="card auth-card">
            <div class="seg-tabs" style="margin-bottom:16px">
              <button type="button" class="seg-tab ${state.authTab === "login" ? "active" : ""}" data-auth-tab="login">${escapeHtml(tr.signIn)}</button>
              <button type="button" class="seg-tab ${state.authTab === "register" ? "active" : ""}" data-auth-tab="register">${escapeHtml(tr.signUp)}</button>
              <button type="button" class="seg-tab ${state.authTab === "reset" ? "active" : ""}" data-auth-tab="reset">${escapeHtml(tr.resetPwTab)}</button>
            </div>
            ${formHtml}
            ${renderServerConfigBlock()}
            <div class="auth-legal-links">
              <a href="disclaimer.html" target="_blank" rel="noopener">${escapeHtml(tr.disclaimerLink || "Disclaimer")}</a>
              <span class="footer-sep" aria-hidden="true">|</span>
              <a href="privacy-policy.html" target="_blank" rel="noopener">${escapeHtml(tr.privacyLink)}</a>
            </div>
          </section>
        </div>
      </div>
    `;
  }

  // ---- SECOND SCREEN: Competitive vs School Mock Test Config, Runner, Scorecard & Review ----
  function orderKnownFirst(values, preferredOrder = []) {
    const unique = [...new Set(values.filter(Boolean))];
    return [
      ...preferredOrder.filter((v) => unique.includes(v)),
      ...unique.filter((v) => !preferredOrder.includes(v)).sort((a, b) => a.localeCompare(b))
    ];
  }

  function catalogMatchesMedium(item, med) {
    if (med === "en") return Boolean(item.has_en);
    if (med === "hi") return Boolean(item.has_hi);
    if (med === "gu") return Boolean(item.has_gu);
    return true;
  }

  function getFilteredCatalog(upToLevel) {
    const mc = state.mockConfig;
    const classLock = getStudentClassLock();
    if (classLock) {
      mc.exam_category = "school_exam";
      mc.grade = classLock;
    }
    const isSchool = mc.exam_category === "school_exam";
    return state.catalog.filter((item) => {
      if (item.exam_category !== mc.exam_category) return false;
      if (upToLevel === "category") return true;

      if (mc.exam_name !== "all" && item.exam_name !== mc.exam_name) return false;
      if (upToLevel === "exam") return true;

      if (!isSchool) {
        if (mc.state_name !== "all" && item.state_name !== mc.state_name) return false;
      } else {
        if (mc.grade !== "all" && !gradeMatches(item.grade, mc.grade)) return false;
        if (isSeniorClass(mc.grade) && mc.stream !== "all" && item.stream !== mc.stream && item.stream !== "All") return false;
      }
      if (upToLevel === "scope") return true;

      if (mc.subject !== "all" && item.subject !== mc.subject) return false;
      if (upToLevel === "subject") return true;

      if (!catalogMatchesMedium(item, mc.medium)) return false;
      if (upToLevel === "medium") return true;

      if (mc.topic !== "all" && item.topic !== mc.topic) return false;
      if (upToLevel === "topic") return true;

      if (mc.difficulty !== "all" && String(item.difficulty || "").toLowerCase() !== mc.difficulty) return false;
      return true;
    });
  }

  function renderMock() {
    const tr = t();
    if (state.mockSession?.result) {
      renderMockResult(tr);
      return;
    }
    if (state.mockSession) {
      renderMockActive(tr);
      return;
    }

    const totalVerified = state.stats?.total_verified ?? 0;
    const testsTaken = state.mockSummary?.total_exams ?? (state.stats?.user_stats?.mock_tests_completed ?? 0);
    const overallPct = state.mockSummary ? `${state.mockSummary.overall_percentage}%` : `${state.stats?.user_stats?.mock_overall_percentage ?? 0}%`;

    const mc = state.mockConfig;
    const classLock = getStudentClassLock();
    if (classLock) {
      mc.exam_category = "school_exam";
      mc.grade = classLock;
    }
    const isSchool = mc.exam_category === "school_exam";

    // Build exam/board choices exclusively from exams that actually have verified questions in catalog
    const examList = orderKnownFirst(
      getFilteredCatalog("category").map((x) => x.exam_name),
      isSchool ? SCHOOL_BOARDS : COMPETITIVE_EXAMS
    );
    if (mc.exam_name !== "all" && !examList.includes(mc.exam_name)) mc.exam_name = "all";

    // States (Competitive) or Classes + Stream (School) strictly from catalog rows in DB
    const stateList = orderKnownFirst(
      getFilteredCatalog("exam").map((x) => x.state_name).filter((s) => s && s !== "All")
    );
    if (!isSchool && mc.state_name !== "all" && !stateList.includes(mc.state_name)) mc.state_name = "all";

    const classList = orderKnownFirst(
      getFilteredCatalog("exam").flatMap((x) => parseGrades(x.grade)).filter((g) => g && g !== "All"),
      SCHOOL_CLASSES
    );
    if (isSchool && mc.grade !== "all" && !classList.includes(mc.grade)) mc.grade = "all";

    const streamList = orderKnownFirst(
      getFilteredCatalog("exam")
        .filter((x) => mc.grade === "all" || gradeMatches(x.grade, mc.grade))
        .map((x) => x.stream)
        .filter((sr) => sr && sr !== "All"),
      SCHOOL_STREAMS
    );
    const showStream = isSchool && isSeniorClass(mc.grade) && streamList.length > 0;
    if (!showStream || (mc.stream !== "all" && !streamList.includes(mc.stream))) mc.stream = "all";

    // Subjects strictly from selected Exam/Board + Class/State (+ Stream)
    const subjectList = orderKnownFirst(
      getFilteredCatalog("scope").map((x) => x.subject),
      SUBJECT_LIST
    );
    if (mc.subject !== "all" && !subjectList.includes(mc.subject)) mc.subject = "all";

    // Mediums strictly available for selected Exam/Board + Class/Stream/State + Subject
    const subjectRows = getFilteredCatalog("subject");
    const MEDIUM_LABELS = { en: "English", hi: "हिंदी (Hindi)" };
    const mediumList = ["en", "hi"].filter((med) =>
      subjectRows.some((row) => catalogMatchesMedium(row, med))
    );
    if (mc.medium !== "all" && !mediumList.includes(mc.medium)) {
      mc.medium = "all";
    }

    // Topics strictly available for selected Subject + Medium
    const topicList = orderKnownFirst(getFilteredCatalog("medium").map((x) => x.topic));
    if (mc.topic !== "all" && !topicList.includes(mc.topic)) mc.topic = "all";

    // Difficulties strictly available for selected filters up through Topic
    const topicRows = getFilteredCatalog("topic");
    const difficultyCounts = { easy: 0, medium: 0, hard: 0 };
    topicRows.forEach((row) => {
      const dk = String(row.difficulty || "").toLowerCase();
      if (dk in difficultyCounts) difficultyCounts[dk] += Number(row.cnt || 0);
    });
    const difficultyList = ["easy", "medium", "hard"].filter((d) => difficultyCounts[d] > 0);
    if (mc.difficulty !== "all" && !difficultyList.includes(mc.difficulty)) mc.difficulty = "all";

    const matchingCount = getFilteredCatalog("all").reduce((accCnt, row) => accCnt + Number(row.cnt || 0), 0);
    if (matchingCount > 0 && (mc.num_questions > matchingCount || mc.num_questions < 1)) {
      mc.num_questions = matchingCount;
    }
    const effectiveQCount = matchingCount > 0 ? Math.min(mc.num_questions, matchingCount) : 0;
    const qCountChips = matchingCount > 0 ? [5, 10, 15, 20].filter((n) => n < matchingCount) : [];

    const presets = [];
    const seenKeys = new Set();
    for (const row of state.catalog) {
      if (!row.exam_name) continue;
      const k = `${row.exam_category}::${row.exam_name}`;
      if (seenKeys.has(k)) continue;
      seenKeys.add(k);
      presets.push({
        exam_category: row.exam_category,
        exam_name: row.exam_name,
        state_name: "all",
        grade: "all",
        stream: "all",
        subject: "all",
        label: row.exam_name
      });
      if (presets.length >= 6) break;
    }
    state._homePresets = presets;

    const compExamsInCatalog = [...new Set(state.catalog.filter((x) => x.exam_category === "competitive").map((x) => x.exam_name).filter(Boolean))];
    const schoolExamsInCatalog = [...new Set(state.catalog.filter((x) => x.exam_category === "school_exam").map((x) => x.exam_name).filter(Boolean))];
    const compSubText = compExamsInCatalog.length
      ? `${compExamsInCatalog.slice(0, 5).join(", ")}${compExamsInCatalog.length > 5 ? "…" : ""} (+1 / -1)`
      : `0 questions (+1 / -1)`;
    const schoolSubText = schoolExamsInCatalog.length
      ? `${schoolExamsInCatalog.slice(0, 5).join(", ")}${schoolExamsInCatalog.length > 5 ? "…" : ""} (+1 / 0)`
      : `0 questions (+1 / 0)`;

    const sum = state.mockSummary || {
      total_exams: testsTaken,
      total_score: state.stats?.user_stats?.mock_total_score ?? 0,
      total_marks: state.stats?.user_stats?.mock_total_marks ?? 0,
      overall_percentage: state.stats?.user_stats?.mock_overall_percentage ?? 0,
      average_percentage: 0
    };

    const formatDateTime = (raw) => {
      if (!raw) return "";
      const iso = String(raw).includes("T") ? String(raw) : String(raw).replace(" ", "T") + "Z";
      const dt = new Date(iso);
      if (Number.isNaN(dt.getTime())) return String(raw);
      return dt.toLocaleString(undefined, { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
    };

    const recentHistory = state.mockHistory.slice(0, 5);
    const historyHtml = recentHistory.length
      ? recentHistory.map((h) => renderHistoryRecordCard(h, tr, { showUser: false, formatDateTime })).join("")
      : `<div class="card empty-state" style="padding:18px">${escapeHtml(tr.noMockHistory)}</div>`;

    els.main.innerHTML = `
      <section class="hero-card" style="padding:15px 18px">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
          <div>
            <div style="font-size:0.78rem;opacity:0.9">Welcome,</div>
            <h2 style="margin:0;font-size:1.15rem">${escapeHtml(state.user.display_name)}</h2>
          </div>
          <span class="badge" style="background:rgba(255,255,255,0.22);color:#fff">${escapeHtml(formatUserCategoryBadge(state.user))}</span>
        </div>
        <div class="stats-row">
          <div class="stat-box"><span class="stat-val">${totalVerified}</span><span class="stat-lbl">${escapeHtml(tr.statVerified)}</span></div>
          <div class="stat-box"><span class="stat-val">${testsTaken}</span><span class="stat-lbl">${escapeHtml(tr.statTests)}</span></div>
          <div class="stat-box"><span class="stat-val">${overallPct}</span><span class="stat-lbl">${escapeHtml(tr.statOverallPct)}</span></div>
        </div>
      </section>

      ${presets.length ? `
        <section>
          <div class="section-header"><h3 class="section-title">${escapeHtml(tr.featuredExamsTitle)}</h3></div>
          <div class="chip-group">
            ${presets.map((f, idx) => `
              <button type="button" class="choice-chip ${mc.exam_category === f.exam_category && mc.exam_name === f.exam_name && (f.grade === "all" || mc.grade === f.grade) && (f.subject === "all" || mc.subject === f.subject) ? "active" : ""}" data-preset-mock="${idx}">
                ${escapeHtml(f.label)}
              </button>`).join("")}
          </div>
        </section>` : ""}

      <div class="desktop-grid-2">
        <div>
          <div class="section-header" style="margin-bottom:8px">
            <h2 class="section-title">${escapeHtml(tr.mockSetupTitle)}</h2>
            <span class="badge ${isSchool ? "badge-verified" : "badge-pending"}">${isSchool ? "+1 / 0" : "+1 / -1"}</span>
          </div>
          <div class="info-banner" style="margin-bottom:10px">${escapeHtml(tr.mockSetupDesc)}</div>
          ${classLock ? `<div class="info-banner" style="margin-bottom:10px;font-weight:700">🎓 ${escapeHtml(tr.studentClassLockedBanner || "Showing content for")} ${escapeHtml(classLock)} only</div>` : ""}

          <form class="card" id="mock-setup-form">
            ${!classLock ? `
              <label class="form-label" style="display:block;margin-bottom:6px">${escapeHtml(tr.mockCategoryLabel)}</label>
              <div class="cat-card-grid">
                <button type="button" class="cat-card ${!isSchool ? "active" : ""}" data-set-cat="competitive">
                  <div class="cat-card-title">🏆 Competitive Exam</div>
                  <div class="cat-card-sub">${escapeHtml(compSubText)}</div>
                </button>
                <button type="button" class="cat-card ${isSchool ? "active" : ""}" data-set-cat="school_exam">
                  <div class="cat-card-title">🏫 School Exam</div>
                  <div class="cat-card-sub">${escapeHtml(schoolSubText)}</div>
                </button>
              </div>` : ""}

            ${!isSchool ? `
              <div class="form-row-2">
                <div class="form-group">
                  <label class="form-label">${escapeHtml(tr.mockExamLabel)}</label>
                  <select class="select" data-mock-field="exam_name">
                    <option value="all">${escapeHtml(tr.allExamsOpt)}</option>
                    ${examList.map((e) => `<option value="${escapeHtml(e)}" ${mc.exam_name === e ? "selected" : ""}>${escapeHtml(e)}</option>`).join("")}
                  </select>
                </div>
                <div class="form-group">
                  <label class="form-label">${escapeHtml(tr.mockStateLabel)}</label>
                  <select class="select" data-mock-field="state_name">
                    <option value="all">${escapeHtml(tr.allStatesOpt)}</option>
                    ${stateList.map((st) => `<option value="${escapeHtml(st)}" ${mc.state_name === st ? "selected" : ""}>${escapeHtml(st)}</option>`).join("")}
                  </select>
                </div>
              </div>
            ` : `
              <div class="form-row-2">
                <div class="form-group">
                  <label class="form-label">${escapeHtml(tr.mockBoardLabel)}</label>
                  <select class="select" data-mock-field="exam_name">
                    <option value="all">${escapeHtml(tr.allBoardsOpt)}</option>
                    ${examList.map((e) => `<option value="${escapeHtml(e)}" ${mc.exam_name === e ? "selected" : ""}>${escapeHtml(e)}</option>`).join("")}
                  </select>
                </div>
                <div class="form-group">
                  <label class="form-label">${escapeHtml(tr.mockClassLabel)}</label>
                  ${classLock ? `
                    <select class="select" disabled>
                      <option value="${escapeHtml(classLock)}" selected>${escapeHtml(classLock)}</option>
                    </select>` : `
                    <select class="select" data-mock-field="grade">
                      <option value="all">${escapeHtml(tr.allClassesOpt)}</option>
                      ${classList.map((g) => `<option value="${escapeHtml(g)}" ${mc.grade === g ? "selected" : ""}>${escapeHtml(g)}</option>`).join("")}
                    </select>`}
                </div>
              </div>
              ${showStream ? `
                <div class="form-group">
                  <label class="form-label">${escapeHtml(tr.mockStreamLabel)}</label>
                  <select class="select" data-mock-field="stream">
                    <option value="all">${escapeHtml(tr.allStreamsOpt)}</option>
                    ${streamList.map((sr) => `<option value="${escapeHtml(sr)}" ${mc.stream === sr ? "selected" : ""}>${escapeHtml(sr)}</option>`).join("")}
                  </select>
                </div>` : ""}
            `}

            <div class="form-row-2">
              <div class="form-group">
                <label class="form-label">${escapeHtml(tr.mockSubjectLabel)}</label>
                <select class="select" data-mock-field="subject">
                  <option value="all">${escapeHtml(tr.subjects.all)}</option>
                  ${subjectList.map((s) => `<option value="${escapeHtml(s)}" ${mc.subject === s ? "selected" : ""}>${escapeHtml(formatSubjectLabel(s, tr))}</option>`).join("")}
                </select>
              </div>
              <div class="form-group">
                <label class="form-label">${escapeHtml(tr.mockMediumLabel)}</label>
                <select class="select" data-mock-field="medium">
                  <option value="all" ${mc.medium === "all" ? "selected" : ""}>${escapeHtml(tr.allMediums)}</option>
                  ${mediumList.map((med) => `<option value="${med}" ${mc.medium === med ? "selected" : ""}>${escapeHtml(MEDIUM_LABELS[med] || med.toUpperCase())}</option>`).join("")}
                </select>
              </div>
            </div>

            <div class="form-row-2">
              <div class="form-group">
                <label class="form-label">${escapeHtml(tr.mockTopicLabel)}</label>
                <select class="select" data-mock-field="topic">
                  <option value="all">${escapeHtml(tr.allTopicsOpt)}</option>
                  ${topicList.map((tp) => `<option value="${escapeHtml(tp)}" ${mc.topic === tp ? "selected" : ""}>${escapeHtml(tp)}</option>`).join("")}
                </select>
              </div>
              <div class="form-group">
                <label class="form-label">${escapeHtml(tr.mockDifficultyLabel || tr.difficultyLabel)}</label>
                <select class="select" data-mock-field="difficulty">
                  <option value="all" ${mc.difficulty === "all" ? "selected" : ""}>${escapeHtml(tr.difficulties.all)}</option>
                  ${difficultyList.map((d) => `<option value="${d}" ${mc.difficulty === d ? "selected" : ""}>${escapeHtml(tr.difficulties[d] || d)} (${difficultyCounts[d]})</option>`).join("")}
                </select>
              </div>
            </div>

            <div class="form-group">
              <label class="form-label">${escapeHtml(tr.mockNumQLabel)}</label>
              <div class="chip-group" style="margin-bottom:8px">
                ${qCountChips.map((n) => `
                  <button type="button" class="choice-chip ${mc.num_questions === n ? "active" : ""}" data-mock-num="${n}">${n}</button>
                `).join("")}
                ${matchingCount > 0 ? `<button type="button" class="choice-chip ${mc.num_questions === matchingCount ? "active" : ""}" data-mock-num="${matchingCount}">All (${matchingCount})</button>` : ""}
              </div>
              <input type="number" class="input" id="mock-num-input" min="1" max="${Math.max(1, matchingCount)}" value="${effectiveQCount}" ${matchingCount === 0 ? "disabled" : ""} />
            </div>

            <div class="badge-row" style="margin-bottom:10px">
              <span class="badge ${matchingCount > 0 ? "badge-verified" : "badge-rejected"}">${matchingCount} ${escapeHtml(tr.availablePoolMsg)}</span>
              <span class="badge badge-sky">${escapeHtml(tr.totalMarksMsg)}: ${effectiveQCount}</span>
              ${mc.difficulty !== "all" ? `<span class="badge ${mc.difficulty === "easy" ? "badge-verified" : (mc.difficulty === "hard" ? "badge-rejected" : "badge-pending")}">${escapeHtml(tr.difficulties[mc.difficulty] || mc.difficulty)}</span>` : ""}
              <span class="badge badge-primary">⏱ ${effectiveQCount} min max (1 min / Q)</span>
            </div>
            <div style="font-size:0.78rem;color:var(--text-muted);margin-bottom:12px">
              ${escapeHtml(isSchool ? tr.markingSchoolMsg : tr.markingCompMsg)}
            </div>

            <button type="submit" class="btn btn-primary btn-block" ${matchingCount === 0 ? "disabled" : ""}>
              ${escapeHtml(tr.beginMockTest)} (${effectiveQCount} Qs • ${effectiveQCount} Marks)
            </button>
          </form>
        </div>

        <div>
          <div class="section-header" style="margin-bottom:8px">
            <h3 class="section-title">${escapeHtml(tr.mockHistoryTitle)}</h3>
            <div style="display:flex;gap:6px;align-items:center">
              ${state.user.role !== "admin" ? `<span class="badge badge-muted" title="${escapeHtml(tr.historyViewOnlyNote || "")}">🔒 ${escapeHtml(tr.historyViewOnlyBadge || "View Only")}</span>` : ""}
              <button type="button" class="btn btn-outline btn-sm" data-open-history="1">${escapeHtml(tr.viewAllHistoryBtn || "View All")} →</button>
            </div>
          </div>
          <div class="card perf-summary-card" style="margin-bottom:12px">
            <div style="font-size:0.78rem;font-weight:700;color:var(--primary);margin-bottom:10px">${escapeHtml(tr.overallPerfTitle)}</div>
            <div class="stats-row">
              <div class="stat-box perf-stat">
                <span class="stat-val" style="color:var(--primary)">${sum.overall_percentage}%</span>
                <span class="stat-lbl" style="color:var(--text-soft)">${escapeHtml(tr.statOverallPct)}</span>
              </div>
              <div class="stat-box perf-stat">
                <span class="stat-val" style="color:var(--emerald)">${sum.total_score} / ${sum.total_marks}</span>
                <span class="stat-lbl" style="color:var(--text-soft)">${escapeHtml(tr.totalScoreLbl)}</span>
              </div>
              <div class="stat-box perf-stat">
                <span class="stat-val" style="color:var(--sky)">${sum.average_percentage}%</span>
                <span class="stat-lbl" style="color:var(--text-soft)">${escapeHtml(tr.avgPctLbl)}</span>
              </div>
            </div>
          </div>
          <div class="history-stack">
            ${historyHtml}
          </div>
        </div>
      </div>
    `;
  }

  function renderMockActive(tr) {
    const ms = state.mockSession;
    const q = ms.questions[ms.currentIdx];
    const qState = ms.answersState[q.id] || blankInteractionState();
    const isFlagged = Boolean(ms.flagged[q.id]);
    const isLocked = Boolean(ms.locked[q.id]);
    const qRem = ms.questionTimeLeft[q.id] ?? 60;
    const totalLeft = Math.max(0, ms.questions.length * 60 - ms.elapsedSec);
    const isComp = ms.info.negative_marks_per_wrong > 0;

    const qTimerCls = qRem <= 10 ? "danger" : (qRem <= 20 ? "warn" : "");

    const paletteHtml = ms.questions.map((item, idx) => {
      const answered = isQuestionAnswered(item, ms.answersState[item.id]);
      const flagged = Boolean(ms.flagged[item.id]);
      const locked = Boolean(ms.locked[item.id]);
      const cls = [
        "palette-btn",
        idx === ms.currentIdx ? "current" : "",
        locked ? "locked" : (flagged ? "flagged" : (answered ? "answered" : ""))
      ].filter(Boolean).join(" ");
      return `<button type="button" class="${cls}" data-mock-jump="${idx}">${idx + 1}</button>`;
    }).join("");

    els.main.innerHTML = `
      <div class="mock-topbar">
        <div>
          <strong style="font-size:0.9rem">${escapeHtml(ms.info.exam_name === "all" ? tr.navMock : ms.info.exam_name)}</strong>
          <div style="font-size:0.74rem;color:var(--text-soft)">
            Q ${ms.currentIdx + 1} / ${ms.questions.length} • ${ms.info.total_marks} Marks (${isComp ? "+1 / -1" : "+1 / 0"})${ms.info.difficulty && ms.info.difficulty !== "all" ? ` • ${escapeHtml(tr.difficulties[ms.info.difficulty] || ms.info.difficulty)}` : ""}
          </div>
        </div>
        <div class="timer-row">
          <span class="timer-pill ${qTimerCls}" id="mock-q-timer-pill" title="${escapeHtml(tr.qTimerLabel)}">⏱ ${formatSeconds(qRem)} / 01:00</span>
          <span class="timer-pill" id="mock-exam-timer-pill" title="${escapeHtml(tr.examTimerLabel)}">${formatSeconds(ms.elapsedSec)} (${formatSeconds(totalLeft)})</span>
        </div>
      </div>
      <div class="q-progress-track">
        <div class="q-progress-fill ${qTimerCls}" id="mock-q-progress" style="width:${Math.round((qRem / 60) * 100)}%"></div>
      </div>

      <div class="mock-runner-layout">
        <div style="display:flex;flex-direction:column;gap:12px">
          ${renderPracticeCard(q, qState, tr, ms.info.medium === "all" ? state.medium : ms.info.medium, false, { isMockActive: true, isLocked })}

          <div class="btn-row">
            <button type="button" class="btn btn-outline btn-sm" id="btn-mock-prev" ${ms.currentIdx === 0 ? "disabled" : ""}>${escapeHtml(tr.prevQuestion)}</button>
            <button type="button" class="btn btn-outline btn-sm" id="btn-mock-flag" ${isLocked ? "disabled" : ""}>${escapeHtml(isFlagged ? tr.unflagReview : tr.markForReview)}</button>
            ${ms.currentIdx < ms.questions.length - 1
              ? `<button type="button" class="btn btn-primary btn-sm" style="flex:1" id="btn-mock-next">${escapeHtml(tr.nextQuestion)} →</button>`
              : `<button type="button" class="btn btn-emerald btn-sm" style="flex:1" id="btn-mock-submit">${escapeHtml(tr.submitMockTest)}</button>`}
          </div>
        </div>

        <div class="card" style="padding:14px">
          <div class="section-header" style="margin-bottom:10px">
            <span class="form-label">Question Palette</span>
            <button type="button" class="btn btn-emerald btn-sm" id="btn-mock-submit-top">${escapeHtml(tr.submitMockTest)}</button>
          </div>
          <div class="palette-grid">${paletteHtml}</div>
          <div class="divider"></div>
          <div style="font-size:0.72rem;color:var(--text-soft);display:flex;flex-wrap:wrap;gap:8px">
            <span>🟢 Answered</span>
            <span>🟠 Flagged</span>
            <span>⬜ Pending</span>
            <span>⛔ 1m Expired</span>
          </div>
        </div>
      </div>
    `;
  }

  function formatUserAnswerSummary(q, userAnswer, primary, tr) {
    if (!userAnswer) return tr.notAnswered;
    if (q.qtype === "objective") {
      const idx = userAnswer.selectedIndex;
      if (typeof idx !== "number" || !primary.options[idx]) return tr.notAnswered;
      return `${["A", "B", "C", "D"][idx]}: ${primary.options[idx]}`;
    }
    if (q.qtype === "true_false") {
      if (typeof userAnswer.selectedBool !== "boolean") return tr.notAnswered;
      return userAnswer.selectedBool ? tr.trueLabel : tr.falseLabel;
    }
    if (q.qtype === "one_word" || q.qtype === "fill_blank") {
      return (userAnswer.text || "").trim() || tr.notAnswered;
    }
    if (q.qtype === "matching") {
      const pairs = userAnswer.pairs || {};
      return primary.pairs
        .map((p, i) => `${p.left} ↔ ${primary.pairs[pairs[i]]?.right || "?"}`)
        .join(" | ");
    }
    return tr.notAnswered;
  }

  function formatDateTimeShort(raw) {
    if (!raw) return "";
    const iso = String(raw).includes("T") ? String(raw) : String(raw).replace(" ", "T") + "Z";
    const dt = new Date(iso);
    if (Number.isNaN(dt.getTime())) return String(raw);
    return dt.toLocaleString(undefined, { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
  }

  function getScoreTone(pct) {
    if (pct >= 75) return "good";
    if (pct >= 45) return "mid";
    return "low";
  }

  function renderHistoryRecordCard(h, tr, opts = {}) {
    const scopeLabel = h.exam_name === "all" ? tr.allExamsOpt : h.exam_name;
    const isComp = h.exam_category === "competitive";
    const subParts = [
      h.state_name && h.state_name !== "all" && h.state_name !== "All" ? h.state_name : null,
      h.grade && h.grade !== "all" && h.grade !== "All" ? h.grade : null,
      h.stream && h.stream !== "all" && h.stream !== "All" ? h.stream : null,
      h.subject === "all" ? tr.subjects.all : formatSubjectLabel(h.subject, tr),
      h.topic && h.topic !== "all" && h.topic !== "All" ? h.topic : null
    ].filter(Boolean);
    const pct = h.percentage ?? (h.total_marks > 0 ? Math.round((h.score / h.total_marks) * 1000) / 10 : 0);
    const clampedPct = Math.max(0, Math.min(100, pct));
    const tone = getScoreTone(pct);
    const isAdmin = state.user?.role === "admin";
    const dateTxt = (opts.formatDateTime || formatDateTimeShort)(h.completed_at || h.started_at);
    const medTxt = h.medium === "all" ? tr.allMediums : String(h.medium || "").toUpperCase();

    return `
      <div class="card history-card tone-${tone}">
        <div class="history-card-top">
          <div style="min-width:0">
            <div class="history-card-title">${escapeHtml(scopeLabel)}</div>
            <div class="history-card-date">
              ${opts.showUser && (h.user_display_name || h.user_username)
                ? `<span class="user-pill-inline">👤 ${escapeHtml(h.user_display_name || h.user_username)}${h.user_username ? ` <small>@${escapeHtml(h.user_username)}</small>` : ""}</span>`
                : ""}
              ${dateTxt ? `<span>📅 ${escapeHtml(dateTxt)}</span>` : ""}
            </div>
          </div>
          <div class="history-score-chip tone-${tone}">
            <strong>${h.score} / ${h.total_marks}</strong>
            <span>${pct}%</span>
          </div>
        </div>

        <div class="score-progress-track">
          <div class="score-progress-fill tone-${tone}" style="width:${clampedPct}%"></div>
        </div>

        <div class="badge-row" style="margin:8px 0 10px">
          <span class="badge ${isComp ? "badge-pending" : "badge-verified"}">${isComp ? "🏆 Competitive (+1/-1)" : "🏫 School (+1/0)"}</span>
          <span class="badge badge-sky">${escapeHtml(medTxt)}</span>
          ${h.difficulty && h.difficulty !== "all" ? `<span class="badge ${h.difficulty === "easy" ? "badge-verified" : (h.difficulty === "hard" ? "badge-rejected" : "badge-pending")}">${escapeHtml(tr.difficulties[h.difficulty] || h.difficulty)}</span>` : ""}
          ${subParts.map((sp) => `<span class="badge badge-muted">${escapeHtml(sp)}</span>`).join("")}
        </div>

        <div class="history-card-foot">
          <div class="history-metrics">
            <span class="hm-ok">✓ ${h.correct_count ?? 0}</span>
            <span class="hm-bad">✕ ${h.wrong_count ?? 0}</span>
            <span class="hm-skip">○ ${h.unanswered_count ?? 0}</span>
            <span class="hm-time">⏱ ${formatSeconds(h.time_taken_sec || 0)}</span>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn btn-soft btn-sm" data-review-past="${h.id}">${escapeHtml(tr.reviewPastBtn)}</button>
            ${isAdmin ? `<button type="button" class="btn btn-rose btn-sm" data-admin-del-history="${h.id}">${escapeHtml(tr.deleteBtn)}</button>` : ""}
          </div>
        </div>
      </div>`;
  }

  function getFilteredMyHistory() {
    const q = (state.historyFilter.search || "").trim().toLowerCase();
    const cat = state.historyFilter.exam_category || "all";
    return state.mockHistory.filter((h) => {
      if (cat !== "all" && h.exam_category !== cat) return false;
      if (!q) return true;
      return [h.exam_name, h.subject, h.topic, h.state_name, h.grade, h.stream, h.medium, h.difficulty]
        .filter(Boolean)
        .some((v) => String(v).toLowerCase().includes(q));
    });
  }

  function renderHistory() {
    const tr = t();
    const isAdmin = state.user?.role === "admin";
    const sum = state.mockSummary || {
      total_exams: state.mockHistory.length,
      total_score: 0,
      total_marks: 0,
      overall_percentage: 0,
      average_percentage: 0,
      best_percentage: 0,
      total_time_sec: 0
    };

    const buildGrid = () => {
      const list = getFilteredMyHistory();
      if (!list.length) {
        return `<div class="card empty-state" style="padding:32px">${escapeHtml(tr.noMockHistory)}</div>`;
      }
      return list.map((h) => renderHistoryRecordCard(h, tr, { showUser: false })).join("");
    };
    state._rebuildMyHistoryGrid = buildGrid;

    els.main.innerHTML = `
      <div class="section-header">
        <div>
          <h2 class="section-title" style="font-size:1.2rem">${escapeHtml(tr.historyPageTitle || "My Exam History")}</h2>
          <div style="font-size:0.78rem;color:var(--text-soft)">${escapeHtml(state.user.display_name)} (@${escapeHtml(state.user.username)})</div>
        </div>
        <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
          ${!isAdmin ? `<span class="badge badge-muted">🔒 ${escapeHtml(tr.historyViewOnlyBadge || "View Only")}</span>` : ""}
          <span class="badge badge-primary">${state.mockHistory.length} ${escapeHtml(tr.statTests)}</span>
        </div>
      </div>

      ${!isAdmin ? `<div class="info-banner">🔒 ${escapeHtml(tr.historyViewOnlyNote || "You can view and review all your completed exams here. Only Admin can delete exam history.")}</div>` : ""}

      <div class="kpi-grid">
        <div class="kpi-card">
          <span class="kpi-icon" style="background:var(--primary-soft);color:var(--primary)">🎯</span>
          <div><strong>${sum.total_exams}</strong><span>${escapeHtml(tr.statTests)}</span></div>
        </div>
        <div class="kpi-card">
          <span class="kpi-icon" style="background:var(--emerald-soft);color:var(--emerald)">📈</span>
          <div><strong>${sum.overall_percentage}%</strong><span>${escapeHtml(tr.statOverallPct)}</span></div>
        </div>
        <div class="kpi-card">
          <span class="kpi-icon" style="background:var(--sky-soft);color:var(--sky)">🏅</span>
          <div><strong>${sum.total_score} / ${sum.total_marks}</strong><span>${escapeHtml(tr.totalScoreLbl)}</span></div>
        </div>
        <div class="kpi-card">
          <span class="kpi-icon" style="background:var(--amber-soft);color:var(--amber)">⭐</span>
          <div><strong>${sum.best_percentage ?? 0}%</strong><span>${escapeHtml(tr.bestPctLbl || "Best %")}</span></div>
        </div>
        <div class="kpi-card">
          <span class="kpi-icon" style="background:var(--violet-soft);color:var(--violet)">📊</span>
          <div><strong>${sum.average_percentage}%</strong><span>${escapeHtml(tr.avgPctLbl)}</span></div>
        </div>
        <div class="kpi-card">
          <span class="kpi-icon" style="background:var(--bg-muted);color:var(--text-muted)">⏱</span>
          <div><strong>${formatSeconds(sum.total_time_sec || 0)}</strong><span>${escapeHtml(tr.totalTimeLbl || "Total Time")}</span></div>
        </div>
      </div>

      <div class="card admin-filter-card">
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <input type="search" class="input" id="history-filter-search" style="flex:1;min-width:200px" value="${escapeHtml(state.historyFilter.search)}" placeholder="${escapeHtml(tr.historySearchPlaceholder || "Search exam, subject or topic...")}" />
          <select class="select-sm" id="history-filter-cat">
            <option value="all" ${state.historyFilter.exam_category === "all" ? "selected" : ""}>${escapeHtml(tr.allCategoriesOpt)}</option>
            <option value="competitive" ${state.historyFilter.exam_category === "competitive" ? "selected" : ""}>${escapeHtml(tr.examCategories.competitive)}</option>
            <option value="school_exam" ${state.historyFilter.exam_category === "school_exam" ? "selected" : ""}>${escapeHtml(tr.examCategories.school_exam)}</option>
          </select>
        </div>
      </div>

      <div class="cards-grid" id="my-history-grid">${buildGrid()}</div>
    `;
  }

  function renderMockResult(tr) {
    const ms = state.mockSession;
    const res = ms.result;
    const review = ms.review || [];
    const showReview = Boolean(ms.showReview);
    const pct = res.percentage ?? res.accuracy_percent ?? 0;
    const clampedPct = Math.max(0, Math.min(100, pct));
    const tone = getScoreTone(pct);
    const radius = 52;
    const circ = 2 * Math.PI * radius;
    const dashOffset = circ * (1 - clampedPct / 100);
    const isAdmin = state.user?.role === "admin";
    const backLbl = ms.returnTab === "history"
      ? `← ${tr.navHistory || "History"}`
      : ms.returnTab === "admin_history"
        ? `← ${tr.adminTabHistory || "Exam History"}`
        : tr.takeAnotherMock;

    const reviewHtml = showReview
      ? review.map((item, idx) => {
          const q = item.question;
          const rawMed = ms.info?.medium || res.medium || state.medium;
          const med = rawMed === "all" ? state.medium : rawMed;
          const { primary } = pickQuestionContent(q, med, false);
          let ansSummary = "";
          if (q.qtype === "objective") {
            ansSummary = `${["A", "B", "C", "D"][primary.correctIndex]}: ${primary.options[primary.correctIndex]}`;
          } else if (q.qtype === "true_false") {
            ansSummary = primary.correctBool ? tr.trueLabel : tr.falseLabel;
          } else if (q.qtype === "one_word" || q.qtype === "fill_blank") {
            ansSummary = primary.answer;
          } else if (q.qtype === "matching") {
            ansSummary = primary.pairs.map((p) => `${p.left} ↔ ${p.right}`).join(" | ");
          }
          const userAnsSummary = formatUserAnswerSummary(q, item.user_answer, primary, tr);
          const marksTxt = item.marks_awarded > 0 ? `+${item.marks_awarded} Mark` : (item.marks_awarded < 0 ? `${item.marks_awarded} Mark` : (item.answered ? "0 Marks" : tr.skippedLbl));
          const badgeCls = item.is_correct ? "badge-verified" : (item.answered ? "badge-rejected" : "badge-muted");
          const userAnsColor = item.is_correct ? "var(--emerald)" : (item.answered ? "var(--rose)" : "var(--text-soft)");
          const diffKey = String(q.difficulty || "medium").toLowerCase();
          const diffBadgeCls = diffKey === "easy" ? "badge-verified" : (diffKey === "hard" ? "badge-rejected" : "badge-pending");
          return `
            <div class="card" style="padding:14px">
              <div class="badge-row" style="margin-bottom:8px">
                <span class="badge badge-primary">Q${idx + 1}</span>
                <span class="badge ${badgeCls}">${escapeHtml(marksTxt)}</span>
                <span class="badge ${diffBadgeCls}">${escapeHtml(tr.difficulties[diffKey] || diffKey)}</span>
                <span class="badge badge-muted">${escapeHtml(q.topic)}</span>
              </div>
              ${q.image_data ? `<div class="q-image-box"><img src="${escapeHtml(q.image_data)}" alt="Question photo" /></div>` : ""}
              <div style="font-weight:700;font-size:0.95rem;margin-bottom:8px">${escapeHtml(primary.prompt)}</div>
              <div style="font-size:0.84rem;color:${userAnsColor};font-weight:600;margin-bottom:4px">
                ${escapeHtml(tr.yourAnswerIs)}: ${escapeHtml(userAnsSummary)}
              </div>
              <div style="font-size:0.84rem;color:var(--emerald);font-weight:700">
                ${escapeHtml(tr.correctAnswerIs)}: ${escapeHtml(ansSummary)}
              </div>
              ${primary.explanation ? `<div style="font-size:0.8rem;color:var(--text-muted);margin-top:8px;background:var(--bg-shell);padding:10px;border-radius:8px"><strong>${escapeHtml(tr.explanation)}:</strong> ${escapeHtml(primary.explanation)}</div>` : ""}
            </div>`;
        }).join("")
      : "";

    els.main.innerHTML = `
      <div class="score-banner tone-${tone}">
        <div class="score-banner-inner">
          <div class="score-ring-wrap">
            <svg viewBox="0 0 124 124" class="score-ring-svg" aria-hidden="true">
              <circle cx="62" cy="62" r="${radius}" class="score-ring-bg" />
              <circle cx="62" cy="62" r="${radius}" class="score-ring-fg" stroke-dasharray="${circ.toFixed(2)}" stroke-dashoffset="${dashOffset.toFixed(2)}" />
            </svg>
            <div class="score-ring-center">
              <strong>${pct}%</strong>
              <span>Score</span>
            </div>
          </div>
          <div class="score-banner-info">
            <div style="font-size:0.86rem;font-weight:700;opacity:0.92">${escapeHtml(tr.mockResultTitle)}</div>
            <div class="score-big">${res.score} / ${res.total_marks}</div>
            <div style="font-size:0.85rem;opacity:0.94">
              ${escapeHtml(tr.marksScored)} • ${res.negative_marks_per_wrong > 0 ? "Competitive (+1 / -1)" : "School (+1 / 0)"}${res.difficulty && res.difficulty !== "all" ? ` • ${escapeHtml(tr.difficulties[res.difficulty] || res.difficulty)}` : ""}
            </div>
            ${res.user_display_name ? `<div class="badge" style="margin-top:8px;background:rgba(255,255,255,0.22);color:#fff">👤 ${escapeHtml(res.user_display_name)}${res.user_username ? ` (@${escapeHtml(res.user_username)})` : ""}</div>` : ""}
          </div>
        </div>
        <div class="stats-row" style="margin-top:16px">
          <div class="stat-box"><span class="stat-val">${res.correct_count}</span><span class="stat-lbl">${escapeHtml(tr.correctLbl)}</span></div>
          <div class="stat-box"><span class="stat-val">${res.wrong_count}</span><span class="stat-lbl">${escapeHtml(tr.wrongLbl)}</span></div>
          <div class="stat-box"><span class="stat-val">${res.unanswered_count ?? 0}</span><span class="stat-lbl">${escapeHtml(tr.skippedLbl)}</span></div>
          <div class="stat-box"><span class="stat-val">${formatSeconds(res.time_taken_sec)}</span><span class="stat-lbl">${escapeHtml(tr.timeTakenLbl)}</span></div>
        </div>
      </div>

      <div class="btn-row">
        <button type="button" class="btn btn-emerald" style="flex:1" id="btn-toggle-review">
          ${escapeHtml(showReview ? tr.hideReviewBtnLabel : tr.reviewBtnLabel)}
        </button>
        ${isAdmin && res.mock_test_id ? `<button type="button" class="btn btn-rose" data-admin-del-history="${res.mock_test_id}" data-del-from-result="1">🗑 ${escapeHtml(tr.deleteBtn)}</button>` : ""}
        <button type="button" class="btn btn-primary" id="btn-mock-restart">${escapeHtml(backLbl)}</button>
      </div>

      ${showReview ? `
        <div class="section-header" style="margin-top:6px">
          <h3 class="section-title">${escapeHtml(tr.answerReviewTitle)}</h3>
        </div>
        <div class="cards-grid">${reviewHtml}</div>
      ` : ""}
    `;
  }

  function renderPractice() {
    const tr = t();
    const list = state.verifiedQuestions;
    const current = list[state.practiceIdx];
    const exams = orderKnownFirst(state.catalog.map((x) => x.exam_name));
    if (state.filters.examName !== "all" && !exams.includes(state.filters.examName)) {
      state.filters.examName = "all";
    }
    const qtypeOrder = ["objective", "true_false", "one_word", "fill_blank", "matching"];
    const practiceCatalogAfterExam = state.catalog.filter(
      (x) => state.filters.examName === "all" || x.exam_name === state.filters.examName
    );
    const practiceQtypes = orderKnownFirst(practiceCatalogAfterExam.map((x) => x.qtype), qtypeOrder);
    if (state.filters.qtype !== "all" && !practiceQtypes.includes(state.filters.qtype)) {
      state.filters.qtype = "all";
    }
    const practiceSubjects = orderKnownFirst(
      practiceCatalogAfterExam
        .filter((x) => state.filters.qtype === "all" || x.qtype === state.filters.qtype)
        .map((x) => x.subject),
      SUBJECT_LIST
    );
    if (state.filters.subject !== "all" && !practiceSubjects.includes(state.filters.subject)) {
      state.filters.subject = "all";
    }
    const PRACTICE_MEDIUM_LABELS = { en: "English", hi: "हिंदी (Hindi)" };
    const practiceSubjectRows = practiceCatalogAfterExam.filter(
      (x) =>
        (state.filters.qtype === "all" || x.qtype === state.filters.qtype) &&
        (state.filters.subject === "all" || x.subject === state.filters.subject)
    );
    const practiceMediums = ["en", "hi"].filter((med) =>
      practiceSubjectRows.some((row) => catalogMatchesMedium(row, med))
    );
    if (state.filters.mediumFilter !== "all" && !practiceMediums.includes(state.filters.mediumFilter)) {
      state.filters.mediumFilter = "all";
    }
    const practiceDifficulties = orderKnownFirst(
      practiceSubjectRows
        .filter((row) => state.filters.mediumFilter === "all" || catalogMatchesMedium(row, state.filters.mediumFilter))
        .map((row) => row.difficulty),
      ["easy", "medium", "hard"]
    );
    if (state.filters.difficulty !== "all" && !practiceDifficulties.includes(state.filters.difficulty)) {
      state.filters.difficulty = "all";
    }

    const filtersHtml = `
      <div class="filter-bar">
        <select class="select-sm" id="filter-exam">
          <option value="all" ${state.filters.examName === "all" ? "selected" : ""}>${escapeHtml(tr.allExamsOpt)}</option>
          ${exams.map((ex) => `<option value="${escapeHtml(ex)}" ${state.filters.examName === ex ? "selected" : ""}>${escapeHtml(ex)}</option>`).join("")}
        </select>
        <select class="select-sm" id="filter-qtype">
          <option value="all" ${state.filters.qtype === "all" ? "selected" : ""}>${escapeHtml(tr.allTypes)}</option>
          ${practiceQtypes
            .map((qt) => `<option value="${qt}" ${state.filters.qtype === qt ? "selected" : ""}>${escapeHtml(tr.qtypes[qt] || qt)}</option>`)
            .join("")}
        </select>
        <select class="select-sm" id="filter-subject">
          <option value="all" ${state.filters.subject === "all" ? "selected" : ""}>${escapeHtml(tr.subjects.all)}</option>
          ${practiceSubjects
            .map((s) => `<option value="${escapeHtml(s)}" ${state.filters.subject === s ? "selected" : ""}>${escapeHtml(formatSubjectLabel(s, tr))}</option>`)
            .join("")}
        </select>
        <select class="select-sm" id="filter-medium">
          <option value="all" ${state.filters.mediumFilter === "all" ? "selected" : ""}>${escapeHtml(tr.allMediums)}</option>
          ${practiceMediums
            .map((med) => `<option value="${med}" ${state.filters.mediumFilter === med ? "selected" : ""}>${escapeHtml(PRACTICE_MEDIUM_LABELS[med] || med.toUpperCase())}</option>`)
            .join("")}
        </select>
        <select class="select-sm" id="filter-difficulty">
          <option value="all" ${state.filters.difficulty === "all" ? "selected" : ""}>${escapeHtml(tr.difficulties.all)}</option>
          ${practiceDifficulties
            .map((d) => `<option value="${d}" ${state.filters.difficulty === d ? "selected" : ""}>${escapeHtml(tr.difficulties[d] || d)}</option>`)
            .join("")}
        </select>
      </div>`;

    const classLock = getStudentClassLock();
    const classBanner = classLock ? `<div class="info-banner" style="font-weight:700">🎓 ${escapeHtml(tr.studentClassLockedBanner || "Showing content for")} ${escapeHtml(classLock)} only</div>` : "";
    if (!current) {
      els.main.innerHTML = `${classBanner}${filtersHtml}<div class="card empty-state">${escapeHtml(tr.noQuestionsMatch)}</div>`;
      return;
    }

    els.main.innerHTML = `
      ${classBanner}
      ${filtersHtml}
      <div class="meta-line" style="padding:0 4px">
        <span><strong>${state.practiceIdx + 1}</strong> / ${list.length}</span>
        <span>✓ ${escapeHtml(tr.statuses.verified)}</span>
      </div>
      ${renderPracticeCard(current, state.practiceState, tr, state.medium, false)}
      <div class="btn-row">
        <button type="button" class="btn btn-outline" id="btn-prev-q" ${state.practiceIdx === 0 ? "disabled" : ""}>${escapeHtml(tr.prevQuestion)}</button>
        ${!state.practiceState.checked
          ? `<button type="button" class="btn btn-primary" style="flex:1" id="btn-check-q">${escapeHtml(tr.checkAnswer)}</button>`
          : `<button type="button" class="btn btn-emerald" style="flex:1" id="btn-next-q">${escapeHtml(tr.nextQuestion)} →</button>`}
      </div>
    `;
  }

  function getDynamicQuestionOptions(category = null) {
    const source = [...state.adminQueue, ...state.catalog, ...state.myQuestions];
    const catSource = category ? source.filter((q) => q.exam_category === category) : source;
    return {
      extraExams: [...new Set(catSource.map((q) => q.exam_name).filter(Boolean))],
      extraStates: [...new Set(catSource.map((q) => q.state_name).filter((s) => s && s !== "All"))],
      extraGrades: [...new Set(catSource.flatMap((q) => parseGrades(q.grade)).filter((g) => g && g !== "All"))],
      extraStreams: [...new Set(catSource.map((q) => q.stream).filter((sr) => sr && sr !== "All"))],
      extraSubjects: [...new Set(catSource.map((q) => q.subject).filter(Boolean))]
    };
  }

  function readFileAsBase64(file) {
    return file.arrayBuffer().then((buf) => {
      const bytes = new Uint8Array(buf);
      let binary = "";
      for (let i = 0; i < bytes.length; i += 8192) {
        binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
      }
      return btoa(binary);
    });
  }

  function buildExcelSummaryBanner(res) {
    const parts = [`${res.inserted || 0} added`, `${res.updated || 0} updated`];
    if (res.classes_merged) parts.push(`${res.classes_merged} class-merged`);
    if (res.duplicates_skipped) parts.push(`${res.duplicates_skipped} duplicate skipped`);
    const otherErr = Math.max(0, (res.error_count || 0) - (res.duplicates_skipped || 0));
    if (otherErr) parts.push(`${otherErr} invalid skipped`);
    const onlyDuplicates = (res.inserted || 0) === 0 && (res.updated || 0) === 0 && (res.duplicates_skipped || 0) > 0 && otherErr === 0;
    const prefix = onlyDuplicates
      ? "Duplicate check blocked upload (no changes saved): "
      : "Excel upload complete: ";
    return {
      summary: `${prefix}${parts.join(", ")}.`,
      errorCount: res.error_count || 0,
      errors: res.errors || []
    };
  }

  function renderSubmit() {
    const tr = t();
    const isAdmin = state.user.role === "admin";
    const classLock = getStudentClassLock();
    if (classLock) {
      state.submitDraft.exam_category = "school_exam";
      state.submitDraft.grade = classLock;
    }
    const dyn = getDynamicQuestionOptions(state.submitDraft.exam_category);
    els.main.innerHTML = `
      <div class="section-header">
        <h2 class="section-title">${escapeHtml(tr.submitTabTitle)}</h2>
        <span class="badge badge-primary">+1 Mark</span>
      </div>
      <div class="info-banner">${escapeHtml(tr.submitNotice)}</div>
      <div class="legal-note-inline">⚠️ ${escapeHtml(tr.copyrightUploadNotice || "Only upload original questions or content you have legal permission to share.")}</div>
      <div class="card" style="background:var(--bg-shell);margin-bottom:12px">
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;justify-content:space-between">
          <div style="font-size:0.85rem;font-weight:700">📊 Bulk Upload Questions via Excel (.xlsx)</div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
            <button type="button" class="btn btn-outline btn-sm" id="btn-user-excel-template">📄 ${escapeHtml(tr.downloadTemplateBtn)}</button>
            <label class="btn btn-primary btn-sm" style="cursor:${state.userExcelUploading ? "not-allowed" : "pointer"};opacity:${state.userExcelUploading ? "0.65" : "1"};margin:0">
              ⬆ ${escapeHtml(state.userExcelUploading ? "Checking..." : tr.uploadExcelBtn)}
              <input type="file" id="user-excel-upload" accept=".xlsx" ${state.userExcelUploading ? "disabled" : ""} style="display:none" />
            </label>
          </div>
        </div>
        ${state.userExcelBanner ? `
          <div class="${state.userExcelBanner.errorCount > 0 ? "warn-banner" : "info-banner"}" style="margin:10px 0 0">
            <div><strong>${escapeHtml(state.userExcelBanner.summary)}</strong></div>
            ${state.userExcelBanner.errors?.length ? `<div style="font-size:0.76rem;margin-top:4px">${state.userExcelBanner.errors.map((err) => escapeHtml(err)).join("<br/>")}</div>` : ""}
          </div>` : ""}
      </div>
      ${state.submitBanner ? `
        <div class="${state.submitBanner.type === "warn" ? "warn-banner" : "info-banner"}" style="margin:0 0 12px">
          <strong>${escapeHtml(state.submitBanner.message)}</strong>
        </div>` : ""}
      <div class="card">
        ${renderQuestionForm(state.submitDraft, tr, {
          isAdmin,
          allowMultiClass: !classLock,
          lockedGrade: classLock,
          showAdminPublishToggle: isAdmin,
          adminPublishChecked: isAdmin,
          submitLabel: isAdmin ? tr.verifyPublishBtn : tr.submitForReview,
          ...dyn
        })}
      </div>
    `;
  }

  function renderMine() {
    const tr = t();
    const cards = state.myQuestions.map((q) => {
      const { primary } = pickQuestionContent(q, state.medium, false);
      const statusCls = q.status === "verified" ? "badge-verified" : q.status === "rejected" ? "badge-rejected" : "badge-pending";
      const canEdit = q.status !== "verified" || state.user.role === "admin";
      return `
        <div class="card">
          <div class="badge-row">
            <span class="badge ${statusCls}">${escapeHtml(tr.statuses[q.status])}</span>
            <span class="badge badge-primary">${escapeHtml(q.exam_name)}${q.grade !== "All" ? ` • ${escapeHtml(q.grade)}` : ""}</span>
            <span class="badge badge-sky">${escapeHtml(formatSubjectLabel(q.subject, tr))}</span>
            <span class="badge badge-muted">${escapeHtml(q.topic)}</span>
            ${q.image_data ? `<span class="badge badge-pending">📷 Photo</span>` : ""}
          </div>
          ${q.image_data ? `<div class="q-image-box"><img src="${escapeHtml(q.image_data)}" alt="Question photo" /></div>` : ""}
          <p class="q-prompt" style="font-size:0.95rem">${escapeHtml(primary?.prompt || "")}</p>
          ${q.admin_note ? `<div class="warn-banner" style="margin-bottom:10px"><strong>${escapeHtml(tr.adminNoteLabel)}:</strong> ${escapeHtml(q.admin_note)}</div>` : ""}
          ${canEdit ? `
            <div class="btn-row">
              <button type="button" class="btn btn-soft btn-sm" data-edit-my="${q.id}">${escapeHtml(tr.editBtn)}</button>
              <button type="button" class="btn btn-outline btn-sm" style="color:var(--rose)" data-delete-my="${q.id}">${escapeHtml(tr.deleteBtn)}</button>
            </div>` : ""}
        </div>`;
    }).join("");

    els.main.innerHTML = `
      <div class="section-header">
        <h2 class="section-title">${escapeHtml(tr.myQuestionsTitle)}</h2>
        <span class="badge badge-muted">${state.myQuestions.length}</span>
      </div>
      ${cards ? `<div class="cards-grid">${cards}</div>` : `<div class="card empty-state">${escapeHtml(tr.noMyQuestions)}</div>`}
    `;
  }

  function renderQuestionPreviewBlocks(q, tr) {
    const blocks = [];
    if (q.image_data) {
      blocks.push(`<div class="q-image-box"><img src="${escapeHtml(q.image_data)}" alt="Photo recognition" /></div>`);
    }
    for (const [lang, label] of [["en", "EN"], ["hi", "हिंदी"], ["gu", "ગુજરાતી"]]) {
      const c = lang === "en" ? q.content_en : (lang === "hi" ? q.content_hi : q.content_gu);
      if (!c) continue;
      let detail = "";
      if (q.qtype === "objective") {
        detail = c.options.map((o, idx) => `<div style="font-size:0.82rem;${idx === c.correctIndex ? "font-weight:700;color:var(--emerald)" : ""}">${["A", "B", "C", "D"][idx]}. ${escapeHtml(o)} ${idx === c.correctIndex ? "✓" : ""}</div>`).join("");
      } else if (q.qtype === "true_false") {
        detail = `<div style="font-size:0.82rem;font-weight:700;color:var(--emerald)">✓ ${c.correctBool ? tr.trueLabel : tr.falseLabel}</div>`;
      } else if (q.qtype === "one_word" || q.qtype === "fill_blank") {
        detail = `<div style="font-size:0.82rem;font-weight:700;color:var(--emerald)">✓ ${escapeHtml(c.answer)}</div>`;
      } else if (q.qtype === "matching") {
        detail = c.pairs.map((p) => `<div style="font-size:0.8rem">${escapeHtml(p.left)} ↔ ${escapeHtml(p.right)}</div>`).join("");
      }
      blocks.push(`
        <div style="background:var(--bg-shell);border-radius:10px;padding:10px;margin-bottom:8px">
          <span class="badge badge-primary" style="margin-bottom:5px">${label}</span>
          <div style="font-weight:700;font-size:0.9rem;margin-bottom:4px">${escapeHtml(c.prompt)}</div>
          ${detail}
          ${c.explanation ? `<div style="font-size:0.78rem;color:var(--text-muted);margin-top:4px">${escapeHtml(tr.explanation)}: ${escapeHtml(c.explanation)}</div>` : ""}
        </div>`);
    }
    return blocks.join("");
  }

  function getFilteredAdminQuestions() {
    const tr = t();
    const af = state.adminFilters;
    const term = (af.search || "").trim().toLowerCase();
    return state.adminQueue.filter((q) => {
      if (state.adminSubTab !== "all" && q.status !== state.adminSubTab) return false;
      if (af.exam_category !== "all" && q.exam_category !== af.exam_category) return false;
      if (af.exam_name !== "all" && q.exam_name !== af.exam_name) return false;
      if (af.state_name !== "all" && (q.state_name || "All") !== af.state_name) return false;
      if (af.grade !== "all" && !gradeMatches(q.grade || "All", af.grade)) return false;
      if (af.stream !== "all" && (q.stream || "All") !== af.stream && (q.stream || "All") !== "All") return false;
      if (af.subject !== "all" && q.subject !== af.subject) return false;
      if (af.topic !== "all" && q.topic !== af.topic) return false;
      if (af.qtype !== "all" && q.qtype !== af.qtype) return false;
      if (af.difficulty !== "all" && q.difficulty !== af.difficulty) return false;
      if (af.medium === "en" && !q.content_en) return false;
      if (af.medium === "hi" && !q.content_hi) return false;
      if (af.medium === "gu" && !q.content_gu) return false;
      if (term) {
        const hay = [
          q.topic,
          q.exam_name,
          q.state_name,
          q.subject,
          formatSubjectLabel(q.subject, tr),
          q.grade,
          q.stream,
          q.author_name,
          q.content_en?.prompt,
          q.content_en?.explanation,
          q.content_hi?.prompt,
          q.content_gu?.prompt
        ]
          .filter(Boolean)
          .join(" ")
          .toLowerCase();
        if (!hay.includes(term)) return false;
      }
      return true;
    });
  }

  function buildAdminResultsHtml() {
    const tr = t();
    const filtered = getFilteredAdminQuestions();
    const pendingInView = filtered.filter((q) => q.status === "pending");

    const cards = filtered.map((q) => {
      const statusCls = q.status === "verified" ? "badge-verified" : q.status === "rejected" ? "badge-rejected" : "badge-pending";
      const medBadges = [q.content_en ? "EN" : null, q.content_hi ? "HI" : null, q.content_gu ? "GU" : null].filter(Boolean).join("/");
      return `
      <div class="card">
        <div class="badge-row">
          <span class="badge ${statusCls}">${escapeHtml(tr.statuses[q.status] || q.status)}</span>
          <span class="badge badge-primary">${escapeHtml(q.exam_name)}${q.grade && q.grade !== "All" ? ` • ${escapeHtml(q.grade)}` : ""}${q.stream && q.stream !== "All" ? ` (${escapeHtml(q.stream)})` : ""}</span>
          ${q.state_name && q.state_name !== "All" ? `<span class="badge badge-muted">${escapeHtml(q.state_name)}</span>` : ""}
          <span class="badge badge-sky">${escapeHtml(formatSubjectLabel(q.subject, tr))}</span>
          <span class="badge badge-muted">${escapeHtml(q.topic)}</span>
          <span class="badge badge-muted">${escapeHtml(tr.qtypes[q.qtype] || q.qtype)}</span>
          <span class="badge badge-muted">${escapeHtml(tr.difficulties[q.difficulty] || q.difficulty)} • ${escapeHtml(medBadges)}</span>
          <span class="badge badge-muted">${escapeHtml(tr.submittedBy)}: ${escapeHtml(q.author_name)}</span>
        </div>
        ${renderQuestionPreviewBlocks(q, tr)}
        ${q.admin_note ? `<div class="warn-banner" style="margin-bottom:8px"><strong>${escapeHtml(tr.adminNoteLabel)}:</strong> ${escapeHtml(q.admin_note)}</div>` : ""}
        <div class="btn-row">
          ${q.status !== "verified" ? `<button type="button" class="btn btn-emerald btn-sm" style="flex:1" data-admin-verify="${q.id}">${escapeHtml(tr.verifyPublishBtn)}</button>` : ""}
          <button type="button" class="btn btn-soft btn-sm" data-admin-edit-verify="${q.id}">${escapeHtml(q.status === "verified" ? tr.editBtn : tr.editVerifyBtn)}</button>
          ${q.status !== "rejected" ? `<button type="button" class="btn btn-outline btn-sm" style="color:var(--amber)" data-admin-reject="${q.id}">${escapeHtml(tr.rejectBtn)}</button>` : ""}
          <button type="button" class="btn btn-rose btn-sm" data-admin-del-q="${q.id}">${escapeHtml(tr.deleteBtn)}</button>
        </div>
      </div>`;
    }).join("");

    return `
      <div class="section-header" style="margin:2px 0;gap:8px;flex-wrap:wrap">
        <span style="font-size:0.84rem;color:var(--text-muted);font-weight:600">
          ${escapeHtml(tr.showingQuestionsLbl)} <strong>${filtered.length}</strong> / ${state.adminQueue.length}
        </span>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          ${pendingInView.length > 0 ? `
            <button type="button" class="btn btn-emerald btn-sm" id="btn-admin-verify-shown">
              ✓ ${escapeHtml(tr.verifyAllShownBtn)} (${pendingInView.length})
            </button>` : ""}
          ${filtered.length > 0 ? `
            <button type="button" class="btn btn-rose btn-sm" id="btn-admin-delete-filtered">
              🗑 ${escapeHtml(tr.deleteFilteredBtn)} (${filtered.length})
            </button>` : ""}
        </div>
      </div>
      ${cards ? `<div class="cards-grid">${cards}</div>` : `<div class="card empty-state">${escapeHtml(tr.noQueueItems)}</div>`}
    `;
  }

  function renderAdmin() {
    const tr = t();
    if (state.user?.role !== "admin") {
      state.tab = "mock";
      renderMock();
      return;
    }

    const sectionTabs = `
      <div class="section-header">
        <h2 class="section-title">${escapeHtml(tr.adminPanelTitle)}</h2>
      </div>
      <div class="seg-tabs">
        <button type="button" class="seg-tab ${state.adminSection === "questions" ? "active" : ""}" data-admin-sec="questions">${escapeHtml(tr.adminTabQuestions)} (${state.adminQueue.length})</button>
        <button type="button" class="seg-tab ${state.adminSection === "users" ? "active" : ""}" data-admin-sec="users">${escapeHtml(tr.adminTabUsers)} (${state.adminUsers.length})</button>
        <button type="button" class="seg-tab ${state.adminSection === "history" ? "active" : ""}" data-admin-sec="history">${escapeHtml(tr.adminTabHistory || "Exam History")} (${state.adminHistory.length})</button>
      </div>`;

    const ephemeralWarningHtml = state.serverInfo && state.serverInfo.db_persistent === false
      ? `<div class="warn-banner" style="margin:0 0 12px">
          <strong>⚠️ Temporary Database Active (${escapeHtml(String(state.serverInfo.db_backend || "sqlite").toUpperCase())})</strong><br/>
          Uploaded data is stored on temporary server disk and will be <strong>automatically erased</strong> when the server sleeps or restarts.
          Configure a persistent <strong>PostgreSQL (<code>DATABASE_URL</code>)</strong> or <strong>MySQL (<code>MYSQL_URL</code>)</strong> database in your hosting Environment Variables, and use <strong>Export All (.xlsx)</strong> to keep a backup.
        </div>`
      : "";

    if (state.adminSection === "users") {
      const formatBlockedUntil = (raw) => {
        if (!raw) return "";
        const iso = String(raw).includes("T") ? String(raw) : String(raw).replace(" ", "T") + "Z";
        const dt = new Date(iso);
        return Number.isNaN(dt.getTime()) ? String(raw) : dt.toLocaleString();
      };
      const buildAdminUsersGridHtml = () => {
        const q = (state.adminUserSearch || "").trim().toLowerCase();
        const fMode = state.adminUserFilter || "all";
        const filtered = state.adminUsers.filter((u) => {
          const isBlocked = !u.is_active || Boolean(u.blocked_until);
          if (fMode === "active" && isBlocked) return false;
          if (fMode === "blocked" && !isBlocked) return false;
          if (fMode === "student" && (u.role !== "student" || (u.user_category || "student") === "teacher")) return false;
          if (fMode === "teacher" && (u.role !== "student" || (u.user_category || "student") !== "teacher")) return false;
          if (fMode === "admin" && u.role !== "admin") return false;
          if (!q) return true;
          return [
            u.display_name,
            u.first_name,
            u.surname,
            u.username,
            u.mobile_number,
            u.email,
            u.city,
            u.district,
            u.state_name,
            u.role,
            u.user_category,
            u.student_class
          ]
            .filter(Boolean)
            .some((v) => String(v).toLowerCase().includes(q));
        });
        if (!filtered.length) {
          return `<div class="card empty-state" style="padding:20px">No matching users found.</div>`;
        }
        return filtered.map((u) => {
          const isSelf = u.id === state.user.id;
          const isTempBlocked = Boolean(u.blocked_until);
          const isBlocked = !u.is_active || isTempBlocked;
          const statusCls = isTempBlocked ? "badge-pending" : isBlocked ? "badge-rejected" : "badge-verified";
          const statusLbl = isTempBlocked ? tr.tempBlockedBadge : isBlocked ? tr.blockedBadge : tr.activeBadge;
          return `
            <div class="card">
              <div class="section-header" style="margin-bottom:6px">
                <div>
                  <strong>${escapeHtml(u.display_name)}</strong>
                  <span style="font-size:0.78rem;color:var(--text-soft)">@${escapeHtml(u.username)}</span>
                </div>
                <div style="display:flex;gap:4px;flex-wrap:wrap">
                  <span class="badge ${u.role === "admin" ? "badge-primary" : ((u.user_category || "student") === "teacher" ? "badge-verified" : "badge-sky")}">${escapeHtml(formatUserCategoryBadge(u))}</span>
                  <span class="badge ${statusCls}">${escapeHtml(statusLbl)}</span>
                </div>
              </div>
              <div class="meta-line" style="margin-bottom:8px">
                <span>📱 ${escapeHtml(u.mobile_number || "—")}</span>
                ${u.email ? `<span>📧 ${escapeHtml(u.email)}</span>` : ""}
                ${u.city || u.district || u.state_name ? `<span>📍 ${escapeHtml([u.city, u.district, u.state_name].filter(Boolean).join(", "))}</span>` : ""}
                <span>${escapeHtml(u.preferred_medium.toUpperCase())}</span>
                ${typeof u.questions_count === "number" ? `<span>📝 ${u.questions_count} Qs</span>` : ""}
                ${typeof u.mock_tests_count === "number" ? `<span>🎯 ${u.mock_tests_count} Tests</span>` : ""}
              </div>
              ${isBlocked ? `
                <div class="warn-banner" style="margin:0 0 10px;padding:7px 10px;font-size:0.78rem">
                  ${isTempBlocked ? `<div><strong>Until:</strong> ${escapeHtml(formatBlockedUntil(u.blocked_until))}</div>` : `<div><strong>Status:</strong> Indefinitely blocked</div>`}
                  ${u.block_reason ? `<div><strong>Reason:</strong> ${escapeHtml(u.block_reason)}</div>` : ""}
                </div>` : ""}
              ${!isSelf ? `
                <div class="btn-row">
                  ${isBlocked ? `
                    <button type="button" class="btn btn-emerald btn-sm" data-admin-unblock-user="${u.id}">
                      ${escapeHtml(tr.unblockBtn)}
                    </button>
                    <button type="button" class="btn btn-outline btn-sm" data-admin-block-user="${u.id}">
                      ⏳ ${escapeHtml(tr.tempBlockBtn)}
                    </button>` : `
                    <button type="button" class="btn btn-outline btn-sm" data-admin-block-user="${u.id}">
                      ⏳ ${escapeHtml(tr.tempBlockBtn)}
                    </button>`}
                  <button type="button" class="btn btn-outline btn-sm" data-admin-user-history="${u.id}">📊 ${escapeHtml(tr.historyBtnLabel || "History")}</button>
                  <button type="button" class="btn btn-soft btn-sm" data-admin-reset-pw="${u.id}">🔑 ${escapeHtml(tr.resetUserPwBtn)}</button>
                  <button type="button" class="btn btn-soft btn-sm" data-admin-edit-user="${u.id}">${escapeHtml(tr.editBtn)}</button>
                  <button type="button" class="btn btn-rose btn-sm" data-admin-del-user="${u.id}">${escapeHtml(tr.deleteBtn)}</button>
                </div>` : `
                <div class="btn-row" style="align-items:center">
                  <button type="button" class="btn btn-outline btn-sm" data-admin-user-history="${u.id}">📊 ${escapeHtml(tr.historyBtnLabel || "History")}</button>
                  <button type="button" class="btn btn-soft btn-sm" data-admin-reset-pw="${u.id}">🔑 ${escapeHtml(tr.resetUserPwBtn)}</button>
                  <span style="font-size:0.75rem;color:var(--text-soft)">Current logged-in Admin</span>
                </div>`}
            </div>`;
        }).join("");
      };

      const activeCount = state.adminUsers.filter((u) => u.is_active && !u.blocked_until).length;
      const blockedCount = state.adminUsers.length - activeCount;
      const studentCount = state.adminUsers.filter((u) => u.role === "student" && (u.user_category || "student") !== "teacher").length;
      const teacherCount = state.adminUsers.filter((u) => u.role === "student" && (u.user_category || "student") === "teacher").length;
      const adminCount = state.adminUsers.filter((u) => u.role === "admin").length;
      const uf = state.adminUserFilter || "all";

      els.main.innerHTML = `
        ${sectionTabs}
        ${ephemeralWarningHtml}
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;justify-content:space-between">
          <button type="button" class="btn btn-primary" id="btn-admin-add-user">${escapeHtml(tr.adminAddUserBtn)}</button>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <span class="badge badge-verified">${escapeHtml(tr.activeBadge)}: ${activeCount}</span>
            <span class="badge badge-rejected">${escapeHtml(tr.blockedBadge)}: ${blockedCount}</span>
          </div>
        </div>
        <div class="seg-tabs" style="margin-top:8px">
          <button type="button" class="seg-tab ${uf === "all" ? "active" : ""}" data-admin-user-filter="all">${escapeHtml(tr.userFilterAll)} (${state.adminUsers.length})</button>
          <button type="button" class="seg-tab ${uf === "active" ? "active" : ""}" data-admin-user-filter="active">${escapeHtml(tr.userFilterActive)} (${activeCount})</button>
          <button type="button" class="seg-tab ${uf === "blocked" ? "active" : ""}" data-admin-user-filter="blocked">${escapeHtml(tr.userFilterBlocked)} (${blockedCount})</button>
          <button type="button" class="seg-tab ${uf === "student" ? "active" : ""}" data-admin-user-filter="student">${escapeHtml(tr.userFilterStudents)} (${studentCount})</button>
          <button type="button" class="seg-tab ${uf === "teacher" ? "active" : ""}" data-admin-user-filter="teacher">${escapeHtml(tr.userFilterTeachers || "Teachers")} (${teacherCount})</button>
          <button type="button" class="seg-tab ${uf === "admin" ? "active" : ""}" data-admin-user-filter="admin">${escapeHtml(tr.userFilterAdmins)} (${adminCount})</button>
        </div>
        <div class="card admin-filter-card">
          <input type="search" class="input" id="admin-user-search" value="${escapeHtml(state.adminUserSearch || "")}" placeholder="${escapeHtml(tr.userSearchPlaceholder)}" />
        </div>
        <div class="cards-grid" id="admin-users-grid">${buildAdminUsersGridHtml()}</div>
      `;
      state._rebuildAdminUsersGrid = buildAdminUsersGridHtml;
      return;
    }

    if (state.adminSection === "history") {
      const hf = state.adminHistoryFilters;
      const getFilteredAdminHistory = () => {
        const q = (hf.search || "").trim().toLowerCase();
        return state.adminHistory.filter((h) => {
          if (hf.user_id !== "all" && String(h.user_id) !== String(hf.user_id)) return false;
          if (hf.exam_category !== "all" && h.exam_category !== hf.exam_category) return false;
          if (!q) return true;
          return [
            h.user_display_name,
            h.user_username,
            h.exam_name,
            h.subject,
            h.topic,
            h.state_name,
            h.grade,
            h.stream,
            h.medium,
            h.difficulty
          ]
            .filter(Boolean)
            .some((v) => String(v).toLowerCase().includes(q));
        });
      };
      state._getFilteredAdminHistory = getFilteredAdminHistory;

      const buildAdminHistoryHtml = () => {
        const filtered = getFilteredAdminHistory();
        const sumScore = filtered.reduce((acc, r) => acc + Number(r.score || 0), 0);
        const sumMarks = filtered.reduce((acc, r) => acc + Number(r.total_marks || 0), 0);
        const overallPct = sumMarks > 0 ? Math.round((sumScore / sumMarks) * 1000) / 10 : 0;
        const avgPct = filtered.length
          ? Math.round((filtered.reduce((acc, r) => acc + Number(r.percentage || 0), 0) / filtered.length) * 10) / 10
          : 0;
        const bestPct = filtered.length
          ? Math.max(...filtered.map((r) => Number(r.percentage || 0)))
          : 0;
        const uniqStudents = new Set(filtered.map((r) => r.user_id).filter((v) => v !== null && v !== undefined)).size;
        const totalTime = filtered.reduce((acc, r) => acc + Number(r.time_taken_sec || 0), 0);

        const cards = filtered.length
          ? `<div class="cards-grid">${filtered.map((h) => renderHistoryRecordCard(h, tr, { showUser: true })).join("")}</div>`
          : `<div class="card empty-state" style="padding:24px">${escapeHtml(tr.noMockHistory)}</div>`;

        return `
          <div class="kpi-grid">
            <div class="kpi-card">
              <span class="kpi-icon" style="background:var(--primary-soft);color:var(--primary)">🎯</span>
              <div><strong>${filtered.length}</strong><span>${escapeHtml(tr.statTests)}</span></div>
            </div>
            <div class="kpi-card">
              <span class="kpi-icon" style="background:var(--sky-soft);color:var(--sky)">👥</span>
              <div><strong>${uniqStudents}</strong><span>${escapeHtml(tr.studentsTestedLbl || "Students")}</span></div>
            </div>
            <div class="kpi-card">
              <span class="kpi-icon" style="background:var(--emerald-soft);color:var(--emerald)">📈</span>
              <div><strong>${overallPct}%</strong><span>${escapeHtml(tr.statOverallPct)}</span></div>
            </div>
            <div class="kpi-card">
              <span class="kpi-icon" style="background:var(--violet-soft);color:var(--violet)">📊</span>
              <div><strong>${avgPct}%</strong><span>${escapeHtml(tr.avgPctLbl)}</span></div>
            </div>
            <div class="kpi-card">
              <span class="kpi-icon" style="background:var(--amber-soft);color:var(--amber)">⭐</span>
              <div><strong>${bestPct}%</strong><span>${escapeHtml(tr.bestPctLbl || "Best %")}</span></div>
            </div>
            <div class="kpi-card">
              <span class="kpi-icon" style="background:var(--bg-muted);color:var(--text-muted)">⏱</span>
              <div><strong>${formatSeconds(totalTime)}</strong><span>${escapeHtml(tr.totalTimeLbl || "Total Time")}</span></div>
            </div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;justify-content:space-between">
            <span style="font-size:0.82rem;color:var(--text-muted);font-weight:700">${escapeHtml(tr.showingQuestionsLbl)} ${filtered.length} / ${state.adminHistory.length}</span>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button type="button" class="btn btn-outline btn-sm" style="color:var(--rose);border-color:rgba(225,29,72,0.35)" id="btn-admin-del-history-filtered" ${filtered.length === 0 ? "disabled" : ""}>🗑 ${escapeHtml(tr.deleteHistoryFilteredBtn || "Delete Filtered History")} (${filtered.length})</button>
              <button type="button" class="btn btn-rose btn-sm" id="btn-admin-del-history-all" ${state.adminHistory.length === 0 ? "disabled" : ""}>🗑 ${escapeHtml(tr.deleteHistoryAllBtn || "Delete All History")} (${state.adminHistory.length})</button>
            </div>
          </div>
          ${cards}
        `;
      };
      state._rebuildAdminHistoryArea = buildAdminHistoryHtml;

      els.main.innerHTML = `
        ${sectionTabs}
        ${ephemeralWarningHtml}
        <div class="info-banner">🛡️ ${escapeHtml(tr.adminHistoryNote || "Only Admin can permanently delete exam history records.")}</div>
        <div class="card admin-filter-card">
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
            <input type="search" class="input" id="admin-history-search" style="flex:1;min-width:210px" value="${escapeHtml(hf.search)}" placeholder="${escapeHtml(tr.adminHistorySearchPlaceholder || "Search student, @username, exam, subject, topic...")}" />
            <select class="select-sm" id="admin-history-user">
              <option value="all" ${hf.user_id === "all" ? "selected" : ""}>${escapeHtml(tr.allUsersOpt || "All Users")}</option>
              ${state.adminUsers.map((u) => `<option value="${u.id}" ${String(hf.user_id) === String(u.id) ? "selected" : ""}>${escapeHtml(u.display_name)} (@${escapeHtml(u.username)})</option>`).join("")}
            </select>
            <select class="select-sm" id="admin-history-cat">
              <option value="all" ${hf.exam_category === "all" ? "selected" : ""}>${escapeHtml(tr.allCategoriesOpt)}</option>
              <option value="competitive" ${hf.exam_category === "competitive" ? "selected" : ""}>${escapeHtml(tr.examCategories.competitive)}</option>
              <option value="school_exam" ${hf.exam_category === "school_exam" ? "selected" : ""}>${escapeHtml(tr.examCategories.school_exam)}</option>
            </select>
            <button type="button" class="btn btn-outline btn-sm" id="btn-admin-history-clear">${escapeHtml(tr.clearFiltersBtn)}</button>
          </div>
        </div>
        <div id="admin-history-area" style="display:flex;flex-direction:column;gap:14px">${buildAdminHistoryHtml()}</div>
      `;
      return;
    }

    const statusCounts = {
      all: state.adminQueue.length,
      pending: state.adminQueue.filter((q) => q.status === "pending").length,
      verified: state.adminQueue.filter((q) => q.status === "verified").length,
      rejected: state.adminQueue.filter((q) => q.status === "rejected").length
    };

    const af = state.adminFilters;
    const adminCatRows = state.adminQueue.filter((q) => af.exam_category === "all" || q.exam_category === af.exam_category);
    const allExamOpts = orderKnownFirst(adminCatRows.map((q) => q.exam_name));
    if (af.exam_name !== "all" && !allExamOpts.includes(af.exam_name)) af.exam_name = "all";

    const adminExamRows = adminCatRows.filter((q) => af.exam_name === "all" || q.exam_name === af.exam_name);
    const allStateOpts = orderKnownFirst(adminExamRows.map((q) => q.state_name).filter((s) => s && s !== "All"));
    if (af.state_name !== "all" && !allStateOpts.includes(af.state_name)) af.state_name = "all";

    const allGradeOpts = orderKnownFirst(
      adminExamRows.flatMap((q) => parseGrades(q.grade)).filter((g) => g && g !== "All"),
      SCHOOL_CLASSES
    );
    if (af.grade !== "all" && !allGradeOpts.includes(af.grade)) af.grade = "all";

    const adminGradeRows = adminExamRows.filter(
      (q) => (af.state_name === "all" || (q.state_name || "All") === af.state_name) && (af.grade === "all" || gradeMatches(q.grade || "All", af.grade))
    );
    const allStreamOpts = orderKnownFirst(
      adminGradeRows.map((q) => q.stream).filter((sr) => sr && sr !== "All"),
      SCHOOL_STREAMS
    );
    if (af.stream !== "all" && !allStreamOpts.includes(af.stream)) af.stream = "all";

    const adminStreamRows = adminGradeRows.filter(
      (q) => af.stream === "all" || (q.stream || "All") === af.stream || (q.stream || "All") === "All"
    );
    const allSubjectOpts = orderKnownFirst(adminStreamRows.map((q) => q.subject), SUBJECT_LIST);
    if (af.subject !== "all" && !allSubjectOpts.includes(af.subject)) af.subject = "all";

    const adminSubjectRows = adminStreamRows.filter((q) => af.subject === "all" || q.subject === af.subject);
    const allMediumOpts = ["en", "hi"].filter((m) =>
      adminSubjectRows.some((q) => (m === "en" && q.content_en) || (m === "hi" && q.content_hi))
    );
    if (af.medium !== "all" && !allMediumOpts.includes(af.medium)) af.medium = "all";

    const adminMediumRows = adminSubjectRows.filter(
      (q) =>
        af.medium === "all" ||
        (af.medium === "en" && q.content_en) ||
        (af.medium === "hi" && q.content_hi)
    );
    const allTopicOpts = orderKnownFirst(adminMediumRows.map((q) => q.topic));
    if (af.topic !== "all" && !allTopicOpts.includes(af.topic)) af.topic = "all";

    const adminTopicRows = adminMediumRows.filter((q) => af.topic === "all" || q.topic === af.topic);
    const allQtypeOpts = orderKnownFirst(
      adminTopicRows.map((q) => q.qtype),
      ["objective", "true_false", "one_word", "fill_blank", "matching"]
    );
    if (af.qtype !== "all" && !allQtypeOpts.includes(af.qtype)) af.qtype = "all";

    const allDifficultyOpts = orderKnownFirst(
      adminTopicRows.filter((q) => af.qtype === "all" || q.qtype === af.qtype).map((q) => q.difficulty),
      ["easy", "medium", "hard"]
    );
    if (af.difficulty !== "all" && !allDifficultyOpts.includes(af.difficulty)) af.difficulty = "all";

    const filterCardHtml = `
      <div class="card admin-filter-card">
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <strong style="font-size:0.84rem;color:var(--text-muted)">🔍 ${escapeHtml(tr.filterDbTitle)}</strong>
          <input type="search" class="input" id="admin-filter-search" style="flex:1;min-width:210px" value="${escapeHtml(af.search)}" placeholder="${escapeHtml(tr.adminSearchPlaceholder)}" />
          <button type="button" class="btn btn-outline btn-sm" id="btn-admin-clear-filters">${escapeHtml(tr.clearFiltersBtn)}</button>
        </div>
        <div class="admin-filter-grid">
          <select class="select-sm" data-admin-filter="exam_category">
            <option value="all" ${af.exam_category === "all" ? "selected" : ""}>${escapeHtml(tr.allCategoriesOpt)}</option>
            <option value="competitive" ${af.exam_category === "competitive" ? "selected" : ""}>${escapeHtml(tr.examCategories.competitive)}</option>
            <option value="school_exam" ${af.exam_category === "school_exam" ? "selected" : ""}>${escapeHtml(tr.examCategories.school_exam)}</option>
          </select>
          <select class="select-sm" data-admin-filter="exam_name">
            <option value="all" ${af.exam_name === "all" ? "selected" : ""}>${escapeHtml(tr.allExamsOpt)}</option>
            ${allExamOpts.map((ex) => `<option value="${escapeHtml(ex)}" ${af.exam_name === ex ? "selected" : ""}>${escapeHtml(ex)}</option>`).join("")}
          </select>
          <select class="select-sm" data-admin-filter="state_name">
            <option value="all" ${af.state_name === "all" ? "selected" : ""}>${escapeHtml(tr.allStatesOpt)}</option>
            ${allStateOpts.map((st) => `<option value="${escapeHtml(st)}" ${af.state_name === st ? "selected" : ""}>${escapeHtml(st)}</option>`).join("")}
          </select>
          <select class="select-sm" data-admin-filter="grade">
            <option value="all" ${af.grade === "all" ? "selected" : ""}>${escapeHtml(tr.allClassesOpt)}</option>
            ${allGradeOpts.map((g) => `<option value="${escapeHtml(g)}" ${af.grade === g ? "selected" : ""}>${escapeHtml(g)}</option>`).join("")}
          </select>
          <select class="select-sm" data-admin-filter="stream">
            <option value="all" ${af.stream === "all" ? "selected" : ""}>${escapeHtml(tr.allStreamsOpt)}</option>
            ${allStreamOpts.map((sr) => `<option value="${escapeHtml(sr)}" ${af.stream === sr ? "selected" : ""}>${escapeHtml(sr)}</option>`).join("")}
          </select>
          <select class="select-sm" data-admin-filter="medium">
            <option value="all" ${af.medium === "all" ? "selected" : ""}>${escapeHtml(tr.allMediums)}</option>
            ${allMediumOpts
              .map((m) => `<option value="${m}" ${af.medium === m ? "selected" : ""}>${m === "en" ? "EN" : "हिंदी (HI)"}</option>`)
              .join("")}
          </select>
          <select class="select-sm" data-admin-filter="subject">
            <option value="all" ${af.subject === "all" ? "selected" : ""}>${escapeHtml(tr.subjects.all)}</option>
            ${allSubjectOpts.map((s) => `<option value="${escapeHtml(s)}" ${af.subject === s ? "selected" : ""}>${escapeHtml(formatSubjectLabel(s, tr))}</option>`).join("")}
          </select>
          <select class="select-sm" data-admin-filter="topic">
            <option value="all" ${af.topic === "all" ? "selected" : ""}>${escapeHtml(tr.allTopicsOpt)}</option>
            ${allTopicOpts.map((tp) => `<option value="${escapeHtml(tp)}" ${af.topic === tp ? "selected" : ""}>${escapeHtml(tp)}</option>`).join("")}
          </select>
          <select class="select-sm" data-admin-filter="qtype">
            <option value="all" ${af.qtype === "all" ? "selected" : ""}>${escapeHtml(tr.allTypes)}</option>
            ${allQtypeOpts
              .map((qt) => `<option value="${qt}" ${af.qtype === qt ? "selected" : ""}>${escapeHtml(tr.qtypes[qt] || qt)}</option>`)
              .join("")}
          </select>
          <select class="select-sm" data-admin-filter="difficulty">
            <option value="all" ${af.difficulty === "all" ? "selected" : ""}>${escapeHtml(tr.difficulties.all)}</option>
            ${allDifficultyOpts
              .map((d) => `<option value="${d}" ${af.difficulty === d ? "selected" : ""}>${escapeHtml(tr.difficulties[d] || d)}</option>`)
              .join("")}
          </select>
        </div>
      </div>`;

    const excelBarHtml = `
      <div class="card admin-filter-card" style="background:var(--bg-shell)">
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <button type="button" class="btn btn-soft btn-sm" id="btn-admin-export-all">⬇ ${escapeHtml(tr.exportAllExcelBtn)}</button>
          <button type="button" class="btn btn-soft btn-sm" id="btn-admin-export-filtered">⬇ ${escapeHtml(tr.exportFilteredExcelBtn)}</button>
          <button type="button" class="btn btn-outline btn-sm" id="btn-admin-excel-template">📄 ${escapeHtml(tr.downloadTemplateBtn)}</button>
          <button type="button" class="btn btn-rose btn-sm" id="btn-admin-delete-all" ${state.adminQueue.length === 0 ? "disabled" : ""}>🗑 ${escapeHtml(tr.deleteAllRecordsBtn)} (${state.adminQueue.length})</button>
          <div style="display:flex;gap:6px;align-items:center;margin-left:auto;flex-wrap:wrap">
            <span style="font-size:0.78rem;color:var(--text-muted);font-weight:600">${escapeHtml(tr.excelImportDefaultLbl)}</span>
            <select class="select-sm" id="admin-excel-default-status">
              <option value="verified" ${state.adminExcelDefaultStatus === "verified" ? "selected" : ""}>${escapeHtml(tr.statuses.verified)}</option>
              <option value="pending" ${state.adminExcelDefaultStatus === "pending" ? "selected" : ""}>${escapeHtml(tr.statuses.pending)}</option>
            </select>
            <label class="btn btn-primary btn-sm" style="cursor:${state.adminExcelUploading ? "not-allowed" : "pointer"};opacity:${state.adminExcelUploading ? "0.65" : "1"};margin:0">
              ⬆ ${escapeHtml(state.adminExcelUploading ? "Checking..." : tr.uploadExcelBtn)}
              <input type="file" id="admin-excel-upload" accept=".xlsx" ${state.adminExcelUploading ? "disabled" : ""} style="display:none" />
            </label>
          </div>
        </div>
        ${state.adminExcelBanner ? `
          <div class="${state.adminExcelBanner.errorCount > 0 ? "warn-banner" : "info-banner"}" style="margin:0">
            <div><strong>${escapeHtml(state.adminExcelBanner.summary)}</strong></div>
            ${state.adminExcelBanner.errors?.length ? `<div style="font-size:0.76rem;margin-top:4px">${state.adminExcelBanner.errors.map((err) => escapeHtml(err)).join("<br/>")}</div>` : ""}
          </div>` : ""}
      </div>`;

    els.main.innerHTML = `
      ${sectionTabs}
      ${ephemeralWarningHtml}
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
        <button type="button" class="btn btn-primary" id="btn-admin-add-q">${escapeHtml(tr.adminAddQuestionBtn)}</button>
        <button type="button" class="btn btn-outline" id="btn-admin-rename-field" ${state.adminQueue.length === 0 ? "disabled" : ""}>✎ Rename / Replace Field</button>
      </div>
      ${excelBarHtml}
      <div class="seg-tabs">
        ${["all", "pending", "verified", "rejected"]
          .map((st) => {
            const lbl = st === "all" ? tr.tabAll : st === "pending" ? tr.tabPending : st === "verified" ? tr.tabVerified : tr.tabRejected;
            return `<button type="button" class="seg-tab ${state.adminSubTab === st ? "active" : ""}" data-admin-sub="${st}">${escapeHtml(lbl)} (${statusCounts[st]})</button>`;
          })
          .join("")}
      </div>
      ${filterCardHtml}
      <div id="admin-results-area">${buildAdminResultsHtml()}</div>
    `;
  }

  function renderFooter() {
    if (!els.footer) return;
    const tr = t();
    els.footer.innerHTML = `
      <p class="footer-disclaimer-text">${escapeHtml(tr.disclaimerShortNotice || "Disclaimer: svlexamsaathi is an independent private educational platform and is not affiliated with any government body or exam board.")}</p>
      <div class="footer-links">
        <a href="disclaimer.html" target="_blank" rel="noopener">${escapeHtml(tr.disclaimerLink || "Disclaimer")}</a>
        <span class="footer-sep" aria-hidden="true">|</span>
        <a href="privacy-policy.html" target="_blank" rel="noopener">${escapeHtml(tr.privacyLink)}</a>
        <span class="footer-sep" aria-hidden="true">|</span>
        <span>&copy; 2026 svlexamsaathi</span>
      </div>
    `;
  }

  function render() {
    renderHeader();
    renderNavBars();
    renderFooter();
    if (!state.user) {
      renderWelcome();
      return;
    }
    if (state.tab === "mock") renderMock();
    else if (state.tab === "practice") renderPractice();
    else if (state.tab === "history") renderHistory();
    else if (state.tab === "submit") renderSubmit();
    else if (state.tab === "mine") renderMine();
    else if (state.tab === "admin") renderAdmin();
    else renderMock();
  }

  // ---- Modals ----
  function openModal(html) {
    els.modalSheet.innerHTML = html;
    els.modalBackdrop.classList.remove("hidden");
  }

  function closeModal() {
    els.modalBackdrop.classList.add("hidden");
    els.modalSheet.innerHTML = "";
  }

  function openAdminRenameFieldModal(initialField = "subject") {
    const tr = t();
    const fieldOptions = [
      { key: "subject", label: "Subject" },
      { key: "exam_name", label: "Exam / Board" },
      { key: "topic", label: "Topic / Chapter" },
      { key: "state_name", label: "State" },
      { key: "grade", label: "Class / Grade" },
      { key: "stream", label: "Stream" }
    ];

    let selectedField = initialField;
    let selectedValues = new Set();

    function getCountsForField(fieldKey) {
      const counts = new Map();
      for (const q of state.adminQueue) {
        const val = String(q[fieldKey] || "").trim();
        if (!val) continue;
        counts.set(val, (counts.get(val) || 0) + 1);
      }
      return Array.from(counts.entries()).sort((a, b) => a[0].localeCompare(b[0]));
    }

    function displayValueLabel(fieldKey, val) {
      return fieldKey === "subject" ? formatSubjectLabel(val, tr) : val;
    }

    function renderRenameContent() {
      const entries = getCountsForField(selectedField);
      const listHtml = entries.length
        ? entries
            .map(([val, cnt]) => {
              const checked = selectedValues.has(val) ? "checked" : "";
              const label = displayValueLabel(selectedField, val);
              const subNote = label !== val ? ` <span style="color:var(--text-soft);font-size:0.74rem">(${escapeHtml(val)})</span>` : "";
              return `
                <label style="display:flex;align-items:center;gap:8px;padding:7px 10px;border:1px solid var(--border);border-radius:10px;cursor:pointer;background:${checked ? "var(--primary-soft)" : "#fff"}">
                  <input type="checkbox" class="rename-val-cb" value="${escapeHtml(val)}" ${checked} />
                  <span style="flex:1;font-size:0.86rem;font-weight:600">${escapeHtml(label)}${subNote}</span>
                  <span class="badge badge-muted">${cnt}</span>
                </label>`;
            })
            .join("")
        : `<div style="color:var(--text-muted);font-size:0.84rem;padding:8px">No values found in this field.</div>`;

      openModal(`
        <div class="section-header">
          <h3 class="section-title">Rename / Replace Field</h3>
          <button type="button" class="btn btn-outline btn-sm" id="modal-close">✕</button>
        </div>
        <p style="margin:0 0 12px;color:var(--text-muted);font-size:0.83rem">
          Merge or rename one or more existing values across all matching questions in the database.
        </p>
        <div class="form-group">
          <label class="form-label" for="rename-field-select">Field to Edit</label>
          <select id="rename-field-select" class="input-control">
            ${fieldOptions.map((f) => `<option value="${f.key}" ${f.key === selectedField ? "selected" : ""}>${escapeHtml(f.label)}</option>`).join("")}
          </select>
        </div>
        <div class="form-group">
          <label class="form-label">Select Existing Value(s) to Replace</label>
          <div style="display:flex;flex-direction:column;gap:6px;max-height:220px;overflow-y:auto;padding:2px">
            ${listHtml}
          </div>
        </div>
        <div class="form-group">
          <label class="form-label" for="rename-custom-from">Or type extra value(s) (comma-separated, optional)</label>
          <input type="text" id="rename-custom-from" class="input-control" placeholder="e.g. Mutual Fund Distributors, V a" />
        </div>
        <div class="form-group">
          <label class="form-label" for="rename-to-value">Replace With (New Value)</label>
          <input type="text" id="rename-to-value" class="input-control" placeholder="e.g. V-A" />
        </div>
        <div id="rename-summary-note" class="info-banner" style="margin:8px 0 12px;font-size:0.82rem">
          Select value(s) and enter the new value to update.
        </div>
        <div style="display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap">
          <button type="button" class="btn btn-outline" id="btn-rename-cancel">Cancel</button>
          <button type="button" class="btn btn-primary" id="btn-rename-apply">Replace in Database</button>
        </div>
      `);

      const summaryEl = document.getElementById("rename-summary-note");
      const updateSummary = () => {
        const countMap = new Map(entries);
        let total = 0;
        selectedValues.forEach((v) => { total += countMap.get(v) || 0; });
        const customRaw = (document.getElementById("rename-custom-from")?.value || "").trim();
        const toVal = (document.getElementById("rename-to-value")?.value || "").trim();
        if (selectedValues.size === 0 && !customRaw) {
          summaryEl.textContent = "Select value(s) and enter the new value to update.";
        } else {
          summaryEl.textContent = `Selected ${selectedValues.size} value(s) (${total} matching question(s))${toVal ? ` → "${toVal}"` : ""}.`;
        }
      };

      document.getElementById("rename-field-select")?.addEventListener("change", (ev) => {
        selectedField = ev.target.value;
        selectedValues = new Set();
        renderRenameContent();
      });
      els.modalSheet.querySelectorAll(".rename-val-cb").forEach((cb) => {
        cb.addEventListener("change", (ev) => {
          if (ev.target.checked) selectedValues.add(ev.target.value);
          else selectedValues.delete(ev.target.value);
          ev.target.closest("label").style.background = ev.target.checked ? "var(--primary-soft)" : "#fff";
          updateSummary();
        });
      });
      document.getElementById("rename-custom-from")?.addEventListener("input", updateSummary);
      document.getElementById("rename-to-value")?.addEventListener("input", updateSummary);
      document.getElementById("btn-rename-cancel")?.addEventListener("click", closeModal);
      document.getElementById("btn-rename-apply")?.addEventListener("click", async () => {
        const customRaw = (document.getElementById("rename-custom-from")?.value || "")
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean);
        const fromValues = Array.from(new Set([...selectedValues, ...customRaw]));
        const toValue = (document.getElementById("rename-to-value")?.value || "").trim();
        if (fromValues.length === 0) {
          showToast("Select or enter at least one value to replace.");
          return;
        }
        if (!toValue) {
          showToast("Enter the new replacement value.");
          return;
        }
        const applyBtn = document.getElementById("btn-rename-apply");
        if (applyBtn) {
          applyBtn.disabled = true;
          applyBtn.textContent = "Updating...";
        }
        try {
          const res = await ApiClient.adminRenameField({
            field: selectedField,
            from_values: fromValues,
            to_value: toValue
          });
          closeModal();
          showToast(`Updated ${res.updated_count || 0} question(s) to "${res.to_value}".`);
          await loadAllTabData();
        } catch (err) {
          showToast(err.message || "Rename failed.");
          if (applyBtn) {
            applyBtn.disabled = false;
            applyBtn.textContent = "Replace in Database";
          }
        }
      });
    }

    renderRenameContent();
  }

  function openAccountModal() {
    const tr = t();
    if (!state.user) return;
    openModal(`
      <div class="section-header">
        <h3 class="section-title">${escapeHtml(state.user.display_name)}</h3>
        <button type="button" class="btn btn-outline btn-sm" id="modal-close">✕</button>
      </div>
      <p style="margin:0 0 12px;color:var(--text-muted);font-size:0.86rem">
        @${escapeHtml(state.user.username)} • <strong>${escapeHtml(formatUserCategoryBadge(state.user))}</strong>
        ${state.user.mobile_number ? ` • 📱 ${escapeHtml(state.user.mobile_number)}` : ""}
        ${state.user.email ? ` • 📧 ${escapeHtml(state.user.email)}` : ""}
        ${state.user.city || state.user.district || state.user.state_name ? `<br/>📍 ${escapeHtml([state.user.city, state.user.district, state.user.state_name].filter(Boolean).join(", "))}` : ""}
      </p>

      <div class="card" style="background:var(--bg-shell);margin-bottom:12px">
        <div class="form-label" style="margin-bottom:8px">${escapeHtml(isSmsOtpEnabled() ? tr.changePasswordTitle : (tr.changePasswordEmailTitle || tr.changePasswordTitle))}</div>
        <div id="modal-otp-banner">${renderOtpBannerHtml()}</div>
        ${state.user.email || isSmsOtpEnabled() ? `
        <form id="modal-change-pw-form">
          ${state.user.email ? `
            <div class="form-group">
              <label class="form-label">${escapeHtml(tr.emailLabel)}</label>
              <div style="display:flex;gap:6px">
                <input type="email" class="input" id="modal-pw-target" name="email" value="${escapeHtml(state.user.email || "")}" required />
                <button type="button" class="btn btn-soft btn-sm" style="white-space:nowrap" id="btn-modal-send-otp" data-channel="email">${escapeHtml(tr.sendOtpBtn)}</button>
              </div>
            </div>` : `
            <div class="form-group">
              <label class="form-label">${escapeHtml(tr.mobileLabel)}</label>
              <div style="display:flex;gap:6px">
                <input type="tel" class="input" id="modal-pw-mobile" name="mobile_number" value="${escapeHtml(state.user.mobile_number || "")}" required />
                <button type="button" class="btn btn-soft btn-sm" style="white-space:nowrap" id="btn-modal-send-otp" data-channel="mobile">${escapeHtml(tr.sendOtpBtn)}</button>
              </div>
            </div>`}
          <div class="form-group">
            <label class="form-label">${escapeHtml(tr.otpCodeLabel)}</label>
            <input type="text" class="input" name="otp_code" maxlength="6" required />
          </div>
          <div class="form-group">
            <label class="form-label">${escapeHtml(tr.newPasswordLabel)}</label>
            <input type="password" class="input" name="new_password" minlength="6" required />
          </div>
          <button type="submit" class="btn btn-primary btn-sm btn-block">${escapeHtml(tr.resetPasswordBtn)}</button>
        </form>` : `
        <p class="subtitle" style="margin:0">No email address is linked to this account yet. Ask an Admin to add your email address to use Email OTP password reset.</p>`}
      </div>

      <button type="button" class="btn btn-rose btn-block" id="btn-logout">${escapeHtml(tr.signOut)}</button>
      ${renderServerConfigBlock()}
      <div class="auth-legal-links" style="margin-top:12px">
        <a href="disclaimer.html" target="_blank" rel="noopener">${escapeHtml(tr.disclaimerLink || "Disclaimer")}</a>
        <span class="footer-sep" aria-hidden="true">|</span>
        <a href="privacy-policy.html" target="_blank" rel="noopener">${escapeHtml(tr.privacyLink)}</a>
      </div>
    `);
  }

  function openUserFormModal(existingUser = null) {
    const tr = t();
    const isEdit = Boolean(existingUser);
    openModal(`
      <div class="section-header">
        <h3 class="section-title">${escapeHtml(isEdit ? tr.editBtn : tr.adminAddUserBtn)}</h3>
        <button type="button" class="btn btn-outline btn-sm" id="modal-close">✕</button>
      </div>
      <form id="admin-user-form" data-edit-id="${existingUser ? existingUser.id : ""}">
        <div class="form-group">
          <label class="form-label">${escapeHtml(tr.usernameLabel)}</label>
          <input type="text" class="input" name="username" value="${escapeHtml(existingUser?.username || "")}" required pattern="[a-zA-Z0-9_]{3,24}" />
        </div>
        <div class="form-row-2">
          <div class="form-group">
            <label class="form-label">${escapeHtml(tr.firstNameLabel)}</label>
            <input type="text" class="input" name="first_name" value="${escapeHtml(existingUser?.first_name || (existingUser?.display_name || "").split(" ")[0] || "")}" required maxlength="60" />
          </div>
          <div class="form-group">
            <label class="form-label">${escapeHtml(tr.surnameLabel)}</label>
            <input type="text" class="input" name="surname" value="${escapeHtml(existingUser?.surname || (existingUser?.display_name || "").split(" ").slice(1).join(" ") || "")}" ${isEdit ? "" : "required"} maxlength="60" />
          </div>
        </div>
        <div class="form-row-2">
          <div class="form-group">
            <label class="form-label">${escapeHtml(tr.mobileLabel)}</label>
            <input type="tel" class="input" name="mobile_number" value="${escapeHtml(existingUser?.mobile_number || "")}" />
          </div>
          <div class="form-group">
            <label class="form-label">${escapeHtml(tr.emailLabel)}</label>
            <input type="email" class="input" name="email" value="${escapeHtml(existingUser?.email || "")}" placeholder="user@example.com" />
          </div>
        </div>
        <div class="form-row-2">
          <div class="form-group">
            <label class="form-label">${escapeHtml(tr.cityLabel)}</label>
            <input type="text" class="input" name="city" value="${escapeHtml(existingUser?.city || "")}" maxlength="80" />
          </div>
          <div class="form-group">
            <label class="form-label">${escapeHtml(tr.districtLabel)}</label>
            <input type="text" class="input" name="district" value="${escapeHtml(existingUser?.district || "")}" maxlength="80" />
          </div>
        </div>
        <div class="form-group">
          <label class="form-label">${escapeHtml(tr.stateLabel)}</label>
          <input type="text" class="input" name="state_name" value="${escapeHtml(existingUser?.state_name || "")}" maxlength="80" />
        </div>
        <div class="form-row-2">
          <div class="form-group">
            <label class="form-label">${escapeHtml(tr.roleLabel)}</label>
            <select class="select" name="role" id="admin-user-role">
              <option value="student" ${existingUser?.role !== "admin" ? "selected" : ""}>User (Student / Teacher)</option>
              <option value="admin" ${existingUser?.role === "admin" ? "selected" : ""}>Admin</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">${escapeHtml(tr.userCategoryLabel || "Designation")}</label>
            <select class="select" name="user_category" id="admin-user-category">
              <option value="student" ${(existingUser?.user_category || "student") !== "teacher" ? "selected" : ""}>🎓 ${escapeHtml(tr.catStudent || "Student")}</option>
              <option value="teacher" ${(existingUser?.user_category || "student") === "teacher" ? "selected" : ""}>👨‍🏫 ${escapeHtml(tr.catTeacher || "Teacher")}</option>
            </select>
          </div>
        </div>
        <div class="form-row-2">
          <div class="form-group ${(existingUser?.role === "admin" || (existingUser?.user_category || "student") === "teacher") ? "hidden" : ""}" id="admin-user-class-wrap">
            <label class="form-label">${escapeHtml(tr.selectClassLabel || "Class")}</label>
            <select class="select" name="student_class" id="admin-user-class">
              <option value="">${escapeHtml(tr.allClassesOpt || "All Classes")}</option>
              ${SCHOOL_CLASSES.map((c) => `<option value="${escapeHtml(c)}" ${existingUser?.student_class === c ? "selected" : ""}>${escapeHtml(c)}</option>`).join("")}
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">${escapeHtml(tr.preferredMediumLabel)}</label>
            <select class="select" name="preferred_medium">
              <option value="en" ${existingUser?.preferred_medium === "en" ? "selected" : ""}>English</option>
              <option value="hi" ${existingUser?.preferred_medium === "hi" ? "selected" : ""}>हिंदी (Hindi)</option>
            </select>
          </div>
        </div>
        <div class="form-group">
          <label class="form-label">${escapeHtml(isEdit ? "New Password (optional)" : tr.passwordLabel)}</label>
          <input type="password" class="input" name="password" ${isEdit ? "" : "required"} minlength="6" />
        </div>
        <button type="submit" class="btn btn-primary btn-block">${escapeHtml(isEdit ? tr.updateResubmit : tr.adminAddUserBtn)}</button>
      </form>
    `);
  }

  function openBlockUserModal(u) {
    const tr = t();
    const defaultCustom = new Date(Date.now() + 24 * 60 * 60 * 1000);
    const localIso = new Date(defaultCustom.getTime() - defaultCustom.getTimezoneOffset() * 60000)
      .toISOString()
      .slice(0, 16);
    openModal(`
      <div class="section-header">
        <h3 class="section-title">⏳ ${escapeHtml(tr.blockModalTitle)}</h3>
        <button type="button" class="btn btn-outline btn-sm" id="modal-close">✕</button>
      </div>
      <p style="margin:0 0 12px;color:var(--text-muted);font-size:0.86rem">
        <strong>${escapeHtml(u.display_name)}</strong> (@${escapeHtml(u.username)})
      </p>
      <form id="admin-block-user-form" data-user-id="${u.id}">
        <div class="form-group">
          <label class="form-label">${escapeHtml(tr.blockDurationLabel)}</label>
          <select class="select" name="duration_choice" id="block-duration-choice">
            <option value="60">1 Hour</option>
            <option value="360">6 Hours</option>
            <option value="1440" selected>24 Hours (1 Day)</option>
            <option value="4320">3 Days</option>
            <option value="10080">7 Days</option>
            <option value="43200">30 Days</option>
            <option value="custom">${escapeHtml(tr.blockCustomUntilLabel)}</option>
            <option value="indefinite">Indefinite Block (Until Unblocked)</option>
          </select>
        </div>
        <div class="form-group hidden" id="block-custom-until-wrap">
          <label class="form-label">${escapeHtml(tr.blockCustomUntilLabel)}</label>
          <input type="datetime-local" class="input" name="custom_until" id="block-custom-until-input" value="${escapeHtml(localIso)}" />
        </div>
        <div class="form-group">
          <label class="form-label">${escapeHtml(tr.blockReasonLabel)}</label>
          <input type="text" class="input" name="block_reason" maxlength="255" value="${escapeHtml(u.block_reason || "")}" placeholder="e.g. Temporary restriction / Misuse" />
        </div>
        <button type="submit" class="btn btn-rose btn-block">${escapeHtml(tr.applyBlockBtn)}</button>
      </form>
    `);
  }

  function openResetUserPasswordModal(u) {
    const tr = t();
    openModal(`
      <div class="section-header">
        <h3 class="section-title">🔑 ${escapeHtml(tr.resetUserPwModalTitle)}</h3>
        <button type="button" class="btn btn-outline btn-sm" id="modal-close">✕</button>
      </div>
      <p style="margin:0 0 12px;color:var(--text-muted);font-size:0.86rem">
        <strong>${escapeHtml(u.display_name)}</strong> (@${escapeHtml(u.username)})
      </p>
      <form id="admin-reset-pw-form" data-user-id="${u.id}">
        <div class="form-group">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px">
            <label class="form-label" style="margin:0">${escapeHtml(tr.newPasswordLabel)}</label>
            <button type="button" class="btn btn-soft btn-sm" id="btn-gen-reset-pw">${escapeHtml(tr.generatePwBtn)}</button>
          </div>
          <input type="text" class="input" id="admin-reset-new-pw" name="new_password" required minlength="6" maxlength="128" autocomplete="new-password" placeholder="Min 6 characters" />
        </div>
        <div class="form-group">
          <label class="form-label">${escapeHtml(tr.confirmPasswordLabel)}</label>
          <input type="text" class="input" id="admin-reset-confirm-pw" name="confirm_password" required minlength="6" maxlength="128" autocomplete="new-password" placeholder="Re-enter new password" />
        </div>
        <button type="submit" class="btn btn-primary btn-block">${escapeHtml(tr.resetUserPwBtn)}</button>
      </form>
    `);
  }

  let modalDraft = null;
  function openEditModal(q, isAdminVerifyMode) {
    const tr = t();
    const isAdmin = state.user?.role === "admin";
    const classLock = getStudentClassLock();
    modalDraft = defaultDraft(q);
    if (classLock) modalDraft.grade = classLock;
    if (isAdminVerifyMode) {
      modalDraft.status = "verified";
    }
    const dyn = getDynamicQuestionOptions(modalDraft.exam_category);
    openModal(`
      <div class="section-header">
        <h3 class="section-title">${escapeHtml(isAdminVerifyMode ? tr.editVerifyBtn : tr.editBtn)}</h3>
        <button type="button" class="btn btn-outline btn-sm" id="modal-close">✕</button>
      </div>
      <div id="modal-form-host">
        ${renderQuestionForm(modalDraft, tr, {
          isAdmin,
          allowMultiClass: !classLock,
          lockedGrade: classLock,
          isEdit: true,
          submitLabel: isAdminVerifyMode ? tr.verifyPublishBtn : tr.updateResubmit,
          ...dyn
        })}
      </div>
    `);

    const host = document.getElementById("modal-form-host");
    bindDraftEvents(host, () => modalDraft, () => {
      const updatedDyn = getDynamicQuestionOptions(modalDraft.exam_category);
      host.innerHTML = renderQuestionForm(modalDraft, tr, {
        isAdmin,
        allowMultiClass: !classLock,
        lockedGrade: classLock,
        isEdit: true,
        submitLabel: isAdminVerifyMode ? tr.verifyPublishBtn : tr.updateResubmit,
        ...updatedDyn
      });
    }, async () => {
      const payload = buildPayloadFromDraft(modalDraft);
      await ApiClient.updateQuestion(q.id, payload);
      showToast(isAdmin && payload.status === "verified" ? tr.verifiedToast : tr.submittedSuccess);
      closeModal();
      await loadAllTabData();
    });
  }

  function bindDraftEvents(container, getDraft, rerenderForm, onSubmit) {
    container.addEventListener("change", async (e) => {
      const draft = getDraft();
      if (e.target.id === "q-photo-file") {
        const file = e.target.files?.[0];
        if (!file) return;
        try {
          draft.image_data = await compressImageFile(file);
          rerenderForm();
        } catch (err) {
          showToast(err.message);
        }
        return;
      }

      const df = e.target.getAttribute("data-draft-field");
      if (df) {
        draft[df] = e.target.value;
        if (df === "exam_category" && !draft.id) {
          const availableExams = getDynamicQuestionOptions(draft.exam_category).extraExams;
          draft.exam_name = availableExams[0] || "";
          if (draft.exam_category === "school_exam") {
            draft.grade = "Class 10";
            draft.stream = "All";
            if (state.user?.role !== "admin") draft.subject = "science";
          } else {
            draft.state_name = "National";
            draft.grade = "All";
            draft.stream = "All";
            if (state.user?.role !== "admin") draft.subject = "gk";
          }
        } else if (df === "grade" && isSeniorClass(draft.grade) && (!draft.stream || draft.stream === "All")) {
          if (state.user?.role !== "admin") {
            draft.stream = "Science";
            draft.subject = "physics";
          }
        } else if (df === "stream" && state.user?.role !== "admin") {
          const allowed = getSubjectsForCriteria(draft.exam_category, draft.exam_name, draft.grade, draft.stream);
          if (!allowed.includes(draft.subject)) draft.subject = allowed[0] || "gk";
        }
        rerenderForm();
        return;
      }
      const dr = e.target.getAttribute("data-draft-radio");
      if (dr === "correctIndex") {
        draft.correctIndex = Number(e.target.value);
      }
    });

    container.addEventListener("input", (e) => {
      const draft = getDraft();
      const di = e.target.getAttribute("data-draft-input");
      if (di) {
        draft[di] = e.target.value;
        return;
      }
      const lang = e.target.getAttribute("data-lang");
      const field = e.target.getAttribute("data-field");
      if (!lang || !field) return;
      const target = draft[lang];
      if (field === "prompt" || field === "explanation" || field === "answer" || field === "hint") {
        target[field] = e.target.value;
      } else if (field === "acceptableAnswers") {
        target.acceptableAnswers = e.target.value;
      } else if (field === "option") {
        const idx = Number(e.target.getAttribute("data-idx"));
        target.options[idx] = e.target.value;
      } else if (field === "pair-left" || field === "pair-right") {
        const idx = Number(e.target.getAttribute("data-idx"));
        while (target.pairs.length <= idx) target.pairs.push({ left: "", right: "" });
        if (field === "pair-left") target.pairs[idx].left = e.target.value;
        else target.pairs[idx].right = e.target.value;
      }
    });

    container.addEventListener("click", (e) => {
      const draft = getDraft();
      const gradeChip = e.target.closest("[data-draft-grade-toggle]");
      if (gradeChip) {
        const val = gradeChip.getAttribute("data-draft-grade-toggle");
        const curSpecific = parseGrades(draft.grade).filter((g) => g.toLowerCase() !== "all");
        if (val === "All") {
          draft.grade = "All";
        } else {
          const existsIdx = curSpecific.findIndex((g) => g.toLowerCase() === val.toLowerCase());
          if (existsIdx >= 0) {
            curSpecific.splice(existsIdx, 1);
            draft.grade = curSpecific.length ? formatGrades(curSpecific) : "All";
          } else {
            if (curSpecific.length >= MAX_CLASSES_PER_QUESTION) {
              showToast(`You can select at most ${MAX_CLASSES_PER_QUESTION} classes for one question.`);
              return;
            }
            curSpecific.push(val);
            draft.grade = formatGrades(curSpecific);
            if (isSeniorClass(draft.grade) && (!draft.stream || draft.stream === "All") && state.user?.role !== "admin") {
              draft.stream = "Science";
            }
          }
        }
        rerenderForm();
        return;
      }

      const addGradeBtn = e.target.closest("[data-draft-grade-add]");
      if (addGradeBtn) {
        const customInput = container.querySelector("#draft-custom-grade");
        const raw = (customInput?.value || "").trim().replace(/\s+/g, " ");
        if (!raw) {
          showToast("Enter a class name first.");
          return;
        }
        const incoming = parseGrades(raw);
        if (!incoming.length || (incoming.length === 1 && incoming[0] === "All")) {
          draft.grade = "All";
          if (customInput) customInput.value = "";
          rerenderForm();
          return;
        }
        const curSpecific = parseGrades(draft.grade).filter((g) => g.toLowerCase() !== "all");
        for (const item of incoming) {
          if (item.length > 40) {
            showToast("Class name cannot exceed 40 characters.");
            return;
          }
          if (curSpecific.some((g) => g.toLowerCase() === item.toLowerCase())) continue;
          if (curSpecific.length >= MAX_CLASSES_PER_QUESTION) {
            showToast(`You can select at most ${MAX_CLASSES_PER_QUESTION} classes for one question.`);
            return;
          }
          curSpecific.push(item);
        }
        draft.grade = curSpecific.length ? formatGrades(curSpecific) : "All";
        if (isSeniorClass(draft.grade) && (!draft.stream || draft.stream === "All") && state.user?.role !== "admin") {
          draft.stream = "Science";
        }
        rerenderForm();
        return;
      }

      const langBtn = e.target.closest("[data-draft-lang]");
      if (langBtn) {
        const code = langBtn.getAttribute("data-draft-lang");
        const activeCount = Object.values(draft.langs).filter(Boolean).length;
        if (draft.langs[code] && activeCount <= 1) {
          showToast("At least one language must be selected.");
          return;
        }
        draft.langs[code] = !draft.langs[code];
        rerenderForm();
        return;
      }

      const tfBtn = e.target.closest("[data-draft-tf]");
      if (tfBtn) {
        draft.correctBool = tfBtn.getAttribute("data-draft-tf") === "true";
        rerenderForm();
        return;
      }
      const actBtn = e.target.closest("[data-action]");
      if (actBtn) {
        const act = actBtn.getAttribute("data-action");
        if (act === "add-pair" && draft.pairCount < 6) {
          draft.pairCount += 1;
          rerenderForm();
        } else if (act === "remove-pair" && draft.pairCount > 2) {
          draft.pairCount -= 1;
          rerenderForm();
        } else if (act === "clear-photo") {
          draft.image_data = "";
          rerenderForm();
        }
      }
    });

    container.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && e.target.id === "draft-custom-grade") {
        e.preventDefault();
        container.querySelector("[data-draft-grade-add]")?.click();
      }
    });

    container.addEventListener("submit", async (e) => {
      if (e.target.id !== "question-form") return;
      e.preventDefault();
      try {
        await onSubmit();
      } catch (err) {
        showToast(err.message);
      }
    });
  }

  async function finalizeMockSubmission() {
    const ms = state.mockSession;
    if (!ms || ms.result) return;
    const answersPayload = {};
    ms.questions.forEach((q) => {
      const val = toServerAnswerPayload(q, ms.answersState[q.id]);
      if (val !== null) answersPayload[String(q.id)] = val;
    });
    try {
      const res = await ApiClient.submitMockTest(ms.info.id, {
        answers: answersPayload,
        time_taken_sec: ms.elapsedSec
      });
      stopMockTimer();
      ms.result = res.result;
      ms.review = res.review;
      ms.showReview = false; // Show Scorecard first; Review opens on Review button click!
      await loadAllTabData();
    } catch (err) {
      showToast(err.message);
    }
  }

  async function handleSendOtp(inputId, purpose, channel = state.otpChannel) {
    const effectiveChannel = isSmsOtpEnabled() ? channel : "email";
    const inp = document.getElementById(inputId);
    const target = (inp?.value || "").trim();
    if (!target) {
      showToast(effectiveChannel === "email" ? "Please enter email address first." : "Please enter mobile number first.");
      return;
    }
    try {
      const reqPayload = effectiveChannel === "email"
        ? { email: target, purpose, channel: "email" }
        : { mobile_number: target, purpose, channel: "mobile" };
      const res = await ApiClient.sendOtp(reqPayload);
      const resolvedTarget = res.email || res.mobile_number || target;
      const sentVia = res.email_sent
        ? `Email (${res.provider || "email"})`
        : (res.sms_sent ? "Mobile / Arattai" : "");
      state.otpHint = {
        target: resolvedTarget,
        channel: res.channel || effectiveChannel,
        purpose,
        demoOtp: res.demo_otp || null,
        sentVia,
        error: null
      };
      if (res.email_sent) {
        showToast(`OTP sent to ${resolvedTarget}!`);
      } else if (res.sms_sent) {
        showToast("OTP sent via Mobile / Arattai!");
      } else {
        showToast(`OTP generated${res.demo_otp ? `: ${res.demo_otp}` : ""}`);
      }
      if (!state.user) {
        const welcomeBanner = document.getElementById("welcome-otp-banner");
        if (welcomeBanner) welcomeBanner.innerHTML = renderOtpBannerHtml();
        else renderWelcome();
      } else {
        const banner = document.getElementById("modal-otp-banner");
        if (banner) banner.innerHTML = renderOtpBannerHtml();
      }
    } catch (err) {
      state.otpHint = {
        target,
        channel: effectiveChannel,
        purpose,
        demoOtp: null,
        sentVia: "",
        error: err.message
      };
      if (!state.user) {
        const welcomeBanner = document.getElementById("welcome-otp-banner");
        if (welcomeBanner) welcomeBanner.innerHTML = renderOtpBannerHtml();
        else renderWelcome();
      } else {
        const banner = document.getElementById("modal-otp-banner");
        if (banner) banner.innerHTML = renderOtpBannerHtml();
      }
      showToast(err.message);
    }
  }

  // ---- Global Event Delegation ----
  els.btnMedEn.addEventListener("click", () => setMedium("en"));
  els.btnMedHi.addEventListener("click", () => setMedium("hi"));
  els.btnAccount.addEventListener("click", () => openAccountModal());

  els.connBanner.addEventListener("click", async (e) => {
    if (e.target.id === "btn-conn-config") openAccountModal();
    if (e.target.id === "btn-conn-retry") await refreshSessionAndData();
  });

  async function handleNavClick(e) {
    const btn = e.target.closest("[data-tab]");
    if (!btn) return;
    const nextTab = btn.getAttribute("data-tab");
    state.tab = nextTab;
    render();
    const isStale = Date.now() - _lastFullLoadAt > 20000;
    if (isStale || (nextTab === "practice" && !_verifiedQuestionsLoaded)) {
      loadAllTabData();
    }
  }
  els.nav.addEventListener("click", handleNavClick);
  els.desktopNav.addEventListener("click", handleNavClick);

  els.main.addEventListener("click", async (e) => {
    const tr = t();

    // Welcome screen actions
    const authTabBtn = e.target.closest("[data-auth-tab]");
    if (authTabBtn && !state.user) {
      state.authTab = authTabBtn.getAttribute("data-auth-tab");
      state.otpHint = null;
      renderWelcome();
      return;
    }
    const regCatBtn = e.target.closest("[data-reg-category]");
    if (regCatBtn && !state.user) {
      state.regCategory = regCatBtn.getAttribute("data-reg-category") === "teacher" ? "teacher" : "student";
      if (state.regCategory === "teacher") state.regClass = "";
      renderWelcome();
      return;
    }
    const otpChannelBtn = e.target.closest("[data-otp-channel]");
    if (otpChannelBtn && !state.user) {
      state.otpChannel = isSmsOtpEnabled() ? otpChannelBtn.getAttribute("data-otp-channel") : "email";
      state.otpHint = null;
      renderWelcome();
      return;
    }
    if (e.target.id === "btn-send-reg-otp") {
      const ch = isSmsOtpEnabled() ? state.otpChannel : "email";
      await handleSendOtp(ch === "email" ? "reg-email" : "reg-mobile", "register", ch);
      return;
    }
    if (e.target.id === "btn-send-reset-otp") {
      const ch = isSmsOtpEnabled() ? state.otpChannel : "email";
      await handleSendOtp(ch === "email" ? "reset-email" : "reset-mobile", "reset_password", ch);
      return;
    }
    if (e.target.id === "btn-gen-reset-pw") {
      const chars = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#";
      let generated = "";
      const buf = new Uint32Array(10);
      if (window.crypto && window.crypto.getRandomValues) {
        window.crypto.getRandomValues(buf);
      } else {
        for (let i = 0; i < buf.length; i++) buf[i] = Math.floor(Math.random() * 1e9);
      }
      for (let i = 0; i < buf.length; i++) {
        generated += chars[buf[i] % chars.length];
      }
      const p1 = document.getElementById("admin-reset-new-pw");
      const p2 = document.getElementById("admin-reset-confirm-pw");
      if (p1) p1.value = generated;
      if (p2) p2.value = generated;
      return;
    }
    if (e.target.id === "btn-save-server") {
      const inp = document.getElementById("input-server-url");
      if (inp) {
        ApiClient.setServerUrl(inp.value);
        ApiClient.setToken("");
        state.user = null;
        showToast("Server URL saved, connecting...");
        await refreshSessionAndData();
      }
      return;
    }
    const demoBtn = e.target.closest("[data-demo-login]");
    if (demoBtn) {
      const [u, p] = demoBtn.getAttribute("data-demo-login").split(":");
      try {
        const res = await ApiClient.login({ username: u, password: p });
        ApiClient.setToken(res.token);
        state.user = res.user;
        state.tab = "mock";
        if (res.user.preferred_medium) {
          state.medium = res.user.preferred_medium === "hi" ? "hi" : "en";
          localStorage.setItem("svlexamsaathi_medium", state.medium);
          localStorage.removeItem("examsetu_medium");
        }
        await loadAllTabData();
      } catch (err) {
        showToast(err.message);
      }
      return;
    }

    if (!state.user) return;

    // Mock Test Presets & Category Switch
    const catBtn = e.target.closest("[data-set-cat]");
    if (catBtn && state.tab === "mock" && !state.mockSession) {
      const newCat = catBtn.getAttribute("data-set-cat");
      state.mockConfig.exam_category = newCat;
      state.mockConfig.exam_name = "all";
      state.mockConfig.state_name = "all";
      state.mockConfig.grade = "all";
      state.mockConfig.stream = "all";
      state.mockConfig.subject = "all";
      state.mockConfig.medium = "all";
      state.mockConfig.topic = "all";
      state.mockConfig.difficulty = "all";
      renderMock();
      return;
    }

    const presetBtn = e.target.closest("[data-preset-mock]");
    if (presetBtn && state._homePresets) {
      const p = state._homePresets[Number(presetBtn.getAttribute("data-preset-mock"))];
      if (p) {
        state.mockSession = null;
        stopMockTimer();
        state.mockConfig.exam_category = p.exam_category;
        state.mockConfig.exam_name = p.exam_name;
        state.mockConfig.state_name = p.state_name;
        state.mockConfig.grade = p.grade;
        state.mockConfig.stream = p.stream;
        state.mockConfig.subject = p.subject;
        state.mockConfig.topic = "all";
        state.mockConfig.difficulty = "all";
        state.mockConfig.num_questions = 10;
        renderMock();
      }
      return;
    }

    const mockNumBtn = e.target.closest("[data-mock-num]");
    if (mockNumBtn && state.tab === "mock" && !state.mockSession) {
      state.mockConfig.num_questions = Number(mockNumBtn.getAttribute("data-mock-num"));
      renderMock();
      return;
    }

    const openHistoryBtn = e.target.closest("[data-open-history]");
    if (openHistoryBtn) {
      state.tab = "history";
      await loadAllTabData();
      return;
    }

    const reviewPastBtn = e.target.closest("[data-review-past]");
    if (reviewPastBtn) {
      const testId = Number(reviewPastBtn.getAttribute("data-review-past"));
      const prevTab = state.tab === "admin" && state.adminSection === "history"
        ? "admin_history"
        : (state.tab === "history" ? "history" : "mock");
      try {
        const detail = await ApiClient.mockTestDetail(testId);
        stopMockTimer();
        state.tab = "mock";
        state.mockSession = {
          info: {
            id: detail.result.mock_test_id,
            exam_name: detail.result.exam_name,
            medium: detail.result.medium,
            difficulty: detail.result.difficulty || "all",
            total_marks: detail.result.total_marks,
            negative_marks_per_wrong: detail.result.negative_marks_per_wrong
          },
          questions: [],
          result: detail.result,
          review: detail.review,
          showReview: true,
          returnTab: prevTab
        };
        render();
      } catch (err) {
        showToast(err.message);
      }
      return;
    }

    const delHistoryBtn = e.target.closest("[data-admin-del-history]");
    if (delHistoryBtn) {
      if (state.user?.role !== "admin") return;
      const tid = Number(delHistoryBtn.getAttribute("data-admin-del-history"));
      const fromResult = delHistoryBtn.getAttribute("data-del-from-result") === "1";
      if (!window.confirm(tr.deleteHistoryConfirm || "Permanently delete this exam history record? This cannot be undone.")) return;
      try {
        await ApiClient.adminDeleteMockTest(tid);
        showToast(tr.historyDeletedToast || "Exam history record deleted.");
        if (fromResult) {
          const ret = state.mockSession?.returnTab;
          state.mockSession = null;
          if (ret === "history") state.tab = "history";
          else if (ret === "admin_history") {
            state.tab = "admin";
            state.adminSection = "history";
          }
        }
        await loadAllTabData();
      } catch (err) {
        showToast(err.message);
      }
      return;
    }

    // Active Mock Test
    if (state.tab === "mock" && state.mockSession && !state.mockSession.result) {
      const ms = state.mockSession;
      const curQ = ms.questions[ms.currentIdx];
      if (!ms.answersState[curQ.id]) ms.answersState[curQ.id] = blankInteractionState();
      const qState = ms.answersState[curQ.id];
      const isLocked = Boolean(ms.locked[curQ.id]);

      const actionBtn = e.target.closest("[data-action]");
      if (actionBtn && !isLocked) {
        const act = actionBtn.getAttribute("data-action");
        if (act === "pick-option") {
          qState.selectedOption = Number(actionBtn.getAttribute("data-idx"));
          renderMock();
        } else if (act === "pick-tf") {
          qState.selectedBool = actionBtn.getAttribute("data-val") === "true";
          renderMock();
        } else if (act === "show-hint") {
          qState.showHint = true;
          renderMock();
        } else if (act === "pick-left") {
          qState.activeLeft = Number(actionBtn.getAttribute("data-idx"));
          renderMock();
        } else if (act === "pick-right") {
          if (qState.activeLeft === null) return;
          const origRight = Number(actionBtn.getAttribute("data-orig-idx"));
          Object.keys(qState.matchPairs).forEach((k) => {
            if (qState.matchPairs[k] === origRight) delete qState.matchPairs[k];
          });
          qState.matchPairs[qState.activeLeft] = origRight;
          qState.activeLeft = null;
          renderMock();
        } else if (act === "clear-pairs") {
          qState.matchPairs = {};
          qState.activeLeft = null;
          renderMock();
        }
        return;
      }

      const jumpIdx = e.target.closest("[data-mock-jump]");
      if (jumpIdx) {
        ms.currentIdx = Number(jumpIdx.getAttribute("data-mock-jump"));
        renderMock();
        return;
      }
      if (e.target.id === "btn-mock-prev" && ms.currentIdx > 0) {
        ms.currentIdx -= 1;
        renderMock();
        return;
      }
      if (e.target.id === "btn-mock-next" && ms.currentIdx < ms.questions.length - 1) {
        ms.currentIdx += 1;
        renderMock();
        return;
      }
      if (e.target.id === "btn-mock-flag" && !isLocked) {
        ms.flagged[curQ.id] = !ms.flagged[curQ.id];
        renderMock();
        return;
      }
      if (e.target.id === "btn-mock-submit" || e.target.id === "btn-mock-submit-top") {
        if (window.confirm(tr.mockConfirmSubmit)) {
          await finalizeMockSubmission();
        }
        return;
      }
    }

    if (e.target.id === "btn-toggle-review" && state.mockSession?.result) {
      state.mockSession.showReview = !state.mockSession.showReview;
      renderMock();
      return;
    }

    if (e.target.id === "btn-mock-restart") {
      const ret = state.mockSession?.returnTab;
      stopMockTimer();
      state.mockSession = null;
      if (ret === "history") {
        state.tab = "history";
        render();
      } else if (ret === "admin_history" && state.user?.role === "admin") {
        state.tab = "admin";
        state.adminSection = "history";
        render();
      } else {
        renderMock();
      }
      return;
    }

    // Practice interactions
    const actionBtn = e.target.closest("[data-action]");
    if (actionBtn && state.tab === "practice") {
      const act = actionBtn.getAttribute("data-action");
      if (act === "pick-option") {
        state.practiceState.selectedOption = Number(actionBtn.getAttribute("data-idx"));
        renderPractice();
      } else if (act === "pick-tf") {
        state.practiceState.selectedBool = actionBtn.getAttribute("data-val") === "true";
        renderPractice();
      } else if (act === "show-hint") {
        state.practiceState.showHint = true;
        renderPractice();
      } else if (act === "pick-left") {
        state.practiceState.activeLeft = Number(actionBtn.getAttribute("data-idx"));
        renderPractice();
      } else if (act === "pick-right") {
        if (state.practiceState.activeLeft === null) return;
        const origRight = Number(actionBtn.getAttribute("data-orig-idx"));
        Object.keys(state.practiceState.matchPairs).forEach((k) => {
          if (state.practiceState.matchPairs[k] === origRight) delete state.practiceState.matchPairs[k];
        });
        state.practiceState.matchPairs[state.practiceState.activeLeft] = origRight;
        state.practiceState.activeLeft = null;
        renderPractice();
      } else if (act === "clear-pairs") {
        state.practiceState.matchPairs = {};
        state.practiceState.activeLeft = null;
        renderPractice();
      }
      return;
    }

    if (e.target.id === "btn-check-q") {
      const current = state.verifiedQuestions[state.practiceIdx];
      if (!current) return;
      const result = evaluateAnswer(current, state.practiceState, state.medium);
      if (result === null) {
        showToast("Please select or enter your answer first.");
        return;
      }
      state.practiceState.checked = true;
      state.practiceState.isCorrect = result;
      ApiClient.recordAttempt(current.id, result).then(() => refreshStatsOnly()).catch(() => {});
      return;
    }

    if (e.target.id === "btn-next-q" && state.verifiedQuestions.length > 0) {
      state.practiceIdx = (state.practiceIdx + 1) % state.verifiedQuestions.length;
      resetPracticeInteraction();
      renderPractice();
      return;
    }

    if (e.target.id === "btn-prev-q" && state.practiceIdx > 0) {
      state.practiceIdx -= 1;
      resetPracticeInteraction();
      renderPractice();
      return;
    }

    // My questions
    const editMyBtn = e.target.closest("[data-edit-my]");
    if (editMyBtn) {
      const q = state.myQuestions.find((x) => x.id === Number(editMyBtn.getAttribute("data-edit-my")));
      if (q) openEditModal(q, false);
      return;
    }
    const delMyBtn = e.target.closest("[data-delete-my]");
    if (delMyBtn) {
      try {
        await ApiClient.deleteQuestion(Number(delMyBtn.getAttribute("data-delete-my")));
        showToast(tr.deletedToast);
        await loadAllTabData();
      } catch (err) {
        showToast(err.message);
      }
      return;
    }

    // Admin actions
    const adminSecBtn = e.target.closest("[data-admin-sec]");
    if (adminSecBtn) {
      state.adminSection = adminSecBtn.getAttribute("data-admin-sec");
      renderAdmin();
      return;
    }
    if (e.target.id === "btn-admin-add-q") {
      state.tab = "submit";
      render();
      return;
    }
    if (e.target.id === "btn-admin-rename-field") {
      openAdminRenameFieldModal("subject");
      return;
    }
    if (e.target.id === "btn-admin-add-user") {
      openUserFormModal(null);
      return;
    }
    const adminSub = e.target.closest("[data-admin-sub]");
    if (adminSub) {
      state.adminSubTab = adminSub.getAttribute("data-admin-sub");
      renderAdmin();
      return;
    }
    if (e.target.id === "btn-admin-clear-filters") {
      state.adminFilters = {
        exam_category: "all",
        exam_name: "all",
        state_name: "all",
        grade: "all",
        stream: "all",
        subject: "all",
        topic: "all",
        qtype: "all",
        difficulty: "all",
        medium: "all",
        search: ""
      };
      renderAdmin();
      return;
    }
    if (e.target.id === "btn-admin-export-all") {
      try {
        await ApiClient.downloadAdminExcel({ status: "all" }, "svlexamsaathi_all_questions.xlsx");
        showToast("Exported all questions to Excel.");
      } catch (err) {
        showToast(err.message);
      }
      return;
    }
    if (e.target.id === "btn-admin-export-filtered") {
      try {
        const af = state.adminFilters;
        const topicSlug = af.topic && af.topic !== "all" ? af.topic.toLowerCase().replace(/[^a-z0-9]+/g, "_") : "filtered";
        await ApiClient.downloadAdminExcel(
          { status: state.adminSubTab, ...af },
          `svlexamsaathi_${topicSlug}.xlsx`
        );
        showToast("Exported filtered questions to Excel.");
      } catch (err) {
        showToast(err.message);
      }
      return;
    }
    if (e.target.id === "btn-admin-excel-template" || e.target.id === "btn-user-excel-template") {
      try {
        await ApiClient.downloadAdminTemplate(state.user?.role === "admin");
        showToast("Downloaded Excel sample template.");
      } catch (err) {
        showToast(err.message);
      }
      return;
    }
    if (e.target.id === "btn-admin-verify-shown") {
      const pendingIds = getFilteredAdminQuestions()
        .filter((q) => q.status === "pending")
        .map((q) => q.id)
        .slice(0, 250);
      if (!pendingIds.length) return;
      if (!window.confirm(`Verify and publish ${pendingIds.length} shown pending question(s)?`)) return;
      try {
        await ApiClient.verifyQuestionsBulk({ question_ids: pendingIds, action: "verify" });
        showToast(tr.verifiedToast);
        await loadAllTabData();
      } catch (err) {
        showToast(err.message);
      }
      return;
    }
    if (e.target.id === "btn-admin-delete-filtered") {
      const filteredIds = getFilteredAdminQuestions().map((q) => q.id);
      if (!filteredIds.length) return;
      if (!window.confirm(`Permanently delete ${filteredIds.length} filtered question record(s) from the database?`)) return;
      try {
        const res = await ApiClient.deleteQuestionsBulk({ mode: "ids", question_ids: filteredIds });
        showToast(`Deleted ${res.deleted_count} filtered record(s).`);
        await loadAllTabData();
      } catch (err) {
        showToast(err.message);
      }
      return;
    }
    if (e.target.id === "btn-admin-delete-all") {
      const totalCount = state.adminQueue.length;
      if (!totalCount) return;
      const typed = window.prompt(
        `WARNING: This will permanently delete ALL ${totalCount} question records from the database.\n\nTip: Export All (.xlsx) first if you want a backup.\n\nType DELETE to confirm:`
      );
      if (!typed || typed.trim().toUpperCase() !== "DELETE") {
        if (typed !== null) showToast("Cancelled: type DELETE to delete all records.");
        return;
      }
      try {
        const res = await ApiClient.deleteQuestionsBulk({ mode: "all" });
        showToast(`Deleted all ${res.deleted_count} record(s) from database.`);
        await loadAllTabData();
      } catch (err) {
        showToast(err.message);
      }
      return;
    }
    const verifyBtn = e.target.closest("[data-admin-verify]");
    if (verifyBtn) {
      try {
        await ApiClient.verifyQuestion(Number(verifyBtn.getAttribute("data-admin-verify")), { action: "verify", admin_note: "" });
        showToast(tr.verifiedToast);
        await loadAllTabData();
      } catch (err) {
        showToast(err.message);
      }
      return;
    }
    const editVerifyBtn = e.target.closest("[data-admin-edit-verify]");
    if (editVerifyBtn) {
      const q = state.adminQueue.find((x) => x.id === Number(editVerifyBtn.getAttribute("data-admin-edit-verify")));
      if (q) openEditModal(q, q.status !== "verified");
      return;
    }
    const rejectBtn = e.target.closest("[data-admin-reject]");
    if (rejectBtn) {
      const note = window.prompt(tr.rejectReasonPrompt);
      if (!note || !note.trim()) return;
      try {
        await ApiClient.verifyQuestion(Number(rejectBtn.getAttribute("data-admin-reject")), { action: "reject", admin_note: note.trim() });
        showToast(tr.rejectedToast);
        await loadAllTabData();
      } catch (err) {
        showToast(err.message);
      }
      return;
    }
    const delQBtn = e.target.closest("[data-admin-del-q]");
    if (delQBtn) {
      if (!window.confirm("Delete this question permanently?")) return;
      try {
        await ApiClient.deleteQuestion(Number(delQBtn.getAttribute("data-admin-del-q")));
        showToast(tr.deletedToast);
        await loadAllTabData();
      } catch (err) {
        showToast(err.message);
      }
      return;
    }

    const userFilterBtn = e.target.closest("[data-admin-user-filter]");
    if (userFilterBtn) {
      state.adminUserFilter = userFilterBtn.getAttribute("data-admin-user-filter") || "all";
      render();
      return;
    }
    const resetUserPwBtn = e.target.closest("[data-admin-reset-pw]");
    if (resetUserPwBtn) {
      const u = state.adminUsers.find((x) => x.id === Number(resetUserPwBtn.getAttribute("data-admin-reset-pw")));
      if (u) openResetUserPasswordModal(u);
      return;
    }
    const blockUserBtn = e.target.closest("[data-admin-block-user]");
    if (blockUserBtn) {
      const u = state.adminUsers.find((x) => x.id === Number(blockUserBtn.getAttribute("data-admin-block-user")));
      if (u) openBlockUserModal(u);
      return;
    }
    const unblockUserBtn = e.target.closest("[data-admin-unblock-user]");
    if (unblockUserBtn) {
      const uid = Number(unblockUserBtn.getAttribute("data-admin-unblock-user"));
      try {
        await ApiClient.adminUpdateUser(uid, { unblock: true });
        showToast(tr.userUnblockedToast);
        await loadAllTabData();
      } catch (err) {
        showToast(err.message);
      }
      return;
    }
    const toggleUserBtn = e.target.closest("[data-admin-toggle-user]");
    if (toggleUserBtn) {
      const uid = Number(toggleUserBtn.getAttribute("data-admin-toggle-user"));
      const currentlyActive = toggleUserBtn.getAttribute("data-active") === "1";
      try {
        await ApiClient.adminUpdateUser(uid, { is_active: !currentlyActive });
        await loadAllTabData();
      } catch (err) {
        showToast(err.message);
      }
      return;
    }
    const editUserBtn = e.target.closest("[data-admin-edit-user]");
    if (editUserBtn) {
      const u = state.adminUsers.find((x) => x.id === Number(editUserBtn.getAttribute("data-admin-edit-user")));
      if (u) openUserFormModal(u);
      return;
    }
    const userHistoryBtn = e.target.closest("[data-admin-user-history]");
    if (userHistoryBtn) {
      state.adminHistoryFilters.user_id = userHistoryBtn.getAttribute("data-admin-user-history") || "all";
      state.adminHistoryFilters.exam_category = "all";
      state.adminHistoryFilters.search = "";
      state.adminSection = "history";
      renderAdmin();
      return;
    }
    if (e.target.id === "btn-admin-history-clear") {
      state.adminHistoryFilters = { user_id: "all", exam_category: "all", search: "" };
      renderAdmin();
      return;
    }
    if (e.target.id === "btn-admin-del-history-filtered") {
      const list = typeof state._getFilteredAdminHistory === "function" ? state._getFilteredAdminHistory() : [];
      const ids = list.map((h) => h.id);
      if (!ids.length) return;
      if (!window.confirm(`Permanently delete ${ids.length} filtered exam history record(s)? This cannot be undone.`)) return;
      try {
        const res = await ApiClient.adminDeleteMockTestsBulk({ mode: "ids", mock_test_ids: ids });
        showToast(`Deleted ${res.deleted_count} exam history record(s).`);
        await loadAllTabData();
      } catch (err) {
        showToast(err.message);
      }
      return;
    }
    if (e.target.id === "btn-admin-del-history-all") {
      const total = state.adminHistory.length;
      if (!total) return;
      const typed = window.prompt(
        `WARNING: This will permanently delete ALL ${total} exam history records across all users.\n\nType DELETE to confirm:`
      );
      if (!typed || typed.trim().toUpperCase() !== "DELETE") {
        if (typed !== null) showToast("Cancelled: type DELETE to delete all exam history.");
        return;
      }
      try {
        const res = await ApiClient.adminDeleteMockTestsBulk({ mode: "all" });
        showToast(`Deleted all ${res.deleted_count} exam history record(s).`);
        await loadAllTabData();
      } catch (err) {
        showToast(err.message);
      }
      return;
    }
    const delUserBtn = e.target.closest("[data-admin-del-user]");
    if (delUserBtn) {
      const uid = Number(delUserBtn.getAttribute("data-admin-del-user"));
      const u = state.adminUsers.find((x) => x.id === uid);
      const label = u ? `"${u.display_name}" (@${u.username})` : `user #${uid}`;
      if (!window.confirm(`Delete ${label} permanently? This cannot be undone.`)) return;
      try {
        await ApiClient.adminDeleteUser(uid);
        showToast(tr.deletedToast);
        await loadAllTabData();
      } catch (err) {
        showToast(err.message);
      }
    }
  });

  // Form submissions
  els.main.addEventListener("submit", async (e) => {
    if (e.target.id === "welcome-login-form") {
      e.preventDefault();
      const payload = Object.fromEntries(new FormData(e.target).entries());
      try {
        const res = await ApiClient.login(payload);
        ApiClient.setToken(res.token);
        state.user = res.user;
        state.tab = "mock";
        if (res.user.preferred_medium) {
          state.medium = res.user.preferred_medium === "hi" ? "hi" : "en";
          localStorage.setItem("svlexamsaathi_medium", state.medium);
          localStorage.removeItem("examsetu_medium");
        }
        await loadAllTabData();
      } catch (err) {
        showToast(err.message);
      }
      return;
    }

    if (e.target.id === "welcome-register-form") {
      e.preventDefault();
      const payload = Object.fromEntries(new FormData(e.target).entries());
      if (!payload.accept_disclaimer) {
        showToast(t().agreeDisclaimerError || "Please accept the Disclaimer & Privacy Policy to register.");
        return;
      }
      delete payload.accept_disclaimer;
      payload.user_category = state.regCategory || "student";
      if (payload.user_category === "student" && !String(payload.student_class || "").trim()) {
        showToast("Please select your class.");
        return;
      }
      if (payload.user_category === "teacher") payload.student_class = "";
      payload.preferred_medium = state.medium === "hi" ? "hi" : "en";
      payload.otp_channel = isSmsOtpEnabled() ? state.otpChannel : "email";
      try {
        const res = await ApiClient.verifyOtpRegister(payload);
        ApiClient.setToken(res.token);
        state.user = res.user;
        state.otpHint = null;
        state.regCategory = "student";
        state.regClass = "";
        state.tab = "mock";
        if (res.user.preferred_medium) {
          state.medium = res.user.preferred_medium === "hi" ? "hi" : "en";
          localStorage.setItem("svlexamsaathi_medium", state.medium);
          localStorage.removeItem("examsetu_medium");
        }
        showToast("Account verified & created!");
        await loadAllTabData();
      } catch (err) {
        showToast(err.message);
      }
      return;
    }

    if (e.target.id === "welcome-reset-form") {
      e.preventDefault();
      const payload = Object.fromEntries(new FormData(e.target).entries());
      payload.otp_channel = isSmsOtpEnabled() ? state.otpChannel : "email";
      try {
        const res = await ApiClient.resetPasswordOtp(payload);
        state.otpHint = null;
        state.authTab = "login";
        showToast(res.message || "Password changed! Please sign in.");
        renderWelcome();
      } catch (err) {
        showToast(err.message);
      }
      return;
    }

    if (e.target.id === "mock-setup-form") {
      e.preventDefault();
      try {
        const res = await ApiClient.startMockTest(state.mockConfig);
        const answersState = {};
        const questionTimeLeft = {};
        res.questions.forEach((q) => {
          answersState[q.id] = blankInteractionState();
          questionTimeLeft[q.id] = 60; // Maximum 1 minute per question
        });
        state.mockSession = {
          info: res.mock_test,
          questions: res.questions,
          currentIdx: 0,
          answersState,
          questionTimeLeft,
          locked: {},
          flagged: {},
          elapsedSec: 0,
          result: null,
          review: null,
          showReview: false
        };
        startMockTimer();
        renderMock();
      } catch (err) {
        showToast(err.message);
      }
    }
  });

  els.main.addEventListener("input", (e) => {
    if (e.target.id === "one-word-input") {
      if (state.tab === "mock" && state.mockSession && !state.mockSession.result) {
        const curQ = state.mockSession.questions[state.mockSession.currentIdx];
        if (!state.mockSession.locked[curQ.id]) {
          if (!state.mockSession.answersState[curQ.id]) state.mockSession.answersState[curQ.id] = blankInteractionState();
          state.mockSession.answersState[curQ.id].oneWordText = e.target.value;
        }
      } else {
        state.practiceState.oneWordText = e.target.value;
      }
    } else if (e.target.id === "mock-num-input") {
      const val = Number(e.target.value);
      const maxPool = Number(e.target.max || 100);
      if (Number.isInteger(val) && val >= 1 && val <= maxPool) {
        state.mockConfig.num_questions = val;
      } else if (Number.isInteger(val) && val > maxPool) {
        state.mockConfig.num_questions = maxPool;
      }
    } else if (e.target.id === "admin-filter-search") {
      state.adminFilters.search = e.target.value;
      const resultsEl = document.getElementById("admin-results-area");
      if (resultsEl) resultsEl.innerHTML = buildAdminResultsHtml();
    } else if (e.target.id === "admin-user-search") {
      state.adminUserSearch = e.target.value;
      const gridEl = document.getElementById("admin-users-grid");
      if (gridEl && typeof state._rebuildAdminUsersGrid === "function") {
        gridEl.innerHTML = state._rebuildAdminUsersGrid();
      }
    } else if (e.target.id === "history-filter-search") {
      state.historyFilter.search = e.target.value;
      const gridEl = document.getElementById("my-history-grid");
      if (gridEl && typeof state._rebuildMyHistoryGrid === "function") {
        gridEl.innerHTML = state._rebuildMyHistoryGrid();
      }
    } else if (e.target.id === "admin-history-search") {
      state.adminHistoryFilters.search = e.target.value;
      const areaEl = document.getElementById("admin-history-area");
      if (areaEl && typeof state._rebuildAdminHistoryArea === "function") {
        areaEl.innerHTML = state._rebuildAdminHistoryArea();
      }
    }
  });

  els.main.addEventListener("change", async (e) => {
    if (e.target.id === "reg-student-class") {
      state.regClass = e.target.value;
      return;
    }
    if (e.target.id === "history-filter-cat") {
      state.historyFilter.exam_category = e.target.value;
      const gridEl = document.getElementById("my-history-grid");
      if (gridEl && typeof state._rebuildMyHistoryGrid === "function") {
        gridEl.innerHTML = state._rebuildMyHistoryGrid();
      }
      return;
    }
    if (e.target.id === "admin-history-user") {
      state.adminHistoryFilters.user_id = e.target.value;
      const areaEl = document.getElementById("admin-history-area");
      if (areaEl && typeof state._rebuildAdminHistoryArea === "function") {
        areaEl.innerHTML = state._rebuildAdminHistoryArea();
      }
      return;
    }
    if (e.target.id === "admin-history-cat") {
      state.adminHistoryFilters.exam_category = e.target.value;
      const areaEl = document.getElementById("admin-history-area");
      if (areaEl && typeof state._rebuildAdminHistoryArea === "function") {
        areaEl.innerHTML = state._rebuildAdminHistoryArea();
      }
      return;
    }
    const adminFilterField = e.target.getAttribute("data-admin-filter");
    if (adminFilterField) {
      state.adminFilters[adminFilterField] = e.target.value;
      if (adminFilterField === "exam_category" || adminFilterField === "exam_name") {
        state.adminFilters.state_name = "all";
        state.adminFilters.grade = "all";
        state.adminFilters.stream = "all";
        state.adminFilters.subject = "all";
        state.adminFilters.topic = "all";
      } else if (adminFilterField === "grade" || adminFilterField === "state_name") {
        state.adminFilters.stream = "all";
        state.adminFilters.subject = "all";
        state.adminFilters.topic = "all";
      } else if (adminFilterField === "stream" || adminFilterField === "subject" || adminFilterField === "medium") {
        state.adminFilters.topic = "all";
      }
      renderAdmin();
      return;
    }
    if (e.target.id === "admin-excel-default-status") {
      state.adminExcelDefaultStatus = e.target.value;
      return;
    }
    if (e.target.id === "admin-excel-upload" || e.target.id === "user-excel-upload") {
      const isAdminUpload = e.target.id === "admin-excel-upload";
      if ((isAdminUpload && state.adminExcelUploading) || (!isAdminUpload && state.userExcelUploading)) {
        e.target.value = "";
        return;
      }
      const file = e.target.files?.[0];
      if (!file) return;
      const setBanner = (banner) => {
        if (isAdminUpload) {
          state.adminExcelBanner = banner;
          renderAdmin();
        } else {
          state.userExcelBanner = banner;
          renderSubmit();
        }
      };
      if (!file.name.toLowerCase().endsWith(".xlsx")) {
        const msg = "Please select an .xlsx Excel file.";
        setBanner({ summary: msg, errorCount: 1, errors: [] });
        showToast(msg);
        e.target.value = "";
        return;
      }
      if (isAdminUpload) state.adminExcelUploading = true;
      else state.userExcelUploading = true;
      setBanner({ summary: `Uploading "${file.name}" and checking for duplicates... Please wait.`, errorCount: 0, errors: [] });
      showToast("Uploading Excel file...");
      try {
        const b64 = await readFileAsBase64(file);
        const res = isAdminUpload
          ? await ApiClient.importAdminExcel({
              file_base64: b64,
              default_status: state.adminExcelDefaultStatus || "verified"
            })
          : await ApiClient.importUserExcel({ file_base64: b64 });
        const summaryBanner = buildExcelSummaryBanner(res);
        if (isAdminUpload) state.adminExcelBanner = summaryBanner;
        else state.userExcelBanner = summaryBanner;
        showToast(summaryBanner.summary);
        await loadAllTabData();
      } catch (err) {
        setBanner({
          summary: err.message || "Excel upload failed.",
          errorCount: 1,
          errors: []
        });
        showToast(err.message || "Excel upload failed.");
      } finally {
        if (isAdminUpload) {
          state.adminExcelUploading = false;
          if (state.tab === "admin") renderAdmin();
        } else {
          state.userExcelUploading = false;
          if (state.tab === "submit") renderSubmit();
        }
        e.target.value = "";
      }
      return;
    }
    const mockField = e.target.getAttribute("data-mock-field");
    if (mockField) {
      state.mockConfig[mockField] = e.target.value;
      if (mockField === "exam_name") {
        state.mockConfig.state_name = "all";
        state.mockConfig.grade = "all";
        state.mockConfig.stream = "all";
        state.mockConfig.subject = "all";
        state.mockConfig.medium = "all";
        state.mockConfig.topic = "all";
        state.mockConfig.difficulty = "all";
      } else if (mockField === "grade" || mockField === "state_name") {
        state.mockConfig.stream = "all";
        state.mockConfig.subject = "all";
        state.mockConfig.medium = "all";
        state.mockConfig.topic = "all";
        state.mockConfig.difficulty = "all";
      } else if (mockField === "stream" || mockField === "subject") {
        state.mockConfig.medium = "all";
        state.mockConfig.topic = "all";
        state.mockConfig.difficulty = "all";
      } else if (mockField === "medium") {
        state.mockConfig.topic = "all";
        state.mockConfig.difficulty = "all";
      } else if (mockField === "topic") {
        state.mockConfig.difficulty = "all";
      }
      renderMock();
      return;
    }
    if (e.target.id === "filter-exam") {
      state.filters.examName = e.target.value;
      state.filters.qtype = "all";
      state.filters.subject = "all";
      state.filters.mediumFilter = "all";
      state.filters.difficulty = "all";
      state.practiceIdx = 0;
      resetPracticeInteraction();
      await refreshVerifiedQuestionsOnly();
    } else if (e.target.id === "filter-qtype") {
      state.filters.qtype = e.target.value;
      state.filters.subject = "all";
      state.filters.mediumFilter = "all";
      state.filters.difficulty = "all";
      state.practiceIdx = 0;
      resetPracticeInteraction();
      await refreshVerifiedQuestionsOnly();
    } else if (e.target.id === "filter-subject") {
      state.filters.subject = e.target.value;
      state.filters.mediumFilter = "all";
      state.filters.difficulty = "all";
      state.practiceIdx = 0;
      resetPracticeInteraction();
      await refreshVerifiedQuestionsOnly();
    } else if (e.target.id === "filter-medium") {
      state.filters.mediumFilter = e.target.value;
      state.filters.difficulty = "all";
      state.practiceIdx = 0;
      resetPracticeInteraction();
      await refreshVerifiedQuestionsOnly();
    } else if (e.target.id === "filter-difficulty") {
      state.filters.difficulty = e.target.value;
      state.practiceIdx = 0;
      resetPracticeInteraction();
      await refreshVerifiedQuestionsOnly();
    }
  });

  bindDraftEvents(
    els.main,
    () => state.submitDraft,
    () => {
      if (state.tab === "submit") renderSubmit();
    },
    async () => {
      const tr = t();
      const payload = buildPayloadFromDraft(state.submitDraft);
      const chkDirect = document.getElementById("chk-publish-direct");
      if (chkDirect?.checked) payload.publish_immediately = true;
      state.submitBanner = null;
      let createRes;
      try {
        createRes = await ApiClient.createQuestion(payload);
      } catch (err) {
        state.submitBanner = { type: "warn", message: err.message || "Could not save question." };
        renderSubmit();
        throw err;
      }
      state.submitDraft = defaultDraft();
      if (createRes?.merged_classes && createRes?.message) {
        showToast(createRes.message);
      } else {
        showToast(payload.publish_immediately ? tr.verifiedToast : tr.submittedSuccess);
      }
      if (state.user?.role === "admin") {
        state.tab = "admin";
        state.adminSubTab = "all";
      } else {
        state.tab = payload.publish_immediately ? "practice" : "mine";
      }
      await loadAllTabData();
    }
  );

  // Modal listeners
  els.modalBackdrop.addEventListener("click", (e) => {
    if (e.target === els.modalBackdrop || e.target.id === "modal-close") closeModal();
  });

  els.modalSheet.addEventListener("click", async (e) => {
    if (e.target.id === "btn-modal-send-otp") {
      const ch = e.target.getAttribute("data-channel") || "mobile";
      await handleSendOtp(ch === "email" ? "modal-pw-target" : "modal-pw-mobile", "reset_password", ch);
      return;
    }
    if (e.target.id === "btn-logout") {
      await ApiClient.logout().catch(() => {});
      ApiClient.setToken("");
      stopMockTimer();
      state.mockSession = null;
      state.user = null;
      state.authTab = "login";
      closeModal();
      await loadAllTabData();
      return;
    }
    if (e.target.id === "btn-gen-reset-pw") {
      const chars = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#";
      let generated = "";
      const buf = new Uint32Array(10);
      if (window.crypto && window.crypto.getRandomValues) {
        window.crypto.getRandomValues(buf);
      } else {
        for (let i = 0; i < buf.length; i++) buf[i] = Math.floor(Math.random() * 1e9);
      }
      for (let i = 0; i < buf.length; i++) {
        generated += chars[buf[i] % chars.length];
      }
      const p1 = document.getElementById("admin-reset-new-pw");
      const p2 = document.getElementById("admin-reset-confirm-pw");
      if (p1) p1.value = generated;
      if (p2) p2.value = generated;
      return;
    }
    if (e.target.id === "btn-save-server") {
      const inp = document.getElementById("input-server-url");
      if (inp) {
        ApiClient.setServerUrl(inp.value);
        ApiClient.setToken("");
        state.user = null;
        showToast("Server URL saved, connecting...");
        await refreshSessionAndData();
      }
    }
  });

  els.modalSheet.addEventListener("submit", async (e) => {
    if (e.target.id === "modal-change-pw-form") {
      e.preventDefault();
      const payload = Object.fromEntries(new FormData(e.target).entries());
      payload.otp_channel = document.getElementById("btn-modal-send-otp")?.getAttribute("data-channel") || "email";
      try {
        const res = await ApiClient.resetPasswordOtp(payload);
        ApiClient.setToken("");
        state.user = null;
        state.authTab = "login";
        closeModal();
        showToast(res.message || "Password changed! Please sign in again.");
        await loadAllTabData();
      } catch (err) {
        showToast(err.message);
      }
      return;
    }

    if (e.target.id === "admin-block-user-form") {
      e.preventDefault();
      const tr = t();
      const uid = Number(e.target.getAttribute("data-user-id"));
      const fd = new FormData(e.target);
      const choice = String(fd.get("duration_choice") || "1440");
      const reason = String(fd.get("block_reason") || "").trim();
      const payload = { block_reason: reason };
      if (choice === "indefinite") {
        payload.is_active = false;
      } else if (choice === "custom") {
        const rawLocal = String(fd.get("custom_until") || "").trim();
        const dt = new Date(rawLocal);
        if (!rawLocal || Number.isNaN(dt.getTime()) || dt.getTime() <= Date.now()) {
          showToast("Please choose a valid future date & time.");
          return;
        }
        payload.blocked_until = dt.toISOString();
      } else {
        payload.block_duration_minutes = Number(choice);
      }
      try {
        await ApiClient.adminUpdateUser(uid, payload);
        closeModal();
        showToast(tr.userBlockedToast);
        await loadAllTabData();
      } catch (err) {
        showToast(err.message);
      }
      return;
    }

    if (e.target.id === "admin-reset-pw-form") {
      e.preventDefault();
      const tr = t();
      const uid = Number(e.target.getAttribute("data-user-id"));
      const fd = new FormData(e.target);
      const newPassword = String(fd.get("new_password") || "");
      const confirmPassword = String(fd.get("confirm_password") || "");
      if (newPassword.length < 6) {
        showToast("Password must be at least 6 characters.");
        return;
      }
      if (newPassword !== confirmPassword) {
        showToast("Passwords do not match.");
        return;
      }
      try {
        await ApiClient.adminResetUserPassword(uid, { new_password: newPassword });
        closeModal();
        showToast(tr.userPwResetToast);
        await loadAllTabData();
      } catch (err) {
        showToast(err.message);
      }
      return;
    }

    if (e.target.id === "admin-user-form") {
      e.preventDefault();
      const editId = e.target.getAttribute("data-edit-id");
      const payload = Object.fromEntries(new FormData(e.target).entries());
      if (payload.role === "admin" || payload.user_category === "teacher") {
        payload.student_class = "";
      }
      if (editId && !payload.password) delete payload.password;
      try {
        if (editId) {
          await ApiClient.adminUpdateUser(Number(editId), payload);
        } else {
          await ApiClient.adminCreateUser(payload);
        }
        closeModal();
        showToast("User saved!");
        await loadAllTabData();
      } catch (err) {
        showToast(err.message);
      }
    }
  });

  els.modalSheet.addEventListener("change", (e) => {
    if (e.target.id === "admin-user-role" || e.target.id === "admin-user-category") {
      const roleEl = document.getElementById("admin-user-role");
      const catEl = document.getElementById("admin-user-category");
      const wrap = document.getElementById("admin-user-class-wrap");
      if (wrap) {
        const hide = roleEl?.value === "admin" || catEl?.value === "teacher";
        wrap.classList.toggle("hidden", hide);
      }
      return;
    }
    if (e.target.id === "block-duration-choice") {
      const wrap = document.getElementById("block-custom-until-wrap");
      if (wrap) wrap.classList.toggle("hidden", e.target.value !== "custom");
    }
  });

  if ("serviceWorker" in navigator && !ApiClient.isBundledAppOrigin()) {
    navigator.serviceWorker.register("sw.js").then((reg) => reg.update().catch(() => {})).catch(() => {});
  }

  resetPracticeInteraction();
  refreshSessionAndData();
})();
