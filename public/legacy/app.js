const API_BASE_URL = 'http://127.0.0.1:8000';

// Application State
let state = {
    reviews: [],
    stats: {
        total_reviews: 0,
        avg_rating: 0.0,
        sentiment_ratio: { positive: 0, neutral: 0, negative: 0 },
        rating_counts: { 1: 0, 2: 0, 3: 0, 4: 0, 5: 0 },
        word_cloud: [],
        split_summary: {
            train_count: 0,
            test_count: 0,
            train_pct: 0,
            test_pct: 0,
            method: "Train-test split 80/20 dengan random_state=42"
        },
        date_summary: {
            start_date: "",
            end_date: "",
            month_count: 0,
            year_count: 0
        }
    },
    filteredReviews: [],
    currentPage: 1,
    rowsPerPage: 10,
    currentTab: 'landing',
    activeProduct: 'toneup',
    sentimentFilter: 'All',
    subsetFilter: 'All',
    searchQuery: '',
    knnK: 5,
    knnMetric: 'cosine',
    knnWeights: 'uniform',
    lastMetrics: null,
    productSource: null
};

// Chart.js Instances
let distributionChart = null;

function escapeHTML(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

function isBackendFetchError(error) {
    return error instanceof TypeError && String(error.message || "").toLowerCase().includes("failed to fetch");
}

function getAPIErrorMessage(error) {
    if (isBackendFetchError(error)) {
        return "Backend FastAPI belum berjalan di http://127.0.0.1:8000. Jalankan backend terlebih dahulu, lalu coba lagi.";
    }
    return error.message || "Terjadi kesalahan tidak diketahui.";
}

function isValidShopeeProductInput(value) {
    const input = String(value || "").trim();
    if (!input) return false;
    const hasShopeeDomain = /shopee\.co\.id|shopee\.com/i.test(input);
    const hasProductPath = /product\/\d+\/\d+/i.test(input);
    const hasItemPattern = /(?:^|[.\-/])i?\.(\d+)\.(\d+)(?:\?|$|[&#/])/i.test(input) || /^\d+\.\d+$/.test(input);
    return hasShopeeDomain || hasProductPath || hasItemPattern;
}

// Initialize on page load
document.addEventListener("DOMContentLoaded", () => {
    const allowedTabs = ['landing', 'dashboard', 'comparison', 'dataset', 'scraper', 'report'];
    const requestedTab = new URLSearchParams(window.location.search).get("tab");
    switchTab(allowedTabs.includes(requestedTab) ? requestedTab : 'dashboard');
    initializeDateRangeInputs();
    loadDataset();
    
    // Bind slider input listener
    const kSlider = document.getElementById("knn-k");
    if (kSlider) {
        kSlider.addEventListener("input", (e) => {
            document.getElementById("knn-k-value").innerText = e.target.value;
        });
    }
});

function initializeDateRangeInputs() {
    const startInput = document.getElementById("scrape-start-date");
    const endInput = document.getElementById("scrape-end-date");
    if (!startInput || !endInput) return;
    
    const endDate = new Date();
    const startDate = new Date();
    startDate.setMonth(startDate.getMonth() - 24);
    
    startInput.value = startDate.toISOString().slice(0, 10);
    endInput.value = endDate.toISOString().slice(0, 10);
}

// UI Navigation / Tab Switcher
function switchTab(tabId) {
    state.currentTab = tabId;
    
    // List of tabs
    const tabs = ['landing', 'dashboard', 'comparison', 'dataset', 'scraper', 'report'];
    
    tabs.forEach(t => {
        const section = document.getElementById(`tab-${t}`);
        const navBtn = document.getElementById(`nav-${t}`);
        
        if (section) {
            if (t === tabId) {
                section.classList.remove('hidden');
            } else {
                section.classList.add('hidden');
            }
        }
        
        if (navBtn) {
            if (t === tabId) {
                navBtn.classList.add('bg-primary-container', 'text-on-primary-container', 'font-bold');
                navBtn.classList.remove('text-on-surface-variant');
            } else {
                navBtn.classList.remove('bg-primary-container', 'text-on-primary-container', 'font-bold');
                navBtn.classList.add('text-on-surface-variant');
            }
        }
    });

    // Refresh components when entering tabs
    if (tabId === 'dashboard') {
        setTimeout(renderCharts, 100);
    }
    if (tabId === 'report') {
        updateReportUI();
    }
}

// Toggle Mobile Menu
function toggleMobileMenu() {
    const menu = document.getElementById("mobile-menu");
    if (menu) {
        menu.classList.toggle("hidden");
    }
}

function toggleProduct(productKey) {
    state.activeProduct = "toneup";
    updateProductButtons("toneup");
    logToScraper("[Sistem] Objek penelitian dikunci ke Hanasui ToneUp Cream.");
}

function updateProductButtons(productKey) {
    const btnToneup = document.getElementById("product-toneup");
    if (!btnToneup) return;
    
    btnToneup.classList.add('bg-white', 'text-primary', 'shadow-sm');
    btnToneup.classList.remove('text-on-surface-variant');
}

// Fetch Dataset and refresh views
function loadDataset() {
    fetch(`${API_BASE_URL}/api/dataset`)
        .then(res => res.json())
        .then(data => {
            state.reviews = data.reviews || [];
            state.stats = data.stats || state.stats;
            state.productSource = data.product_source || state.productSource;
            updateProductSourceUI();
            
            // Update Dashboard UI Stats
            document.getElementById("stat-total-reviews").innerText = state.stats.total_reviews.toLocaleString();
            document.getElementById("stat-avg-rating").innerText = state.stats.avg_rating;
            
            const pos = state.stats.sentiment_ratio.positive;
            const neg = state.stats.sentiment_ratio.negative;
            const neu = state.stats.sentiment_ratio.neutral;
            
            document.getElementById("stat-pos-pct").innerText = `Positif: ${pos}%`;
            document.getElementById("stat-neg-pct").innerText = `Negatif: ${neg}% (Netral: ${neu}%)`;
            
            document.getElementById("bar-pos").style.width = `${pos}%`;
            document.getElementById("bar-neg").style.width = `${neg}%`;
            
            updateSplitSummaryUI();
            updateDateSummaryUI();
            
            // Update Key Extractors (Word Cloud)
            renderWordCloud(state.stats.word_cloud);
            
            // Update reviews table
            applyFilterAndSearch();
            
            // Re-render charts if on active tab
            if (state.currentTab === 'dashboard') {
                renderCharts();
            }
            updateReportUI();
            if (state.reviews.length > 0 && !state.lastMetrics) {
                retrainWithParams();
            }
        })
        .catch(err => {
            console.error("API error loading dataset:", err);
        });
}

function formatProductSource(source) {
    if (!source) return "Sumber data belum tersedia.";
    const productName = source.product_name || "produk yang dianalisis";
    const sourceType = source.source_type || "Dataset";
    const ids = source.shop_id && source.item_id ? ` | shop_id ${source.shop_id}, item_id ${source.item_id}` : "";
    const url = source.source_url ? ` | ${shortenText(source.source_url, 90)}` : "";
    return `Sumber data: ${sourceType} - ${productName}${ids}${url}`;
}

function shortenText(value, maxLength = 120) {
    const text = String(value || "");
    if (text.length <= maxLength) return text;
    return `${text.slice(0, Math.max(0, maxLength - 1))}...`;
}

function updateProductSourceUI() {
    const el = document.getElementById("product-source-status");
    if (el) {
        el.innerText = formatProductSource(state.productSource);
    }
}

function updateSplitSummaryUI() {
    const split = state.stats.split_summary || {};
    const total = state.stats.total_reviews || 0;
    const totalEl = document.getElementById("split-total-count");
    const trainCountEl = document.getElementById("split-train-count");
    const trainPctEl = document.getElementById("split-train-pct");
    const testCountEl = document.getElementById("split-test-count");
    const testPctEl = document.getElementById("split-test-pct");
    
    if (totalEl) totalEl.innerText = total.toLocaleString();
    if (trainCountEl) trainCountEl.innerText = (split.train_count || 0).toLocaleString();
    if (trainPctEl) trainPctEl.innerText = `${split.train_pct || 0}%`;
    if (testCountEl) testCountEl.innerText = (split.test_count || 0).toLocaleString();
    if (testPctEl) testPctEl.innerText = `${split.test_pct || 0}%`;
}

function updateDateSummaryUI() {
    const dateSummary = state.stats.date_summary || {};
    const startEl = document.getElementById("date-range-start");
    const endEl = document.getElementById("date-range-end");
    const monthEl = document.getElementById("date-range-months");
    const yearEl = document.getElementById("date-range-years");
    
    if (startEl) startEl.innerText = dateSummary.start_date || "-";
    if (endEl) endEl.innerText = dateSummary.end_date || "-";
    if (monthEl) monthEl.innerText = `${dateSummary.month_count || 0} bulan`;
    if (yearEl) yearEl.innerText = `${dateSummary.year_count || 0} tahun`;
}

// Render Word Cloud Elements
function renderWordCloud(words) {
    const container = document.getElementById("word-cloud-container");
    if (!container) return;
    
    container.innerHTML = '';
    
    if (!words || words.length === 0) {
        container.innerHTML = '<span class="text-on-surface-variant text-sm">Belum ada kata kunci yang diekstraksi.</span>';
        return;
    }
    
    // Harmonious styling classes for tags
    const fontSizes = ['text-3xl', 'text-2xl', 'text-xl', 'text-lg', 'text-sm', 'text-xs'];
    const textColors = ['text-primary', 'text-tertiary', 'text-secondary', 'text-primary-container', 'text-tertiary-container'];
    
    words.forEach((w, idx) => {
        const span = document.createElement("span");
        span.className = `word-cloud-item font-body-lg font-semibold m-2 transition-all duration-200`;
        span.innerText = w.text;
        
        // Scale font size based on ranking index
        const sizeClass = fontSizes[Math.min(idx, fontSizes.length - 1)];
        // Determine random/harmonious color
        const colorClass = textColors[idx % textColors.length];
        
        span.classList.add(sizeClass, colorClass);
        span.style.opacity = Math.max(0.5, 1 - (idx * 0.03));
        
        span.onclick = () => {
            // Fill word in search boxes
            document.getElementById("table-search").value = w.text;
            document.getElementById("global-search").value = w.text;
            state.searchQuery = w.text;
            switchTab('dataset');
            applyFilterAndSearch();
        };
        
        container.appendChild(span);
    });
}

// Render Chart.js visual statistics
function renderCharts() {
    const ctx = document.getElementById('chart-sentiment-distribution');
    if (!ctx) return;
    
    // Destroy previous chart to prevent overlaps
    if (distributionChart) {
        distributionChart.destroy();
    }
    
    const labels = ['Bintang 1', 'Bintang 2', 'Bintang 3', 'Bintang 4', 'Bintang 5'];
    const ratings = state.stats.rating_counts || {1:0, 2:0, 3:0, 4:0, 5:0};
    const dataValues = [ratings[1], ratings[2], ratings[3], ratings[4], ratings[5]];
    
    distributionChart = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: labels,
            datasets: [{
                label: 'Jumlah Ulasan',
                data: dataValues,
                backgroundColor: [
                    'rgba(186, 26, 26, 0.7)',  // 1-star (Error Red)
                    'rgba(129, 81, 91, 0.7)',  // 2-star (Secondary Pink-Brown)
                    'rgba(117, 118, 132, 0.7)', // 3-star (Outline Gray)
                    'rgba(0, 100, 114, 0.7)',  // 4-star (Tertiary Blue-Teal)
                    'rgba(36, 56, 156, 0.7)'   // 5-star (Primary Indigo)
                ],
                borderColor: [
                    '#ba1a1a', '#81515b', '#757684', '#006472', '#24389c'
                ],
                borderWidth: 1.5,
                borderRadius: 6
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false }
            },
            scales: {
                y: {
                    beginAtZero: true,
                    grid: { color: 'rgba(63, 81, 181, 0.05)' }
                },
                x: {
                    grid: { display: false }
                }
            }
        }
    });
}

