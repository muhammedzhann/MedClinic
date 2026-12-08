function validationMessage(field) {
    const { validity, value, type, required } = field;

    if (validity.badInput) {
        return "Мәнді дұрыс енгізіңіз.";
    }
    if (validity.valueMissing || (required && type !== "password" && !value.trim())) {
        return field.tagName === "SELECT" ? "Тізімнен мән таңдаңыз." : "Бұл өрісті толтырыңыз.";
    }
    if (!value) {
        return "";
    }
    if (type === "tel" && field.hasAttribute("data-phone-mask")) {
        if (!required && value === "+7") {
            return "";
        }
        if (!/^\+7 [0-9]{3} [0-9]{3} [0-9]{4}$/.test(value)) {
            return "Телефон нөмірін +7 778 078 4151 пішімінде енгізіңіз.";
        }
    }
    if (type === "email" && (validity.typeMismatch || !value.split("@")[1]?.includes("."))) {
        return "Email мекенжайын дұрыс енгізіңіз.";
    }
    if (type === "password" && Array.from(value).length < field.minLength) {
        return `Құпиясөз кемінде ${field.minLength} таңбадан тұруы керек.`;
    }
    if (validity.patternMismatch) {
        if (field.name === "iin") {
            return "ЖСН дәл 12 цифрдан тұруы керек.";
        }
        return field.title || "Мәннің пішімі дұрыс емес.";
    }
    if (validity.tooLong || (field.maxLength >= 0 && value.length > field.maxLength)) {
        return `Ең көбі ${field.maxLength} таңба енгізіңіз.`;
    }
    if (validity.rangeUnderflow) {
        return `${field.min} немесе одан үлкен мәнді таңдаңыз.`;
    }
    if (validity.rangeOverflow) {
        return `${field.max} немесе одан кіші мәнді таңдаңыз.`;
    }
    if (validity.stepMismatch) {
        return "Бүтін сан енгізіңіз.";
    }
    return "";
}

const bookingClose = document.querySelector("dialog[open] [data-booking-close]");
if (bookingClose) {
    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
            event.preventDefault();
            bookingClose.click();
        }
    });
}

function formatPhone(value) {
    const raw = value.trim();
    let digits = raw.replace(/[^0-9]/g, "");
    if (/^(?:\+7|7 )/.test(raw) || (/^[78]/.test(digits) && digits.length === 11)) {
        digits = digits.slice(1);
    }
    const groups = [digits.slice(0, 3), digits.slice(3, 6), digits.slice(6, 10)];
    return ["+7", ...groups.filter(Boolean)].join(" ");
}

for (const field of document.querySelectorAll("[data-phone-mask]")) {
    field.addEventListener("beforeinput", (event) => {
        if (event.inputType === "insertText" && event.data && /[^0-9]/.test(event.data)) {
            event.preventDefault();
            return;
        }
        if (field.selectionStart === field.selectionEnd && field.selectionStart <= 2) {
            field.setSelectionRange(2, 2);
            if (event.inputType === "deleteContentBackward") {
                event.preventDefault();
            }
        }
    });
    field.addEventListener("paste", (event) => {
        const pasted = event.clipboardData.getData("text").trim();
        if (!/^\+?[0-9]+(?: +[0-9]+)*$/.test(pasted)) {
            event.preventDefault();
        }
    });
    field.addEventListener("input", () => {
        const tailDigits = field.value.slice(field.selectionStart).replace(/[^0-9]/g, "").length;
        field.value = formatPhone(field.value);
        let caret = field.value.length;
        for (let remaining = tailDigits; remaining > 0 && caret > 2; caret--) {
            if (/[0-9]/.test(field.value[caret - 1])) {
                remaining--;
            }
        }
        field.setSelectionRange(caret, caret);
    });
}

for (const [formIndex, form] of document.querySelectorAll("form.entry-form, form[data-validate]").entries()) {
    form.noValidate = true;
    const fields = Array.from(form.elements).filter(
        (field) => field.willValidate && field.matches("input, select, textarea")
    );
    const checks = new Map(fields.map((field, fieldIndex) => {
        const label = field.closest("label");
        const error = label?.querySelector(".field-error") || document.createElement("span");
        if (!error.id) {
            error.id = `validation-${formIndex}-${fieldIndex}`;
            error.className = "field-error";
            error.hidden = true;
            field.after(error);
        }
        error.setAttribute("aria-live", "polite");
        const descriptions = new Set((field.getAttribute("aria-describedby") || "").split(/\s+/).filter(Boolean));
        descriptions.add(error.id);
        field.setAttribute("aria-describedby", Array.from(descriptions).join(" "));
        return [field, error];
    }));

    const validate = (field) => {
        field.setCustomValidity("");
        const message = validationMessage(field);
        field.setCustomValidity(message);
        const error = checks.get(field);
        error.textContent = message;
        error.hidden = !message;
        if (message) {
            field.setAttribute("aria-invalid", "true");
        } else {
            field.removeAttribute("aria-invalid");
        }
        return field.validity.valid;
    };
    form.addEventListener("focusout", ({ target }) => {
        if (checks.has(target) && !target.hasAttribute("aria-invalid")) {
            validate(target);
        }
    });
    for (const eventName of ["input", "change"]) {
        form.addEventListener(eventName, ({ target }) => {
            if (checks.has(target) && target.hasAttribute("aria-invalid")) {
                validate(target);
            }
        });
    }
    form.addEventListener("submit", (event) => {
        const invalidFields = fields.filter((field) => !validate(field));
        if (invalidFields.length) {
            event.preventDefault();
            invalidFields[0].focus();
        }
    });
}
