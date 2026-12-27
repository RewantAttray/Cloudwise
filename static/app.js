const PRESETS = {
  exam: {
    name: "College Exam Portal",
    users: 150,
    storage_gb: 80,
    transfer_gb: 200,
    iaas_tier: "medium",
    ops_team: "small",
    custom_code_needed: true,
    compliance_onprem: false,
    hourly_rps: [15, 10, 8, 8, 12, 25, 60, 120, 260, 420, 380, 210, 160, 190, 340, 460, 310, 180, 120, 90, 65, 45, 30, 20],
  },
  flash: {
    name: "E-Commerce Flash Sale",
    users: 400,
    storage_gb: 250,
    transfer_gb: 600,
    iaas_tier: "large",
    ops_team: "small",
    custom_code_needed: true,
    compliance_onprem: false,
    hourly_rps: [20, 15, 15, 15, 20, 35, 60, 90, 140, 220, 520, 780, 640, 350, 210, 170, 150, 160, 180, 140, 95, 60, 40, 25],
  },
  steady: {
    name: "Steady SaaS App",
    users: 80,
    storage_gb: 40,
    transfer_gb: 90,
    iaas_tier: "small",
    ops_team: "none",
    custom_code_needed: false,
    compliance_onprem: false,
    hourly_rps: [40, 35, 35, 35, 40, 50, 70, 95, 115, 125, 130, 130, 120, 125, 130, 125, 115, 95, 80, 70, 60, 55, 50, 45],
  },
  batch: {
    name: "Nightly Analytics & Batch Job",
    users: 40,
    storage_gb: 500,
    transfer_gb: 150,
    iaas_tier: "medium",
    ops_team: "dedicated",
    custom_code_needed: true,
    compliance_onprem: false,
    hourly_rps: [320, 340, 310, 280, 120, 30, 20, 20, 25, 30, 35, 35, 30, 30, 30, 35, 35, 30, 25, 25, 30, 45, 140, 290],
  },
};

let costChart = null;
let elasticityChart = null;
let breakevenChart = null;
let savedScenariosCache = [];

const fmtINR = (val) => `₹${Number(val).toLocaleString("en-IN", { minimumFractionDigits: 0, maximumFractionDigits: 2 })}`;

function initTabs() {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
      if (btn.dataset.tab === "compare") {
        loadSavedScenarios();
      }
    });
  });
}

function buildHourlyGrid() {
  const grid = document.getElementById("hourlyGrid");
  grid.innerHTML = "";
  for (let h = 0; h < 24; h++) {
    const cell = document.createElement("div");
    cell.className = "hour-cell";
    const label = document.createElement("span");
    label.textContent = String(h).padStart(2, "0");
    const input = document.createElement("input");
    input.type = "number";
    input.min = "0";
    input.id = `hour-${h}`;
    cell.appendChild(label);
    cell.appendChild(input);
    grid.appendChild(cell);
  }
}

function applyWorkloadToForm(w) {
  document.getElementById("workloadName").value = w.name;
  document.getElementById("usersInput").value = w.users;
  document.getElementById("storageInput").value = w.storage_gb;
  document.getElementById("transferInput").value = w.transfer_gb;
  document.getElementById("tierSelect").value = w.iaas_tier;
  document.getElementById("opsSelect").value = w.ops_team;
  document.getElementById("customCodeCheck").checked = Boolean(w.custom_code_needed);
  document.getElementById("complianceCheck").checked = Boolean(w.compliance_onprem);
  w.hourly_rps.forEach((val, idx) => {
    const el = document.getElementById(`hour-${idx}`);
    if (el) el.value = val;
  });
}

function readWorkloadFromForm() {
  const hourly_rps = [];
  for (let h = 0; h < 24; h++) {
    const val = parseFloat(document.getElementById(`hour-${h}`).value || "0");
    hourly_rps.push(Math.max(0, isNaN(val) ? 0 : val));
  }
  return {
    name: document.getElementById("workloadName").value.trim() || "My Workload",
    users: Math.max(1, parseInt(document.getElementById("usersInput").value || "1", 10)),
    storage_gb: Math.max(0, parseFloat(document.getElementById("storageInput").value || "0")),
    transfer_gb: Math.max(0, parseFloat(document.getElementById("transferInput").value || "0")),
    iaas_tier: document.getElementById("tierSelect").value,
    ops_team: document.getElementById("opsSelect").value,
    custom_code_needed: document.getElementById("customCodeCheck").checked,
    compliance_onprem: document.getElementById("complianceCheck").checked,
    hourly_rps,
  };
}