// Scraper module triggers
function runScraper() {
    const url = document.getElementById("shopee-url").value.trim();
    const limit = parseInt(document.getElementById("scrape-limit").value);
    const startDate = document.getElementById("scrape-start-date").value;
    const endDate = document.getElementById("scrape-end-date").value;
    const btn = document.getElementById("btn-run-scrape");
    
    if (!url) {
        alert("Silakan masukkan URL Shopee atau format shopid.itemid yang valid.");
        return;
    }
    if (!isValidShopeeProductInput(url)) {
        alert("Input tidak dikenali sebagai URL/ID produk Shopee. Gunakan link produk Shopee atau format shopid.itemid, contoh: 80775223.740957681.");
        return;
    }
    if (!startDate || !endDate) {
        alert("Silakan isi tanggal mulai dan tanggal akhir.");
        return;
    }
    if (startDate > endDate) {
        alert("Tanggal mulai tidak boleh lebih besar dari tanggal akhir.");
        return;
    }
    
    // Lock button and clear logs
    btn.disabled = true;
    btn.innerText = "Memproses...";
    clearLogs();
    renderExplanation("scraper", null);
    
    logToScraper("[Sistem] Menginisialisasi Pipa Scraper Shopee...");
    logToScraper(`[Sistem] URL/ID Target: ${url}`);
    logToScraper(`[Sistem] Batas Target: ${limit} ulasan`);
    logToScraper(`[Sistem] Rentang Tanggal: ${startDate} sampai ${endDate}`);
    
    setTimeout(() => {
        logToScraper("[Scraper] Mengurai ID produk dan ID toko...");
    }, 800);
    
    setTimeout(() => {
        logToScraper("[Scraper] Menghubungkan ke API Rating Shopee...");
    }, 1600);
    
    setTimeout(() => {
        logToScraper("[Scraper] Mengambil database ulasan komentar...");
    }, 2400);

    // Call Scrape API
    fetch(`${API_BASE_URL}/api/scrape`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            url: url,
            limit: limit,
            product_hint: state.activeProduct,
            start_date: startDate,
            end_date: endDate
        })
    })
    .then(res => {
        if (!res.ok) {
            throw new Error("Failed to scrape reviews or invalid product ID.");
        }
        return res.json();
    })
    .then(data => {
        state.productSource = data.product_source || state.productSource;
        updateProductSourceUI();
        logToScraper(`[Sistem] Scraping berhasil! Mengimpor ${data.total_reviews} ulasan mentah.`);
        if (state.productSource) {
            logToScraper(`[Produk] ${formatProductSource(state.productSource)}`);
        }
        logToScraper(`[NLP] Memicu pipa preprocessing teks...`);
        logToScraper(`[Model] Melatih model Naive Bayes & KNN pada dataset terbaru...`);
        if (data.explanation?.summary) {
            logToScraper(`[Kesimpulan] ${data.explanation.summary}`);
        }
        logToScraper(`[Sistem] Penjelasan hasil telah dibuat untuk admin.`);
        syncActiveProductFromInput(url);
        renderExplanation("scraper", data.explanation);
        if (data.metrics) {
            updateComparisonUI(data.metrics);
        }
        
        loadDataset();
        retrainWithParams();
        
        btn.disabled = false;
        btn.innerHTML = `<span class="material-symbols-outlined text-[20px] mr-2">download</span> Mulai Ambil Ulasan`;
    })
    .catch(err => {
        const message = getAPIErrorMessage(err);
        logToScraper(`[Error] Scraper mengembalikan: "${message}"`);
        if (isBackendFetchError(err)) {
            alert(message);
            btn.disabled = false;
            btn.innerHTML = `<span class="material-symbols-outlined text-[20px] mr-2">download</span> Mulai Ambil Ulasan`;
            return;
        }
        logToScraper(`[Sistem] Beralih ke Generator Ulasan Simulasi...`);
        
        logToScraper(`[Sistem] Menghasilkan dataset simulasi untuk Hanasui ToneUp Cream...`);
        syncActiveProductFromInput(url);
        
        loadDataset();
        retrainWithParams();
        
        btn.disabled = false;
        btn.innerHTML = `<span class="material-symbols-outlined text-[20px] mr-2">download</span> Mulai Ambil Ulasan`;
    });
}

