import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";

// Trainer's correction: total, percentage and verdict follow each mark. The
// server computes and checks the same values when the result is validated.
export class TrainingEvaluationGrading extends Interaction {
    static selector = ".o_tm_grading";
    dynamicContent = {
        _document: { "t-on-input": this.onInput },
    };
    start() {
        this.update();
    }
    onInput(ev) {
        if (ev.target.matches(".o_tm_grading_mark, .tm_grading_score")) {
            this.update();
        }
    }
    update() {
        const threshold = parseFloat(this.el.dataset.threshold || "0");
        const verdict = this.el.querySelector(".tm_grading_verdict");
        const marks = [...document.querySelectorAll('.o_tm_grading_mark[form="evaluation-decision"]')];
        const scoreInput = this.el.querySelector(".tm_grading_score");
        let percent = null;
        if (marks.length) {
            const max = parseFloat(this.el.dataset.max || "0");
            let marked = 0;
            let missing = 0;
            for (const input of marks) {
                const value = parseFloat(input.value);
                if (input.value === "" || Number.isNaN(value)) {
                    missing++;
                } else {
                    marked += value;
                }
            }
            const total = parseFloat(this.el.dataset.autoPoints || "0") + marked;
            this.el.querySelector(".tm_grading_marked").textContent = this.format(marked);
            this.el.querySelector(".tm_grading_total").textContent = this.format(total);
            percent = max ? Math.max((total * 100) / max, 0) : 0;
            this.el.querySelector(".tm_grading_percent").textContent = Math.round(percent);
            const left = this.el.querySelector(".tm_grading_left");
            left.textContent = missing
                ? _t("%s open question(s) left to mark.", missing)
                : _t("Every open question is marked.");
            this.el.querySelector(".tm_grading_submit").disabled = missing > 0;
            if (missing) {
                percent = null;
            }
        } else if (scoreInput && scoreInput.value !== "") {
            percent = parseFloat(scoreInput.value);
        }
        if (verdict && percent !== null && !Number.isNaN(percent)) {
            verdict.textContent = percent >= threshold ? _t("Acquired") : _t("Not acquired");
        }
    }
    format(value) {
        return String(Math.round(value * 100) / 100);
    }
}

registry.category("public.interactions").add("training_management.evaluation_grading", TrainingEvaluationGrading);
