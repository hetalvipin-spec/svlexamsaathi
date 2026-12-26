window.ExamComponents = (() => {
  const COMPETITIVE_EXAMS = [];

  const COMPETITIVE_STATES = [
    "Gujarat",
    "Rajasthan",
    "MP",
    "Maharashtra",
    "UP",
    "Bihar",
    "Delhi",
    "Haryana",
    "Punjab",
    "Karnataka",
    "Tamil Nadu",
    "West Bengal",
    "Odisha",
    "Kerala",
    "Telangana",
    "Andhra Pradesh",
    "National"
  ];
  const SCHOOL_BOARDS = [];
  const SCHOOL_CLASSES = [
    "Class 5",
    "Class 6",
    "Class 7",
    "Class 8",
    "Class 9",
    "Class 10",
    "Class 11",
    "Class 12"
  ];
  const SCHOOL_STREAMS = ["Science", "Commerce", "Humanities"];

  const SUBJECT_LIST = [
    "gk",
    "state_gk",
    "polity",
    "science",
    "math",
    "reasoning",
    "english",
    "hindi",
    "gujarati",
    "computer",
    "it_402",
    "ip",
    "libreoffice_impress_6_3",
    "rural_economy",
    "social_science",
    "history",
    "geography",
    "economics",
    "physics",
    "chemistry",
    "biology",
    "accountancy",
    "business_studies",
    "political_science",
    "sociology",
    "pedagogy",
    "banking_awareness",
    "current_affairs"
  ];

  const MAX_CLASSES_PER_QUESTION = 10;

  function parseGrades(raw) {
    if (!raw) return [];
    const items = Array.isArray(raw) ? raw : String(raw).split(/[,;]+/);
    const seen = new Set();
    const out = [];
    for (const part of items) {
      const clean = String(part || "").replace(/\s+/g, " ").trim();
      if (!clean) continue;
      const low = clean.toLowerCase();
      if (low === "all") {
        if (!seen.has("all")) {
          seen.add("all");
          out.push("All");
        }
        continue;
      }
      if (!seen.has(low)) {
        seen.add(low);
        out.push(clean);
      }
    }
    const specific = out.filter((g) => g.toLowerCase() !== "all");
    return specific.length ? specific : (out.length ? ["All"] : []);
  }

  function formatGrades(grades) {
    const clean = parseGrades(grades);
    return clean.length ? clean.join(", ") : "All";
  }

  function gradeMatches(rawGrade, targetGrade) {
    const target = String(targetGrade || "").replace(/\s+/g, " ").trim().toLowerCase();
    if (!target || target === "all") return true;
    return parseGrades(rawGrade || "All").some((g) => g.toLowerCase() === target);
  }

  function isSeniorClass(grade) {
    return parseGrades(grade).some((g) => g === "Class 11" || g === "Class 12");
  }

  function getSubjectsForCriteria(category, examName, grade, stream) {
    if (category === "school_exam") {
      if (isSeniorClass(grade)) {
        if (stream === "Science") return ["physics", "chemistry", "math", "biology", "ip"];
        if (stream === "Commerce") return ["accountancy", "business_studies", "economics", "math", "english", "ip"];
        if (stream === "Humanities") return ["history", "political_science", "geography", "economics", "sociology", "hindi", "english", "ip"];
        return [
          "physics",
          "chemistry",
          "math",
          "biology",
          "accountancy",
          "business_studies",
          "economics",
          "history",
          "political_science",
          "geography",
          "sociology",
          "english",
          "hindi",
          "ip"
        ];
      }
      return ["english", "hindi", "math", "science", "social_science", "computer", "it_402", "gujarati"];
    }
    return [
      "gk",
      "state_gk",
      "math",
      "reasoning",
      "english",
      "hindi",
      "gujarati",
      "computer",
      "libreoffice_impress_6_3",
      "polity",
      "rural_economy",
      "banking_awareness",
      "pedagogy",
      "physics",
      "chemistry",
      "biology",
      "history",
      "geography",
      "economics",
      "current_affairs"
    ];
  }

  const SUBJECT_MINOR_WORDS = new Set(["to", "of", "and", "in", "for", "on", "with", "the", "a", "an", "by"]);

  function formatSubjectLabel(subject, trObj = null) {
    const raw = String(subject || "").trim();
    if (!raw) return "";
    const map = trObj && trObj.subjects ? trObj.subjects : null;
    if (map) {
      if (map[raw]) return map[raw];
      const lowerKey = raw.toLowerCase();
      if (map[lowerKey]) return map[lowerKey];
    }
    if (raw.includes("-")) {
      return raw
        .replace(/_/g, " ")
        .replace(/\s*-\s*/g, "-")
        .trim()
        .split("-")
        .map((seg) =>
          seg
            .trim()
            .split(/\s+/)
            .map((w) => (w ? w.charAt(0).toUpperCase() + w.slice(1) : ""))
            .join(" ")
        )
        .join("-");
    }
    return raw
      .replace(/_/g, " ")
      .replace(/\s+/g, " ")
      .trim()
      .split(" ")
      .map((word, idx) => {
        const lower = word.toLowerCase();
        if (idx > 0 && SUBJECT_MINOR_WORDS.has(lower)) return lower;
        return lower ? lower.charAt(0).toUpperCase() + lower.slice(1) : "";
      })
      .join(" ");
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function pickQuestionContent(q, medium, bilingual) {
    let primary = null;
    let primaryLang = "en";
    if (medium === "gu" && q.content_gu) {
      primary = q.content_gu;
      primaryLang = "gu";
    } else if (medium === "hi" && q.content_hi) {
      primary = q.content_hi;
      primaryLang = "hi";
    } else if (q.content_en) {
      primary = q.content_en;
      primaryLang = "en";
    } else if (q.content_hi) {
      primary = q.content_hi;
      primaryLang = "hi";
    } else {
      primary = q.content_gu;
      primaryLang = "gu";
    }

    let secondary = null;
    if (bilingual) {
      if (primaryLang !== "en" && q.content_en) secondary = q.content_en;
      else if (primaryLang !== "hi" && q.content_hi) secondary = q.content_hi;
      else if (primaryLang !== "gu" && q.content_gu) secondary = q.content_gu;
    }
    return { primary, primaryLang, secondary };
  }

  function normalizeText(val) {
    return String(val ?? "").trim().toLowerCase().replace(/\s+/g, " ");
  }

  function deterministicShuffle(items, seed) {
    const arr = items.map((item, idx) => ({ item, origIdx: idx }));
    let s = (seed * 9301 + 49297) % 233280;
    for (let i = arr.length - 1; i > 0; i--) {
      s = (s * 9301 + 49297) % 233280;
      const j = s % (i + 1);
      [arr[i], arr[j]] = [arr[j], arr[i]];
    }
    if (arr.length > 1 && arr.every((x, i) => x.origIdx === i)) {
      [arr[0], arr[1]] = [arr[1], arr[0]];
    }
    return arr;
  }

  function renderQuestionBody(q, qState, t, primary, secondary, readOnly = false) {
    if (q.qtype === "objective") {
      const letters = ["A", "B", "C", "D"];
      return `<div class="option-list">
        ${primary.options
          .map((opt, idx) => {
            const secOpt = secondary?.options?.[idx]
              ? `<div style="font-size:0.8rem;color:var(--text-soft)">${escapeHtml(secondary.options[idx])}</div>`
              : "";
            let cls = "option-btn";
            if (qState.checked && typeof primary.correctIndex === "number") {
              if (idx === primary.correctIndex) cls += " correct";
              else if (qState.selectedOption === idx) cls += " wrong";
            } else if (qState.selectedOption === idx) {
              cls += " selected";
            }
            return `
              <button type="button" class="${cls}" data-action="pick-option" data-idx="${idx}" ${readOnly ? "disabled" : ""}>
                <span class="option-key">${letters[idx]}</span>
                <div>
                  <div>${escapeHtml(opt)}</div>
                  ${secOpt}
                </div>
              </button>`;
          })
          .join("")}
      </div>`;
    }

    if (q.qtype === "true_false") {
      const tfChoices = [
        { val: true, label: t.trueLabel },
        { val: false, label: t.falseLabel }
      ];
      return `<div class="tf-grid">
        ${tfChoices
          .map((c) => {
            let cls = "tf-btn";
            if (qState.checked && typeof primary.correctBool === "boolean") {
              if (c.val === primary.correctBool) cls += " correct";
              else if (qState.selectedBool === c.val) cls += " wrong";
            } else if (qState.selectedBool === c.val) {
              cls += " selected";
            }
            return `<button type="button" class="${cls}" data-action="pick-tf" data-val="${c.val}" ${readOnly ? "disabled" : ""}>${escapeHtml(c.label)}</button>`;
          })
          .join("")}
      </div>`;
    }

    if (q.qtype === "one_word" || q.qtype === "fill_blank") {
      const hintBtn = primary.hint && !qState.showHint && !readOnly
        ? `<button type="button" class="btn btn-soft btn-sm" data-action="show-hint">${escapeHtml(t.showHint)}</button>`
        : "";
      const hintBox = primary.hint && qState.showHint
        ? `<div class="info-banner" style="margin-top:8px"><strong>${escapeHtml(t.hintLabel)}:</strong> ${escapeHtml(primary.hint)}</div>`
        : "";
      return `
        <div class="form-group" style="margin-bottom:8px">
          <input type="text" class="input" id="one-word-input" placeholder="${escapeHtml(t.oneWordPlaceholder)}" value="${escapeHtml(qState.oneWordText || "")}" ${readOnly ? "disabled" : ""} />
        </div>
        ${hintBtn}
        ${hintBox}
      `;
    }

    if (q.qtype === "matching") {
      const shuffledRight = deterministicShuffle(primary.pairs, q.id || 1);
      const pairMap = qState.matchPairs || {};
      return `
        <p style="font-size:0.8rem;color:var(--text-muted);margin:0 0 8px">${escapeHtml(t.matchingHelp)}</p>
        <div class="match-columns">
          <div class="match-col">
            <div class="form-label">${escapeHtml(t.colA)}</div>
            ${primary.pairs
              .map((p, lIdx) => {
                const isPaired = pairMap[lIdx] !== undefined;
                const activeCls = qState.activeLeft === lIdx ? "active-left" : "";
                const tag = isPaired
                  ? `<span class="pair-tag pair-c${lIdx % 6}">${lIdx + 1}</span>`
                  : `<span class="badge badge-muted">${lIdx + 1}</span>`;
                return `
                  <button type="button" class="match-item ${activeCls}" data-action="pick-left" data-idx="${lIdx}" ${readOnly ? "disabled" : ""}>
                    <span>${escapeHtml(p.left)}</span>
                    ${tag}
                  </button>`;
              })
              .join("")}
          </div>
          <div class="match-col">
            <div class="form-label">${escapeHtml(t.colB)}</div>
            ${shuffledRight
              .map(({ item, origIdx }) => {
                const matchedLeft = Object.keys(pairMap).find((k) => pairMap[k] === origIdx);
                let tag = "";
                if (matchedLeft !== undefined) {
                  const lNum = Number(matchedLeft);
                  tag = `<span class="pair-tag pair-c${lNum % 6}">${lNum + 1}</span>`;
                }
                return `
                  <button type="button" class="match-item" data-action="pick-right" data-orig-idx="${origIdx}" ${readOnly ? "disabled" : ""}>
                    <span>${escapeHtml(item.right)}</span>
                    ${tag}
                  </button>`;
              })
              .join("")}
          </div>
        </div>
        ${!readOnly && Object.keys(pairMap).length > 0 ? `<button type="button" class="btn btn-outline btn-sm" style="margin-top:8px" data-action="clear-pairs">${escapeHtml(t.clearPairs)}</button>` : ""}
      `;
    }

    return "";
  }

  function renderPracticeCard(q, qState, t, medium, bilingual, options = {}) {
    const { isMockActive = false, isLocked = false } = options;
    const { primary, secondary } = pickQuestionContent(q, medium, bilingual);
    const subjLabel = formatSubjectLabel(q.subject, t);
    const typeLabel = t.qtypes[q.qtype] || q.qtype;
    const bodyHtml = renderQuestionBody(q, qState, t, primary, secondary, Boolean(qState.checked) || isLocked);

    let feedbackHtml = "";
    if (!isMockActive && qState.checked) {
      let correctSummary = "";
      if (q.qtype === "objective") {
        correctSummary = `${["A", "B", "C", "D"][primary.correctIndex]}: ${primary.options[primary.correctIndex]}`;
      } else if (q.qtype === "true_false") {
        correctSummary = primary.correctBool ? t.trueLabel : t.falseLabel;
      } else if (q.qtype === "one_word" || q.qtype === "fill_blank") {
        correctSummary = primary.answer;
      } else if (q.qtype === "matching") {
        correctSummary = primary.pairs.map((p) => `${p.left} ↔ ${p.right}`).join(" | ");
      }
      feedbackHtml = `
        <div class="feedback-box ${qState.isCorrect ? "ok" : "bad"}">
          <div><strong>${escapeHtml(qState.isCorrect ? t.correctMsg : t.wrongMsg)}</strong></div>
          ${!qState.isCorrect ? `<div style="margin-top:4px"><strong>${escapeHtml(t.correctAnswerIs)}:</strong> ${escapeHtml(correctSummary)}</div>` : ""}
          ${primary.explanation ? `<div style="margin-top:4px"><strong>${escapeHtml(t.explanation)}:</strong> ${escapeHtml(primary.explanation)}</div>` : ""}
        </div>`;
    }

    const scopeParts = [q.exam_name];
    if (q.state_name && q.state_name !== "All") scopeParts.push(q.state_name);
    if (q.grade && q.grade !== "All") scopeParts.push(q.grade);
    if (q.stream && q.stream !== "All") scopeParts.push(q.stream);
    const diffKey = String(q.difficulty || "medium").toLowerCase();
    const diffBadgeCls = diffKey === "easy" ? "badge-verified" : (diffKey === "hard" ? "badge-rejected" : "badge-pending");
    const diffLabel = t.difficulties?.[diffKey] || diffKey;

    return `
      <div class="card">
        <div class="badge-row">
          <span class="badge badge-primary">${escapeHtml(scopeParts.join(" • "))}</span>
          <span class="badge badge-sky">${escapeHtml(subjLabel)}</span>
          <span class="badge badge-muted">${escapeHtml(q.topic)}</span>
          <span class="badge badge-muted">${escapeHtml(typeLabel)}</span>
          <span class="badge ${diffBadgeCls}">${escapeHtml(diffLabel)}</span>
          ${q.image_data ? `<span class="badge badge-pending">📷 Photo</span>` : ""}
          <span class="badge badge-verified">+1 Mark</span>
        </div>

        ${isLocked ? `<div class="warn-banner" style="margin-bottom:10px">⏱ ${escapeHtml(t.qLockedMsg)}</div>` : ""}

        ${q.image_data ? `
          <div class="q-image-box">
            <img src="${escapeHtml(q.image_data)}" alt="Question visual" />
          </div>` : ""}

        <p class="q-prompt">${escapeHtml(primary.prompt)}</p>
        ${secondary ? `<div class="q-prompt-secondary">${escapeHtml(secondary.prompt)}</div>` : ""}

        ${bodyHtml}
        ${feedbackHtml}

        ${!isMockActive ? `
          <div class="divider"></div>
          <div class="meta-line">
            <span>${escapeHtml(t.submittedBy)}: <strong>${escapeHtml(q.author_name || "Admin")}</strong></span>
            ${q.verified_by_name ? `<span>✓ ${escapeHtml(t.verifiedBy)}: ${escapeHtml(q.verified_by_name)}</span>` : ""}
          </div>` : ""}
      </div>`;
  }

  function evaluateAnswer(q, qState, medium) {
    const { primary } = pickQuestionContent(q, medium, false);
    if (q.qtype === "objective") {
      if (qState.selectedOption === null || qState.selectedOption === undefined) return null;
      return qState.selectedOption === primary.correctIndex;
    }
    if (q.qtype === "true_false") {
      if (qState.selectedBool === null || qState.selectedBool === undefined) return null;
      return qState.selectedBool === primary.correctBool;
    }
    if (q.qtype === "one_word" || q.qtype === "fill_blank") {
      const typed = normalizeText(qState.oneWordText);
      if (!typed) return null;
      const allAcceptable = [];
      if (q.content_en?.acceptableAnswers) allAcceptable.push(...q.content_en.acceptableAnswers);
      if (q.content_hi?.acceptableAnswers) allAcceptable.push(...q.content_hi.acceptableAnswers);
      if (q.content_gu?.acceptableAnswers) allAcceptable.push(...q.content_gu.acceptableAnswers);
      if (primary.answer) allAcceptable.push(primary.answer);
      return allAcceptable.some((ans) => normalizeText(ans) === typed);
    }
    if (q.qtype === "matching") {
      const pairs = qState.matchPairs || {};
      if (Object.keys(pairs).length < primary.pairs.length) return null;
      return primary.pairs.every((_, idx) => pairs[idx] === idx);
    }
    return false;
  }

  function isQuestionAnswered(q, qState) {
    if (!qState) return false;
    if (q.qtype === "objective") return qState.selectedOption !== null && qState.selectedOption !== undefined;
    if (q.qtype === "true_false") return qState.selectedBool !== null && qState.selectedBool !== undefined;
    if (q.qtype === "one_word" || q.qtype === "fill_blank") return Boolean((qState.oneWordText || "").trim());
    if (q.qtype === "matching") {
      const len = (q.content_en?.pairs || q.content_hi?.pairs || q.content_gu?.pairs || []).length;
      return Object.keys(qState.matchPairs || {}).length >= len;
    }
    return false;
  }

  function toServerAnswerPayload(q, qState) {
    if (!qState || !isQuestionAnswered(q, qState)) return null;
    if (q.qtype === "objective") return { selectedIndex: qState.selectedOption };
    if (q.qtype === "true_false") return { selectedBool: qState.selectedBool };
    if (q.qtype === "one_word" || q.qtype === "fill_blank") return { text: (qState.oneWordText || "").trim() };
    if (q.qtype === "matching") return { pairs: qState.matchPairs };
    return null;
  }

  function blankLangObj() {
    return {
      prompt: "",
      options: ["", "", "", ""],
      answer: "",
      acceptableAnswers: [],
      hint: "",
      pairs: [{ left: "", right: "" }, { left: "", right: "" }, { left: "", right: "" }],
      explanation: ""
    };
  }

  function defaultDraft(existing = null) {
    if (existing) {
      const hasEn = Boolean(existing.content_en);
      const hasHi = Boolean(existing.content_hi);
      const hasGu = Boolean(existing.content_gu);
      return {
        id: existing.id,
        qtype: existing.qtype,
        exam_category: existing.exam_category || "competitive",
        exam_name: existing.exam_name || "",
        state_name: existing.state_name || "All",
        grade: existing.grade || "All",
        stream: existing.stream || "All",
        subject: existing.subject || "gk",
        topic: existing.topic || "",
        difficulty: existing.difficulty || "medium",
        status: existing.status || "pending",
        admin_note: existing.admin_note || "",
        customSubject: "",
        image_data: existing.image_data || "",
        langs: { en: hasEn, hi: hasHi, gu: hasGu },
        correctIndex: existing.content_en?.correctIndex ?? existing.content_hi?.correctIndex ?? existing.content_gu?.correctIndex ?? 0,
        correctBool: existing.content_en?.correctBool ?? existing.content_hi?.correctBool ?? existing.content_gu?.correctBool ?? true,
        pairCount: existing.content_en?.pairs?.length ?? existing.content_hi?.pairs?.length ?? existing.content_gu?.pairs?.length ?? 3,
        en: existing.content_en ? JSON.parse(JSON.stringify(existing.content_en)) : blankLangObj(),
        hi: existing.content_hi ? JSON.parse(JSON.stringify(existing.content_hi)) : blankLangObj(),
        gu: existing.content_gu ? JSON.parse(JSON.stringify(existing.content_gu)) : blankLangObj()
      };
    }
    return {
      id: null,
      qtype: "objective",
      exam_category: "competitive",
      exam_name: "",
      state_name: "National",
      grade: "All",
      stream: "All",
      subject: "gk",
      topic: "",
      difficulty: "medium",
      status: "pending",
      admin_note: "",
      customSubject: "",
      image_data: "",
      langs: { en: true, hi: true, gu: false },
      correctIndex: 0,
      correctBool: true,
      pairCount: 3,
      en: blankLangObj(),
      hi: blankLangObj(),
      gu: blankLangObj()
    };
  }

  function renderMediumInputs(draft, lang, t) {
    const data = draft[lang];
    const title = lang === "en" ? t.englishSection : (lang === "hi" ? t.hindiSection : t.gujaratiSection);
    let typeSpecificHtml = "";

    if (draft.qtype === "objective") {
      const letters = ["A", "B", "C", "D"];
      typeSpecificHtml = `
        <div class="form-group">
          <label class="form-label">${escapeHtml(t.optionsLabel)}</label>
          ${[0, 1, 2, 3]
            .map((i) => `
              <div style="display:flex;align-items:center;gap:8px;margin-bottom:6px">
                <input type="radio" name="correctIndex-${lang}" value="${i}" data-draft-radio="correctIndex" ${draft.correctIndex === i ? "checked" : ""} />
                <span class="badge badge-muted">${letters[i]}</span>
                <input type="text" class="input" data-lang="${lang}" data-field="option" data-idx="${i}" value="${escapeHtml(data.options?.[i] || "")}" placeholder="${letters[i]}" />
              </div>`)
            .join("")}
        </div>`;
    } else if (draft.qtype === "one_word" || draft.qtype === "fill_blank") {
      const alts = Array.isArray(data.acceptableAnswers) ? data.acceptableAnswers.join(", ") : (data.acceptableAnswers || "");
      typeSpecificHtml = `
        <div class="form-group">
          <label class="form-label">${escapeHtml(t.oneWordAnsLabel)}</label>
          <input type="text" class="input" data-lang="${lang}" data-field="answer" value="${escapeHtml(data.answer || "")}" />
        </div>
        <div class="form-group">
          <label class="form-label">${escapeHtml(t.oneWordAltsLabel)}</label>
          <input type="text" class="input" data-lang="${lang}" data-field="acceptableAnswers" value="${escapeHtml(alts)}" />
        </div>
        <div class="form-group">
          <label class="form-label">${escapeHtml(t.hintInputLabel)}</label>
          <input type="text" class="input" data-lang="${lang}" data-field="hint" value="${escapeHtml(data.hint || "")}" />
        </div>`;
    } else if (draft.qtype === "matching") {
      const pairs = data.pairs || [];
      while (pairs.length < draft.pairCount) pairs.push({ left: "", right: "" });
      typeSpecificHtml = `
        <div class="form-group">
          <label class="form-label">${escapeHtml(t.pairsLabel)}</label>
          ${pairs.slice(0, draft.pairCount).map((p, idx) => `
            <div class="form-row-2" style="margin-bottom:6px">
              <input type="text" class="input" data-lang="${lang}" data-field="pair-left" data-idx="${idx}" placeholder="${escapeHtml(t.colA)} #${idx + 1}" value="${escapeHtml(p.left || "")}" />
              <input type="text" class="input" data-lang="${lang}" data-field="pair-right" data-idx="${idx}" placeholder="${escapeHtml(t.colB)} #${idx + 1}" value="${escapeHtml(p.right || "")}" />
            </div>`).join("")}
        </div>`;
    }

    return `
      <div class="card" style="background:var(--bg-shell);margin-bottom:10px">
        <div class="section-header" style="margin-bottom:10px">
          <span class="badge badge-primary">${escapeHtml(title)}</span>
        </div>
        <div class="form-group">
          <label class="form-label">${escapeHtml(t.questionTextLabel)}</label>
          <textarea class="textarea" data-lang="${lang}" data-field="prompt">${escapeHtml(data.prompt || "")}</textarea>
        </div>
        ${typeSpecificHtml}
        <div class="form-group" style="margin-bottom:0">
          <label class="form-label">${escapeHtml(t.explanationLabel)}</label>
          <textarea class="textarea" style="min-height:56px" data-lang="${lang}" data-field="explanation">${escapeHtml(data.explanation || "")}</textarea>
        </div>
      </div>`;
  }

  function renderQuestionForm(draft, t, options = {}) {
    const {
      isAdmin = false,
      allowMultiClass = isAdmin,
      lockedGrade = "",
      submitLabel = t.submitForReview,
      showAdminPublishToggle = false,
      adminPublishChecked = false,
      extraExams = [],
      extraStates = [],
      extraGrades = [],
      extraSubjects = [],
      isEdit = Boolean(draft.id)
    } = options;
    const isSchool = draft.exam_category === "school_exam";
    const examSuggestions = [...new Set(extraExams.filter(Boolean))];
    const stateSuggestions = [...new Set(["All", "National", ...COMPETITIVE_STATES, ...extraStates])];
    const selectedGrades = parseGrades(lockedGrade || draft.grade || (isSchool ? "Class 10" : "All"));
    const selectedSpecific = selectedGrades.filter((g) => g.toLowerCase() !== "all");
    const gradeSuggestions = [...new Set([...SCHOOL_CLASSES, "Graduate", "Postgraduate", ...extraGrades.filter((g) => g && g.toLowerCase() !== "all"), ...selectedSpecific])];
    const streamSuggestions = ["All", ...SCHOOL_STREAMS];
    const showStream = isAdmin || (isSchool && isSeniorClass(lockedGrade || draft.grade));
    const subjOptions = isAdmin
      ? [...new Set([...SUBJECT_LIST, ...extraSubjects])]
      : getSubjectsForCriteria(draft.exam_category, draft.exam_name, lockedGrade || draft.grade, draft.stream);
    if (draft.subject && draft.subject !== "__custom__" && !subjOptions.includes(draft.subject)) {
      subjOptions.unshift(draft.subject);
    }

    const stateFieldHtml = isAdmin
      ? `
        <div class="form-group">
          <label class="form-label">${escapeHtml(t.stateInputLabel)}</label>
          <input type="text" class="input" list="state-name-datalist" data-draft-input="state_name" value="${escapeHtml(draft.state_name || "All")}" />
          <datalist id="state-name-datalist">
            ${stateSuggestions.map((st) => `<option value="${escapeHtml(st)}"></option>`).join("")}
          </datalist>
        </div>`
      : (!isSchool ? `
        <div class="form-group">
          <label class="form-label">${escapeHtml(t.stateInputLabel)}</label>
          <select class="select" data-draft-field="state_name">
            <option value="All" ${draft.state_name === "All" ? "selected" : ""}>${escapeHtml(t.allStatesOpt)}</option>
            ${COMPETITIVE_STATES.map((st) => `<option value="${escapeHtml(st)}" ${draft.state_name === st ? "selected" : ""}>${escapeHtml(st)}</option>`).join("")}
          </select>
        </div>` : "");

    const isAllSelected = selectedSpecific.length === 0;
    const gradeFieldHtml = lockedGrade
      ? `
        <div class="form-group">
          <label class="form-label">${escapeHtml(t.gradeInputLabel)}</label>
          <input type="text" class="input" value="${escapeHtml(lockedGrade)}" disabled />
        </div>`
      : (allowMultiClass ? `
        <div class="form-group" style="grid-column: 1 / -1">
          <div class="multi-grade-picker">
            <div class="multi-grade-header">
              <label class="form-label" style="margin:0">${escapeHtml(t.gradeInputLabel)} (select up to ${MAX_CLASSES_PER_QUESTION})</label>
              <span class="badge ${selectedSpecific.length >= MAX_CLASSES_PER_QUESTION ? "badge-pending" : "badge-muted"}">${isAllSelected ? "All classes" : `${selectedSpecific.length} / ${MAX_CLASSES_PER_QUESTION} selected`}</span>
            </div>
            <div class="multi-grade-chips">
              <button type="button" class="grade-chip ${isAllSelected ? "active" : ""}" data-draft-grade-toggle="All">All</button>
              ${gradeSuggestions.map((g) => {
                const active = selectedSpecific.some((sg) => sg.toLowerCase() === g.toLowerCase());
                return `<button type="button" class="grade-chip ${active ? "active" : ""}" data-draft-grade-toggle="${escapeHtml(g)}">${active ? "✓ " : ""}${escapeHtml(g)}</button>`;
              }).join("")}
            </div>
            <div class="multi-grade-custom">
              <input type="text" class="input" id="draft-custom-grade" placeholder="Add custom class (e.g. Class 4, Diploma)" maxlength="40" />
              <button type="button" class="btn btn-outline btn-sm" data-draft-grade-add="1">+ Add</button>
            </div>
          </div>
        </div>` : (isSchool ? `
        <div class="form-group">
          <label class="form-label">${escapeHtml(t.gradeInputLabel)}</label>
          <select class="select" data-draft-field="grade">
            ${SCHOOL_CLASSES.map((g) => `<option value="${escapeHtml(g)}" ${draft.grade === g ? "selected" : ""}>${escapeHtml(g)}</option>`).join("")}
          </select>
        </div>` : ""));

    const streamFieldHtml = showStream
      ? (isAdmin ? `
        <div class="form-group">
          <label class="form-label">${escapeHtml(t.streamInputLabel)}</label>
          <input type="text" class="input" list="stream-datalist" data-draft-input="stream" value="${escapeHtml(draft.stream || "All")}" />
          <datalist id="stream-datalist">
            ${streamSuggestions.map((sr) => `<option value="${escapeHtml(sr)}"></option>`).join("")}
          </datalist>
        </div>` : `
        <div class="form-group">
          <label class="form-label">${escapeHtml(t.streamInputLabel)}</label>
          <select class="select" data-draft-field="stream">
            <option value="All" ${draft.stream === "All" || draft.stream === "all" ? "selected" : ""}>${escapeHtml(t.allStreamsOpt)}</option>
            ${SCHOOL_STREAMS.map((sr) => `<option value="${escapeHtml(sr)}" ${draft.stream === sr ? "selected" : ""}>${escapeHtml(sr)}</option>`).join("")}
          </select>
        </div>`)
      : "";

    const subjectFieldHtml = `
      <div class="form-group">
        <label class="form-label">${escapeHtml(t.subjectLabel)}</label>
        <select class="select" data-draft-field="subject">
          ${subjOptions.map((s) => `<option value="${escapeHtml(s)}" ${draft.subject === s ? "selected" : ""}>${escapeHtml(formatSubjectLabel(s, t))}</option>`).join("")}
          ${isAdmin ? `<option value="__custom__" ${draft.subject === "__custom__" ? "selected" : ""}>${escapeHtml(t.customSubjectOpt)}</option>` : ""}
        </select>
        ${isAdmin && draft.subject === "__custom__" ? `
          <input type="text" class="input" style="margin-top:6px" data-draft-input="customSubject" value="${escapeHtml(draft.customSubject || "")}" placeholder="${escapeHtml(t.customSubjectPlaceholder)}" required />
        ` : ""}
      </div>`;

    return `
      <form id="question-form">
        <div class="form-row-2">
          <div class="form-group">
            <label class="form-label">${escapeHtml(t.mockCategoryLabel)}</label>
            <select class="select" data-draft-field="exam_category">
              <option value="competitive" ${!isSchool ? "selected" : ""}>${escapeHtml(t.examCategories.competitive)}</option>
              <option value="school_exam" ${isSchool ? "selected" : ""}>${escapeHtml(t.examCategories.school_exam)}</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">${escapeHtml(t.examNameInputLabel)}</label>
            <input type="text" class="input" list="exam-name-datalist" data-draft-input="exam_name" value="${escapeHtml(draft.exam_name)}" placeholder="${escapeHtml(isSchool ? "Enter board name" : "Enter exam name")}" required />
            <datalist id="exam-name-datalist">
              ${examSuggestions.map((e) => `<option value="${escapeHtml(e)}"></option>`).join("")}
            </datalist>
          </div>
        </div>

        ${isAdmin ? `
          <div class="form-row-2">
            ${stateFieldHtml}
            ${gradeFieldHtml}
          </div>
          <div class="form-row-2">
            ${streamFieldHtml}
            ${subjectFieldHtml}
          </div>
        ` : `
          <div class="form-row-2">
            ${stateFieldHtml || gradeFieldHtml}
            ${showStream ? streamFieldHtml : subjectFieldHtml}
          </div>
          ${showStream ? subjectFieldHtml : ""}
        `}

        ${isAdmin && isEdit ? `
          <div class="form-row-2">
            <div class="form-group">
              <label class="form-label">${escapeHtml(t.statusLabel)}</label>
              <select class="select" data-draft-field="status">
                ${["pending", "verified", "rejected"]
                  .map((st) => `<option value="${st}" ${draft.status === st ? "selected" : ""}>${escapeHtml(t.statuses[st] || st)}</option>`)
                  .join("")}
              </select>
            </div>
            <div class="form-group">
              <label class="form-label">${escapeHtml(t.adminNoteLabel)}</label>
              <input type="text" class="input" data-draft-input="admin_note" value="${escapeHtml(draft.admin_note || "")}" />
            </div>
          </div>
        ` : ""}

        <div class="form-row-2">
          <div class="form-group">
            <label class="form-label">${escapeHtml(t.topicInputLabel)}</label>
            <input type="text" class="input" data-draft-input="topic" value="${escapeHtml(draft.topic)}" required />
          </div>
          <div class="form-group">
            <label class="form-label">${escapeHtml(t.questionTypeLabel)}</label>
            <select class="select" data-draft-field="qtype">
              ${["objective", "true_false", "one_word", "fill_blank", "matching"]
                .map((qt) => `<option value="${qt}" ${draft.qtype === qt ? "selected" : ""}>${escapeHtml(t.qtypes[qt])}</option>`)
                .join("")}
            </select>
          </div>
        </div>

        <div class="form-row-2">
          <div class="form-group">
            <label class="form-label">${escapeHtml(t.difficultyLabel)}</label>
            <select class="select" data-draft-field="difficulty">
              ${["easy", "medium", "hard"]
                .map((d) => `<option value="${d}" ${draft.difficulty === d ? "selected" : ""}>${escapeHtml(t.difficulties[d])}</option>`)
                .join("")}
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">${escapeHtml(t.enterMediumLabel)}</label>
            <div class="chip-group" style="padding-top:4px">
              ${[["en", "EN"], ["hi", "हिंदी"]].map(([code, lbl]) => `
                <button type="button" class="choice-chip ${draft.langs[code] ? "active" : ""}" data-draft-lang="${code}">${lbl}</button>
              `).join("")}
            </div>
          </div>
        </div>

        <div class="card" style="background:var(--bg-shell);margin-bottom:12px;padding:12px">
          <label class="form-label" style="display:block;margin-bottom:6px">${escapeHtml(t.photoLabel)}</label>
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:6px">
            <input type="file" accept="image/*" id="q-photo-file" style="font-size:0.78rem;max-width:220px" />
            ${draft.image_data ? `<button type="button" class="btn btn-outline btn-sm" data-action="clear-photo">${escapeHtml(t.removePhotoBtn)}</button>` : ""}
          </div>
          <input type="url" class="input" data-draft-input="image_data" placeholder="https://... or uploaded photo data" value="${escapeHtml(draft.image_data || "")}" />
          <div style="font-size:0.72rem;color:var(--text-soft);margin-top:4px">${escapeHtml(t.photoUploadHelp)}</div>
          ${draft.image_data ? `<div style="margin-top:8px"><img class="q-image-preview" src="${escapeHtml(draft.image_data)}" alt="Preview" /></div>` : ""}
        </div>

        ${draft.qtype === "true_false" ? `
          <div class="form-group">
            <label class="form-label">${escapeHtml(t.correctTfLabel)}</label>
            <div class="tf-grid">
              <button type="button" class="tf-btn ${draft.correctBool === true ? "selected" : ""}" data-draft-tf="true">${escapeHtml(t.trueLabel)}</button>
              <button type="button" class="tf-btn ${draft.correctBool === false ? "selected" : ""}" data-draft-tf="false">${escapeHtml(t.falseLabel)}</button>
            </div>
          </div>` : ""}

        ${draft.qtype === "matching" ? `
          <div class="btn-row" style="margin-bottom:10px">
            <button type="button" class="btn btn-soft btn-sm" data-action="add-pair" ${draft.pairCount >= 6 ? "disabled" : ""}>${escapeHtml(t.addPair)}</button>
            <button type="button" class="btn btn-outline btn-sm" data-action="remove-pair" ${draft.pairCount <= 2 ? "disabled" : ""}>${escapeHtml(t.removePair)}</button>
          </div>` : ""}

        ${draft.langs.en ? renderMediumInputs(draft, "en", t) : ""}
        ${draft.langs.hi ? renderMediumInputs(draft, "hi", t) : ""}

        ${isAdmin && showAdminPublishToggle ? `
          <label style="display:flex;align-items:center;gap:8px;font-size:0.84rem;font-weight:600;margin-bottom:12px">
            <input type="checkbox" id="chk-publish-direct" ${adminPublishChecked ? "checked" : ""} />
            <span>${escapeHtml(t.publishDirectlyAdmin)}</span>
          </label>` : ""}

        <button type="submit" class="btn btn-primary btn-block">${escapeHtml(submitLabel)}</button>
      </form>
    `;
  }

  function buildPayloadFromDraft(draft) {
    const buildSide = (lang) => {
      const src = draft[lang];
      const base = {
        prompt: (src.prompt || "").trim(),
        explanation: (src.explanation || "").trim()
      };
      if (draft.qtype === "objective") {
        return {
          ...base,
          options: [0, 1, 2, 3].map((i) => (src.options?.[i] || "").trim()),
          correctIndex: Number(draft.correctIndex)
        };
      }
      if (draft.qtype === "true_false") {
        return { ...base, correctBool: Boolean(draft.correctBool) };
      }
      if (draft.qtype === "one_word" || draft.qtype === "fill_blank") {
        const rawAlts = Array.isArray(src.acceptableAnswers)
          ? src.acceptableAnswers
          : String(src.acceptableAnswers || "")
              .split(",")
              .map((s) => s.trim())
              .filter(Boolean);
        return {
          ...base,
          answer: (src.answer || "").trim(),
          acceptableAnswers: rawAlts,
          hint: (src.hint || "").trim()
        };
      }
      if (draft.qtype === "matching") {
        return {
          ...base,
          pairs: (src.pairs || []).slice(0, draft.pairCount).map((p) => ({
            left: (p.left || "").trim(),
            right: (p.right || "").trim()
          }))
        };
      }
      return base;
    };

    const isSchool = draft.exam_category === "school_exam";
    const resolvedSubject = draft.subject === "__custom__"
      ? (draft.customSubject || "").trim().toLowerCase().replace(/[\s-]+/g, "_").replace(/^_+|_+$/g, "")
      : draft.subject;
    const payload = {
      qtype: draft.qtype,
      exam_category: draft.exam_category,
      exam_name: (draft.exam_name || "").trim(),
      state_name: (draft.state_name || "All").trim() || "All",
      grade: formatGrades(draft.grade || (isSchool ? "Class 10" : "All")),
      stream: (draft.stream || "All").trim() || "All",
      subject: resolvedSubject,
      topic: (draft.topic || "").trim(),
      difficulty: draft.difficulty,
      image_data: (draft.image_data || "").trim() || null,
      content_en: draft.langs.en ? buildSide("en") : null,
      content_hi: draft.langs.hi ? buildSide("hi") : null,
      content_gu: draft.langs.gu ? buildSide("gu") : null
    };
    if (draft.id) {
      payload.status = draft.status || "pending";
      payload.admin_note = (draft.admin_note || "").trim();
    }
    return payload;
  }

  function compressImageFile(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onerror = () => reject(new Error("Could not read image file."));
      reader.onload = () => {
        const img = new Image();
        img.onerror = () => reject(new Error("Unsupported image format."));
        img.onload = () => {
          const maxDim = 760;
          let { width, height } = img;
          if (width > maxDim || height > maxDim) {
            const scale = Math.min(maxDim / width, maxDim / height);
            width = Math.round(width * scale);
            height = Math.round(height * scale);
          }
          const canvas = document.createElement("canvas");
          canvas.width = width;
          canvas.height = height;
          const ctx = canvas.getContext("2d");
          ctx.fillStyle = "#ffffff";
          ctx.fillRect(0, 0, width, height);
          ctx.drawImage(img, 0, 0, width, height);
          resolve(canvas.toDataURL("image/jpeg", 0.78));
        };
        img.src = reader.result;
      };
      reader.readAsDataURL(file);
    });
  }

  return {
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
  };
})();
