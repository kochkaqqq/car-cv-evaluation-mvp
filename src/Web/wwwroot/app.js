"use strict";

const form = document.querySelector("#upload-form");
const input = document.querySelector("#photo");
const picker = document.querySelector("#picker");
const pickerText = document.querySelector("#picker-text");
const fileName = document.querySelector("#file-name");
const preview = document.querySelector("#preview");
const image = document.querySelector("#photo-preview");
const overlayControl = document.querySelector("#overlay-control");
const mode = document.querySelector("#overlay-mode");
const overlay = document.querySelector("#overlay");
const run = document.querySelector("#run");
const notice = document.querySelector("#notice");
const resultPanel = document.querySelector("#result-panel");
const placeholder = document.querySelector("#placeholder");
const status = document.querySelector("#result-status");
const results = document.querySelector("#results");

const labels = {
    crack: "Трещина",
    dent: "Вмятина",
    "glass shatter": "Разбитое стекло",
    "lamp broken": "Разбитая фара",
    scratch: "Царапина",
    "tire flat": "Спущенная шина"
};
const colors = {
    crack: "#facc15",
    dent: "#38bdf8",
    "glass shatter": "#fb7185",
    "lamp broken": "#fbbf24",
    scratch: "#a78bfa",
    "tire flat": "#4ade80"
};
const percent = new Intl.NumberFormat("ru", { style: "percent", maximumFractionDigits: 1 });
let previewUrl;
let assessment;

function showNotice(message = "") {
    notice.textContent = message;
    notice.hidden = !message;
}

function resetResults(message) {
    assessment = undefined;
    results.replaceChildren();
    results.hidden = true;
    placeholder.hidden = false;
    status.textContent = message;
    overlayControl.hidden = true;
    drawOverlay();
}

input.addEventListener("change", () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = undefined;
    preview.hidden = true;
    image.removeAttribute("src");
    showNotice();
    resetResults("Здесь появятся результаты анализа.");

    const file = input.files[0];
    if (file && (!/\.(jpe?g|png|webp)$/i.test(file.name) || !file.size || file.size > 20 * 1024 * 1024)) {
        input.value = "";
        showNotice("Выберите непустое фото JPEG, PNG или WebP размером до 20 МиБ.");
    }

    const selected = input.files[0];
    run.disabled = !selected;
    fileName.hidden = !selected;
    fileName.textContent = selected?.name ?? "";
    picker.classList.toggle("compact", Boolean(selected));
    pickerText.textContent = selected ? "Выбрать другое фото" : "Выбрать фотографию";
    if (selected) {
        previewUrl = URL.createObjectURL(selected);
        image.src = previewUrl;
    }
});

image.addEventListener("load", () => {
    preview.hidden = false;
    drawOverlay();
});
image.addEventListener("error", () => {
    preview.hidden = true;
});
mode.addEventListener("change", drawOverlay);

form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!input.files.length || input.disabled) return;

    const body = new FormData(form);
    input.disabled = run.disabled = true;
    run.textContent = "Анализируем…";
    resultPanel.setAttribute("aria-busy", "true");
    showNotice();
    resetResults("Модели обрабатывают фотографию…");

    try {
        const response = await fetch("api/evaluations", { method: "POST", body });
        if (!response.ok) {
            const problem = await response.json().catch(() => null);
            throw new Error(response.status === 400 && problem?.title
                ? problem.title
                : "Обработка не удалась. Попробуйте ещё раз.");
        }
        assessment = (await response.json()).assessment;
        renderResults();
    } catch (error) {
        resetResults("Результаты анализа пока недоступны.");
        showNotice(error instanceof TypeError ? "Сервис недоступен. Попробуйте ещё раз." : error.message);
    } finally {
        input.disabled = run.disabled = false;
        run.textContent = "Оценить фото";
        resultPanel.removeAttribute("aria-busy");
    }
});

function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    if (className) node.className = className;
    return node;
}

