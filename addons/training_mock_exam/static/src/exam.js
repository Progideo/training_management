import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";

const RETRY_STATUS = [409, 429, 502, 503, 504];
const RETRY_DELAYS = [500, 1000, 2000];

// The countdown is survey.SurveyTimer, unmodified. This interaction adds P07
// navigation and per-change saves to the native survey question widgets.
export class TrainingExam extends Interaction {
    static selector = ".o_training_exam";
    dynamicContent = {
        ".o_survey_form_choice_item, .tm_review": { "t-on-change": this.onChange },
        ".tm_clear": { "t-on-click": this.onClear },
        ".tm_question_link": { "t-on-click": this.onNavigate },
        ".tm_previous": { "t-on-click": () => this.show(this.current - 1) },
        ".tm_next": { "t-on-click": () => this.show(this.current + 1) },
        ".tm_summary": { "t-on-click": this.onSummary },
        ".tm_submit": { "t-on-click": this.onSubmit },
        ".tm_back": { "t-on-click": this.onBack },
        ".tm_retry": { "t-on-click": this.onRetry },
        ".o_survey_timer": { "t-on-time_up": this.onExpired },
        _window: { "t-on-beforeunload": this.beforeUnload },
    };
    setup() {
        this.questions = [...this.el.querySelectorAll(".tm_question")];
        this.queue = Promise.resolve();
        this.failed = false;
        this.unsaved = new Map();
        this.recovering = false;
        this.ending = false;
        this.current = 0;
    }
    start() {
        // The palette stays open beside the question on wide screens and
        // folds into one summary line on phones.
        const palette = this.el.querySelector(".tm_palette_box");
        if (palette) { palette.open = window.matchMedia("(min-width: 992px)").matches; }
        this.show(0, false);
        this.updatePalette();
        this.watchTimer();
    }
    watchTimer() {
        // Display only: the native timer counts, the server decides expiry.
        const timer = this.el.querySelector(".o_survey_timer");
        const box = this.el.querySelector(".o_tm_exam_timer");
        if (!timer || !box) { return; }
        const check = () => {
            const [minutes, seconds] = timer.textContent.split(":").map(Number);
            box.classList.toggle("o_tm_exam_timer_low", Number.isFinite(seconds) && minutes * 60 + seconds <= 300);
        };
        check();
        this.timerWatch = setInterval(check, 1000);
        this.registerCleanup(() => clearInterval(this.timerWatch));
    }
    status(text, error = false) {
        const status = this.el.querySelector(".tm_save_status");
        status.textContent = text;
        status.classList.toggle("o_tm_exam_status_error", error);
    }
    answered(question) {
        return !!question.querySelector(".o_survey_form_choice_item:checked");
    }
    marked(question) {
        return question.querySelector(".tm_review").checked;
    }
    async send(values) {
        // A transient conflict or network loss replays the same idempotent payload
        // before asking the user. A stalled request keeps its own 15 s limit.
        for (let attempt = 0; ; attempt++) {
            let response;
            try {
                response = await this.post(values);
            } catch (error) {
                if (error.name === "AbortError" || attempt >= RETRY_DELAYS.length) {
                    throw error;
                }
            }
            if (response?.ok && response.headers.get("Content-Type")?.includes("application/json")) {
                return await response.json();
            }
            if (response && (attempt >= RETRY_DELAYS.length || !RETRY_STATUS.includes(response.status))) {
                throw new Error("Exam operation refused");
            }
            const delay = RETRY_DELAYS[attempt];
            await new Promise((resolve) => setTimeout(resolve, delay + Math.random() * delay));
        }
    }
    async post(values) {
        const data = new FormData();
        data.set("csrf_token", this.el.querySelector("[name=csrf_token]").value);
        for (const [key, value] of Object.entries(values)) {
            data.set(key, value);
        }
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 15000);
        try {
            return await fetch(this.el.dataset.endpoint, { method: "POST", body: data, signal: controller.signal });
        } finally {
            clearTimeout(timeout);
        }
    }
    onChange(ev) {
        this.save(ev.target.closest(".tm_question"));
    }
    onClear(ev) {
        const question = ev.target.closest(".tm_question");
        question.querySelectorAll(".o_survey_form_choice_item").forEach((input) => { input.checked = false; });
        this.save(question);
    }
    save(question) {
        if (this.ending) { return; }
        // Keep the latest local value per question until its exact payload is acknowledged.
        // It stays in this page only; no private answers are persisted in browser storage.
        const values = {
            question: question.dataset.question,
            choices: JSON.stringify([...question.querySelectorAll(".o_survey_form_choice_item:checked")].map((i) => Number(i.value))),
            marked: question.querySelector(".tm_review").checked ? "1" : "0",
        };
        this.unsaved.set(values.question, values);
        this.refreshStatus();
        this.flush();
        this.updatePalette();
    }
    flush() {
        this.queue = this.queue.then(async () => {
            while (this.unsaved.size && !this.failed) {
                const [key, values] = this.unsaved.entries().next().value;
                try {
                    const result = await this.send(values);
                    if (result.done) { this.finished(); return; }
                    if (this.unsaved.get(key) === values) { this.unsaved.delete(key); }
                } catch {
                    this.failed = true;
                }
                this.refreshStatus();
                this.updatePalette();
            }
        });
        return this.queue;
    }
    refreshStatus() {
        this.el.querySelector(".tm_retry").hidden = !this.failed;
        this.el.querySelector(".tm_retry").disabled = this.recovering;
        if (this.failed) {
            this.status(_t("%s question(s) not confirmed on the server. Check your connection, then retry saving. Keep this page open.", this.unsaved.size), true);
        } else {
            this.status(this.unsaved.size ? _t("Saving…") : _t("✓ Answers saved"));
        }
    }
    freeze(value) {
        this.ending = value;
        this.questions.forEach((question) => { question.disabled = value; });
        this.el.querySelector(".tm_submit").disabled = value;
    }
    finished() {
        this.freeze(true);
        this.unsaved.clear();
        this.failed = false;
        window.location.reload();
    }
    async onRetry() {
        if (this.ending || this.recovering) { return; }
        this.recovering = true;
        this.refreshStatus();
        await this.queue;
        try {
            // Recheck the server deadline before replaying local answers.
            const result = await this.send({ kind: "status" });
            if (result.done) { this.finished(); return; }
            this.failed = false;
            await this.flush();
        } catch {
            this.failed = true;
        } finally {
            this.recovering = false;
            this.refreshStatus();
        }
    }
    beforeUnload(ev) {
        if (this.unsaved.size || this.failed) { ev.preventDefault(); ev.returnValue = ""; }
    }
    show(index, focus = true) {
        this.current = Math.max(0, Math.min(this.questions.length - 1, index));
        this.recap(false);
        this.questions.forEach((q, i) => { q.hidden = i !== this.current; });
        this.el.querySelector(".tm_position").textContent = this.current + 1;
        this.el.querySelector(".tm_previous").disabled = this.current === 0;
        this.el.querySelector(".tm_next").disabled = this.current === this.questions.length - 1;
        if (focus) { this.questions[this.current]?.querySelector("legend").focus(); }
        this.updatePalette();
    }
    recap(open) {
        this.el.querySelector(".tm_recap").hidden = !open;
        this.el.querySelector(".o_tm_exam_nav").hidden = open;
        if (open) { this.questions.forEach((q) => { q.hidden = true; }); }
    }
    onNavigate(ev) {
        const palette = this.el.querySelector(".tm_palette_box");
        if (palette && !window.matchMedia("(min-width: 992px)").matches) { palette.open = false; }
        this.show(this.questions.findIndex((q) => q.dataset.question === ev.currentTarget.dataset.question));
    }
    onBack() {
        this.show(this.current);
    }
    updatePalette() {
        let answeredCount = 0;
        let markedCount = 0;
        this.el.querySelectorAll(".tm_question_link").forEach((button, index) => {
            const question = this.questions[index];
            const answered = this.answered(question);
            const review = this.marked(question);
            answeredCount += answered;
            markedCount += review;
            question.querySelector(".tm_question_save_state").textContent = this.unsaved.has(question.dataset.question) ? _t("Changes not yet confirmed on the server") : _t("Saved on the server.");
            button.classList.toggle("tm_answered", answered);
            button.classList.toggle("tm_marked", review);
            button.setAttribute("aria-label", _t("Question %s", index + 1) + ": " + (answered ? _t("Answered") : _t("Unanswered")) + (review ? ", " + _t("Marked for review") : ""));
            button.setAttribute("aria-current", index === this.current ? "step" : "false");
        });
        const counts = {
            ".tm_count_answered": answeredCount,
            ".tm_count_unanswered": this.questions.length - answeredCount,
            ".tm_count_marked": markedCount,
        };
        for (const [selector, value] of Object.entries(counts)) {
            this.el.querySelectorAll(selector).forEach((el) => { el.textContent = value; });
        }
        const fill = this.el.querySelector(".tm_progress_fill");
        if (fill) { fill.style.width = `${this.questions.length ? (100 * answeredCount) / this.questions.length : 0}%`; }
    }
    onSummary() {
        const answered = this.questions.filter((q) => this.answered(q)).length;
        const marked = this.questions.filter((q) => this.marked(q)).length;
        this.el.querySelector(".tm_recap_answered").textContent = answered;
        this.el.querySelector(".tm_recap_unanswered").textContent = this.questions.length - answered;
        this.el.querySelector(".tm_recap_marked").textContent = marked;
        const list = this.el.querySelector(".tm_recap_list");
        list.replaceChildren();
        this.questions.forEach((question, index) => {
            const missing = !this.answered(question);
            if (!missing && !this.marked(question)) { return; }
            const item = document.createElement("li");
            const button = document.createElement("button");
            button.type = "button";
            button.className = "o_tm_exam_recap_item";
            const title = document.createElement("span");
            title.textContent = question.querySelector("legend").textContent.replace(/\s+/g, " ").trim();
            const state = document.createElement("strong");
            state.textContent = missing ? _t("Unanswered") : _t("Marked");
            state.className = missing ? "o_tm_exam_recap_missing" : "o_tm_exam_recap_marked";
            button.append(title, state);
            button.addEventListener("click", () => this.show(index));
            item.append(button);
            list.append(item);
        });
        this.el.querySelector(".tm_recap_check").hidden = !list.children.length;
        this.recap(true);
        this.el.querySelector("#exam-recap-title")?.focus();
    }
    async onSubmit() {
        if (this.ending || this.recovering) { return; }
        this.freeze(true);
        await this.queue;
        if (this.failed || this.unsaved.size) {
            this.freeze(false);
            this.status(_t("Before submitting, retry saving the unconfirmed answers."), true);
            return;
        }
        try {
            await this.send({ kind: "submit" });
            this.finished();
        } catch {
            this.freeze(false);
            this.status(_t("Submission not confirmed. Check your connection and retry."), true);
        }
    }
    async onExpired() {
        // A native timer event prompts the server; only the server decides expiry.
        // Pending unsent answers are not replayed after the deadline.
        if (this.ending || this.recovering) { return; }
        this.freeze(true);
        await this.queue;
        try {
            const result = await this.send({ kind: "status" });
            if (result.done) { this.finished(); return; }
        } catch {
            this.failed = true;
            this.refreshStatus();
            this.status(_t("Time elapsed. Only answers received before the server deadline are retained. Reconnect to see the result."), true);
        }
        this.freeze(false);
    }
}
registry.category("public.interactions").add("training_mock_exam.exam", TrainingExam);
