import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";

// Answering an evaluation as a mock exam: one question at a time, the whole form
// saved after each change. Without JavaScript the page keeps its plain form.
export class TrainingEvaluation extends Interaction {
    static selector = ".o_training_evaluation";
    dynamicContent = {
        ".tm_answer": { "t-on-change": this.onChange, "t-on-input": this.onInput },
        ".tm_clear": { "t-on-click": this.onClear },
        ".tm_question_link": { "t-on-click": this.onNavigate },
        ".tm_previous": { "t-on-click": () => this.show(this.current - 1) },
        ".tm_next": { "t-on-click": () => this.show(this.current + 1) },
        ".tm_summary": { "t-on-click": this.onSummary },
        ".tm_back": { "t-on-click": () => this.show(this.current) },
        ".tm_retry": { "t-on-click": this.onRetry },
        ".tm_submit": { "t-on-click": this.onSubmit },
        _window: { "t-on-beforeunload": this.beforeUnload },
    };
    setup() {
        this.questions = [...this.el.querySelectorAll(".tm_question")];
        this.queue = Promise.resolve();
        this.dirty = false;
        this.failed = false;
        this.current = 0;
    }
    start() {
        this.el.closest(".o_tm_eval").classList.add("tm_ready");
        const palette = this.el.querySelector(".tm_palette_box");
        if (palette) { palette.open = window.matchMedia("(min-width: 992px)").matches; }
        this.show(0, false);
    }
    answered(question) {
        const text = question.querySelector("textarea.tm_answer");
        return text ? !!text.value.trim() : !!question.querySelector(".tm_answer:checked");
    }
    status(text, error = false) {
        const status = this.el.querySelector(".tm_save_status");
        status.textContent = text;
        status.classList.toggle("o_tm_eval_status_error", error);
        this.el.querySelector(".tm_retry").hidden = !error;
    }
    onChange() {
        this.save();
    }
    onInput(ev) {
        // Written answers are saved once the person pauses typing.
        if (ev.target.tagName !== "TEXTAREA") { return; }
        this.updatePalette();
        clearTimeout(this.typing);
        this.typing = setTimeout(() => this.save(), 1200);
    }
    onClear(ev) {
        const question = ev.target.closest(".tm_question");
        question.querySelectorAll(".tm_answer").forEach((input) => {
            if (input.tagName === "TEXTAREA") { input.value = ""; } else { input.checked = false; }
        });
        this.save();
    }
    save() {
        this.dirty = true;
        this.status(_t("Saving…"));
        this.updatePalette();
        this.queue = this.queue.then(() => this.send());
        return this.queue;
    }
    async send() {
        if (!this.dirty) { return; }
        this.dirty = false;
        const data = new FormData(this.el);
        data.set("operation", "save");
        data.set("ajax", "1");
        try {
            const response = await fetch(this.el.dataset.endpoint, { method: "POST", body: data });
            const result = response.ok ? await response.json() : { ok: false };
            if (!result.ok) {
                this.failed = true;
                this.status(result.error || _t("Answers not saved. Check your connection, then retry."), true);
                return;
            }
            this.failed = false;
            if (!this.dirty) { this.status(_t("✓ Answers saved")); }
        } catch {
            this.failed = true;
            this.dirty = true;
            this.status(_t("Answers not saved. Check your connection, then retry."), true);
        }
    }
    onRetry() {
        this.dirty = true;
        this.queue = this.queue.then(() => this.send());
    }
    beforeUnload(ev) {
        if (this.dirty || this.failed) { ev.preventDefault(); ev.returnValue = ""; }
    }
    show(index, focus = true) {
        this.current = Math.max(0, Math.min(this.questions.length - 1, index));
        this.el.querySelector(".tm_recap").hidden = true;
        this.el.querySelector(".o_tm_eval_nav").hidden = false;
        this.questions.forEach((q, i) => { q.hidden = i !== this.current; });
        this.el.querySelector(".tm_position").textContent = this.current + 1;
        this.el.querySelector(".tm_previous").disabled = this.current === 0;
        this.el.querySelector(".tm_next").disabled = this.current === this.questions.length - 1;
        if (focus) { this.questions[this.current]?.querySelector("legend").focus(); }
        this.updatePalette();
    }
    onNavigate(ev) {
        const palette = this.el.querySelector(".tm_palette_box");
        if (palette && !window.matchMedia("(min-width: 992px)").matches) { palette.open = false; }
        this.show(this.questions.findIndex((q) => q.dataset.question === ev.currentTarget.dataset.question));
    }
    updatePalette() {
        let answeredCount = 0;
        this.el.querySelectorAll(".tm_question_link").forEach((button, index) => {
            const answered = this.answered(this.questions[index]);
            answeredCount += answered;
            button.classList.toggle("tm_answered", answered);
            button.setAttribute("aria-label", _t("Question %s", index + 1) + ": " + (answered ? _t("Answered") : _t("Unanswered")));
            button.setAttribute("aria-current", index === this.current ? "step" : "false");
        });
        this.el.querySelectorAll(".tm_count_answered").forEach((el) => { el.textContent = answeredCount; });
        this.el.querySelectorAll(".tm_count_unanswered").forEach((el) => { el.textContent = this.questions.length - answeredCount; });
        const fill = this.el.querySelector(".tm_progress_fill");
        if (fill) { fill.style.width = `${this.questions.length ? (100 * answeredCount) / this.questions.length : 0}%`; }
    }
    onSummary() {
        const missing = this.questions.filter((q) => !this.answered(q));
        this.el.querySelector(".tm_recap_answered").textContent = this.questions.length - missing.length;
        this.el.querySelector(".tm_recap_unanswered").textContent = missing.length;
        const list = this.el.querySelector(".tm_recap_list");
        list.replaceChildren();
        missing.forEach((question) => {
            const item = document.createElement("li");
            const button = document.createElement("button");
            button.type = "button";
            button.className = "o_tm_eval_recap_item";
            const title = document.createElement("span");
            title.textContent = question.querySelector("legend").textContent.replace(/\s+/g, " ").trim();
            const state = document.createElement("strong");
            state.textContent = _t("Unanswered");
            button.append(title, state);
            button.addEventListener("click", () => this.show(this.questions.indexOf(question)));
            item.append(button);
            list.append(item);
        });
        this.el.querySelector(".tm_recap_check").hidden = !missing.length;
        this.questions.forEach((q) => { q.hidden = true; });
        this.el.querySelector(".o_tm_eval_nav").hidden = true;
        this.el.querySelector(".tm_recap").hidden = false;
        this.el.querySelector("#evaluation-recap-title")?.focus();
    }
    async onSubmit(ev) {
        // The submission is a plain form post, once pending saves are done.
        ev.preventDefault();
        clearTimeout(this.typing);
        await this.queue;
        this.dirty = false;
        this.failed = false;
        const submit = document.createElement("input");
        submit.type = "hidden";
        submit.name = "operation";
        submit.value = "submit";
        this.el.append(submit);
        this.el.submit();
    }
}
registry.category("public.interactions").add("training_management.evaluation", TrainingEvaluation);