function syncActiveProductFromInput(rawInput) {
    state.activeProduct = "toneup";
    updateProductButtons("toneup");
}

function logToScraper(text) {
    const consoleBox = document.getElementById("scraper-logs");
    if (consoleBox) {
        const line = document.createElement("div");
        line.innerText = `${new Date().toLocaleTimeString()} ${text}`;
        consoleBox.appendChild(line);
        consoleBox.scrollTop = consoleBox.scrollHeight;
    }
}

function clearLogs() {
    const consoleBox = document.getElementById("scraper-logs");
    if (consoleBox) {
        consoleBox.innerHTML = '';
    }
}

function renderExplanation(target, explanation) {
    const prefixMap = {
        test: "test",
        comparison: "comparison",
        scraper: "scraper"
    };
    const prefix = prefixMap[target] || "scraper";
    const card = document.getElementById(`${prefix}-explanation-card`);
    const title = document.getElementById(`${prefix}-explanation-title`);
    const summary = document.getElementById(`${prefix}-explanation-summary`);
    const points = document.getElementById(`${prefix}-explanation-points`);
    
    if (!card || !title || !summary || !points) return;
    
    if (!explanation) {
        card.classList.add("hidden");
        title.innerText = "";
        summary.innerText = "";
        points.innerHTML = "";
        return;
    }
    
    title.innerText = explanation.title || "Penjelasan Hasil";
    summary.innerText = explanation.summary || "";
    points.innerHTML = "";
    
    (explanation.points || []).forEach(point => {
        const li = document.createElement("li");
        li.innerText = point;
        points.appendChild(li);
    });
    
    card.classList.remove("hidden");
}