async function runEstimate() {
  const workload = readWorkloadFromForm();
  const res = await fetch("/api/estimate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(workload),
  });
  if (!res.ok) {
    alert("Failed to calculate estimate. Please check your inputs.");
    return;
  }
  const data = await res.json();
  renderResults(data);
}

function renderResults(data) {
  const { summary, models, elasticity, breakeven, workload } = data;

  // Recommendation card
  document.getElementById("recModelName").textContent = summary.recommended_name;
  document.getElementById("recAmount").textContent = fmtINR(summary.recommended_total);
  const reasonsEl = document.getElementById("recReasons");
  reasonsEl.innerHTML = "";
  summary.reasons.forEach((r) => {
    const li = document.createElement("li");
    li.textContent = r;
    reasonsEl.appendChild(li);
  });

  // KPI strip
  const iaasSim = elasticity.iaas;
  document.getElementById("kpiLoad").textContent = `${summary.peak_rps} / ${summary.avg_rps} req/s`;
  document.getElementById("kpiSpike").textContent = `${summary.spike_ratio}x peak-to-avg`;
  document.getElementById("kpiWaste").textContent = `${iaasSim.autoscale_waste_pct}%`;
  document.getElementById("kpiStaticWaste").textContent = `vs ${iaasSim.static_waste_pct}% static`;
  document.getElementById("kpiSaved").textContent = fmtINR(iaasSim.money_saved_monthly);
  document.getElementById("kpiBreaches").textContent = `${iaasSim.sla_breach_count} hr(s)`;
  document.getElementById("kpiBreachHours").textContent =
    iaasSim.sla_breach_hours.length > 0
      ? `At hour(s): ${iaasSim.sla_breach_hours.map((h) => String(h).padStart(2, "0") + ":00").join(", ")}`
      : "No SLA breaches";

  // Cost Table
  const tbody = document.querySelector("#costTable tbody");
  tbody.innerHTML = "";
  models.forEach((m) => {
    const tr = document.createElement("tr");
    if (m.id === summary.recommended_id) tr.className = "recommended-row";
    tr.innerHTML = `
      <td><strong>${m.name}</strong><br><span class="hint">${m.notes}</span></td>
      <td>${fmtINR(m.compute)}</td>
      <td>${fmtINR(m.storage)}</td>
      <td>${fmtINR(m.transfer)}</td>
      <td><strong>${fmtINR(m.total)}</strong></td>
      <td>${m.waste_pct}%</td>
      <td>${m.sla_breach_count} hr</td>
    `;
    tbody.appendChild(tr);
  });

  renderCostChart(models);
  renderElasticityChart(workload.hourly_rps, iaasSim);
  renderBreakevenChart(breakeven);
}

function renderCostChart(models) {
  const ctx = document.getElementById("costChart").getContext("2d");
  if (costChart) costChart.destroy();
  costChart = new Chart(ctx, {
    type: "bar",
    data: {
      labels: models.map((m) => m.name.replace(" (On-Demand)", "").replace(" (Reserved 40% Off)", " Reserved")),
      datasets: [
        { label: "Compute (₹)", data: models.map((m) => m.compute), backgroundColor: "#4f46e5" },
        { label: "Storage (₹)", data: models.map((m) => m.storage), backgroundColor: "#0ea5e9" },
        { label: "Transfer (₹)", data: models.map((m) => m.transfer), backgroundColor: "#f59e0b" },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { stacked: true },
        y: { stacked: true, beginAtZero: true },
      },
    },
  });
}

function renderElasticityChart(hourlyRps, iaasSim) {
  const ctx = document.getElementById("elasticityChart").getContext("2d");
  if (elasticityChart) elasticityChart.destroy();
  const labels = Array.from({ length: 24 }, (_, h) => `${String(h).padStart(2, "0")}:00`);
  elasticityChart = new Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: "Traffic Demand (req/s)",
          data: hourlyRps,
          borderColor: "#ef4444",
          backgroundColor: "rgba(239, 68, 68, 0.12)",
          fill: true,
          tension: 0.25,
        },
        {
          label: "Auto-Scale Capacity (1-hr delay)",
          data: iaasSim.provisioned_capacity_rps,
          borderColor: "#4f46e5",
          borderWidth: 2.5,
          stepped: true,
        },
        {
          label: "Static Peak Capacity",
          data: iaasSim.static_capacity_rps,
          borderColor: "#94a3b8",
          borderDash: [6, 6],
          stepped: true,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: { y: { beginAtZero: true } },
    },
  });
}

