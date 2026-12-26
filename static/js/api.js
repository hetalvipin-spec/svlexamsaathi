window.ApiClient = (() => {
  const TOKEN_KEY = "svlexamsaathi_token";
  const LEGACY_TOKEN_KEY = "examsetu_token";
  const SERVER_URL_KEY = "svlexamsaathi_server_url";
  const LEGACY_SERVER_URL_KEY = "examsetu_server_url";

  function isBundledAppOrigin() {
    return (
      window.location.protocol === "file:" ||
      window.location.hostname === "appassets.androidplatform.net"
    );
  }

  function getServerUrl() {
    const saved = (localStorage.getItem(SERVER_URL_KEY) || localStorage.getItem(LEGACY_SERVER_URL_KEY) || "").trim().replace(/\/+$/, "");
    if (saved) return saved;
    if (window.SVLEXAMSAATHI_DEFAULT_SERVER_URL || window.EXAMSETU_DEFAULT_SERVER_URL) {
      return String(window.SVLEXAMSAATHI_DEFAULT_SERVER_URL || window.EXAMSETU_DEFAULT_SERVER_URL).trim().replace(/\/+$/, "");
    }
    return isBundledAppOrigin() ? "http://10.0.2.2:8080" : "";
  }

  function setServerUrl(url) {
    const clean = (url || "").trim().replace(/\/+$/, "");
    if (clean) localStorage.setItem(SERVER_URL_KEY, clean);
    else localStorage.removeItem(SERVER_URL_KEY);
    localStorage.removeItem(LEGACY_SERVER_URL_KEY);
  }

  function getToken() {
    return localStorage.getItem(TOKEN_KEY) || localStorage.getItem(LEGACY_TOKEN_KEY) || "";
  }

  function setToken(token) {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(LEGACY_TOKEN_KEY);
  }

  async function request(path, options = {}) {
    const headers = { ...(options.headers || {}) };
    const token = getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    if (options.body !== undefined && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }
    const base = getServerUrl();
    const res = await fetch(`${base}${path}`, {
      method: options.method || "GET",
      headers,
      cache: "no-store",
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined
    });
    const text = await res.text();
    let data = {};
    try {
      data = text ? JSON.parse(text) : {};
    } catch {
      data = { error: text || "Unexpected server response" };
    }
    if (!res.ok) {
      const err = new Error(data.error || `Request failed (${res.status})`);
      err.status = res.status;
      throw err;
    }
    return data;
  }

  return {
    isBundledAppOrigin,
    getServerUrl,
    setServerUrl,
    getToken,
    setToken,
    health: () => request("/api/health"),
    catalog: () => request("/api/catalog"),
    me: () => request("/api/auth/me"),
    updateMe: (payload) => request("/api/auth/me", { method: "PATCH", body: payload }),
    sendOtp: (payload) => request("/api/auth/send-otp", { method: "POST", body: payload }),
    verifyOtpRegister: (payload) => request("/api/auth/verify-otp-register", { method: "POST", body: payload }),
    resetPasswordOtp: (payload) => request("/api/auth/reset-password-otp", { method: "POST", body: payload }),
    login: (payload) => request("/api/auth/login", { method: "POST", body: payload }),
    logout: () => request("/api/auth/logout", { method: "POST" }),
    stats: () => request("/api/stats"),
    listQuestions: (params = {}) => {
      const qs = new URLSearchParams();
      Object.entries(params).forEach(([k, v]) => {
        if (v !== undefined && v !== null && v !== "") qs.set(k, v);
      });
      return request(`/api/questions?${qs.toString()}`);
    },
    createQuestion: (payload) => request("/api/questions", { method: "POST", body: payload }),
    updateQuestion: (id, payload) => request(`/api/questions/${id}`, { method: "PUT", body: payload }),
    deleteQuestion: (id) => request(`/api/questions/${id}`, { method: "DELETE" }),
    verifyQuestion: (id, payload) =>
      request(`/api/admin/questions/${id}/verify`, { method: "POST", body: payload }),
    verifyQuestionsBulk: (payload) =>
      request("/api/admin/questions/verify-bulk", { method: "POST", body: payload }),
    deleteQuestionsBulk: (payload) =>
      request("/api/admin/questions/delete-bulk", { method: "POST", body: payload }),
    adminRenameField: (payload) =>
      request("/api/admin/questions/rename-field", { method: "POST", body: payload }),
    importAdminExcel: (payload) =>
      request("/api/admin/questions/import-excel", { method: "POST", body: payload }),
    importUserExcel: (payload) =>
      request("/api/questions/import-excel", { method: "POST", body: payload }),
    downloadAdminExcel: async (params = {}, fallbackName = "svlexamsaathi_questions.xlsx") => {
      const qs = new URLSearchParams();
      Object.entries(params).forEach(([k, v]) => {
        if (v !== undefined && v !== null && v !== "" && String(v).toLowerCase() !== "all") {
          qs.set(k, v);
        }
      });
      if (params.status) qs.set("status", params.status);
      const base = getServerUrl();
      const headers = {};
      const token = getToken();
      if (token) headers.Authorization = `Bearer ${token}`;
      const query = qs.toString();
      const res = await fetch(`${base}/api/admin/questions/export.xlsx${query ? `?${query}` : ""}`, { headers });
      if (!res.ok) {
        const text = await res.text();
        let msg = `Export failed (${res.status})`;
        try {
          msg = JSON.parse(text).error || msg;
        } catch {}
        throw new Error(msg);
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = fallbackName;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    },
    downloadAdminTemplate: async (isAdmin = true) => {
      const base = getServerUrl();
      const headers = {};
      const token = getToken();
      if (token) headers.Authorization = `Bearer ${token}`;
      const endpoint = isAdmin ? "/api/admin/questions/template.xlsx" : "/api/questions/template.xlsx";
      const res = await fetch(`${base}${endpoint}`, { headers });
      if (!res.ok) throw new Error(`Template download failed (${res.status})`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "svlexamsaathi_questions_template.xlsx";
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    },
    recordAttempt: (question_id, is_correct) =>
      request("/api/attempts", { method: "POST", body: { question_id, is_correct } }),
    startMockTest: (payload) =>
      request("/api/mock-tests/start", { method: "POST", body: payload }),
    submitMockTest: (id, payload) =>
      request(`/api/mock-tests/${id}/submit`, { method: "POST", body: payload }),
    mockHistory: () => request("/api/mock-tests/history"),
    mockTestDetail: (id) => request(`/api/mock-tests/${id}`),
    adminMockHistory: (params = {}) => {
      const qs = new URLSearchParams();
      Object.entries(params).forEach(([k, v]) => {
        if (v !== undefined && v !== null && v !== "" && String(v).toLowerCase() !== "all") qs.set(k, v);
      });
      const q = qs.toString();
      return request(`/api/admin/mock-tests/history${q ? `?${q}` : ""}`);
    },
    adminDeleteMockTest: (id) => request(`/api/admin/mock-tests/${id}`, { method: "DELETE" }),
    adminDeleteMockTestsBulk: (payload) =>
      request("/api/admin/mock-tests/delete-bulk", { method: "POST", body: payload }),
    adminListUsers: () => request("/api/admin/users"),
    adminCreateUser: (payload) => request("/api/admin/users", { method: "POST", body: payload }),
    adminUpdateUser: (id, payload) => request(`/api/admin/users/${id}`, { method: "PATCH", body: payload }),
    adminResetUserPassword: (id, payload) =>
      request(`/api/admin/users/${id}/reset-password`, { method: "POST", body: payload }),
    adminDeleteUser: (id) => request(`/api/admin/users/${id}`, { method: "DELETE" })
  };
})();