function uploadCSV() {
    const input = document.getElementById("csv-upload");
    const status = document.getElementById("upload-status");
    const btn = document.getElementById("btn-upload-csv");
    if (!input || !input.files || input.files.length === 0) {
        alert("Pilih file CSV terlebih dahulu.");
        return;
    }

    const file = input.files[0];
    if (!file.name.toLowerCase().endsWith(".csv")) {
        alert("File harus berformat CSV.");
        return;
    }

    const formData = new FormData();
    formData.append("file", file);
    if (status) status.innerText = "Mengupload dataset dan melatih model...";
    if (btn) btn.disabled = true;

    fetch(`${API_BASE_URL}/api/dataset/upload`, {
        method: "POST",
        body: formData
    })
    .then(res => {
        if (!res.ok) {
            return res.json().then(errData => {
                throw new Error(errData.detail || "Upload CSV gagal.");
            });
        }
        return res.json();
    })
    .then(data => {
        state.productSource = data.product_source || state.productSource;
        updateProductSourceUI();
        state.lastMetrics = data.metrics;
        if (status) {
            status.innerText = data.explanation?.summary || `Berhasil: ${data.valid_rows} baris valid, ${data.invalid_rows} baris tidak valid.`;
        }
        renderExplanation("scraper", data.explanation);
        updateComparisonUI(data.metrics);
        loadDataset();
        switchTab("dataset");
    })
    .catch(err => {
        const message = getAPIErrorMessage(err);
        if (status) status.innerText = `Gagal upload: ${message}`;
        alert("Gagal upload CSV: " + message);
    })
    .finally(() => {
        if (btn) btn.disabled = false;
    });
}

// Retrain model triggers
function retrainWithParams() {
    const kVal = parseInt(document.getElementById("knn-k").value);
    const metric = document.getElementById("knn-metric").value;
    const weights = document.getElementById("knn-weights")?.value || "uniform";
    
    state.knnK = kVal;
    state.knnMetric = metric;
    state.knnWeights = weights;
    
    fetch(`${API_BASE_URL}/api/train`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ k: kVal, metric: metric, weights: weights })
    })
    .then(res => {
        if (!res.ok) {
            return res.json().then(errData => {
                throw new Error(errData.detail || "Gagal melatih model.");
            });
        }
        return res.json();
    })
    .then(data => {
        state.lastMetrics = data;
        // Update Comparison metrics
        updateComparisonUI(data);
        updateReportUI();
        if (state.currentTab === 'scraper') {
            renderExplanation("scraper", data.dataset_explanation || data.explanation);
        }
    })
    .catch(err => {
        console.error("API error retraining model:", err);
        alert("Gagal melatih model: " + getAPIErrorMessage(err));
    });
}

