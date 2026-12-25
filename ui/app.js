/**
 * Thủy Văn Đại Ninh — Frontend Controller (IObit UI Kit + pywebview Bridge)
 */

(function () {
  const state = {
    config: {},
    saStatus: null,
    autoRunning: false,
    currentDate: "",
    currentRecords: [],
    logs: [],
    busy: false,
    lastUpdateInfo: null,
  };

  // @FIXED: Chong gan trung su kien click 2 lan (DOMContentLoaded + pywebviewready) lam nut Bat Tu Dong bi Bat->Tat tuc thi - Do not remove
  let uiInitialized = false;
  let apiBootstrapped = false;
  let autoTogglePending = false;
  let apiWaitTimer = null;

  function $(id) {
    return document.getElementById(id);
  }

  function hasApi() {
    return !!(window.pywebview && window.pywebview.api);
  }

  function todayStr() {
    const d = new Date();
    const dd = String(d.getDate()).padStart(2, "0");
    const mm = String(d.getMonth() + 1).padStart(2, "0");
    const yyyy = d.getFullYear();
    return `${dd}/${mm}/${yyyy}`;
  }

  function firstOfMonthStr() {
    const d = new Date();
    const mm = String(d.getMonth() + 1).padStart(2, "0");
    const yyyy = d.getFullYear();
    return `01/${mm}/${yyyy}`;
  }

  function fmtNum(val) {
    if (val === null || val === undefined || val === "") return "";
    const n = Number(val);
    return Number.isFinite(n) ? n.toFixed(2) : String(val);
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  // =========================================================================
  // Theme Sync (Classic Dark <-> White Light)
  // =========================================================================
  function updateThemeButton() {
    const theme = IObitUI.getTheme();
    const lbl = $("btn-theme-label");
    if (lbl) {
      lbl.textContent = theme === "classic" ? "Sáng" : "Tối";
    }
  }

  async function onToggleTheme() {
    const next = IObitUI.toggleTheme();
    updateThemeButton();
    if (hasApi()) {
      try {
        await window.pywebview.api.set_theme(next);
      } catch (_) {}
    }
  }

  // =========================================================================
  // Navigation (Left Rail)
  // =========================================================================
  function switchView(viewId) {
    document.querySelectorAll(".io-rail-item[data-nav]").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.nav === viewId);
    });
    document.querySelectorAll(".io-view").forEach((sec) => {
      sec.classList.toggle("is-active", sec.id === `view-${viewId}`);
    });
  }

  // =========================================================================
  // Rendering: Hourly Table + KPI + 3 Key Hours
  // =========================================================================
  function renderHourlyData(records, dateStr) {
    state.currentRecords = Array.isArray(records) ? records : [];
    const dStr = dateStr || $("input-date").value.trim() || todayStr();
    state.currentDate = dStr;
    if ($("input-date").value.trim() !== dStr) {
      $("input-date").value = dStr;
    }

    const byHour = {};
    let latestRec = null;
    let latestHour = -1;

    for (const r of state.currentRecords) {
      const t = String(r.gio_yeu_cau || "");
      const m = t.match(/(\d{1,2}):\d{2}/);
      if (!m) continue;
      let h = parseInt(m[1], 10);
      if (h === 0 && !t.startsWith(dStr)) h = 24;
      if (h >= 1 && h <= 24) {
        byHour[h] = r;
        if (r.Htl !== null && r.Htl !== undefined && h >= latestHour) {
          latestHour = h;
          latestRec = r;
        }
      }
    }

    const tbody = $("tbody-hourly");
    const rowsHtml = [];
    let validCount = 0;

    for (let h = 1; h <= 24; h++) {
      const hh = String(h).padStart(2, "0");
      const timeLabel = `${dStr} ${hh}:00`;
      const isKey = h === 7 || h === 16 || h === 24;
      const r = byHour[h];
      const hasVal = r && r.Htl !== null && r.Htl !== undefined;
      if (hasVal) validCount++;

      const keyTag = isKey ? '<span class="tv-key-tag">Lưu trữ</span>' : "";
      const trClass = [
        isKey ? "is-key-hour" : "",
        !hasVal ? "is-empty-row" : "",
      ].filter(Boolean).join(" ");

      rowsHtml.push(`
        <tr class="${trClass}">
          <td class="col-time">${escapeHtml(timeLabel)}${keyTag}</td>
          <td>${hasVal ? fmtNum(r.Htl) : "—"}</td>
          <td>${hasVal ? fmtNum(r.Hdbt) : "—"}</td>
          <td>${hasVal ? fmtNum(r.Hc) : "—"}</td>
          <td>${hasVal ? fmtNum(r.Qve) : "—"}</td>
          <td>${hasVal ? fmtNum(r.Qx) : "—"}</td>
          <td>${hasVal ? fmtNum(r.Qxt) : "—"}</td>
          <td>${hasVal ? fmtNum(r.Qxm) : "—"}</td>
          <td class="col-center">${hasVal ? (r.Ncxs ?? 0) : "—"}</td>
          <td class="col-center">${hasVal ? (r.Ncxm ?? 0) : "—"}</td>
        </tr>
      `);
    }
    tbody.innerHTML = rowsHtml.join("");

    // KPI Update
    if (latestRec) {
      $("kpi-htl").innerHTML = `${fmtNum(latestRec.Htl)} <small>m</small>`;
      $("kpi-htl-sub").textContent = `Mốc ${latestRec.gio_yeu_cau}`;
      $("kpi-qve").innerHTML = `${fmtNum(latestRec.Qve)} <small>m³/s</small>`;
      $("kpi-qve-sub").textContent = `Hdbt: ${fmtNum(latestRec.Hdbt)}m | Hc: ${fmtNum(latestRec.Hc)}m`;
      $("kpi-qx").innerHTML = `${fmtNum(latestRec.Qx)} <small>m³/s</small>`;
      $("kpi-qx-sub").textContent = `Tràn: ${fmtNum(latestRec.Qxt)} | Nhà máy: ${fmtNum(latestRec.Qxm)}`;
    } else {
      $("kpi-htl").innerHTML = `-- <small>m</small>`;
      $("kpi-htl-sub").textContent = "Chưa có số liệu";
      $("kpi-qve").innerHTML = `-- <small>m³/s</small>`;
      $("kpi-qve-sub").textContent = "Mốc mới nhất";
      $("kpi-qx").innerHTML = `-- <small>m³/s</small>`;
      $("kpi-qx-sub").textContent = "Tràn: -- | Nhà máy: --";
    }

    $("kpi-coverage").innerHTML = `${validCount} / 24 <small>giờ</small>`;
    $("kpi-progress-bar").style.width = `${Math.round((validCount / 24) * 100)}%`;

    // 3 Key Hours Preview on Archive tab
    [
      [7, "kh-07"],
      [16, "kh-16"],
      [24, "kh-24"],
    ].forEach(([h, elId]) => {
      const r = byHour[h];
      const el = $(elId);
      if (!el) return;
      if (r && r.Htl !== null && r.Htl !== undefined) {
        el.textContent = `Ngày ${dStr} • Htl: ${fmtNum(r.Htl)} m | Qve: ${fmtNum(r.Qve)} m³/s`;
      } else {
        el.textContent = `Ngày ${dStr} • Chưa có số liệu mốc ${String(h).padStart(2, "0")}:00`;
      }
    });
  }

  // =========================================================================
  // Rendering: Service Account Status & Config
  // =========================================================================
  function renderServiceAccountStatus(st) {
    state.saStatus = st || {};
    const pill = $("pill-sa-status");
    const pillText = $("pill-sa-text");
    const cardBadge = $("sa-card-badge");
    const emailEl = $("sa-email-val");
    const metaEl = $("sa-meta-val");
    const errBox = $("sa-error-box");
    const btnCopy = $("btn-copy-sa-email");
    const btnRemove = $("btn-sa-remove");

    if (st && st.has_key && st.client_email) {
      emailEl.textContent = st.client_email;
      btnCopy.disabled = false;
      btnRemove.disabled = false;

      if (st.verified_remote && st.connected) {
        pill.className = "io-badge io-badge-green";
        pillText.textContent = "Service Account: Đã kết nối";
        cardBadge.className = "io-badge io-badge-green";
        cardBadge.textContent = "Đã xác minh quyền Sheet";
        metaEl.textContent = `Project: ${st.project_id || "—"} • Sheet: "${st.sheet_title || "OK"}"`;
        errBox.style.display = "none";
      } else if (st.error) {
        pill.className = "io-badge io-badge-danger";
        pillText.textContent = "Service Account: Lỗi quyền/kết nối";
        cardBadge.className = "io-badge io-badge-danger";
        cardBadge.textContent = "Cần kiểm tra quyền";
        metaEl.textContent = `Project: ${st.project_id || "—"}`;
        errBox.textContent = st.error;
        errBox.style.display = "block";
      } else {
        pill.className = "io-badge io-badge-green";
        pillText.textContent = "Service Account: Đã nạp khóa";
        cardBadge.className = "io-badge io-badge-green";
        cardBadge.textContent = "Đã nạp khóa";
        metaEl.textContent = `Project: ${st.project_id || "—"} • Bấm 'Kiểm tra kết nối Sheet' để xác minh quyền Editor.`;
        errBox.style.display = "none";
      }
    } else {
      emailEl.textContent = "Chưa nạp file service_account.json";
      btnCopy.disabled = true;
      btnRemove.disabled = true;
      pill.className = "io-badge io-badge-orange";
      pillText.textContent = "Chưa nạp Service Account";
      cardBadge.className = "io-badge io-badge-orange";
      cardBadge.textContent = "Chưa cấu hình";
      metaEl.textContent = st && st.key_path ? `Đích lưu khóa: ${st.key_path}` : "--";
      if (st && st.error) {
        errBox.textContent = st.error;
        errBox.style.display = "block";
      } else {
        errBox.style.display = "none";
      }
    }
  }

  function renderAutoSyncState(running) {
    state.autoRunning = !!running;
    const pill = $("pill-auto-status");
    const pillText = $("pill-auto-text");
    const btn = $("btn-toggle-auto");
    const btnLbl = $("btn-auto-label");

    if (state.autoRunning) {
      pill.className = "io-badge io-badge-green is-pulsing tv-pill-clickable";
      pillText.textContent = "Tự động: Đang chạy";
      btn.className = "io-btn io-btn-sm io-btn-soft-danger";
      btnLbl.textContent = "⏹ Dừng Tự Động";
    } else {
      pill.className = "io-badge io-badge-blue tv-pill-clickable";
      pillText.textContent = "Tự động: Tắt";
      btn.className = "io-btn io-btn-sm io-btn-outline-green";
      btnLbl.textContent = "▶ Bật Tự Động";
    }
  }

  function renderAutostartStatus(autoInfo) {
    if (!autoInfo) return;
    $("sw-autostart").checked = !!autoInfo.enabled;
    const desc = $("desc-autostart");
    if (autoInfo.enabled && autoInfo.registered_command) {
      desc.textContent = `Đang bật (${autoInfo.is_path_synced ? "Đường dẫn khớp" : "Lệch đường dẫn"}): ${autoInfo.registered_command}`;
    } else {
      desc.textContent = "Tự chạy nền thu nhỏ xuống khay hệ thống khi đăng nhập Windows (--minimized).";
    }
  }

  function applyConfigToUI(cfg, dataDir, autostartInfo) {
    state.config = cfg || {};
    $("cfg-url").value = cfg.spreadsheet_url || "";
    $("cfg-sheet-name").value = cfg.sheet_name || "daininh";
    $("cfg-archive-name").value = cfg.archive_sheet_name || "data_daininh";
    $("lbl-archive-sheet-title").textContent = cfg.archive_sheet_name || "data_daininh";

    const resVal = `${cfg.reservoir_id || 45}|${cfg.reservoir_name || "Đại Ninh"}`;
    const sel = $("cfg-reservoir");
    if ([...sel.options].some((o) => o.value === resVal)) {
      sel.value = resVal;
    }

    $("topbar-sub").textContent = `Hồ ${cfg.reservoir_name || "Đại Ninh"} (ID: ${cfg.reservoir_id || 45}) • Service Account`;
    $("sw-min-tray").checked = cfg.minimize_to_tray_on_close !== false;
    $("sw-notify-ok").checked = cfg.notify_on_success !== false;
    $("sw-notify-err").checked = cfg.notify_on_error !== false;

    if (dataDir) {
      $("lbl-data-dir").textContent = dataDir;
    }
    if (autostartInfo) {
      renderAutostartStatus(autostartInfo);
    }
    if (cfg.theme === "classic" || cfg.theme === "white") {
      IObitUI.setTheme(cfg.theme);
      updateThemeButton();
    }
    if ($("cfg-update-source") && typeof cfg.update_source === "string") {
      $("cfg-update-source").value = cfg.update_source;
    }
    if ($("cfg-github-token") && typeof cfg.github_token === "string") {
      $("cfg-github-token").value = cfg.github_token;
    }
  }

  function renderBuildInfo(buildInfo, installDir) {
    if (!buildInfo) return;
    const ver = buildInfo.version || "2.1.0";
    const bid = buildInfo.build_id ? ` (build ${buildInfo.build_id})` : "";
    if ($("upd-badge")) $("upd-badge").textContent = `v${ver}`;
    if ($("upd-current-ver")) $("upd-current-ver").textContent = `v${ver}${bid}`;
    if ($("upd-install-dir") && installDir) $("upd-install-dir").textContent = installDir;
  }

  function renderUpdateCheckResult(res) {
    state.lastUpdateInfo = res || null;
    const statusEl = $("upd-status-text");
    const applyBtn = $("btn-upd-apply");
    const topLbl = $("btn-update-top-label");
    if (!statusEl || !applyBtn) return;

    if (!res || !res.ok) {
      statusEl.className = "tv-upd-status-text is-err";
      statusEl.textContent = (res && res.error) || "Không thể kiểm tra bản cập nhật.";
      applyBtn.style.display = "none";
      return;
    }

    if (res.has_update) {
      statusEl.className = "tv-upd-status-text is-ok";
      const notes = res.notes ? ` — ${res.notes}` : "";
      statusEl.textContent = `Có bản cập nhật mới: v${res.remote_version} (build ${res.remote_build_id || "mới"})${notes}`;
      applyBtn.style.display = "inline-flex";
      applyBtn.textContent = `Cập Nhật Lên v${res.remote_version} Ngay`;
      if (topLbl) topLbl.textContent = `Cập Nhật (v${res.remote_version})`;
      IObitUI.toast(`Phát hiện bản cập nhật mới v${res.remote_version}!`, { type: "success", duration: 4000 });
    } else {
      statusEl.className = "tv-upd-status-text";
      statusEl.textContent = `Ứng dụng đang ở bản mới nhất (v${res.current_version}, build ${res.current_build_id}). Bạn vẫn có thể bấm cập nhật lại nếu vừa sửa code.`;
      applyBtn.style.display = res.package_source ? "inline-flex" : "none";
      applyBtn.textContent = "Cài Đè Lại Bản Này Ngay";
      if (topLbl) topLbl.textContent = "Cập Nhật";
    }
  }

  // =========================================================================
  // Logs
  // =========================================================================
  function appendLog(timestamp, message, level = "info") {
    const entry = { timestamp, message, level };
    state.logs.push(entry);
    if (state.logs.length > 400) state.logs.shift();

    const footer = $("footer-last-log");
    if (footer) {
      footer.textContent = `[${timestamp}] ${message}`;
    }

    const consoleEl = $("log-console");
    if (consoleEl) {
      const div = document.createElement("div");
      const cls =
        level === "success" ? "is-ok" :
        level === "warning" ? "is-warn" :
        level === "error" ? "is-err" : "";
      div.className = `tv-log-line ${cls}`;
      div.innerHTML = `<span class="tv-log-time">[${escapeHtml(timestamp)}]</span>${escapeHtml(message)}`;
      consoleEl.appendChild(div);
      consoleEl.scrollTop = consoleEl.scrollHeight;
    }
  }

  // =========================================================================
  // Global Callbacks Invoked From Python Worker Threads
  // =========================================================================
  window.AppEvents = {
    onLog(ts, msg, level) {
      appendLog(ts, msg, level || "info");
    },
    onDataUpdated(records, dateStr) {
      renderHourlyData(records, dateStr);
    },
    onServiceAccountStatus(st) {
      renderServiceAccountStatus(st);
    },
    onAutoSyncChanged(running) {
      renderAutoSyncState(running);
    },
    onToast(msg, type = "success") {
      IObitUI.toast(msg, { type, duration: 3500 });
    },
    onBackfillProgress(statusText, done, isError) {
      $("bf-status-text").textContent = statusText;
      $("bf-progress-wrap").style.display = done ? "none" : "block";
      $("btn-run-backfill").disabled = !done;
      if (done) {
        IObitUI.toast(statusText, { type: isError ? "danger" : "success", duration: 4000 });
      }
    },
    onBusyChanged(busy) {
      state.busy = !!busy;
      $("btn-sync-day").disabled = state.busy;
      $("btn-sync-latest").disabled = state.busy;
      $("btn-sync-archive-now").disabled = state.busy;
      $("btn-export-local").disabled = state.busy;
    },
    onUpdateCheckResult(res) {
      renderUpdateCheckResult(res);
    },
    onUpdateProgress(pct, text, done, isError) {
      const wrap = $("upd-progress-wrap");
      const bar = $("upd-progress-bar");
      const st = $("upd-status-text");
      if (wrap) wrap.style.display = done ? "none" : "block";
      if (bar) bar.style.width = `${Math.max(0, Math.min(100, pct || 0))}%`;
      if (st) {
        st.className = `tv-upd-status-text ${isError ? "is-err" : "is-ok"}`;
        st.textContent = text || "";
      }
      if (done && isError) {
        $("btn-upd-apply").disabled = false;
        $("btn-upd-from-zip").disabled = false;
        IObitUI.toast(text || "Cập nhật thất bại", { type: "danger", duration: 5000 });
      }
    },
  };

  // =========================================================================
  // UI Event Bindings
  // =========================================================================
  function bindEvents() {
    document.querySelectorAll(".io-rail-item[data-nav]").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.nav));
    });

    $("btn-theme-toggle").addEventListener("click", onToggleTheme);

    $("btn-date-today").addEventListener("click", () => {
      $("input-date").value = todayStr();
    });

    $("btn-open-sheet-top").addEventListener("click", () => {
      if (hasApi()) window.pywebview.api.open_google_sheet();
    });

    // Auto-Updater Actions
    $("btn-check-update-top").addEventListener("click", async () => {
      switchView("settings");
      const card = $("card-updater");
      if (card) card.scrollIntoView({ behavior: "smooth", block: "center" });
      if (!hasApi()) return;
      IObitUI.toast("Đang kiểm tra phiên bản mới...", { type: "warning", duration: 2000 });
      await window.pywebview.api.check_app_update(
        $("cfg-update-source").value.trim(),
        $("cfg-github-token").value.trim()
      );
    });

    $("btn-toggle-token-vis").addEventListener("click", () => {
      const inp = $("cfg-github-token");
      const btn = $("btn-toggle-token-vis");
      if (!inp || !btn) return;
      const isPwd = inp.type === "password";
      inp.type = isPwd ? "text" : "password";
      btn.textContent = isPwd ? "Ẩn" : "Hiện";
    });

    $("btn-browse-update-dir").addEventListener("click", async () => {
      if (!hasApi()) return;
      const res = await window.pywebview.api.browse_update_folder();
      if (res && res.ok && res.path) {
        $("cfg-update-source").value = res.path;
        IObitUI.toast("Đã chọn thư mục nguồn cập nhật!", { type: "success" });
      }
    });

    $("btn-save-update-source").addEventListener("click", async () => {
      if (!hasApi()) return;
      const src = $("cfg-update-source").value.trim();
      const tok = $("cfg-github-token").value.trim();
      const res = await window.pywebview.api.save_update_source(src, tok);
      if (res && res.ok) {
        IObitUI.toast("Đã lưu cấu hình nguồn cập nhật & GitHub Token!", { type: "success" });
      }
    });

    $("btn-upd-check").addEventListener("click", async () => {
      if (!hasApi()) return;
      const src = $("cfg-update-source").value.trim();
      const tok = $("cfg-github-token").value.trim();
      await window.pywebview.api.save_update_source(src, tok);
      $("upd-status-text").className = "tv-upd-status-text is-warn";
      $("upd-status-text").textContent = "Đang kiểm tra nguồn cập nhật...";
      await window.pywebview.api.check_app_update(src, tok);
    });

    $("btn-upd-apply").addEventListener("click", async () => {
      if (!hasApi() || !state.lastUpdateInfo || !state.lastUpdateInfo.package_source) return;
      const info = state.lastUpdateInfo;
      const ok = await IObitUI.confirmDialog({
        title: "Cập Nhật Ứng Dụng Tại Chỗ",
        message: `Cập nhật lên v${info.remote_version} ngay bây giờ mà không cần gỡ ứng dụng cũ?`,
        subtext: "Ứng dụng sẽ tải bản mới, tự động ghi đè vào thư mục cài đặt (giữ nguyên 100% cấu hình & Service Account) và khởi động lại.",
        confirmText: "Cập nhật ngay",
        cancelText: "Để sau",
        variant: "warning",
      });
      if (!ok) return;
      $("btn-upd-apply").disabled = true;
      $("btn-upd-from-zip").disabled = true;
      const res = await window.pywebview.api.apply_app_update(
        info.package_source,
        !!info.is_remote_url,
        info.sha256 || "",
        info.remote_version || "",
        !!info.use_octet_stream
      );
      if (res && !res.ok) {
        $("btn-upd-apply").disabled = false;
        $("btn-upd-from-zip").disabled = false;
        IObitUI.toast(res.error || "Không thể bắt đầu cập nhật", { type: "danger", duration: 5000 });
      }
    });

    $("btn-upd-from-zip").addEventListener("click", async () => {
      if (!hasApi()) return;
      const res = await window.pywebview.api.apply_update_from_zip_dialog();
      if (res && res.canceled) return;
      if (res && !res.ok) {
        IObitUI.toast(res.error || "Không thể cập nhật từ tệp ZIP", { type: "danger", duration: 5000 });
      }
    });

    $("btn-sync-day").addEventListener("click", async () => {
      if (!hasApi()) return;
      const d = $("input-date").value.trim();
      const res = await window.pywebview.api.sync_selected_date(d);
      if (res && !res.ok) IObitUI.toast(res.error || "Lỗi đồng bộ ngày", { type: "danger" });
    });

    $("btn-sync-latest").addEventListener("click", async () => {
      if (!hasApi()) return;
      const d = $("input-date").value.trim();
      const res = await window.pywebview.api.sync_latest(d);
      if (res && !res.ok) IObitUI.toast(res.error || "Lỗi lấy giờ mới nhất", { type: "danger" });
    });

    async function handleToggleAutoSync() {
      if (!hasApi() || autoTogglePending) return;
      autoTogglePending = true;
      try {
        const res = await window.pywebview.api.toggle_auto_sync();
        if (res && typeof res.running === "boolean") {
          renderAutoSyncState(res.running);
          IObitUI.toast(
            res.running
              ? "Đã BẬT chế độ tự động đồng bộ theo giờ (24/7)."
              : "Đã TẮT chế độ tự động đồng bộ.",
            { type: res.running ? "success" : "warning", duration: 2500 }
          );
        }
      } catch (err) {
        IObitUI.toast(`Không thể chuyển chế độ tự động: ${err}`, { type: "danger" });
      } finally {
        autoTogglePending = false;
      }
    }

    $("btn-toggle-auto").addEventListener("click", handleToggleAutoSync);
    $("pill-auto-status").addEventListener("click", handleToggleAutoSync);
    $("pill-auto-status").addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        handleToggleAutoSync();
      }
    });

    $("btn-export-local").addEventListener("click", async () => {
      if (!hasApi()) return;
      const d = $("input-date").value.trim();
      const res = await window.pywebview.api.export_local_files(d);
      if (res && !res.ok) IObitUI.toast(res.error || "Lỗi xuất file", { type: "danger" });
    });

    const openOut = () => hasApi() && window.pywebview.api.open_output_dir();
    $("btn-open-output-quick").addEventListener("click", openOut);
    $("btn-open-output").addEventListener("click", openOut);
    $("btn-open-datadir").addEventListener("click", () => hasApi() && window.pywebview.api.open_data_dir());

    // Archive Tab
    $("btn-sync-archive-now").addEventListener("click", async () => {
      if (!hasApi()) return;
      const d = $("input-date").value.trim();
      const res = await window.pywebview.api.sync_archive_date(d);
      if (res && !res.ok) IObitUI.toast(res.error || "Lỗi đồng bộ lưu trữ", { type: "danger" });
    });

    $("btn-sync-from-sheet").addEventListener("click", async () => {
      if (!hasApi()) return;
      const res = await window.pywebview.api.sync_archive_from_daily_sheet();
      if (res && !res.ok) IObitUI.toast(res.error || "Lỗi đồng bộ từ sheet ngày", { type: "danger" });
    });

    $("btn-run-backfill").addEventListener("click", async () => {
      if (!hasApi()) return;
      const s = $("bf-start").value.trim();
      const e = $("bf-end").value.trim();
      const res = await window.pywebview.api.run_backfill(s, e);
      if (res && !res.ok) {
        IObitUI.toast(res.error || "Ngày không hợp lệ", { type: "danger" });
      }
    });

    // Logs Tab
    $("btn-clear-logs").addEventListener("click", () => {
      state.logs = [];
      $("log-console").innerHTML = "";
      IObitUI.toast("Đã xóa nhật ký hiển thị", { type: "success" });
    });

    $("btn-copy-logs").addEventListener("click", async () => {
      const text = state.logs.map((l) => `[${l.timestamp}] ${l.message}`).join("\n");
      await IObitUI.copyText(text || "(Trống)");
      IObitUI.toast("Đã sao chép toàn bộ nhật ký", { type: "success" });
    });

    // Settings: Save Target Config
    $("btn-save-settings").addEventListener("click", async () => {
      if (!hasApi()) return;
      const [resId, resName] = $("cfg-reservoir").value.split("|");
      const payload = {
        spreadsheet_url: $("cfg-url").value.trim(),
        sheet_name: $("cfg-sheet-name").value.trim() || "daininh",
        archive_sheet_name: $("cfg-archive-name").value.trim() || "data_daininh",
        reservoir_id: parseInt(resId, 10) || 45,
        reservoir_name: resName || "Đại Ninh",
      };
      const res = await window.pywebview.api.save_settings(payload);
      if (res && res.ok) {
        applyConfigToUI(res.config);
        IObitUI.toast("Đã lưu cấu hình đích thành công!", { type: "success" });
      } else {
        IObitUI.toast((res && res.error) || "Không thể lưu cấu hình", { type: "danger" });
      }
    });

    // Settings: Service Account Actions
    $("btn-copy-sa-email").addEventListener("click", async () => {
      const email = state.saStatus && state.saStatus.client_email;
      if (!email) return;
      await IObitUI.copyText(email);
      IObitUI.toast(`Đã sao chép email: ${email}`, { type: "success" });
    });

    $("btn-sa-import-file").addEventListener("click", async () => {
      if (!hasApi()) return;
      const res = await window.pywebview.api.import_service_account_dialog();
      if (res && res.canceled) return;
      if (res && res.ok) {
        renderServiceAccountStatus(res.status);
        IObitUI.toast("Đã nạp khóa Google Service Account thành công!", { type: "success" });
      } else {
        IObitUI.toast((res && res.error) || "File JSON không hợp lệ", { type: "danger" });
      }
    });

    $("btn-sa-paste-json").addEventListener("click", () => {
      $("txt-sa-json").value = "";
      IObitUI.openModal("modal-paste-sa");
    });

    $("btn-confirm-paste-sa").addEventListener("click", async () => {
      if (!hasApi()) return;
      const raw = $("txt-sa-json").value.trim();
      const res = await window.pywebview.api.import_service_account_text(raw);
      if (res && res.ok) {
        IObitUI.closeModal("modal-paste-sa");
        renderServiceAccountStatus(res.status);
        IObitUI.toast("Đã lưu khóa Service Account!", { type: "success" });
      } else {
        IObitUI.toast((res && res.error) || "JSON không hợp lệ", { type: "danger" });
      }
    });

    $("btn-sa-test").addEventListener("click", async () => {
      if (!hasApi()) return;
      IObitUI.toast("Đang kiểm tra kết nối Google Sheets...", { type: "warning", duration: 2000 });
      await window.pywebview.api.verify_service_account_remote();
    });

    $("btn-sa-remove").addEventListener("click", async () => {
      if (!hasApi()) return;
      const ok = await IObitUI.confirmDialog({
        title: "Xóa khóa Service Account",
        message: "Bạn có chắc muốn xóa file khóa service_account.json trên máy này?",
        subtext: "Ứng dụng sẽ không thể đồng bộ Google Sheets cho đến khi bạn nạp lại khóa mới.",
        confirmText: "Xóa khóa",
        cancelText: "Hủy",
        variant: "danger",
      });
      if (!ok) return;
      const res = await window.pywebview.api.disconnect_service_account();
      if (res && res.ok) {
        renderServiceAccountStatus(res.status);
        IObitUI.toast("Đã xóa khóa Service Account.", { type: "warning" });
      }
    });

    $("btn-sa-guide").addEventListener("click", () => {
      IObitUI.openModal("modal-sa-guide");
    });

    document.querySelectorAll("[data-close-modal]").forEach((btn) => {
      btn.addEventListener("click", () => IObitUI.closeModal(btn.dataset.closeModal));
    });

    // System Switches
    $("sw-autostart").addEventListener("change", async (e) => {
      if (!hasApi()) return;
      const enabled = e.target.checked;
      const res = await window.pywebview.api.set_autostart(enabled);
      if (res && res.ok) {
        renderAutostartStatus(res.autostart);
        IObitUI.toast(enabled ? "Đã BẬT khởi động cùng Windows" : "Đã TẮT khởi động cùng Windows", { type: "success" });
      } else {
        e.target.checked = !enabled;
        IObitUI.toast((res && res.error) || "Không thể ghi Windows Registry", { type: "danger" });
      }
    });

    $("sw-min-tray").addEventListener("change", async (e) => {
      if (!hasApi()) return;
      await window.pywebview.api.set_option("minimize_to_tray_on_close", e.target.checked);
      IObitUI.toast(e.target.checked ? "Đóng cửa sổ sẽ thu nhỏ xuống khay" : "Đóng cửa sổ sẽ thoát hoàn toàn", { type: "success" });
    });

    $("sw-notify-ok").addEventListener("change", async (e) => {
      if (!hasApi()) return;
      await window.pywebview.api.set_option("notify_on_success", e.target.checked);
    });

    $("sw-notify-err").addEventListener("change", async (e) => {
      if (!hasApi()) return;
      await window.pywebview.api.set_option("notify_on_error", e.target.checked);
    });
  }

  // =========================================================================
  // Bootstrap (Idempotent — khong bao gio gan trung event listener)
  // =========================================================================
  function initUIOnce() {
    if (uiInitialized) return;
    uiInitialized = true;
    IObitUI.init();
    updateThemeButton();
    $("input-date").value = todayStr();
    $("bf-start").value = firstOfMonthStr();
    $("bf-end").value = todayStr();
    bindEvents();
  }

  async function bootstrapApiOnce() {
    if (apiBootstrapped || !hasApi()) return;
    apiBootstrapped = true;
    if (apiWaitTimer) {
      clearInterval(apiWaitTimer);
      apiWaitTimer = null;
    }
    try {
      const boot = await window.pywebview.api.get_initial_state();
      if (boot) {
        applyConfigToUI(boot.config, boot.data_dir, boot.autostart);
        renderBuildInfo(boot.build_info, boot.install_dir);
        renderServiceAccountStatus(boot.service_account);
        renderAutoSyncState(boot.auto_sync_running);
        if (Array.isArray(boot.logs)) {
          boot.logs.forEach((l) => appendLog(l.ts, l.msg, l.level));
        }
      }
      // Kick off non-blocking initial data load + remote SA verify
      window.pywebview.api.start_background_bootstrap();
    } catch (err) {
      apiBootstrapped = false;
      appendLog("ERR", `Lỗi khởi tạo giao diện: ${err}`, "error");
    }
  }

  function initApp() {
    initUIOnce();
    bootstrapApiOnce();
  }

  window.addEventListener("pywebviewready", initApp);
  window.addEventListener("DOMContentLoaded", () => {
    initUIOnce();
    if (hasApi()) {
      bootstrapApiOnce();
      return;
    }
    // Phong truong hop pywebviewready no truoc khi app.js kip dang ky hoac no tre tren may cham
    let attempts = 0;
    apiWaitTimer = setInterval(() => {
      attempts += 1;
      if (hasApi()) {
        bootstrapApiOnce();
      } else if (attempts >= 20) {
        clearInterval(apiWaitTimer);
        apiWaitTimer = null;
      }
    }, 250);
  });
  window.addEventListener("beforeunload", () => {
    if (apiWaitTimer) {
      clearInterval(apiWaitTimer);
      apiWaitTimer = null;
    }
  });
})();