function rows(entries) {
    const list = element("dl");
    for (const [label, value] of entries) {
        const row = element("div", "", "score");
        row.append(element("dt", label), element("dd", value));
        list.append(row);
    }
    return list;
}

function modelDetails(name, description, ...content) {
    const details = element("details", "", "model");
    const summary = element("summary", name);
    summary.append(element("span", description));
    const body = element("div", "", "model-content");
    body.append(...content);
    details.append(summary, body);
    return details;
}

function renderResults() {
    const { car, segmentation, classification } = assessment;
    const confidence = car.selectedConfidence ?? car.bestConfidence;
    const detection = element("div", "", car.detected ? "detection" : "detection no-car");
    detection.append(
        element("strong", car.detected ? "Автомобиль найден" : "Автомобиль не найден"),
        element("p", confidence == null ? car.model : car.model + " · уверенность " + percent.format(confidence))
    );
    results.append(detection);

    if (car.detected) {
        for (const [name, result] of Object.entries(segmentation)) {
            const items = Object.entries(result.counts).map(([label, count]) => [labels[label] ?? label, String(count)]);
            const summary = items.length
                ? items.map(([label, count]) => label + " × " + count).join(", ")
                : "Повреждения не найдены";
            const scores = result.instances.map(({ label, confidence }) => [
                labels[label] ?? label, percent.format(confidence)
            ]);
            results.append(modelDetails(name, summary,
                scores.length ? rows(scores) : element("p", "Областей выше порога модели нет.")));
        }

        for (const [name, result] of Object.entries(classification)) {
            const severity = result.heavy ? "Есть серьёзные повреждения" : "Нет видимых серьёзных повреждений";
            const severityRows = Object.entries(result.severityScores).map(([label, score]) => [label, percent.format(score)]);
            const damageRows = Object.entries(result.damageScores).map(([label, score]) => [labels[label] ?? label, percent.format(score)]);
            const flags = result.flags.map(label => labels[label] ?? label);
            results.append(modelDetails(name, severity,
                element("h3", "Серьёзность"), rows(severityRows),
                element("h3", "Типы повреждений"), rows(damageRows),
                element("p", flags.length ? "Выше порога 60% · " + flags.join(", ") : "Типов выше порога 60% нет.")));
        }

        mode.value = "car";
        overlayControl.hidden = false;
        drawOverlay();
    } else {
        results.append(element("p", "Анализ повреждений пропущен.", "result-note"));
    }

    placeholder.hidden = true;
    results.hidden = false;
}

function drawOverlay() {
    const ctx = overlay.getContext("2d");
    ctx.resetTransform();
    ctx.clearRect(0, 0, overlay.width, overlay.height);
    if (!assessment?.car.cropBox || !image.naturalWidth || mode.value === "none") return;

    const scale = Math.min(1, 1400 / Math.max(image.naturalWidth, image.naturalHeight));
    overlay.width = Math.round(image.naturalWidth * scale);
    overlay.height = Math.round(image.naturalHeight * scale);
    ctx.scale(scale, scale);
    ctx.lineWidth = Math.max(image.naturalWidth, image.naturalHeight) / 160;
    ctx.lineJoin = "round";

    const [left, top, right, bottom] = assessment.car.cropBox;
    if (mode.value === "car") {
        ctx.strokeStyle = "#4ade80";
        ctx.strokeRect(left, top, right - left, bottom - top);
        return;
    }

    ctx.translate(left, top);
    for (const { label, maskPolygonXy, boxXyxy } of assessment.segmentation[mode.value].instances) {
        const color = colors[label] ?? "#4ade80";
        ctx.strokeStyle = color;
        if (maskPolygonXy.length < 3) {
            const [x1, y1, x2, y2] = boxXyxy;
            ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
            continue;
        }
        ctx.beginPath();
        for (const [x, y] of maskPolygonXy) ctx.lineTo(x, y);
        ctx.closePath();
        ctx.fillStyle = color + "55";
        ctx.fill();
        ctx.stroke();
    }
}