// Update Comparison view components
function updateComparisonUI(report) {
    if (!report || !report.nb_metrics || !report.knn_metrics) return;
    state.lastMetrics = report;
    const nb = report.nb_metrics;
    const knn = report.knn_metrics;
    const delta = report.comparison;
    
    // Accuracy Rings
    document.getElementById("ring-nb-accuracy").style.strokeDasharray = `${Math.round(nb.accuracy * 100)}, 100`;
    document.getElementById("label-nb-accuracy").innerText = `${Math.round(nb.accuracy * 100)}%`;
    
    document.getElementById("ring-knn-accuracy").style.strokeDasharray = `${Math.round(knn.accuracy * 100)}, 100`;
    document.getElementById("label-knn-accuracy").innerText = `${Math.round(knn.accuracy * 100)}%`;
    
    // NB metrics labels
    document.getElementById("nb-precision").innerText = nb.precision.toFixed(3);
    document.getElementById("nb-recall").innerText = nb.recall.toFixed(3);
    document.getElementById("nb-f1").innerText = nb.f1_score.toFixed(3);
    
    // KNN metrics labels
    document.getElementById("knn-precision").innerText = knn.precision.toFixed(3);
    document.getElementById("knn-recall").innerText = knn.recall.toFixed(3);
    document.getElementById("knn-f1").innerText = knn.f1_score.toFixed(3);
    
    // Confusion Matrix cells NB
    document.getElementById("nb-cm-00").innerText = nb.confusion_matrix[0][0];
    document.getElementById("nb-cm-01").innerText = nb.confusion_matrix[0][1];
    document.getElementById("nb-cm-02").innerText = nb.confusion_matrix[0][2];
    document.getElementById("nb-cm-10").innerText = nb.confusion_matrix[1][0];
    document.getElementById("nb-cm-11").innerText = nb.confusion_matrix[1][1];
    document.getElementById("nb-cm-12").innerText = nb.confusion_matrix[1][2];
    document.getElementById("nb-cm-20").innerText = nb.confusion_matrix[2][0];
    document.getElementById("nb-cm-21").innerText = nb.confusion_matrix[2][1];
    document.getElementById("nb-cm-22").innerText = nb.confusion_matrix[2][2];
    
    // Confusion Matrix cells KNN
    document.getElementById("knn-cm-00").innerText = knn.confusion_matrix[0][0];
    document.getElementById("knn-cm-01").innerText = knn.confusion_matrix[0][1];
    document.getElementById("knn-cm-02").innerText = knn.confusion_matrix[0][2];
    document.getElementById("knn-cm-10").innerText = knn.confusion_matrix[1][0];
    document.getElementById("knn-cm-11").innerText = knn.confusion_matrix[1][1];
    document.getElementById("knn-cm-12").innerText = knn.confusion_matrix[1][2];
    document.getElementById("knn-cm-20").innerText = knn.confusion_matrix[2][0];
    document.getElementById("knn-cm-21").innerText = knn.confusion_matrix[2][1];
    document.getElementById("knn-cm-22").innerText = knn.confusion_matrix[2][2];
    
    // Table values
    document.getElementById("table-nb-acc").innerText = nb.accuracy.toFixed(3);
    document.getElementById("table-knn-acc").innerText = knn.accuracy.toFixed(3);
    document.getElementById("table-nb-prec").innerText = nb.precision.toFixed(3);
    document.getElementById("table-knn-prec").innerText = knn.precision.toFixed(3);
    document.getElementById("table-nb-rec").innerText = nb.recall.toFixed(3);
    document.getElementById("table-knn-rec").innerText = knn.recall.toFixed(3);
    document.getElementById("table-nb-f1").innerText = nb.f1_score.toFixed(3);
    document.getElementById("table-knn-f1").innerText = knn.f1_score.toFixed(3);
    document.getElementById("table-nb-time").innerText = `${nb.inference_time_ms.toFixed(3)} ms`;
    document.getElementById("table-knn-time").innerText = `${knn.inference_time_ms.toFixed(3)} ms`;
    
    // Delta tags
    document.getElementById("delta-acc").innerText = `${delta.accuracy_delta >= 0 ? '+' : ''}${delta.accuracy_delta.toFixed(3)} (${delta.accuracy_delta >= 0 ? 'NB' : 'KNN'})`;
    document.getElementById("delta-prec").innerText = `${delta.precision_delta >= 0 ? '+' : ''}${delta.precision_delta.toFixed(3)} (${delta.precision_delta >= 0 ? 'NB' : 'KNN'})`;
    document.getElementById("delta-rec").innerText = `${delta.recall_delta >= 0 ? '+' : ''}${delta.recall_delta.toFixed(3)} (${delta.recall_delta >= 0 ? 'NB' : 'KNN'})`;
    document.getElementById("delta-f1").innerText = `${delta.f1_delta >= 0 ? '+' : ''}${delta.f1_delta.toFixed(3)} (${delta.f1_delta >= 0 ? 'NB' : 'KNN'})`;
    
    const timeSpeedup = nb.inference_time_ms > 0 ? knn.inference_time_ms / nb.inference_time_ms : 0;
    document.getElementById("delta-time").innerText = `${timeSpeedup.toFixed(1)}x Faster (NB)`;
    renderExplanation("comparison", report.explanation);
    updateReportUI();
}

function updateReportUI() {
    const totalEl = document.getElementById("report-total");
    if (!totalEl) return;

    totalEl.innerText = (state.stats.total_reviews || 0).toLocaleString();
    const metrics = state.lastMetrics;
    const split = state.stats.split_summary || {};
    const datasetInfo = metrics?.dataset || split || {};
    const bestModel = metrics?.comparison?.best_model || "-";
    const bestEl = document.getElementById("report-best-model");
    const paramEl = document.getElementById("report-knn-param");
    if (bestEl) bestEl.innerText = bestModel;
    if (paramEl) paramEl.innerText = `K=${state.knnK}, ${state.knnMetric}, ${state.knnWeights}`;
    const uniqueEl = document.getElementById("report-unique-total");
    const duplicateEl = document.getElementById("report-duplicate-count");
    const trainEl = document.getElementById("report-train-count");
    const testEl = document.getElementById("report-test-count");
    if (uniqueEl) uniqueEl.innerText = (datasetInfo.deduplicated_count || split.training_total || 0).toLocaleString();
    if (duplicateEl) duplicateEl.innerText = `${(datasetInfo.duplicate_count || split.duplicate_count || 0).toLocaleString()} duplikat dihapus sebelum training.`;
    if (trainEl) trainEl.innerText = (metrics?.train_count || split.train_count || 0).toLocaleString();
    if (testEl) testEl.innerText = (metrics?.test_count || split.test_count || 0).toLocaleString();

    if (!metrics || !metrics.nb_metrics || !metrics.knn_metrics) return;
    const nb = metrics.nb_metrics;
    const knn = metrics.knn_metrics;
    const setText = (id, value) => {
        const el = document.getElementById(id);
        if (el) el.innerText = Number(value).toFixed(3);
    };

    setText("report-nb-acc", nb.accuracy);
    setText("report-nb-prec", nb.precision);
    setText("report-nb-rec", nb.recall);
    setText("report-nb-f1", nb.f1_score);
    setText("report-knn-acc", knn.accuracy);
    setText("report-knn-prec", knn.precision);
    setText("report-knn-rec", knn.recall);
    setText("report-knn-f1", knn.f1_score);
    const nbCm = document.getElementById("report-nb-cm");
    const knnCm = document.getElementById("report-knn-cm");
    if (nbCm) nbCm.innerText = JSON.stringify(nb.confusion_matrix, null, 2);
    if (knnCm) knnCm.innerText = JSON.stringify(knn.confusion_matrix, null, 2);

    const summary = document.getElementById("report-summary");
    if (summary) {
        summary.innerText = metrics.explanation?.summary || `Evaluasi memakai ${metrics.train_count} data latih dan ${metrics.test_count} data uji setelah ${datasetInfo.duplicate_count || 0} duplikat ulasan dihapus. Split dilakukan sebelum TF-IDF; vectorizer hanya fit pada data latih dan data uji hanya transform. Model terbaik adalah ${bestModel}. Naive Bayes memperoleh F1 ${nb.f1_score.toFixed(3)}, sedangkan KNN memperoleh F1 ${knn.f1_score.toFixed(3)} pada dataset aktif.`;
    }
}