function renderBreakevenChart(be) {
  const badge = document.getElementById("breakevenBadge");
  badge.textContent = be.breakeven_month
    ? `Break-even at Month ${be.breakeven_month}`
    : "Cloud stays cheaper for 36+ months";

  const ctx = document.getElementById("breakevenChart").getContext("2d");
  if (breakevenChart) breakevenChart.destroy();
  breakevenChart = new Chart(ctx, {
    type: "line",
    data: {
      labels: be.months.map((m) => `M${m}`),
      datasets: [
        {
          label: `On-Prem (${be.onprem_servers} server CapEx + OpEx)`,
          data: be.onprem_cumulative,
          borderColor: "#f59e0b",
          borderWidth: 2,
        },
        {
          label: `Best Cloud (${be.best_cloud_name})`,
          data: be.cloud_cumulative,
          borderColor: "#16a34a",
          borderWidth: 2,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: { y: { beginAtZero: true } },
    },
  });
}

async function saveScenario() {
  const workload = readWorkloadFromForm();
  const statusEl = document.getElementById("saveStatus");
  statusEl.textContent = "Saving to database...";
  const res = await fetch("/api/scenarios", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(workload),
  });
  if (!res.ok) {
    statusEl.textContent = "Error saving scenario.";
    return;
  }
  const saved = await res.json();
  const shareUrl = `${window.location.origin}/scenario/${saved.id}`;
  statusEl.innerHTML = `Saved! Shareable link: <a href="/scenario/${saved.id}">${shareUrl}</a>`;
}

async function loadSavedScenarios() {
  const res = await fetch("/api/scenarios");
  if (!res.ok) return;
  const data = await res.json();
  savedScenariosCache = data.scenarios || [];

  const tbody = document.querySelector("#savedTable tbody");
  tbody.innerHTML = "";

  const selA = document.getElementById("compareSelectA");
  const selB = document.getElementById("compareSelectB");
  selA.innerHTML = "";
  selB.innerHTML = "";

  if (savedScenariosCache.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6" class="hint">No saved scenarios yet. Save one from the Advisor tab!</td></tr>`;
    document.getElementById("compareResult").innerHTML = `<p class="hint">Save at least 2 scenarios to compare side-by-side.</p>`;
    return;
  }

  savedScenariosCache.forEach((s, idx) => {
    const tr = document.createElement("tr");
    const dt = new Date(s.created_at).toLocaleString();
    tr.innerHTML = `
      <td><strong>${s.name}</strong><br><span class="hint">ID: ${s.id}</span></td>
      <td>${s.result.summary.recommended_name}</td>
      <td>${fmtINR(s.result.summary.recommended_total)}</td>
      <td>${s.result.summary.peak_rps} req/s</td>
      <td>${dt}</td>
      <td>
        <button class="btn btn-secondary btn-sm" onclick="openScenario('${s.id}')">Load</button>
        <button class="btn btn-danger" onclick="deleteScenario('${s.id}')">Delete</button>
      </td>
    `;
    tbody.appendChild(tr);

    const optA = new Option(`${s.name} (${fmtINR(s.result.summary.recommended_total)})`, s.id);
    const optB = new Option(`${s.name} (${fmtINR(s.result.summary.recommended_total)})`, s.id);
    selA.add(optA);
    selB.add(optB);
    if (idx === 1) selB.selectedIndex = 1;
  });

  renderSideBySide();
}

function renderSideBySide() {
  const idA = document.getElementById("compareSelectA").value;
  const idB = document.getElementById("compareSelectB").value;
  const a = savedScenariosCache.find((s) => s.id === idA);
  const b = savedScenariosCache.find((s) => s.id === idB);
  const container = document.getElementById("compareResult");

  if (!a || !b) {
    container.innerHTML = "";
    return;
  }

  const cardHtml = (s) => `
    <div class="compare-box">
      <h3>${s.name}</h3>
      <p class="hint">Recommended: <strong>${s.result.summary.recommended_name}</strong></p>
      <hr style="margin: 8px 0; border: 0; border-top: 1px solid #e2e8f0;" />
      <p><strong>Monthly Cost:</strong> ${fmtINR(s.result.summary.recommended_total)}</p>
      <p><strong>Peak / Avg Load:</strong> ${s.result.summary.peak_rps} / ${s.result.summary.avg_rps} req/s (${s.result.summary.spike_ratio}x)</p>
      <p><strong>Users / Storage / Transfer:</strong> ${s.workload.users} users, ${s.workload.storage_gb} GB, ${s.workload.transfer_gb} GB</p>
      <p><strong>Auto-Scale Waste:</strong> ${s.result.elasticity.iaas.autoscale_waste_pct}%</p>
      <p><strong>Saved vs Static:</strong> ${fmtINR(s.result.elasticity.iaas.money_saved_monthly)}/mo</p>
      <p><strong>SLA Breach Hours:</strong> ${s.result.elasticity.iaas.sla_breach_count} hr(s)</p>
    </div>
  `;
  container.innerHTML = cardHtml(a) + cardHtml(b);
}

window.openScenario = async (id) => {
  const res = await fetch(`/api/scenarios/${id}`);
  if (!res.ok) return;
  const data = await res.json();
  applyWorkloadToForm(data.workload);
  renderResults(data.result);
  document.querySelector('.tab-btn[data-tab="advisor"]').click();
};

window.deleteScenario = async (id) => {
  await fetch(`/api/scenarios/${id}`, { method: "DELETE" });
  loadSavedScenarios();
};

async function loadSystemConfig() {
  const res = await fetch("/api/config");
  if (!res.ok) return;
  const cfg = await res.json();
  document.getElementById("dbBadge").textContent = `DB: ${cfg.db_backend}`;
  document.getElementById("cfgUtil").textContent = `${Math.round(cfg.target_utilisation * 100)}%`;
  document.getElementById("cfgMinInst").textContent = `${cfg.min_instances}`;
  document.getElementById("cfgDelay").textContent = `${cfg.scale_up_delay_hours}-hour`;

  const tbody = document.querySelector("#rateCardTable tbody");
  tbody.innerHTML = `
    <tr><td>IaaS Small</td><td>100 req/s</td><td>₹4/hr</td></tr>
    <tr><td>IaaS Medium</td><td>200 req/s</td><td>₹8/hr</td></tr>
    <tr><td>IaaS Large</td><td>400 req/s</td><td>₹16/hr</td></tr>
    <tr><td>Reserved IaaS</td><td>Same as tier</td><td>40% off (720 hrs/mo)</td></tr>
    <tr><td>PaaS</td><td>150 req/s</td><td>₹6/hr (1 at a time)</td></tr>
    <tr><td>SaaS</td><td>Unlimited</td><td>₹150/user/mo</td></tr>
    <tr><td>On-Premises</td><td>400 req/s</td><td>₹2,40,000/36 mo + ₹3,000/mo</td></tr>
    <tr><td>Storage &amp; Transfer</td><td>—</td><td>₹${cfg.storage_rate_per_gb_month}/GB-mo &bull; ₹${cfg.transfer_rate_per_gb}/GB out</td></tr>
  `;
}

async function boot() {
  initTabs();
  buildHourlyGrid();
  await loadSystemConfig();

  document.getElementById("presetSelect").addEventListener("change", (e) => {
    const preset = PRESETS[e.target.value];
    if (preset) {
      applyWorkloadToForm(preset);
      runEstimate();
    }
  });
  document.getElementById("calculateBtn").addEventListener("click", runEstimate);
  document.getElementById("saveScenarioBtn").addEventListener("click", saveScenario);
  document.getElementById("refreshScenariosBtn").addEventListener("click", loadSavedScenarios);
  document.getElementById("compareSelectA").addEventListener("change", renderSideBySide);
  document.getElementById("compareSelectB").addEventListener("change", renderSideBySide);
  document.getElementById("printBtn").addEventListener("click", () => window.print());

  // Check if opened via /scenario/{id}
  const match = window.location.pathname.match(/^\/scenario\/([a-zA-Z0-9_-]+)$/);
  if (match) {
    const res = await fetch(`/api/scenarios/${match[1]}`);
    if (res.ok) {
      const scenario = await res.json();
      applyWorkloadToForm(scenario.workload);
      renderResults(scenario.result);
      return;
    }
  }

  applyWorkloadToForm(PRESETS.exam);
  runEstimate();
}

boot();
