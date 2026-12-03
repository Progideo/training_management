import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class TrainingAttendance extends Interaction {
    static selector = ".o_training_attendance_form";
    dynamicContent = {
        "select[name=attendance], input[name=attendance]": { "t-on-change": this.updateWording },
        _root: { "t-on-submit": this.checkDrawing },
    };
    start() { this.updateWording(); }
    checkDrawing(ev) {
        // A fresh drawing is required for each half-day; the server checks it again.
        const drawing = this.el.querySelector("input[name=drawing]");
        const missing = this.el.querySelector(".tm_attendance_drawing_missing");
        if (drawing && !drawing.value) {
            ev.preventDefault();
            if (missing) { missing.hidden = false; }
        }
    }
    updateWording() {
        const label = this.el.querySelector(".tm_attendance_wording");
        if (label) {
            const choice = this.el.querySelector("input[name=attendance]:checked, select[name=attendance]");
            label.textContent = choice?.value === "absent" ? label.dataset.absent : label.dataset.present;
        }
    }
}
registry.category("public.interactions").add("training_management.attendance", TrainingAttendance);

function openAttendanceTarget() {
    const target = document.getElementById(decodeURIComponent(window.location.hash.slice(1)));
    if (target?.classList.contains("tm_attendance_details")) {
        target.open = true;
    }
}
window.addEventListener("hashchange", openAttendanceTarget);
if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", openAttendanceTarget);
} else {
    openAttendanceTarget();
}