// Reset Dataset to default Mock database
function resetDataset() {
    if (!confirm("Apakah Anda yakin ingin mengatur ulang dataset ke ulasan default ToneUp Cream?")) return;
    
    fetch(`${API_BASE_URL}/api/reset`, { method: 'POST' })
        .then(res => {
            if (!res.ok) {
                throw new Error("Gagal melakukan reset dataset.");
            }
            return res.json();
        })
        .then(data => {
            state.productSource = data.product_source || state.productSource;
            updateProductSourceUI();
            alert(data.explanation?.summary || data.message);
            if (data.metrics) {
                updateComparisonUI(data.metrics);
            }
            loadDataset();
            retrainWithParams();
        })
    .catch(err => {
        console.error(err);
        alert("Error: " + getAPIErrorMessage(err));
        });
}

// Table logic - Filter & Search reviews list
function setSentimentFilter(filterVal) {
    state.sentimentFilter = filterVal;
    
    const btnAll = document.getElementById("btn-filter-all");
    const btnPos = document.getElementById("btn-filter-positive");
    const btnNeu = document.getElementById("btn-filter-neutral");
    const btnNeg = document.getElementById("btn-filter-negative");
    
    const btns = [btnAll, btnPos, btnNeu, btnNeg];
    btns.forEach(b => {
        b.classList.remove('bg-surface-container-high', 'text-on-background', 'font-semibold', 'shadow-sm');
        b.classList.add('text-on-surface-variant', 'font-medium');
    });
    
    const targetMap = {
        'All': btnAll,
        'Positif': btnPos,
        'Netral': btnNeu,
        'Negatif': btnNeg
    };
    
    const activeBtn = targetMap[filterVal];
    if (activeBtn) {
        activeBtn.classList.add('bg-surface-container-high', 'text-on-background', 'font-semibold', 'shadow-sm');
        activeBtn.classList.remove('text-on-surface-variant', 'font-medium');
    }
    
    state.currentPage = 1;
    applyFilterAndSearch();
}

function setSubsetFilter(filterVal) {
    state.subsetFilter = filterVal;
    
    const btnAll = document.getElementById("btn-subset-all");
    const btnTrain = document.getElementById("btn-subset-train");
    const btnTest = document.getElementById("btn-subset-test");
    const btns = [btnAll, btnTrain, btnTest];
    
    btns.forEach(b => {
        if (!b) return;
        b.classList.remove('bg-surface-container-high', 'text-on-background', 'font-semibold', 'shadow-sm');
        b.classList.add('text-on-surface-variant', 'font-medium');
    });
    
    const targetMap = {
        'All': btnAll,
        'Data Latih': btnTrain,
        'Data Uji': btnTest
    };
    
    const activeBtn = targetMap[filterVal];
    if (activeBtn) {
        activeBtn.classList.add('bg-surface-container-high', 'text-on-background', 'font-semibold', 'shadow-sm');
        activeBtn.classList.remove('text-on-surface-variant', 'font-medium');
    }
    
    state.currentPage = 1;
    applyFilterAndSearch();
}

function filterTable() {
    const inputVal = document.getElementById("table-search").value.toLowerCase();
    state.searchQuery = inputVal;
    state.currentPage = 1;
    applyFilterAndSearch();
}

function triggerGlobalSearch() {
    const query = document.getElementById("global-search").value.toLowerCase();
    document.getElementById("table-search").value = query;
    state.searchQuery = query;
    state.currentPage = 1;
    applyFilterAndSearch();
}

function applyFilterAndSearch() {
    state.filteredReviews = state.reviews.filter(r => {
        // Sentiment filter
        if (state.sentimentFilter !== 'All' && r.sentiment !== state.sentimentFilter) {
            return false;
        }
        // Train/test subset filter
        if (state.subsetFilter !== 'All' && r.subset !== state.subsetFilter) {
            return false;
        }
        // Search query
        if (state.searchQuery) {
            const matchesText = r.comment_raw.toLowerCase().includes(state.searchQuery);
            const matchesUser = r.username.toLowerCase().includes(state.searchQuery);
            const matchesDate = (r.review_date || "").toLowerCase().includes(state.searchQuery);
            const matchesYear = (r.review_year || "").toLowerCase().includes(state.searchQuery);
            return matchesText || matchesUser || matchesDate || matchesYear;
        }
        return true;
    });
    
    renderTable();
}

function renderTable() {
    const tbody = document.getElementById("reviews-table-body");
    const cardList = document.getElementById("reviews-card-list");
    const pagination = document.getElementById("table-pagination-controls");
    const entriesInfo = document.getElementById("table-entries-info");
    
    if (!tbody) return;
    tbody.innerHTML = '';
    if (cardList) cardList.innerHTML = '';
    
    const total = state.filteredReviews.length;
    
    if (total === 0) {
        tbody.innerHTML = `<tr><td colspan="9" class="p-8 text-center text-on-surface-variant">Tidak ada data yang cocok dengan kriteria filter/pencarian.</td></tr>`;
        if (cardList) {
            cardList.innerHTML = `<div class="p-6 text-center text-on-surface-variant">Tidak ada data yang cocok dengan kriteria filter/pencarian.</div>`;
        }
        if (pagination) pagination.innerHTML = '';
        if (entriesInfo) entriesInfo.innerText = `Menampilkan 0 sampai 0 dari 0 ulasan`;
        return;
    }
    
    // Page logic
    const startIdx = (state.currentPage - 1) * state.rowsPerPage;
    const endIdx = Math.min(startIdx + state.rowsPerPage, total);
    const paginatedItems = state.filteredReviews.slice(startIdx, endIdx);
    
    // Render Rows
    paginatedItems.forEach(r => {
        const tr = document.createElement("tr");
        tr.className = `hover:bg-surface-container-lowest/50 transition-colors`;
        
        // Sentiment tag styling
        let tagClass = "bg-surface-variant text-on-surface-variant";
        if (r.sentiment === "Positif") tagClass = "bg-tertiary-fixed text-on-tertiary-fixed";
        else if (r.sentiment === "Negatif") tagClass = "bg-secondary-fixed text-on-secondary-fixed";
        else if (r.sentiment === "Netral") tagClass = "bg-primary-fixed/30 text-on-primary-fixed-variant";
        
        const subset = r.subset || "Data Latih";
        const subsetClass = subset === "Data Uji"
            ? "bg-tertiary-fixed/40 text-tertiary"
            : "bg-primary-fixed/40 text-primary";
        
        tr.innerHTML = `
            <td class="py-4 px-md text-on-background font-medium">${escapeHTML(r.username)}</td>
            <td class="py-4 px-md text-center text-on-surface-variant">${escapeHTML(r.review_date || '-')}</td>
            <td class="py-4 px-md text-on-surface-variant max-w-sm overflow-hidden text-ellipsis">${escapeHTML(r.comment_raw)}</td>
            <td class="py-4 px-md text-on-surface-variant max-w-sm overflow-hidden text-ellipsis">${escapeHTML(r.comment_clean || '-')}</td>
            <td class="py-4 px-md text-center">
                <div class="flex items-center justify-center text-tertiary">
                    <span class="material-symbols-outlined text-[16px]" style="font-variation-settings: 'FILL' 1;">star</span>
                    <span class="ml-1 font-bold">${escapeHTML(r.rating)}</span>
                </div>
            </td>
            <td class="py-4 px-md text-center">
                <span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold ${tagClass}">${escapeHTML(r.sentiment)}</span>
            </td>
            <td class="py-4 px-md text-center text-primary font-semibold">${escapeHTML(r.prediksi_naive_bayes || r.sentiment)}</td>
            <td class="py-4 px-md text-center text-tertiary font-semibold">${escapeHTML(r.prediksi_knn || r.sentiment)}</td>
            <td class="py-4 px-md text-center">
                <span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold ${subsetClass}">${escapeHTML(subset)}</span>
            </td>
        `;
        tbody.appendChild(tr);

        if (cardList) {
            const card = document.createElement("article");
            card.className = "p-4 space-y-3 bg-surface-container-lowest/40";
            card.innerHTML = `
                <div class="flex items-start justify-between gap-3">
                    <div class="min-w-0">
                        <div class="font-semibold text-on-background break-words">${escapeHTML(r.username)}</div>
                        <div class="text-xs text-on-surface-variant">${escapeHTML(r.review_date || '-')} · Rating ${escapeHTML(r.rating)}</div>
                    </div>
                    <span class="inline-flex items-center px-2.5 py-0.5 rounded-lg text-xs font-semibold ${tagClass}">${escapeHTML(r.sentiment)}</span>
                </div>
                <p class="text-sm text-on-surface-variant leading-relaxed break-words">${escapeHTML(r.comment_raw)}</p>
                <div class="rounded-lg bg-surface-container-low p-3 text-xs text-on-surface-variant break-words">
                    <span class="font-semibold text-on-surface">Ulasan bersih:</span> ${escapeHTML(r.comment_clean || '-')}
                </div>
                <div class="grid grid-cols-2 gap-2 text-xs">
                    <div class="rounded-lg bg-primary-fixed/30 p-2">
                        <span class="block text-on-surface-variant">Naive Bayes</span>
                        <span class="font-semibold text-primary">${escapeHTML(r.prediksi_naive_bayes || r.sentiment)}</span>
                    </div>
                    <div class="rounded-lg bg-tertiary-fixed/30 p-2">
                        <span class="block text-on-surface-variant">KNN</span>
                        <span class="font-semibold text-tertiary">${escapeHTML(r.prediksi_knn || r.sentiment)}</span>
                    </div>
                </div>
                <span class="inline-flex items-center px-2.5 py-0.5 rounded-lg text-xs font-semibold ${subsetClass}">${escapeHTML(subset)}</span>
            `;
            cardList.appendChild(card);
        }
    });
    
    // Update pagination tags
    if (entriesInfo) {
        entriesInfo.innerText = `Menampilkan ${startIdx + 1} sampai ${endIdx} dari ${total} ulasan`;
    }
    
    if (pagination) {
        pagination.innerHTML = '';
        const totalPages = Math.ceil(total / state.rowsPerPage);
        
        const prevBtn = document.createElement("button");
        prevBtn.className = "px-3 py-1 rounded border border-outline-variant text-on-surface-variant hover:bg-surface-container-low disabled:opacity-50 text-xs";
        prevBtn.innerText = "Sebelumnya";
        prevBtn.disabled = state.currentPage === 1;
        prevBtn.onclick = () => {
            if (state.currentPage > 1) {
                state.currentPage--;
                renderTable();
            }
        };
        pagination.appendChild(prevBtn);
        
        // Render 3 numeric pages around current page
        let startPage = Math.max(1, state.currentPage - 1);
        let endPage = Math.min(totalPages, startPage + 2);
        if (endPage - startPage < 2) {
            startPage = Math.max(1, endPage - 2);
        }
        
        for (let i = startPage; i <= endPage; i++) {
            const numBtn = document.createElement("button");
            numBtn.className = `px-3 py-1 rounded text-xs transition-all ${i === state.currentPage ? 'bg-primary-container text-on-primary-container font-semibold' : 'border border-outline-variant text-on-surface-variant hover:bg-surface-container-low'}`;
            numBtn.innerText = i;
            numBtn.onclick = () => {
                state.currentPage = i;
                renderTable();
            };
            pagination.appendChild(numBtn);
        }
        
        const nextBtn = document.createElement("button");
        nextBtn.className = "px-3 py-1 rounded border border-outline-variant text-on-surface-variant hover:bg-surface-container-low disabled:opacity-50 text-xs";
        nextBtn.innerText = "Berikutnya";
        nextBtn.disabled = state.currentPage === totalPages;
        nextBtn.onclick = () => {
            if (state.currentPage < totalPages) {
                state.currentPage++;
                renderTable();
            }
        };
        pagination.appendChild(nextBtn);
    }
}

// Live text sentiment classifier & visual preprocessor
function testSentiment() {
    const text = document.getElementById("test-text").value;
    if (!text) {
        alert("Silakan tulis kalimat untuk diklasifikasikan.");
        return;
    }
    renderExplanation("test", null);
    
    fetch(`${API_BASE_URL}/api/predict`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: text })
    })
    .then(res => {
        if (!res.ok) {
            return res.json().then(errData => {
                throw new Error(errData.detail || "Gagal memprediksi sentimen.");
            });
        }
        return res.json();
    })
    .then(data => {
        // Predictions
        document.getElementById("output-nb-pred").innerText = data.nb_pred;
        document.getElementById("output-knn-pred").innerText = data.knn_pred;
        const nbProb = data.nb_probability || {};
        const nbProbText = Object.keys(nbProb).length
            ? Object.entries(nbProb).map(([label, value]) => `${label}: ${Math.round(value * 100)}%`).join(", ")
            : "-";
        document.getElementById("output-nb-prob").innerText = `Probabilitas: ${nbProbText}`;
        const neighbors = data.knn_neighbors || [];
        document.getElementById("output-knn-neighbors").innerText = neighbors.length
            ? `Tetangga: ${neighbors.map(n => `#${n.index} (${n.distance})`).join(", ")}`
            : "Tetangga: -";
        
        // Preprocess steps visual
        const prep = data.preprocessed;
        document.getElementById("stage-cleaned").innerText = prep.cleaned || 'N/A';
        document.getElementById("stage-normalized").innerText = prep.normalized || 'N/A';
        document.getElementById("stage-stemmed").innerText = prep.stemmed || 'N/A';
        document.getElementById("stage-final").innerText = prep.final || 'N/A';
        
        renderExplanation("test", data.explanation);
    })
    .catch(err => {
        console.error("API error classifying text:", err);
        alert("Gagal klasifikasi: " + getAPIErrorMessage(err));
    });
}

// Download dataset as CSV file with UTF-8 BOM
function downloadCSV() {
    if (!state.reviews || state.reviews.length === 0) {
        alert("Dataset kosong. Silakan ambil ulasan terlebih dahulu sebelum mengunduh.");
        return;
    }
    
    const split = state.stats.split_summary || {};
    const dateSummary = state.stats.date_summary || {};
    const trainRows = state.reviews.filter(r => (r.subset || "Data Latih") === "Data Latih");
    const testRows = state.reviews.filter(r => r.subset === "Data Uji");
    const header = ["No", "Tanggal Ulasan", "Bulan", "Tahun", "Username", "Ulasan Asli", "Ulasan Bersih", "Rating", "Label Sentimen", "Prediksi Naive Bayes", "Prediksi KNN", "Subset Data"];
    
    const rows = [
        ["RINGKASAN PEMBAGIAN DATASET"],
        ["Total Dataset", state.reviews.length],
        ["Data Latih", trainRows.length, `${split.train_pct || 0}%`],
        ["Data Uji", testRows.length, `${split.test_pct || 0}%`],
        ["Periode Tanggal", dateSummary.start_date || "-", dateSummary.end_date || "-"],
        ["Jumlah Bulan Terwakili", dateSummary.month_count || 0],
        ["Jumlah Tahun Terwakili", dateSummary.year_count || 0],
        ["Metode", split.method || "Train-test split 80/20 dengan random_state=42"],
        [],
        ["KELOMPOK DATA LATIH"],
        header
    ];
    
    const appendReviewRows = (items, subsetLabel) => {
        items.forEach((r, idx) => {
        // Hapus baris baru (newline) dari ulasan agar tidak merusak baris tabel di Excel
        const commentRawCleaned = String(r.comment_raw).replace(/[\r\n]+/g, " ");
        const commentCleanCleaned = String(r.comment_clean || "").replace(/[\r\n]+/g, " ");
        
        rows.push([
            idx + 1,
            r.review_date || "",
            r.review_month || "",
            r.review_year || "",
            r.username,
            commentRawCleaned,
            commentCleanCleaned,
            r.rating,
            r.sentiment,
            r.prediksi_naive_bayes || r.sentiment,
            r.prediksi_knn || r.sentiment,
            subsetLabel
        ]);
        });
    };

    appendReviewRows(trainRows, "Data Latih");
    rows.push([]);
    rows.push(["KELOMPOK DATA UJI"]);
    rows.push(header);
    appendReviewRows(testRows, "Data Uji");
    
    // Gunakan sep=, di baris pertama agar Excel otomatis memisahkan kolom secara rapi
    const csvString = "sep=,\n" + rows.map(e => e.map(val => `"${String(val).replace(/"/g, '""')}"`).join(",")).join("\n");
    
    // Create a Blob with UTF-8 BOM so Excel opens it with correct encoding (especially for emojis/special characters)
    const blob = new Blob(["\ufeff" + csvString], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    
    const link = document.createElement("a");
    link.setAttribute("href", url);
    const filename = `dataset_hanasui_${state.activeProduct}_${new Date().toISOString().slice(0, 10)}.csv`;
    link.setAttribute("download", filename);
    link.style.visibility = 'hidden';
    
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
}

// Export report by opening browser print view styled for PDF print
function exportReport() {
    if (!state.reviews || state.reviews.length === 0) {
        alert("Dataset kosong. Silakan ambil ulasan terlebih dahulu.");
        return;
    }
    
    // Trigger standard browser print window, which allows saving as PDF elegantly
    window.print();
}

function downloadBackendReport() {
    window.open(`${API_BASE_URL}/api/export/report`, "_blank");
}
